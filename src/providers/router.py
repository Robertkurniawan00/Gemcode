"""
9Router Smart Multi-Provider Gateway Engine for GemCode IDE.
Provides:
- Multi-provider connection registry (Gemini Pool, Ollama Local, OpenAI,
  Anthropic, OpenRouter, DeepSeek, Groq, Mistral, xAI, Together, Custom)
- 3-Tier Smart Auto-Fallback & Combo Model Stacks (fallback, round-robin,
  lowest-latency, cost-first)
- Cooldown-aware health tracking & live connection testing
- Built-in RTK Token Saver compression before upstream dispatch
- Persistent usage telemetry, cost estimation, and local gateway API keys
"""

import copy
import csv
import io
import json
import logging
import os
import secrets
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from .. import config as config_mod
from .base import BaseLLMProvider, mask_secrets
from .gemini_api import FREE_TIER_MODELS, GeminiAPIProvider, check_single_model_quota
from .ollama_provider import OllamaProvider
from .openai_compat import PROVIDER_PRESETS, OpenAICompatProvider, ProviderHTTPError
from .rtk import apply_rtk_to_contents


# Approximate USD per 1M tokens (input, output) for cost telemetry
MODEL_PRICE_PER_1M: Dict[str, Tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "o3-mini": (1.10, 4.40),
    "claude-3-7-sonnet": (3.00, 15.00),
    "claude-3-5-haiku": (0.80, 4.00),
    "deepseek-chat": (0.27, 1.10),
    "deepseek-reasoner": (0.55, 2.19),
    "codestral": (0.30, 0.90),
    "grok-3-mini": (0.30, 0.50),
    "grok-3": (3.00, 15.00),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-3.1-pro": (1.25, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-3-flash": (0.15, 0.60),
}
_SORTED_PRICE_PREFIXES: List[Tuple[str, Tuple[float, float]]] = sorted(
    MODEL_PRICE_PER_1M.items(), key=lambda kv: len(kv[0]), reverse=True
)


def estimate_cost_usd(
    model_id: str,
    prompt_tokens: int,
    output_tokens: int,
    tier: int = 3,
    cached_tokens: int = 0,
    custom_pricing: Optional[Dict[str, Tuple[float, float]]] = None,
) -> float:
    m = (model_id or "").lower()
    if ":free" in m or "ollama" in m or "flash-lite" in m:
        return 0.0
    eff_cached = max(0, min(prompt_tokens, int(cached_tokens or 0)))
    uncached_in = max(0, prompt_tokens - eff_cached)
    eff_in = uncached_in + (eff_cached * 0.25)
    if custom_pricing:
        for prefix, pair in sorted(custom_pricing.items(), key=lambda kv: len(str(kv[0])), reverse=True):
            if str(prefix).lower() in m and isinstance(pair, (list, tuple)) and len(pair) >= 2:
                return round((eff_in * float(pair[0]) + output_tokens * float(pair[1])) / 1_000_000.0, 6)
    for prefix, (in_p, out_p) in _SORTED_PRICE_PREFIXES:
        if prefix in m:
            return round((eff_in * in_p + output_tokens * out_p) / 1_000_000.0, 6)
    if tier >= 3:
        return 0.0
    return 0.0


def _mask_secret(secret: str) -> str:
    s = (secret or "").strip()
    if not s:
        return ""
    # Handle comma/newline multi-key pools gracefully
    parts = [p.strip() for p in s.replace("\n", ",").split(",") if p.strip()]
    masked_parts = []
    for p in parts:
        if len(p) > 12:
            masked_parts.append(f"{p[:6]}...{p[-4:]}")
        elif len(p) > 4:
            masked_parts.append(f"{p[:2]}***{p[-2:]}")
        else:
            masked_parts.append("***")
    return ", ".join(masked_parts)


def _protect_secret(secret: str) -> str:
    return config_mod.protect_secret(secret)


def _unprotect_secret(stored: str) -> str:
    return config_mod.unprotect_secret(stored)


def _default_router_state(app_cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = app_cfg if app_cfg is not None else config_mod.load_config()
    ollama_ep = (cfg.get("ollama_endpoint") or "http://127.0.0.1:11434").rstrip("/")
    ollama_model = cfg.get("ollama_model") or "qwen2.5-coder:7b"
    gemini_model = cfg.get("model") or "gemini-flash-lite-latest"

    return {
        "version": 1,
        "rtk_enabled": bool(cfg.get("rtk_enabled", True)),
        "rtk_max_tool_chars": int(cfg.get("rtk_max_tool_chars", 6000) or 6000),
        "auto_fallback": True,
        "free_only_mode": bool(cfg.get("free_only_mode", False)),
        "daily_budget_usd": max(0.0, float(cfg.get("daily_budget_usd", 0.0) or 0.0)),
        "smart_tier_downgrade": bool(cfg.get("smart_tier_downgrade", True)),
        "default_combo": str(cfg.get("router_default_combo") or "combo/smart-3tier"),
        "require_gateway_key": bool(cfg.get("router_require_key", False)),
        "connections": [
            {
                "id": "gemini_builtin",
                "name": "Google AI Studio (Key Pool)",
                "preset": "gemini",
                "type": "gemini_api",
                "tier": 3,
                "base_url": cfg.get("gemini_base_url") or GeminiAPIProvider.DEFAULT_BASE_URL,
                "api_key": "",  # Synced dynamically from settings.json unless overridden
                "use_app_key": True,
                "models": [m["id"] for m in FREE_TIER_MODELS],
                "enabled": True,
                "priority": 10,
            },
            {
                "id": "ollama_builtin",
                "name": "Ollama Local Runtime",
                "preset": "ollama",
                "type": "ollama",
                "tier": 3,
                "base_url": ollama_ep,
                "api_key": "",
                "use_app_key": True,
                "models": [ollama_model],
                "enabled": True,
                "priority": 90,
            },
        ],
        "combos": [
            {
                "id": "combo/smart-3tier",
                "name": "Smart 3-Tier Auto-Fallback",
                "description": "Prioritizes Tier 1 -> Tier 2 -> Gemini Free Pool -> Ollama Local fallback.",
                "strategy": "fallback",
                "auto_include_tiers": True,
                "targets": [
                    {"connection_id": "gemini_builtin", "model": gemini_model},
                    {"connection_id": "gemini_builtin", "model": "gemini-3.6-flash"},
                    {"connection_id": "gemini_builtin", "model": "gemini-3.5-flash"},
                    {"connection_id": "ollama_builtin", "model": ollama_model},
                ],
            },
            {
                "id": "combo/free-unlimited",
                "name": "Free & Local Unlimited",
                "description": "Cycles through free-tier Gemini models and falls back to local Ollama.",
                "strategy": "fallback",
                "auto_include_tiers": False,
                "targets": [
                    {"connection_id": "gemini_builtin", "model": "gemini-flash-lite-latest"},
                    {"connection_id": "gemini_builtin", "model": "gemini-3.8-flash"},
                    {"connection_id": "gemini_builtin", "model": "gemini-3.5-flash-lite"},
                    {"connection_id": "ollama_builtin", "model": ollama_model},
                ],
            },
            {
                "id": "combo/round-robin",
                "name": "Load-Balanced Round-Robin",
                "description": "Distributes requests evenly across active healthy models.",
                "strategy": "round-robin",
                "auto_include_tiers": False,
                "targets": [
                    {"connection_id": "gemini_builtin", "model": "gemini-flash-lite-latest"},
                    {"connection_id": "gemini_builtin", "model": "gemini-3.6-flash"},
                    {"connection_id": "gemini_builtin", "model": "gemini-3.5-flash"},
                ],
            },
            {
                "id": "combo/local-first",
                "name": "Offline-First (Ollama -> Cloud)",
                "description": "Runs locally via Ollama first and falls back to cloud only when offline.",
                "strategy": "fallback",
                "auto_include_tiers": False,
                "targets": [
                    {"connection_id": "ollama_builtin", "model": ollama_model},
                    {"connection_id": "gemini_builtin", "model": "gemini-flash-lite-latest"},
                ],
            },
        ],
        "gateway_keys": [],
    }


class SmartRouterProvider(BaseLLMProvider):
    """
    9Router-inspired Multi-Provider Smart Gateway.
    Implements BaseLLMProvider so both the internal AgentEngine and external
    /v1/chat/completions & /v1/messages gateway endpoints share the exact same
    3-tier routing, combo execution, RTK token compression, and telemetry.
    """

    DEFAULT_COOLDOWN_SEC = 30.0
    MAX_COOLDOWN_SEC = 180.0

    def __init__(
        self,
        app_config: Optional[Dict[str, Any]] = None,
        workspace_root: str = "",
        gemini_provider: Optional[GeminiAPIProvider] = None,
        ollama_provider: Optional[OllamaProvider] = None,
    ):
        self._lock = threading.RLock()
        self.workspace_root = workspace_root
        self.app_config = app_config if app_config is not None else config_mod.load_config()
        self.temperature = float(self.app_config.get("temperature", 0.2) or 0.2)
        self.thinking_budget = int(self.app_config.get("thinking_budget", 0) or 0)
        self.max_output_tokens = max(0, int(self.app_config.get("max_output_tokens", 0) or 0))
        self.request_timeout = max(15, min(300, int(self.app_config.get("api_timeout_seconds", 90) or 90)))

        self._builtin_gemini = gemini_provider
        self._builtin_ollama = ollama_provider
        self._provider_cache: Dict[str, BaseLLMProvider] = {}
        self._conn_runtime: Dict[str, Dict[str, Any]] = {}
        self._model_runtime: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._rr_cursors: Dict[str, int] = {}
        self._today_spend_date: Optional[Tuple[int, int, int]] = None
        self._today_spend_usd: float = 0.0
        self._last_metrics_save: float = 0.0

        self.router_config: Dict[str, Any] = self._load_router_config()
        self._load_model_metrics()
        if self.app_config.get("provider") == "router" and self.app_config.get("model"):
            self.model_name = str(self.app_config["model"])
        else:
            self.model_name = str(
                self.app_config.get("router_default_combo")
                or self.router_config.get("default_combo")
                or "combo/smart-3tier"
            )

    @property
    def config_path(self) -> Path:
        return Path(config_mod.CONFIG_FILE).resolve().parent / "router_config.json"

    @property
    def usage_path(self) -> Path:
        return Path(config_mod.CONFIG_FILE).resolve().parent / "router_usage.jsonl"

    @property
    def metrics_path(self) -> Path:
        return Path(config_mod.CONFIG_FILE).resolve().parent / "router_metrics.json"

    def _load_model_metrics(self):
        p = self.metrics_path
        if not p.is_file():
            return
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            for key_str, val in raw.items():
                if not isinstance(val, dict) or "::" not in key_str:
                    continue
                cid, mid = key_str.split("::", 1)
                self._model_runtime[(cid, mid)] = {
                    "cooldown_until": 0.0,
                    "consecutive_errors": int(val.get("consecutive_errors") or 0),
                    "requests": int(val.get("requests") or 0),
                    "successes": int(val.get("successes") or 0),
                    "avg_latency_ms": int(val.get("avg_latency_ms") or 0),
                    "last_error": mask_secrets(str(val.get("last_error") or "")),
                }
        except Exception:
            pass

    def _save_model_metrics(self, force: bool = False):
        now = time.time()
        if not force and (now - self._last_metrics_save) < 10.0:
            return
        self._last_metrics_save = now
        try:
            self.metrics_path.parent.mkdir(parents=True, exist_ok=True)
            out: Dict[str, Any] = {}
            for (cid, mid), val in list(self._model_runtime.items())[:200]:
                out[f"{cid}::{mid}"] = {
                    "consecutive_errors": int(val.get("consecutive_errors") or 0),
                    "requests": int(val.get("requests") or 0),
                    "successes": int(val.get("successes") or 0),
                    "avg_latency_ms": int(val.get("avg_latency_ms") or 0),
                    "last_error": mask_secrets(str(val.get("last_error") or ""))[:180],
                }
            tmp_p = self.metrics_path.with_suffix(".json.tmp")
            with open(tmp_p, "w", encoding="utf-8") as f:
                f.write(json.dumps(out, indent=2))
            os.replace(tmp_p, self.metrics_path)
        except Exception as exc:
            logging.getLogger(__name__).debug("Failed to persist router model metrics: %s", exc)

    def _load_router_config(self) -> Dict[str, Any]:
        default_cfg = _default_router_state(self.app_config)
        p = self.config_path
        if p.is_file():
            try:
                loaded = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    merged = dict(default_cfg)
                    for k in ("rtk_enabled", "rtk_max_tool_chars", "auto_fallback", "free_only_mode", "daily_budget_usd", "smart_tier_downgrade", "default_combo", "require_gateway_key", "model_pricing_overrides"):
                        if k in loaded:
                            merged[k] = loaded[k]
                    if isinstance(loaded.get("connections"), list) and loaded["connections"]:
                        conns = copy.deepcopy(loaded["connections"])
                        for c in conns:
                            if isinstance(c, dict) and c.get("api_key"):
                                c["api_key"] = _unprotect_secret(c["api_key"])
                        merged["connections"] = conns
                    if isinstance(loaded.get("combos"), list) and loaded["combos"]:
                        merged["combos"] = loaded["combos"]
                    if isinstance(loaded.get("gateway_keys"), list):
                        gkeys = copy.deepcopy(loaded["gateway_keys"])
                        for k in gkeys:
                            if isinstance(k, dict) and k.get("token"):
                                k["token"] = _unprotect_secret(k["token"])
                        merged["gateway_keys"] = gkeys
                    return merged
            except Exception:
                pass
        return default_cfg

    def _save_router_config(self):
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            to_save = copy.deepcopy(self.router_config)
            for c in to_save.get("connections", []):
                if isinstance(c, dict) and c.get("api_key"):
                    c["api_key"] = _protect_secret(c["api_key"])
            for k in to_save.get("gateway_keys", []):
                if isinstance(k, dict) and k.get("token"):
                    k["token"] = _protect_secret(k["token"])
            tmp_path = self.config_path.with_suffix(".json.tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(json.dumps(to_save, indent=2))
            os.replace(tmp_path, self.config_path)
        except Exception as e:
            print(f"[Warning] Failed to save router_config.json: {e}")

    def sync_app_config(
        self,
        app_cfg: Dict[str, Any],
        workspace_root: str = "",
        gemini_provider: Optional[GeminiAPIProvider] = None,
        ollama_provider: Optional[OllamaProvider] = None,
    ):
        with self._lock:
            self.app_config = app_cfg or config_mod.load_config()
            if workspace_root is not None:
                self.workspace_root = workspace_root
            self.temperature = float(self.app_config.get("temperature", 0.2) or 0.2)
            self.thinking_budget = int(self.app_config.get("thinking_budget", 0) or 0)
            self.max_output_tokens = max(0, int(self.app_config.get("max_output_tokens", 0) or 0))
            self.request_timeout = max(15, min(300, int(self.app_config.get("api_timeout_seconds", 90) or 90)))
            if gemini_provider is not None:
                self._builtin_gemini = gemini_provider
            if ollama_provider is not None:
                self._builtin_ollama = ollama_provider
            if "rtk_enabled" in self.app_config:
                self.router_config["rtk_enabled"] = bool(self.app_config["rtk_enabled"])
            if "rtk_max_tool_chars" in self.app_config:
                self.router_config["rtk_max_tool_chars"] = max(800, int(self.app_config["rtk_max_tool_chars"] or 6000))
            if "free_only_mode" in self.app_config:
                self.router_config["free_only_mode"] = bool(self.app_config["free_only_mode"])
            if "daily_budget_usd" in self.app_config:
                self.router_config["daily_budget_usd"] = max(0.0, float(self.app_config["daily_budget_usd"] or 0.0))
            if "smart_tier_downgrade" in self.app_config:
                self.router_config["smart_tier_downgrade"] = bool(self.app_config["smart_tier_downgrade"])
            if "auto_bypass_429" in self.app_config:
                self.router_config["auto_fallback"] = bool(self.app_config["auto_bypass_429"])
                if self._builtin_gemini is not None:
                    self._builtin_gemini.auto_bypass_429 = bool(self.app_config["auto_bypass_429"])
            if "router_require_key" in self.app_config:
                self.router_config["require_gateway_key"] = bool(self.app_config["router_require_key"])
            if self.app_config.get("router_default_combo"):
                self.router_config["default_combo"] = str(self.app_config["router_default_combo"])
            if self.app_config.get("provider") == "router" and self.app_config.get("model"):
                self.model_name = str(self.app_config["model"])
            else:
                self.model_name = str(self.router_config.get("default_combo") or "combo/smart-3tier")
            self._provider_cache.clear()

    def set_model(self, model_name: str):
        self.model_name = model_name

    def set_api_key(self, api_key: str):
        if self._builtin_gemini:
            self._builtin_gemini.set_api_key(api_key)

    def get_current_api_key(self) -> str:
        if self._builtin_gemini:
            return self._builtin_gemini.get_current_api_key()
        return str(self.app_config.get("gemini_api_key") or "")

    def _get_runtime(self, conn_id: str) -> Dict[str, Any]:
        return self._conn_runtime.setdefault(
            conn_id,
            {
                "cooldown_until": 0.0,
                "consecutive_errors": 0,
                "requests": 0,
                "successes": 0,
                "failures": 0,
                "rate_limits": 0,
                "avg_latency_ms": 0,
                "last_error": "",
                "last_used_at": 0.0,
            },
        )

    def _get_model_runtime(self, conn_id: str, model_id: str) -> Dict[str, Any]:
        return self._model_runtime.setdefault(
            (conn_id, model_id),
            {
                "cooldown_until": 0.0,
                "consecutive_errors": 0,
                "requests": 0,
                "successes": 0,
                "avg_latency_ms": 0,
                "last_error": "",
            },
        )

    def _is_in_cooldown(self, conn_id: str, model_id: Optional[str] = None) -> bool:
        now = time.time()
        rt = self._get_runtime(conn_id)
        if now < float(rt.get("cooldown_until", 0.0)):
            return True
        if model_id:
            mrt = self._model_runtime.get((conn_id, model_id))
            return bool(mrt and now < float(mrt.get("cooldown_until", 0.0)))
        conn = self._get_connection(conn_id)
        conn_models = [str(m).strip() for m in (conn or {}).get("models", []) if str(m).strip()]
        if conn_models:
            return all(
                now < float((self._model_runtime.get((conn_id, m)) or {}).get("cooldown_until", 0.0))
                for m in conn_models
            )
        return any(
            cid == conn_id and now < float(mrt.get("cooldown_until", 0.0))
            for (cid, _mid), mrt in self._model_runtime.items()
        )

    def _mark_conn_failure(
        self,
        conn_id: str,
        status_code: int,
        err_msg: str,
        retry_after: Optional[float] = None,
        model_id: Optional[str] = None,
    ):
        with self._lock:
            rt = self._get_runtime(conn_id)
            rt["requests"] += 1
            rt["failures"] += 1
            rt["last_error"] = mask_secrets(err_msg or f"HTTP {status_code}")[:220]
            rt["last_used_at"] = time.time()
            if status_code == 429:
                rt["rate_limits"] += 1

            # Granular cooldown: model-specific errors (429/404/400) isolate to (conn_id, model_id);
            # auth/transport outages (401/403/503/500) cool down the whole connection.
            if model_id and status_code in (400, 404, 429):
                mrt = self._get_model_runtime(conn_id, model_id)
                mrt["requests"] += 1
                mrt["consecutive_errors"] += 1
                mrt["last_error"] = rt["last_error"]
                if retry_after and retry_after > 0:
                    cd = min(self.MAX_COOLDOWN_SEC, float(retry_after))
                else:
                    cd = min(self.MAX_COOLDOWN_SEC, self.DEFAULT_COOLDOWN_SEC * (2 ** min(mrt["consecutive_errors"] - 1, 2)))
                mrt["cooldown_until"] = time.time() + cd
            else:
                rt["consecutive_errors"] += 1
                if retry_after and retry_after > 0:
                    cd = min(self.MAX_COOLDOWN_SEC, float(retry_after))
                else:
                    cd = min(self.MAX_COOLDOWN_SEC, self.DEFAULT_COOLDOWN_SEC * (2 ** min(rt["consecutive_errors"] - 1, 2)))
                rt["cooldown_until"] = time.time() + cd

    def _mark_conn_success(self, conn_id: str, latency_ms: int, model_id: Optional[str] = None):
        with self._lock:
            rt = self._get_runtime(conn_id)
            rt["requests"] += 1
            rt["successes"] += 1
            rt["consecutive_errors"] = 0
            rt["cooldown_until"] = 0.0
            rt["last_error"] = ""
            rt["last_used_at"] = time.time()
            prev = int(rt.get("avg_latency_ms") or 0)
            rt["avg_latency_ms"] = latency_ms if prev <= 0 else int(prev * 0.7 + latency_ms * 0.3)
            if model_id:
                mrt = self._get_model_runtime(conn_id, model_id)
                mrt["requests"] += 1
                mrt["successes"] += 1
                mrt["consecutive_errors"] = 0
                mrt["cooldown_until"] = 0.0
                mrt["last_error"] = ""
                mprev = int(mrt.get("avg_latency_ms") or 0)
                mrt["avg_latency_ms"] = latency_ms if mprev <= 0 else int(mprev * 0.7 + latency_ms * 0.3)
                self._save_model_metrics(force=False)

    def reset_connection_cooldown(self, conn_id: str) -> bool:
        with self._lock:
            found = any(c.get("id") == conn_id for c in self.router_config.get("connections", []))
            if conn_id in self._conn_runtime:
                self._conn_runtime[conn_id]["cooldown_until"] = 0.0
                self._conn_runtime[conn_id]["consecutive_errors"] = 0
                self._conn_runtime[conn_id]["last_error"] = ""
                found = True
            for (cid, _mid), mrt in self._model_runtime.items():
                if cid == conn_id:
                    mrt["cooldown_until"] = 0.0
                    mrt["consecutive_errors"] = 0
                    mrt["last_error"] = ""
                    found = True
            return found

    def _get_connection(self, conn_id: str) -> Optional[Dict[str, Any]]:
        for c in self.router_config.get("connections", []):
            if c.get("id") == conn_id:
                return c
        return None

    def _build_adapter(self, conn: Dict[str, Any], model_id: str) -> BaseLLMProvider:
        with self._lock:
            cid = conn["id"]
            ctype = conn.get("type", "openai_compat")

            if ctype == "gemini_api":
                use_app_key = bool(conn.get("use_app_key", True))
                eff_key = conn.get("api_key") or (self.app_config.get("gemini_api_key", "") if use_app_key else "")
                eff_base = (conn.get("base_url") or self.app_config.get("gemini_base_url") or GeminiAPIProvider.DEFAULT_BASE_URL).rstrip("/")
                if self._builtin_gemini is not None and not conn.get("api_key") and use_app_key and eff_base == self._builtin_gemini.base_url:
                    return self._builtin_gemini
                cached = self._provider_cache.get(cid)
                if isinstance(cached, GeminiAPIProvider):
                    cached.set_api_key(eff_key)
                    cached.set_base_url(eff_base)
                    cached.temperature = self.temperature
                    cached.thinking_budget = self.thinking_budget
                    cached.max_output_tokens = self.max_output_tokens
                    cached.request_timeout = self.request_timeout
                    return cached
                prov = GeminiAPIProvider(
                    api_key=eff_key,
                    model_name=model_id,
                    temperature=self.temperature,
                    thinking_budget=self.thinking_budget,
                    max_output_tokens=self.max_output_tokens,
                    request_timeout=self.request_timeout,
                    base_url=eff_base,
                )
                self._provider_cache[cid] = prov
                return prov

            if ctype == "ollama":
                eff_ep = (conn.get("base_url") or self.app_config.get("ollama_endpoint") or "http://127.0.0.1:11434").rstrip("/")
                parsed_ep = urllib.parse.urlparse(eff_ep)
                if (parsed_ep.hostname or "").lower() not in ("127.0.0.1", "localhost", "::1"):
                    eff_ep = "http://127.0.0.1:11434"
                if self._builtin_ollama is not None and eff_ep == self._builtin_ollama.endpoint:
                    return self._builtin_ollama
                cached = self._provider_cache.get(cid)
                if isinstance(cached, OllamaProvider):
                    cached.endpoint = eff_ep
                    cached.workspace_root = self.workspace_root
                    return cached
                prov = OllamaProvider(
                    endpoint=eff_ep,
                    model_name=model_id,
                    temperature=self.temperature,
                    workspace_root=self.workspace_root,
                )
                self._provider_cache[cid] = prov
                return prov

            api_fmt = "anthropic" if ctype == "anthropic" else "openai"
            cached = self._provider_cache.get(cid)
            if isinstance(cached, OpenAICompatProvider):
                cached.set_api_key(conn.get("api_key", ""))
                cached.base_url = (conn.get("base_url") or cached.base_url).rstrip("/")
                cached.api_format = api_fmt
                cached.temperature = self.temperature
                cached.max_output_tokens = self.max_output_tokens
                cached.request_timeout = self.request_timeout
                return cached
            prov = OpenAICompatProvider(
                api_key=conn.get("api_key", ""),
                base_url=conn.get("base_url") or "https://api.openai.com/v1",
                model_name=model_id,
                api_format=api_fmt,
                temperature=self.temperature,
                max_output_tokens=self.max_output_tokens,
                request_timeout=self.request_timeout,
            )
            self._provider_cache[cid] = prov
            return prov

    def _effective_key_present(self, conn: Dict[str, Any]) -> bool:
        ctype = conn.get("type", "")
        if ctype == "ollama":
            return True
        if ctype == "gemini_api":
            k = conn.get("api_key") or (self.app_config.get("gemini_api_key", "") if conn.get("use_app_key", True) else "")
            return bool(str(k).strip())
        return bool(str(conn.get("api_key") or "").strip())

    def get_today_spend_usd(self) -> float:
        now_lt = time.localtime()
        today_key = (now_lt.tm_year, now_lt.tm_mon, now_lt.tm_mday)
        with self._lock:
            if self._today_spend_date == today_key:
                return round(self._today_spend_usd, 6)
            if not self.usage_path.is_file():
                self._today_spend_date = today_key
                self._today_spend_usd = 0.0
                return 0.0
            day_start = time.mktime((now_lt.tm_year, now_lt.tm_mon, now_lt.tm_mday, 0, 0, 0, 0, 0, -1))
            total = 0.0
            try:
                for line in self.usage_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    try:
                        e = json.loads(line)
                        if float(e.get("ts") or 0.0) >= day_start:
                            total += float(e.get("estimated_cost_usd") or 0.0)
                    except Exception:
                        continue
            except Exception:
                pass
            self._today_spend_date = today_key
            self._today_spend_usd = total
            return round(total, 6)

    def is_budget_exceeded(self) -> bool:
        cap = float(self.router_config.get("daily_budget_usd") or 0.0)
        return cap > 0.0 and self.get_today_spend_usd() >= cap

    def _is_target_free(self, conn: Dict[str, Any], model_id: str) -> bool:
        if conn.get("id") == "ollama_builtin" or conn.get("type") == "ollama":
            return True
        m = (model_id or "").lower()
        if ":free" in m or "ollama" in m or "flash-lite" in m:
            return True
        for prefix, _ in _SORTED_PRICE_PREFIXES:
            if prefix in m:
                return False
        return int(conn.get("tier", 3)) >= 3

    def _score_target_health(
        self,
        conn: Dict[str, Any],
        model_id: str,
        role_hint: Optional[str] = None,
        complexity_hint: Optional[str] = None,
    ) -> float:
        """Computes adaptive priority score (lower is better) using reliability EWMA, latency, tier, and role suitability."""
        cid = conn["id"]
        tier = int(conn.get("tier", 3))
        rt = self._get_runtime(cid)
        mrt = self._model_runtime.get((cid, model_id)) or rt
        reqs = int(mrt.get("requests") or 0)
        succ = int(mrt.get("successes") or 0)
        err_streak = int(mrt.get("consecutive_errors") or 0)
        reliability = (succ + 2.0) / (reqs + 2.0)  # Laplace smoothed reliability in (0, 1]
        lat_ms = int(mrt.get("avg_latency_ms") or rt.get("avg_latency_ms") or 450)

        score = (1.0 - reliability) * 600.0 + min(lat_ms, 5000) * 0.04 + err_streak * 250.0
        m_low = (model_id or "").lower()
        role = (role_hint or "").lower()
        comp = (complexity_hint or "").lower()

        if role in ("planner", "architect", "reviewer") or comp == "high":
            if any(k in m_low for k in ("pro", "sonnet", "opus", "reasoner", "o3", "o1", "deepseek-r1", "gpt-4o")):
                score -= 180.0
            elif "flash-lite" in m_low:
                score += 120.0
        elif role == "fast" or comp == "low":
            if any(k in m_low for k in ("flash-lite", "mini", "haiku", ":free", "hydrogen")) or tier >= 3:
                score -= 140.0
        return score

    def resolve_targets(
        self,
        requested_model: Optional[str] = None,
        prefer_free_first: bool = False,
        role_hint: Optional[str] = None,
        complexity_hint: Optional[str] = None,
    ) -> Tuple[List[Dict[str, str]], Optional[str]]:
        """
        Resolves a requested model or combo ID into an ordered list of
        {"connection_id": str, "model": str} execution hops according to
        combo strategy, adaptive telemetry, and live connection/model health.
        Returns (targets_list, matched_combo_id_or_None).
        """
        with self._lock:
            req = (requested_model or self.model_name or self.router_config.get("default_combo") or "combo/smart-3tier").strip()
            connections = self.router_config.get("connections", [])
            enabled_conns = {c["id"]: c for c in connections if c.get("enabled", True)}

            combos = {c["id"]: c for c in self.router_config.get("combos", [])}
            combo = combos.get(req)
            raw_targets: List[Dict[str, str]] = []
            strategy = "fallback"
            combo_id: Optional[str] = None

            if combo:
                combo_id = combo["id"]
                strategy = str(combo.get("strategy") or "fallback").lower()
                if combo.get("auto_include_tiers"):
                    # Prepend enabled Tier 1 / Tier 2 external providers that have keys configured
                    tiered_conns = sorted(
                        [c for c in enabled_conns.values() if c.get("tier", 3) in (1, 2) and self._effective_key_present(c)],
                        key=lambda c: (int(c.get("tier", 3)), int(c.get("priority", 50))),
                    )
                    for tc in tiered_conns:
                        models = tc.get("models") or []
                        if models:
                            raw_targets.append({"connection_id": tc["id"], "model": models[0]})
                for t in combo.get("targets") or []:
                    if isinstance(t, dict) and t.get("connection_id") and t.get("model"):
                        raw_targets.append({"connection_id": str(t["connection_id"]), "model": str(t["model"])})
            elif "/" in req:
                prefix, sub_model = req.split("/", 1)
                if prefix in enabled_conns:
                    raw_targets.append({"connection_id": prefix, "model": sub_model})
                else:
                    # OpenRouter / Together style namespaced model id (e.g. "anthropic/claude-sonnet-4")
                    for c in enabled_conns.values():
                        if req in (c.get("models") or []):
                            raw_targets.append({"connection_id": c["id"], "model": req})
                    if not raw_targets:
                        for c in sorted(enabled_conns.values(), key=lambda x: (int(x.get("tier", 3)), int(x.get("priority", 50)))):
                            if c.get("type") == "openai_compat" and self._effective_key_present(c):
                                if c.get("preset") in ("openrouter", "together", "custom") or c.get("id") in ("openrouter", "together"):
                                    raw_targets.append({"connection_id": c["id"], "model": req})
                    if self.router_config.get("auto_fallback", True):
                        default_combo = combos.get(self.router_config.get("default_combo", "combo/smart-3tier"))
                        if default_combo:
                            for t in default_combo.get("targets") or []:
                                if isinstance(t, dict) and t.get("connection_id") and t.get("model"):
                                    raw_targets.append({"connection_id": str(t["connection_id"]), "model": str(t["model"])})
            else:
                # Bare model name -> match enabled connection owning this model
                for c in sorted(enabled_conns.values(), key=lambda x: (int(x.get("tier", 3)), int(x.get("priority", 50)))):
                    models = c.get("models") or []
                    if req in models:
                        raw_targets.append({"connection_id": c["id"], "model": req})
                if not raw_targets:
                    if req.lower().startswith("gemini"):
                        if "gemini_builtin" in enabled_conns:
                            raw_targets.append({"connection_id": "gemini_builtin", "model": req})
                    elif ":" in req or any(k in req.lower() for k in ("llama", "qwen", "deepseek-r1", "mistral")):
                        if "ollama_builtin" in enabled_conns:
                            raw_targets.append({"connection_id": "ollama_builtin", "model": req})
                    for c in enabled_conns.values():
                        if c.get("type") in ("openai_compat", "anthropic") and self._effective_key_present(c):
                            raw_targets.append({"connection_id": c["id"], "model": req})

                # Append auto-fallback chain from default combo if auto_fallback enabled
                if self.router_config.get("auto_fallback", True):
                    default_combo = combos.get(self.router_config.get("default_combo", "combo/smart-3tier"))
                    if default_combo:
                        for t in default_combo.get("targets") or []:
                            if isinstance(t, dict) and t.get("connection_id") and t.get("model"):
                                raw_targets.append({"connection_id": str(t["connection_id"]), "model": str(t["model"])})

            # Deduplicate while filtering to enabled connections & credit budget guard
            free_only = bool(self.router_config.get("free_only_mode", False)) or self.is_budget_exceeded()
            deduped: List[Dict[str, str]] = []
            seen = set()
            for t in raw_targets:
                cid = t["connection_id"]
                mid = t["model"]
                if cid not in enabled_conns:
                    continue
                if not self._effective_key_present(enabled_conns[cid]):
                    continue
                if free_only and not self._is_target_free(enabled_conns[cid], mid):
                    continue
                sig = (cid, mid)
                if sig not in seen:
                    seen.add(sig)
                    deduped.append({"connection_id": cid, "model": mid})

            if not deduped:
                return [], combo_id

            # Partition healthy vs in-cooldown (granular conn+model cooldowns)
            healthy = [t for t in deduped if not self._is_in_cooldown(t["connection_id"], t["model"])]
            cooling = [t for t in deduped if self._is_in_cooldown(t["connection_id"], t["model"])]

            if strategy == "round-robin" and len(healthy) > 1:
                cursor_key = combo_id or req
                idx = self._rr_cursors.get(cursor_key, 0) % len(healthy)
                self._rr_cursors[cursor_key] = idx + 1
                healthy = healthy[idx:] + healthy[:idx]
            elif strategy in ("lowest-latency", "adaptive", "smart") and len(healthy) > 1:
                healthy.sort(
                    key=lambda t: self._score_target_health(
                        enabled_conns[t["connection_id"]], t["model"], role_hint=role_hint, complexity_hint=complexity_hint
                    )
                )
            elif (strategy == "cost-first" or prefer_free_first) and len(healthy) > 1:
                healthy.sort(
                    key=lambda t: (
                        0 if self._is_target_free(enabled_conns[t["connection_id"]], t["model"]) else 1,
                        -int(enabled_conns[t["connection_id"]].get("tier", 3)),
                        self._score_target_health(enabled_conns[t["connection_id"]], t["model"]),
                    )
                )
            elif (role_hint or complexity_hint) and combo_id == "combo/smart-3tier" and len(healthy) > 1:
                # Subtle reliability & role reordering within smart-3tier when role/complexity metadata is provided
                healthy.sort(
                    key=lambda t: self._score_target_health(
                        enabled_conns[t["connection_id"]], t["model"], role_hint=role_hint, complexity_hint=complexity_hint
                    )
                )

            return healthy + cooling, combo_id

    def _record_usage(self, entry: Dict[str, Any]):
        with self._lock:
            now_lt = time.localtime()
            today_key = (now_lt.tm_year, now_lt.tm_mon, now_lt.tm_mday)
            if self._today_spend_date != today_key:
                # Re-sync baseline for new calendar day before incrementing
                self._today_spend_date = None
                self.get_today_spend_usd()
            self._today_spend_usd += float(entry.get("estimated_cost_usd") or 0.0)
            try:
                self.usage_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.usage_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
            except Exception as exc:
                logging.getLogger(__name__).debug("Failed to append router usage record: %s", exc)

    def generate_turn(
        self,
        contents: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        system_instruction: str,
        on_text_chunk: Optional[Callable[[str], None]] = None,
        on_thought_chunk: Optional[Callable[[str], None]] = None,
        model_override: Optional[str] = None,
        thinking_budget_override: Optional[int] = None,
        temperature_override: Optional[float] = None,
        max_output_tokens_override: Optional[int] = None,
        client_key_label: str = "internal",
        emit_failover_notes: bool = True,
        role_hint: Optional[str] = None,
        complexity_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        req_model = (model_override or self.model_name or self.router_config.get("default_combo") or "combo/smart-3tier").strip()
        prefer_free = False
        if self.router_config.get("smart_tier_downgrade", True) and req_model == "combo/smart-3tier":
            has_img = any(
                isinstance(p, dict) and ("inline_data" in p or "inlineData" in p)
                for m in (contents or [])
                for p in (m.get("parts") or [])
            )
            last_txt = ""
            total_chars = len(system_instruction or "")
            for m in (contents or []):
                for p in (m.get("parts") or []):
                    if isinstance(p, dict) and p.get("text"):
                        total_chars += len(str(p["text"]))
            if contents:
                for p in contents[-1].get("parts") or []:
                    if isinstance(p, dict) and p.get("text"):
                        last_txt += str(p["text"])
            if not has_img and len(contents or []) <= 2 and total_chars < 2400 and len(last_txt.strip()) < 450 and len(tools or []) <= 12:
                prefer_free = True
                if not complexity_hint:
                    complexity_hint = "low"
        targets, combo_id = self.resolve_targets(
            req_model,
            prefer_free_first=prefer_free,
            role_hint=role_hint,
            complexity_hint=complexity_hint,
        )

        if not targets:
            if self.is_budget_exceeded():
                err = (
                    f"9Router: Daily USD budget cap (${float(self.router_config.get('daily_budget_usd') or 0):.2f}) reached "
                    f"and no enabled free/local fallback model is available for `{req_model}`."
                )
                if on_text_chunk:
                    on_text_chunk(f"\n> [!WARNING]\n> {err}\n")
                return {"text": err, "thought": "", "tool_calls": [], "error": True, "error_code": 402}
            err = (
                f"9Router: No enabled provider connection with valid credentials could handle `{req_model}`. "
                f"Configure an API key or enable Ollama / Gemini in Settings -> 9Router Gateway."
            )
            if on_text_chunk:
                on_text_chunk(f"\n> [!WARNING]\n> {err}\n")
            return {"text": err, "thought": "", "tool_calls": [], "error": True, "error_code": 503}

        # Apply RTK Token Saver if enabled
        rtk_stats = {"tokens_saved": 0, "chars_saved": 0, "items_compressed": 0}
        effective_contents = contents
        if self.router_config.get("rtk_enabled", True):
            max_c = int(self.router_config.get("rtk_max_tool_chars", 6000) or 6000)
            saver_mode = str(self.app_config.get("credit_saver_mode") or "balanced").strip().lower()
            min_c = 350 if saver_mode == "ultra" else 600
            effective_contents, rtk_stats = apply_rtk_to_contents(
                contents, max_chars=max_c, min_compress_chars=min_c
            )

        eff_temp = self.temperature if temperature_override is None else float(temperature_override)
        last_err = ""
        last_code = 500

        for hop_idx, target in enumerate(targets):
            cid = target["connection_id"]
            mid = target["model"]
            conn = self._get_connection(cid)
            if not conn:
                continue
            tier = int(conn.get("tier", 3))
            ctype = conn.get("type", "openai_compat")
            adapter = self._build_adapter(conn, mid)

            # Suppress status/error callouts on non-final hops & prevent partial mid-stream corruption across failovers
            emitted_real_content = False

            def _hop_text(chk: str):
                nonlocal emitted_real_content
                stripped = (chk or "").lstrip()
                is_status_callout = (
                    stripped.startswith("> [!CAUTION]")
                    or stripped.startswith("> [!WARNING]")
                    or stripped.startswith("> [!TIP]")
                    or stripped.startswith("> [!NOTE]")
                    or stripped.startswith("> [!IMPORTANT]")
                    or "Connection Error" in (chk or "")
                )
                if is_status_callout and (not emit_failover_notes or (hop_idx < len(targets) - 1 and not emitted_real_content)):
                    return
                if not is_status_callout and chk:
                    emitted_real_content = True
                if on_text_chunk:
                    on_text_chunk(chk)

            def _hop_thought(chk: str):
                if on_thought_chunk:
                    on_thought_chunk(chk)

            t0 = time.time()
            try:
                if isinstance(adapter, GeminiAPIProvider):
                    res = adapter.generate_turn(
                        contents=effective_contents,
                        tools=tools,
                        system_instruction=system_instruction,
                        on_text_chunk=_hop_text,
                        on_thought_chunk=_hop_thought,
                        model_override=mid,
                        thinking_budget_override=thinking_budget_override,
                        temperature_override=eff_temp,
                        max_output_tokens_override=max_output_tokens_override,
                        disable_fallback_chain=(len(targets) > 1),
                        emit_status_notes=emit_failover_notes,
                    )
                elif isinstance(adapter, OpenAICompatProvider):
                    res = adapter.generate_turn(
                        contents=effective_contents,
                        tools=tools,
                        system_instruction=system_instruction,
                        on_text_chunk=_hop_text,
                        on_thought_chunk=_hop_thought,
                        model_override=mid,
                        thinking_budget_override=thinking_budget_override,
                        temperature_override=eff_temp,
                        max_output_tokens_override=max_output_tokens_override,
                    )
                else:
                    # OllamaProvider (pass overrides safely without mutating shared instance state)
                    res = adapter.generate_turn(
                        contents=effective_contents,
                        tools=tools,
                        system_instruction=system_instruction,
                        on_text_chunk=_hop_text,
                        on_thought_chunk=_hop_thought,
                        model_override=mid,
                        thinking_budget_override=thinking_budget_override,
                        temperature_override=eff_temp,
                        max_output_tokens_override=max_output_tokens_override,
                    )

                latency_ms = max(1, int((time.time() - t0) * 1000))
                if res.get("error"):
                    err_code = int(res.get("error_code") or 500)
                    err_txt = mask_secrets(str(res.get("text") or "Provider returned error"))
                    last_code = err_code
                    last_err = err_txt[:220]
                    self._mark_conn_failure(cid, err_code, err_txt, model_id=mid)
                    self._save_model_metrics(force=True)
                    if hop_idx < len(targets) - 1 and not emitted_real_content:
                        if emit_failover_notes and on_text_chunk:
                            next_t = targets[hop_idx + 1]
                            on_text_chunk(
                                f"\n> [!NOTE]\n> 9Router failover: `{cid}/{mid}` failed (HTTP {err_code}). "
                                f"Switching to `{next_t['connection_id']}/{next_t['model']}`...\n\n"
                            )
                        continue
                    self._record_usage({
                        "ts": time.time(),
                        "request_model": req_model,
                        "combo_id": combo_id,
                        "connection_id": cid,
                        "provider_type": ctype,
                        "actual_model": mid,
                        "tier": tier,
                        "status": "error",
                        "hops": hop_idx + 1,
                        "latency_ms": latency_ms,
                        "prompt_tokens": 0,
                        "output_tokens": 0,
                        "total_tokens": 0,
                        "rtk_tokens_saved": rtk_stats["tokens_saved"],
                        "estimated_cost_usd": 0.0,
                        "client_key_label": client_key_label,
                        "error": last_err,
                    })
                    return res

                # Success!
                self._mark_conn_success(cid, latency_ms, model_id=mid)
                usage = res.get("usage") if isinstance(res.get("usage"), dict) else {}
                p_tok = int(usage.get("prompt_tokens") or 0)
                o_tok = int(usage.get("output_tokens") or 0)
                c_tok = int(usage.get("cached_tokens") or 0)
                t_tok = int(usage.get("total_tokens") or (p_tok + o_tok))
                used_model = res.get("model_used") or mid
                custom_pricing = self.router_config.get("model_pricing_overrides")
                cost = estimate_cost_usd(
                    used_model,
                    p_tok,
                    o_tok,
                    tier=tier,
                    cached_tokens=c_tok,
                    custom_pricing=custom_pricing if isinstance(custom_pricing, dict) else None,
                )

                self._record_usage({
                    "ts": time.time(),
                    "request_model": req_model,
                    "combo_id": combo_id,
                    "connection_id": cid,
                    "provider_type": ctype,
                    "actual_model": used_model,
                    "tier": tier,
                    "status": "fallback_ok" if hop_idx > 0 else "ok",
                    "hops": hop_idx + 1,
                    "latency_ms": latency_ms,
                    "prompt_tokens": p_tok,
                    "output_tokens": o_tok,
                    "cached_tokens": c_tok,
                    "total_tokens": t_tok,
                    "rtk_tokens_saved": rtk_stats["tokens_saved"],
                    "estimated_cost_usd": cost,
                    "client_key_label": client_key_label,
                })
                res["model_used"] = used_model
                res["route_meta"] = {
                    "connection_id": cid,
                    "tier": tier,
                    "hops": hop_idx + 1,
                    "latency_ms": latency_ms,
                    "cached_tokens": c_tok,
                    "role_hint": role_hint,
                    "rtk": rtk_stats,
                }
                return res

            except ProviderHTTPError as pe:
                latency_ms = max(1, int((time.time() - t0) * 1000))
                last_code = pe.status_code
                last_err = pe.message
                self._mark_conn_failure(cid, pe.status_code, pe.message, retry_after=pe.retry_after, model_id=mid)
                if hop_idx < len(targets) - 1 and not emitted_real_content:
                    if emit_failover_notes and on_text_chunk:
                        next_t = targets[hop_idx + 1]
                        on_text_chunk(
                            f"\n> [!NOTE]\n> 9Router failover: `{cid}/{mid}` returned HTTP {pe.status_code}. "
                            f"Switching to `{next_t['connection_id']}/{next_t['model']}`...\n\n"
                        )
                    continue
                break
            except Exception as ex:
                latency_ms = max(1, int((time.time() - t0) * 1000))
                last_code = 500
                last_err = str(ex)
                self._mark_conn_failure(cid, 500, str(ex), model_id=mid)
                if hop_idx < len(targets) - 1 and not emitted_real_content:
                    continue
                break

        final_msg = f"9Router Error ({last_code}): All {len(targets)} fallback target(s) failed for `{req_model}`. Last error: {last_err}"
        self._record_usage({
            "ts": time.time(),
            "request_model": req_model,
            "combo_id": combo_id,
            "connection_id": targets[-1]["connection_id"],
            "provider_type": "router",
            "actual_model": targets[-1]["model"],
            "tier": 3,
            "status": "error",
            "hops": len(targets),
            "latency_ms": 0,
            "prompt_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "rtk_tokens_saved": rtk_stats["tokens_saved"],
            "estimated_cost_usd": 0.0,
            "client_key_label": client_key_label,
            "error": last_err[:220],
        })
        if on_text_chunk:
            on_text_chunk(f"\n> [!CAUTION]\n> {final_msg}\n")
        return {"text": final_msg, "thought": "", "tool_calls": [], "error": True, "error_code": last_code}

    # =========================================================================
    # Management, Diagnostics, Gateway Keys & Telemetry API Helpers
    # =========================================================================

    def upsert_connection(self, conn_data: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            cid = str(conn_data.get("id") or "").strip()
            preset_name = str(conn_data.get("preset") or "custom").strip().lower()
            preset = PROVIDER_PRESETS.get(preset_name, {})

            if not cid:
                slug = "".join(ch for ch in (conn_data.get("name") or preset_name or "provider").lower() if ch.isalnum() or ch in ("_", "-"))[:18] or "conn"
                cid = f"{slug}_{secrets.token_hex(2)}"

            existing = self._get_connection(cid)
            models_raw = conn_data.get("models")
            if isinstance(models_raw, str):
                models = [m.strip() for m in models_raw.replace("\n", ",").split(",") if m.strip()]
            elif isinstance(models_raw, list):
                models = [str(m).strip() for m in models_raw if str(m).strip()]
            elif existing:
                models = existing.get("models", [])
            else:
                models = list(preset.get("default_models") or [])

            raw_key = conn_data.get("api_key")
            existing_masked = _mask_secret(existing.get("api_key", "")) if existing else ""
            if existing and (raw_key is None or str(raw_key).strip() == existing_masked):
                eff_key = existing.get("api_key", "")
            else:
                eff_key = str(raw_key or "").strip()

            ctype = str(conn_data.get("type") or (existing.get("type") if existing else None) or ("anthropic" if preset.get("api_format") == "anthropic" else "openai_compat"))
            if preset_name == "gemini":
                ctype = "gemini_api"
            elif preset_name == "ollama":
                ctype = "ollama"

            raw_base = str(conn_data.get("base_url") or (existing.get("base_url") if existing else None) or preset.get("base_url") or "").strip().rstrip("/")
            if raw_base and not raw_base.startswith(("http://", "https://")):
                raw_base = f"http://{raw_base}" if ctype == "ollama" else f"https://{raw_base}"
            try:
                tier_val = int(conn_data.get("tier") or (existing.get("tier") if existing else None) or preset.get("default_tier", 2))
            except (TypeError, ValueError):
                tier_val = int(preset.get("default_tier", 2) or 2)
            try:
                prio_val = int(conn_data.get("priority") or (existing.get("priority") if existing else 50))
            except (TypeError, ValueError):
                prio_val = 50
            entry = {
                "id": cid,
                "name": str(conn_data.get("name") or (existing.get("name") if existing else None) or preset.get("label") or cid).strip(),
                "preset": preset_name,
                "type": ctype,
                "tier": max(1, min(3, tier_val)),
                "base_url": raw_base,
                "api_key": eff_key,
                "use_app_key": bool(conn_data.get("use_app_key", existing.get("use_app_key", False) if existing else False)),
                "models": models,
                "enabled": bool(conn_data.get("enabled", existing.get("enabled", True) if existing else True)),
                "priority": max(1, min(999, prio_val)),
            }

            conns = self.router_config.setdefault("connections", [])
            replaced = False
            for idx, c in enumerate(conns):
                if c.get("id") == cid:
                    conns[idx] = entry
                    replaced = True
                    break
            if not replaced:
                conns.append(entry)
            self._provider_cache.pop(cid, None)
            self._save_router_config()
            return self._sanitize_connection(entry)

    def delete_connection(self, conn_id: str) -> bool:
        if conn_id in ("gemini_builtin", "ollama_builtin"):
            return False
        with self._lock:
            conns = self.router_config.get("connections", [])
            new_conns = [c for c in conns if c.get("id") != conn_id]
            if len(new_conns) == len(conns):
                return False
            self.router_config["connections"] = new_conns
            self._provider_cache.pop(conn_id, None)
            self._save_router_config()
            return True

    def toggle_connection(self, conn_id: str, enabled: Optional[bool] = None) -> Optional[Dict[str, Any]]:
        with self._lock:
            conn = self._get_connection(conn_id)
            if not conn:
                return None
            conn["enabled"] = (not conn.get("enabled", True)) if enabled is None else bool(enabled)
            self._save_router_config()
            return self._sanitize_connection(conn)

    def test_connection(self, conn_id: str) -> Dict[str, Any]:
        with self._lock:
            found = self._get_connection(conn_id)
            conn = copy.deepcopy(found) if found else None
        if not conn:
            return {"success": False, "error": "Connection not found"}
        ctype = conn.get("type", "openai_compat")
        t0 = time.time()
        try:
            if ctype == "gemini_api":
                key = conn.get("api_key") or (self.app_config.get("gemini_api_key", "") if conn.get("use_app_key", True) else "")
                if not key:
                    return {"success": False, "status": "no_key", "latency_ms": 0, "error": "Gemini API Key missing"}
                first_k = [k.strip() for k in key.replace("\n", ",").split(",") if k.strip()][0]
                m_id = (conn.get("models") or ["gemini-flash-lite-latest"])[0]
                res = check_single_model_quota({"id": m_id, "title": m_id, "type": "Gemini"}, first_k)
                ok = res.get("status") == "online"
                return {"success": ok, "status": res.get("status"), "latency_ms": res.get("latency_ms", 0), "details": res.get("details", "")}

            if ctype == "ollama":
                ep = (conn.get("base_url") or "http://127.0.0.1:11434").rstrip("/")
                parsed = urllib.parse.urlparse(ep)
                if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
                    return {"success": False, "error": "Ollama endpoint must be localhost"}
                r = requests.get(f"{ep}/api/tags", timeout=3.0)
                ms = int((time.time() - t0) * 1000)
                if r.status_code == 200:
                    models = [m.get("name") for m in r.json().get("models", []) if m.get("name")]
                    return {"success": True, "status": "online", "latency_ms": ms, "models": models}
                return {"success": False, "status": f"http_{r.status_code}", "latency_ms": ms, "error": r.text[:160]}

            base = (conn.get("base_url") or "").strip().rstrip("/")
            if not base.startswith(("http://", "https://")):
                return {"success": False, "status": "invalid_url", "latency_ms": 0, "error": "Base URL must start with http:// or https://"}
            key = (conn.get("api_key") or "").strip()
            if key:
                key = [k.strip() for k in key.replace("\n", ",").split(",") if k.strip()][0]
            headers = {"Content-Type": "application/json"}
            if ctype == "anthropic":
                headers["x-api-key"] = key
                headers["anthropic-version"] = "2023-06-01"
                r = requests.get(f"{base}/models", headers=headers, timeout=5.0)
            else:
                if key:
                    headers["Authorization"] = f"Bearer {key}"
                r = requests.get(f"{base}/models", headers=headers, timeout=5.0)
            ms = int((time.time() - t0) * 1000)
            if r.status_code == 200:
                return {"success": True, "status": "online", "latency_ms": ms, "details": f"Connected ({ms}ms)"}
            return {"success": False, "status": f"http_{r.status_code}", "latency_ms": ms, "error": r.text[:200]}
        except Exception as ex:
            return {"success": False, "status": "error", "latency_ms": int((time.time() - t0) * 1000), "error": str(ex)[:200]}

    def fetch_connection_models(self, conn_data: Dict[str, Any]) -> Dict[str, Any]:
        """Auto-discovers available models from a saved or unsaved provider connection."""
        cid = str(conn_data.get("id") or "").strip()
        existing = self._get_connection(cid) if cid else None
        preset_name = str(conn_data.get("preset") or (existing.get("preset") if existing else None) or "custom").strip().lower()
        preset = PROVIDER_PRESETS.get(preset_name, {})

        ctype = str(conn_data.get("type") or (existing.get("type") if existing else None) or ("anthropic" if preset.get("api_format") == "anthropic" else "openai_compat"))
        if preset_name == "gemini":
            ctype = "gemini_api"
        elif preset_name == "ollama":
            ctype = "ollama"

        base = str(conn_data.get("base_url") or (existing.get("base_url") if existing else None) or preset.get("base_url") or "").strip().rstrip("/")
        raw_key = str(conn_data.get("api_key") or "").strip()
        existing_masked = _mask_secret(existing.get("api_key", "")) if existing else ""
        if existing and (not raw_key or raw_key == existing_masked):
            raw_key = str(existing.get("api_key") or "")
        use_app_key = bool(conn_data.get("use_app_key", existing.get("use_app_key", True) if existing else True))
        if not raw_key and ctype == "gemini_api" and use_app_key:
            raw_key = str(self.app_config.get("gemini_api_key") or "")
        first_key = [k.strip() for k in raw_key.replace("\n", ",").split(",") if k.strip()][0] if raw_key.strip() else ""

        t0 = time.time()
        try:
            if ctype == "gemini_api":
                models = [m["id"] for m in FREE_TIER_MODELS]
                if first_key:
                    gbase = base or GeminiAPIProvider.DEFAULT_BASE_URL
                    r = requests.get(f"{gbase}/v1beta/models", headers={"x-goog-api-key": first_key}, timeout=6.0)
                    if r.status_code == 200:
                        allowed = set(models)
                        live = [
                            str(m.get("name", "")).replace("models/", "")
                            for m in r.json().get("models", [])
                            if str(m.get("name", "")).replace("models/", "") in allowed
                        ]
                        if live:
                            models = live
                return {"success": True, "models": models, "latency_ms": int((time.time() - t0) * 1000)}

            if ctype == "ollama":
                ep = base or "http://127.0.0.1:11434"
                parsed = urllib.parse.urlparse(ep)
                if parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
                    return {"success": False, "error": "Ollama endpoint must be localhost", "models": []}
                r = requests.get(f"{ep}/api/tags", timeout=4.0)
                ms = int((time.time() - t0) * 1000)
                if r.status_code == 200:
                    models = [m.get("name") for m in r.json().get("models", []) if m.get("name")]
                    return {"success": True, "models": models, "latency_ms": ms}
                return {"success": False, "error": r.text[:160], "models": [], "latency_ms": ms}

            if not base:
                return {"success": False, "error": "Base URL is required", "models": list(preset.get("default_models") or [])}

            parsed_base = urllib.parse.urlparse(base)
            is_local_host = (parsed_base.hostname or "").lower() in ("127.0.0.1", "localhost", "::1")
            preset_models = list(preset.get("default_models") or [])
            if not first_key and not is_local_host and preset_models:
                return {
                    "success": True,
                    "models": preset_models,
                    "source": "preset",
                    "note": "API key not configured; returning built-in preset models.",
                    "latency_ms": 0,
                }

            headers = {"Content-Type": "application/json"}
            if ctype == "anthropic":
                if first_key:
                    headers["x-api-key"] = first_key
                headers["anthropic-version"] = "2023-06-01"
            elif first_key:
                headers["Authorization"] = f"Bearer {first_key}"

            r = requests.get(f"{base}/models", headers=headers, timeout=6.0)
            ms = int((time.time() - t0) * 1000)
            if r.status_code == 200:
                payload = r.json()
                raw_list = payload.get("data") if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
                models = []
                for item in raw_list or []:
                    mid = item.get("id") if isinstance(item, dict) else str(item)
                    if mid and mid not in models:
                        models.append(str(mid))
                return {"success": True, "models": models[:60], "latency_ms": ms}
            return {
                "success": False,
                "error": f"HTTP {r.status_code}: {r.text[:160]}",
                "models": list(preset.get("default_models") or []),
                "latency_ms": ms,
            }
        except Exception as ex:
            return {
                "success": False,
                "error": str(ex)[:180],
                "models": list(preset.get("default_models") or []),
                "latency_ms": int((time.time() - t0) * 1000),
            }

    def upsert_combo(self, combo_data: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            raw_id = str(combo_data.get("id") or combo_data.get("name") or "").strip()
            slug = "".join(ch for ch in raw_id.lower().replace(" ", "-") if ch.isalnum() or ch in ("-", "_", "/"))
            if not slug:
                slug = f"combo/custom-{secrets.token_hex(2)}"
            if not slug.startswith("combo/"):
                slug = f"combo/{slug.lstrip('/')}"

            strategy = str(combo_data.get("strategy") or "fallback").strip().lower()
            if strategy not in ("fallback", "round-robin", "lowest-latency", "cost-first"):
                strategy = "fallback"

            targets_clean: List[Dict[str, str]] = []
            for t in combo_data.get("targets") or []:
                if isinstance(t, dict) and t.get("connection_id") and t.get("model"):
                    targets_clean.append({"connection_id": str(t["connection_id"]).strip(), "model": str(t["model"]).strip()})
                elif isinstance(t, str) and "/" in t:
                    c_id, m_id = t.split("/", 1)
                    targets_clean.append({"connection_id": c_id.strip(), "model": m_id.strip()})

            entry = {
                "id": slug,
                "name": str(combo_data.get("name") or slug).strip(),
                "description": str(combo_data.get("description") or "").strip(),
                "strategy": strategy,
                "auto_include_tiers": bool(combo_data.get("auto_include_tiers", False)),
                "targets": targets_clean,
            }
            combos = self.router_config.setdefault("combos", [])
            replaced = False
            for idx, cb in enumerate(combos):
                if cb.get("id") == slug:
                    combos[idx] = entry
                    replaced = True
                    break
            if not replaced:
                combos.append(entry)
            self._save_router_config()
            return entry

    def delete_combo(self, combo_id: str) -> bool:
        with self._lock:
            combos = self.router_config.get("combos", [])
            new_combos = [c for c in combos if c.get("id") != combo_id]
            if len(new_combos) == len(combos):
                return False
            self.router_config["combos"] = new_combos
            self._save_router_config()
            return True

    def create_gateway_key(self, label: str = "IDE Client") -> Dict[str, Any]:
        with self._lock:
            token = f"sk-9r-{secrets.token_hex(16)}"
            entry = {
                "id": f"key_{secrets.token_hex(4)}",
                "label": (label or "IDE Client").strip()[:48],
                "token": token,
                "created_at": time.time(),
            }
            self.router_config.setdefault("gateway_keys", []).append(entry)
            self._save_router_config()
            return entry

    def delete_gateway_key(self, key_id: str) -> bool:
        with self._lock:
            keys = self.router_config.get("gateway_keys", [])
            new_keys = [k for k in keys if k.get("id") != key_id]
            if len(new_keys) == len(keys):
                return False
            self.router_config["gateway_keys"] = new_keys
            self._save_router_config()
            return True

    def validate_gateway_key(self, provided_token: Optional[str]) -> Tuple[bool, str]:
        """
        Validates an incoming gateway client key.
        If `require_gateway_key` is False, always permits access while attributing
        usage to a matching key label if supplied.
        """
        require_auth = bool(self.router_config.get("require_gateway_key", False))
        tok = (provided_token or "").strip()
        if tok.lower().startswith("bearer "):
            tok = tok[7:].strip()

        keys = self.router_config.get("gateway_keys", [])
        for k in keys:
            stored_tok = str(k.get("token") or "")
            if stored_tok and tok and secrets.compare_digest(stored_tok, tok):
                return True, str(k.get("label") or k.get("id"))

        if not require_auth:
            return True, "local-open"
        return False, "unauthorized"

    def update_settings(self, updates: Dict[str, Any]):
        with self._lock:
            if "rtk_enabled" in updates:
                self.router_config["rtk_enabled"] = bool(updates["rtk_enabled"])
            if "rtk_max_tool_chars" in updates:
                try:
                    self.router_config["rtk_max_tool_chars"] = max(800, min(32000, int(updates["rtk_max_tool_chars"])))
                except (TypeError, ValueError):
                    pass
            if "auto_fallback" in updates:
                self.router_config["auto_fallback"] = bool(updates["auto_fallback"])
            if "free_only_mode" in updates:
                self.router_config["free_only_mode"] = bool(updates["free_only_mode"])
            if "daily_budget_usd" in updates:
                try:
                    self.router_config["daily_budget_usd"] = round(max(0.0, float(updates["daily_budget_usd"] or 0.0)), 4)
                except Exception:
                    pass
            if "smart_tier_downgrade" in updates:
                self.router_config["smart_tier_downgrade"] = bool(updates["smart_tier_downgrade"])
            if "require_gateway_key" in updates:
                self.router_config["require_gateway_key"] = bool(updates["require_gateway_key"])
            if "default_combo" in updates and str(updates["default_combo"]).strip():
                self.router_config["default_combo"] = str(updates["default_combo"]).strip()
                self.model_name = self.router_config["default_combo"]
            self._save_router_config()

    def clear_usage(self):
        with self._lock:
            self._today_spend_date = None
            self._today_spend_usd = 0.0
            try:
                if self.usage_path.exists():
                    self.usage_path.unlink()
            except Exception:
                pass

    def export_usage_csv(self) -> str:
        """Export recorded router usage telemetry rows as RFC-4180 CSV."""
        fields = [
            "ts",
            "requested_model",
            "connection_id",
            "model",
            "tier",
            "latency_ms",
            "prompt_tokens",
            "output_tokens",
            "cached_tokens",
            "total_tokens",
            "rtk_tokens_saved",
            "estimated_cost_usd",
            "status",
        ]
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        if self.usage_path.is_file():
            try:
                for line in self.usage_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    try:
                        rec = json.loads(line)
                        if isinstance(rec, dict):
                            safe_row: Dict[str, Any] = {}
                            for k in fields:
                                v = rec.get(k, "")
                                if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
                                    v = "'" + v
                                safe_row[k] = v
                            writer.writerow(safe_row)
                    except Exception:
                        continue
            except Exception as exc:
                logging.getLogger(__name__).debug("Failed reading router usage for CSV export: %s", exc)
        return buf.getvalue()

    def get_usage_summary(self, recent_limit: int = 40) -> Dict[str, Any]:
        entries: List[Dict[str, Any]] = []
        if self.usage_path.is_file():
            try:
                for line in self.usage_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    try:
                        entries.append(json.loads(line))
                    except Exception:
                        continue
            except Exception:
                pass

        total_reqs = len(entries)
        ok_reqs = sum(1 for e in entries if e.get("status") in ("ok", "fallback_ok"))
        fallback_reqs = sum(1 for e in entries if e.get("status") == "fallback_ok")
        error_reqs = sum(1 for e in entries if e.get("status") == "error")
        total_prompt = sum(int(e.get("prompt_tokens") or 0) for e in entries)
        total_output = sum(int(e.get("output_tokens") or 0) for e in entries)
        total_cached = sum(int(e.get("cached_tokens") or 0) for e in entries)
        total_tokens = sum(int(e.get("total_tokens") or 0) for e in entries)
        rtk_saved = sum(int(e.get("rtk_tokens_saved") or 0) for e in entries)
        total_cost = round(sum(float(e.get("estimated_cost_usd") or 0.0) for e in entries), 6)

        by_provider: Dict[str, Dict[str, Any]] = {}
        for e in entries:
            cid = str(e.get("connection_id") or "unknown")
            bp = by_provider.setdefault(cid, {"requests": 0, "tokens": 0, "errors": 0, "rtk_saved": 0})
            bp["requests"] += 1
            bp["tokens"] += int(e.get("total_tokens") or 0)
            bp["rtk_saved"] += int(e.get("rtk_tokens_saved") or 0)
            if e.get("status") == "error":
                bp["errors"] += 1

        denom = total_prompt + rtk_saved
        rtk_pct = round((rtk_saved / denom) * 100, 1) if denom > 0 else 0.0

        return {
            "total_requests": total_reqs,
            "success_requests": ok_reqs,
            "fallback_recoveries": fallback_reqs,
            "error_requests": error_reqs,
            "prompt_tokens": total_prompt,
            "output_tokens": total_output,
            "cached_tokens": total_cached,
            "total_tokens": total_tokens,
            "rtk_tokens_saved": rtk_saved,
            "rtk_savings_pct": rtk_pct,
            "estimated_cost_usd": total_cost,
            "by_provider": by_provider,
            "recent": list(reversed(entries[-recent_limit:])),
        }

    def _sanitize_connection(self, c: Dict[str, Any]) -> Dict[str, Any]:
        rt = self._get_runtime(c["id"])
        now = time.time()
        cd_rem = max(0, int(round(rt["cooldown_until"] - now))) if rt["cooldown_until"] > now else 0
        raw_key = c.get("api_key") or (self.app_config.get("gemini_api_key", "") if c.get("use_app_key") and c.get("type") == "gemini_api" else "")
        key_count = len([k for k in str(raw_key).replace("\n", ",").split(",") if k.strip()])
        return {
            "id": c["id"],
            "name": c.get("name", c["id"]),
            "preset": c.get("preset", "custom"),
            "type": c.get("type", "openai_compat"),
            "tier": int(c.get("tier", 3)),
            "base_url": c.get("base_url", ""),
            "has_key": self._effective_key_present(c),
            "key_count": key_count,
            "masked_key": _mask_secret(raw_key),
            "use_app_key": bool(c.get("use_app_key", False)),
            "models": list(c.get("models") or []),
            "enabled": bool(c.get("enabled", True)),
            "priority": int(c.get("priority", 50)),
            "runtime": {
                "healthy": cd_rem == 0,
                "cooldown_remaining_s": cd_rem,
                "requests": rt["requests"],
                "successes": rt["successes"],
                "failures": rt["failures"],
                "rate_limits": rt["rate_limits"],
                "avg_latency_ms": rt["avg_latency_ms"],
                "last_error": rt["last_error"],
            },
        }

    def list_gateway_models(self) -> List[Dict[str, str]]:
        """
        Lists available models for /v1/models:
        Always includes FREE_TIER_MODELS + active router combos + custom provider models.
        """
        seen = set()
        out: List[Dict[str, str]] = []

        for m in FREE_TIER_MODELS:
            mid = m["id"]
            if mid not in seen:
                seen.add(mid)
                out.append({"id": mid, "object": "model", "owned_by": "google"})

        with self._lock:
            for cb in self.router_config.get("combos", []):
                cid = cb.get("id")
                if cid and cid not in seen:
                    seen.add(cid)
                    out.append({"id": cid, "object": "model", "owned_by": "9router-combo"})

            for conn in self.router_config.get("connections", []):
                if not conn.get("enabled", True):
                    continue
                if not self._effective_key_present(conn):
                    continue
                for mid in conn.get("models") or []:
                    full_id = f"{conn['id']}/{mid}"
                    if full_id not in seen:
                        seen.add(full_id)
                        out.append({"id": full_id, "object": "model", "owned_by": conn["id"]})

        return out

    def get_public_state(self) -> Dict[str, Any]:
        with self._lock:
            conns = [self._sanitize_connection(c) for c in self.router_config.get("connections", [])]
            combos = copy.deepcopy(self.router_config.get("combos", []))
            keys = [
                {
                    "id": k["id"],
                    "label": k.get("label", "Client"),
                    "masked": _mask_secret(k.get("token", "")),
                    "created_at": k.get("created_at", 0),
                }
                for k in self.router_config.get("gateway_keys", [])
            ]
            presets = [
                {"id": k, **v}
                for k, v in PROVIDER_PRESETS.items()
            ]
            daily_cap = float(self.router_config.get("daily_budget_usd", 0.0) or 0.0)
            today_spend = self.get_today_spend_usd()
            return {
                "rtk_enabled": bool(self.router_config.get("rtk_enabled", True)),
                "rtk_max_tool_chars": int(self.router_config.get("rtk_max_tool_chars", 6000)),
                "auto_fallback": bool(self.router_config.get("auto_fallback", True)),
                "free_only_mode": bool(self.router_config.get("free_only_mode", False)),
                "daily_budget_usd": daily_cap,
                "smart_tier_downgrade": bool(self.router_config.get("smart_tier_downgrade", True)),
                "today_spend_usd": today_spend,
                "budget_exceeded": daily_cap > 0.0 and today_spend >= daily_cap,
                "default_combo": self.router_config.get("default_combo", "combo/smart-3tier"),
                "require_gateway_key": bool(self.router_config.get("require_gateway_key", False)),
                "connections": conns,
                "combos": combos,
                "gateway_keys": keys,
                "presets": presets,
                "model_metrics_tracked": len(self._model_runtime),
                "usage": self.get_usage_summary(),
            }

    def get_quick_summary(self) -> Dict[str, Any]:
        with self._lock:
            conns = self.router_config.get("connections", [])
            enabled = [c for c in conns if c.get("enabled", True)]
            healthy = [c for c in enabled if not self._is_in_cooldown(c["id"]) and self._effective_key_present(c)]
            usage = self.get_usage_summary(recent_limit=5)
            daily_cap = float(self.router_config.get("daily_budget_usd", 0.0) or 0.0)
            today_spend = self.get_today_spend_usd()
            return {
                "active_mode": self.app_config.get("provider") == "router",
                "default_combo": self.router_config.get("default_combo", "combo/smart-3tier"),
                "rtk_enabled": bool(self.router_config.get("rtk_enabled", True)),
                "free_only_mode": bool(self.router_config.get("free_only_mode", False)),
                "daily_budget_usd": daily_cap,
                "today_spend_usd": today_spend,
                "budget_exceeded": daily_cap > 0.0 and today_spend >= daily_cap,
                "connections_total": len(conns),
                "connections_healthy": len(healthy),
                "model_metrics_tracked": len(self._model_runtime),
                "total_requests": usage.get("total_requests", 0),
                "rtk_tokens_saved": usage.get("rtk_tokens_saved", 0),
                "rtk_savings_pct": usage.get("rtk_savings_pct", 0.0),
                "estimated_cost_usd": usage.get("estimated_cost_usd", 0.0),
            }
