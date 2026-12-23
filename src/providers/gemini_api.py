"""
Google Gemini API Provider.
Supports Free-Tier Google Gemini models (Gemini 4 Hydrogen, Gemini 3.8/3.7/3.6/3.5 Flash,
Gemini 3 Flash Preview, and Gemini 3.5/3.1 Flash-Lite) with:
- SSE Streaming
- Live Quota Checking & Health Monitoring
- Automatic Fallback Chains on 429 (Quota) / 503 (Spike) / 404
- Deep Reasoning / Thinking stream extraction
- Function Calling / Tool execution
- Header-based authentication (x-goog-api-key)
"""

import json
import re
import time
import threading
import requests
import concurrent.futures
from typing import Dict, Any, List, Optional, Callable
from .base import BaseLLMProvider


def normalize_model_name(name: str) -> str:
    clean = name.lower().replace("models/", "").strip()
    aliases = {
        "argon": "gemini-4-argon",
        "gemini-4-argon": "gemini-4-argon",
        "carbon": "gemini-4-carbon",
        "gemini-4-carbon": "gemini-4-carbon",
        "hydrogen": "gemini-4-hydrogen",
        "gemini-4-hydrogen": "gemini-4-hydrogen",
        "neon": "gemini-4-neon",
        "gemini-4-neon": "gemini-4-neon",
        "3.8-flash": "gemini-3.8-flash",
        "gemini-3.8-flash": "gemini-3.8-flash",
        "3.6-flash": "gemini-3.6-flash",
        "gemini-3.6-flash": "gemini-3.6-flash",
        "3.5-flash-lite": "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite": "gemini-3.5-flash-lite",
        "3.1-flash-lite": "gemini-3.1-flash-lite",
        "gemini-3.1-flash-lite": "gemini-3.1-flash-lite",
        "3.1-pro": "gemini-3.1-pro-preview",
        "gemini-3.1-pro": "gemini-3.1-pro-preview",
        "2.5-pro": "gemini-2.5-pro",
        "gemini-2.5-pro": "gemini-2.5-pro",
        "2.5-flash": "gemini-2.5-flash",
        "gemini-2.5-flash": "gemini-2.5-flash",
        "pro-latest": "gemini-pro-latest",
        "pro": "gemini-pro-latest",
        "gemini-pro-latest": "gemini-pro-latest",
        "flash-latest": "gemini-flash-latest",
        "flash": "gemini-flash-latest",
        "gemini-flash-latest": "gemini-flash-latest",
        "flash-lite-latest": "gemini-flash-lite-latest",
        "gemini-flash-lite-latest": "gemini-flash-lite-latest",
    }
    return aliases.get(clean, clean)


def check_single_model_quota(
    item: Dict[str, str],
    api_key: str,
    base_url: str = "https://generativelanguage.googleapis.com",
) -> Dict[str, Any]:
    """Pings a single model and measures real response latency and quota status."""
    m_id = item["id"]
    eff_base = (base_url or "https://generativelanguage.googleapis.com").rstrip("/")
    url = f"{eff_base}/v1beta/models/{m_id}:generateContent"
    headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
    ping_payload = {
        "contents": [{"parts": [{"text": "ping"}]}],
        "generationConfig": {"maxOutputTokens": 1}
    }

    t0 = time.time()
    try:
        with requests.post(url, headers=headers, json=ping_payload, timeout=5.0) as resp:
            latency_ms = int((time.time() - t0) * 1000)
            code = resp.status_code

            if code == 200:
                status = "online"
                label = "Online"
                details = f"{item['title']} active and ready for autonomous coding and reasoning."
            elif code == 429:
                resp_body = resp.text
                if "limit: 0" in resp_body:
                    status = "billing_required"
                    label = "Billing Required (Tier 1)"
                    details = "Model has 0 quota on Google AI Studio Free Tier. Requires GCP Billing Tier 1."
                else:
                    status = "rate_limited"
                    label = "Rate Limited (HTTP 429)"
                    details = "Requests per minute (RPM) limit reached. System will rotate keys or fallback."
            elif code == 503:
                status = "high_demand"
                label = "High Server Load (HTTP 503)"
                details = "Google servers under temporary high load. Fallback to backup model available."
            else:
                status = "unavailable"
                label = f"Unavailable (HTTP {code})"
                details = f"HTTP Error {code}. Model not available for current API tier."

            return {
                "id": m_id,
                "title": item["title"],
                "type": item["type"],
                "status": status,
                "code": code,
                "latency_ms": latency_ms,
                "label": label,
                "details": details
            }
    except requests.exceptions.Timeout:
        return {
            "id": m_id,
            "title": item["title"],
            "type": item["type"],
            "status": "slow",
            "code": 408,
            "latency_ms": 5000,
            "label": "Timeout (HTTP 408)",
            "details": "Response time exceeded 5.0 seconds threshold."
        }
    except Exception as e:
        return {
            "id": m_id,
            "title": item["title"],
            "type": item["type"],
            "status": "error",
            "code": 0,
            "latency_ms": 0,
            "label": "Connection Error",
            "details": str(e)[:60]
        }


FREE_TIER_MODELS: List[Dict[str, str]] = [
    {"id": "gemini-3.6-flash", "title": "Gemini 3.6 Flash", "type": "Next-Gen Flash"},
    {"id": "gemini-3.5-flash", "title": "Gemini 3.5 Flash", "type": "Production Flash"},
    {"id": "gemini-3-flash-preview", "title": "Gemini 3 Flash Preview", "type": "Flash Preview"},
    {"id": "gemini-4-hydrogen", "title": "Gemini 4 Hydrogen", "type": "Ultra-Fast Flash"},
    {"id": "gemini-3.8-flash", "title": "Gemini 3.8 Flash", "type": "High-Speed Flash"},
    {"id": "gemini-3.7-flash", "title": "Gemini 3.7 Flash", "type": "Balanced Flash"},
    {"id": "gemini-3.5-flash-lite", "title": "Gemini 3.5 Flash-Lite", "type": "Production Flash-Lite"},
    {"id": "gemini-3.1-flash-lite", "title": "Gemini 3.1 Flash Lite", "type": "Lightweight Flash-Lite"},
    {"id": "gemini-flash-latest", "title": "Gemini Flash Latest", "type": "Flash Latest"},
    {"id": "gemini-flash-lite-latest", "title": "Gemini Flash Lite Latest", "type": "Fast Lightweight"},
]


def check_all_model_quotas(
    api_key: str,
    base_url: str = "https://generativelanguage.googleapis.com",
) -> List[Dict[str, Any]]:
    """Checks real-time availability and quota status for candidate models concurrently."""
    from .base import split_api_keys
    keys = split_api_keys(api_key)
    primary_key = keys[0] if keys else ""
    if not primary_key:
        return []

    test_models = FREE_TIER_MODELS

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(test_models)) as executor:
        custom_base = bool(base_url and base_url.rstrip("/") != GeminiAPIProvider.DEFAULT_BASE_URL)
        futures = [
            (
                executor.submit(check_single_model_quota, item, primary_key, base_url)
                if custom_base
                else executor.submit(check_single_model_quota, item, primary_key)
            )
            for item in test_models
        ]
        results = [f.result() for f in futures]

    return results


def sanitize_contents_for_thought_signature(contents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Sanitizes conversation contents by ensuring all functionCall parts contain
    valid cryptographic thought signatures or Google's documented bypass
    'skip_thought_signature_validator' strictly at the Part level. This prevents Gemini API
    400 Bad Request errors while preserving full tool call and response structures.
    """
    sanitized = []
    for msg in contents:
        role = msg.get("role", "user")
        parts = msg.get("parts", [])
        new_parts = []
        for p in parts:
            if "functionCall" in p:
                fc = p.get("functionCall") or {}
                ts = (
                    p.get("thoughtSignature")
                    or p.get("thought_signature")
                    or (fc.get("thoughtSignature") if isinstance(fc, dict) else None)
                    or (fc.get("thought_signature") if isinstance(fc, dict) else None)
                )
                effective_ts = ts if ts else "skip_thought_signature_validator"
                if isinstance(fc, dict):
                    fc_clean = {k: v for k, v in fc.items() if k in ["name", "args", "id"]}
                else:
                    fc_clean = {}
                new_parts.append({
                    "functionCall": fc_clean,
                    "thoughtSignature": effective_ts
                })
            elif "functionResponse" in p:
                new_parts.append(dict(p))
            elif "text" in p and p.get("text"):
                new_parts.append({"text": p["text"]})
            else:
                new_parts.append(dict(p))
        if new_parts:
            sanitized.append({
                "role": role,
                "parts": new_parts
            })
    return sanitized


class GeminiAPIProvider(BaseLLMProvider):
    DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com"
    DEFAULT_KEY_COOLDOWN_SEC = 30.0
    MAX_KEY_COOLDOWN_SEC = 120.0

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-flash-lite-latest",
        temperature: float = 0.2,
        thinking_budget: int = 4096,
        max_output_tokens: int = 0,
        request_timeout: int = 90,
        base_url: str = DEFAULT_BASE_URL,
        fallback_models: Optional[List[str]] = None,
    ):
        self._pool_lock = threading.RLock()
        self.api_keys: List[str] = []
        self.active_key_index = 0
        self._key_cooldowns: Dict[str, float] = {}
        self._key_stats: Dict[str, Dict[str, Any]] = {}
        self.model_name = model_name
        self.temperature = temperature
        self.thinking_budget = thinking_budget
        self.max_output_tokens = max(0, int(max_output_tokens or 0))
        self.request_timeout = max(15, min(300, int(request_timeout or 90)))
        self.auto_bypass_429 = True
        self.set_base_url(base_url)
        self.set_fallback_models(fallback_models)
        self.set_api_key(api_key)

    def set_base_url(self, base_url: Optional[str]):
        clean = (base_url or "").strip().rstrip("/")
        if clean.startswith("https://") or clean.startswith("http://"):
            self.base_url = clean
        else:
            self.base_url = self.DEFAULT_BASE_URL

    def set_fallback_models(self, fallback_models: Optional[Any]):
        if isinstance(fallback_models, str):
            parsed = [normalize_model_name(m) for m in re.split(r"[\r\n,;]+", fallback_models) if m.strip()]
            self.fallback_models = [m for m in parsed if m]
        elif isinstance(fallback_models, list):
            self.fallback_models = [normalize_model_name(str(m)) for m in fallback_models if str(m).strip()]
        else:
            self.fallback_models = []

    def set_model(self, model_name: str):
        self.model_name = model_name

    def set_api_key(self, api_key: str):
        from .base import split_api_keys
        self.api_key = (api_key or "").strip()
        keys = list(dict.fromkeys(split_api_keys(self.api_key)))
        with self._pool_lock:
            self.api_keys = keys
            self.active_key_index = 0
            existing_cd = getattr(self, "_key_cooldowns", {})
            existing_st = getattr(self, "_key_stats", {})
            self._key_cooldowns = {k: existing_cd[k] for k in self.api_keys if k in existing_cd}
            self._key_stats = {
                k: existing_st.get(k, {"in_flight": 0, "successes": 0, "failures": 0, "consecutive_429": 0})
                for k in self.api_keys
            }

    def _ensure_key_stat_locked(self, key: str) -> Dict[str, Any]:
        if key not in self._key_stats:
            self._key_stats[key] = {"in_flight": 0, "successes": 0, "failures": 0, "consecutive_429": 0}
        return self._key_stats[key]

    def mark_key_cooldown(self, key: str, seconds: Optional[float] = None):
        if not key:
            return
        with self._pool_lock:
            st = self._ensure_key_stat_locked(key)
            st["consecutive_429"] += 1
            st["failures"] += 1
            if seconds is None:
                # Escalating cooldown across consecutive 429s: 30s -> 60s -> 120s
                cd_sec = min(
                    self.MAX_KEY_COOLDOWN_SEC,
                    self.DEFAULT_KEY_COOLDOWN_SEC * (2 ** min(st["consecutive_429"] - 1, 2)),
                )
            else:
                cd_sec = max(1.0, float(seconds))
            self._key_cooldowns[key] = time.time() + cd_sec

    def record_key_success(self, key: str):
        if not key:
            return
        with self._pool_lock:
            st = self._ensure_key_stat_locked(key)
            st["consecutive_429"] = 0
            st["successes"] += 1
            self._key_cooldowns.pop(key, None)

    def is_key_in_cooldown(self, key: str) -> bool:
        with self._pool_lock:
            exp = getattr(self, "_key_cooldowns", {}).get(key, 0.0)
            return time.time() < exp

    def _select_best_key_index_locked(self, exclude_idx: Optional[int] = None) -> int:
        n = len(self.api_keys)
        if n <= 1:
            return 0
        now = time.time()
        anchor = (exclude_idx if exclude_idx is not None else self.active_key_index) % n
        candidates = [i for i in range(n) if i != exclude_idx] if (exclude_idx is not None and n > 1) else list(range(n))
        healthy = [i for i in candidates if now >= self._key_cooldowns.get(self.api_keys[i], 0.0)]
        if healthy:
            return min(
                healthy,
                key=lambda i: (
                    self._ensure_key_stat_locked(self.api_keys[i])["in_flight"],
                    (i - anchor) % n,
                ),
            )
        return min(
            candidates,
            key=lambda i: (
                self._key_cooldowns.get(self.api_keys[i], 0.0),
                self._ensure_key_stat_locked(self.api_keys[i])["in_flight"],
                (i - anchor) % n,
            ),
        )

    def acquire_api_key(self) -> str:
        with self._pool_lock:
            if not self.api_keys:
                return self.api_key
            idx = self._select_best_key_index_locked()
            self.active_key_index = idx
            key = self.api_keys[idx]
            self._ensure_key_stat_locked(key)["in_flight"] += 1
            return key

    def release_api_key(self, key: str):
        if not key:
            return
        with self._pool_lock:
            st = self._key_stats.get(key)
            if st and st["in_flight"] > 0:
                st["in_flight"] -= 1

    def get_key_pool_stats(self) -> Dict[str, Any]:
        with self._pool_lock:
            keys = self.api_keys or ([self.api_key] if self.api_key else [])
            now = time.time()
            cd_map = getattr(self, "_key_cooldowns", {})
            per_key = []
            cooldown_cnt = 0
            for idx, k in enumerate(keys):
                exp = cd_map.get(k, 0.0)
                rem = max(0, int(round(exp - now))) if now < exp else 0
                if rem > 0:
                    cooldown_cnt += 1
                st = self._key_stats.get(k, {})
                masked = (k[:8] + "..." + k[-4:]) if len(k) > 14 else ("***" if k else "-")
                per_key.append({
                    "label": f"Key #{idx + 1}",
                    "masked": masked,
                    "healthy": rem == 0,
                    "cooldown_remaining_s": rem,
                    "in_flight": int(st.get("in_flight", 0)),
                    "successes": int(st.get("successes", 0)),
                    "failures": int(st.get("failures", 0)),
                })
            return {
                "total_keys": len(keys),
                "healthy_keys": max(0, len(keys) - cooldown_cnt),
                "cooldown_keys": cooldown_cnt,
                "per_key": per_key,
            }

    def get_current_api_key(self) -> str:
        with self._pool_lock:
            if not self.api_keys:
                return self.api_key
            idx = self._select_best_key_index_locked()
            self.active_key_index = idx
            return self.api_keys[idx]

    def rotate_api_key(self, mark_cooldown: bool = False, current_key: Optional[str] = None) -> str:
        with self._pool_lock:
            if len(self.api_keys) > 1:
                if current_key and current_key in self.api_keys:
                    old_idx = self.api_keys.index(current_key)
                else:
                    old_idx = self.active_key_index % len(self.api_keys)
                curr = self.api_keys[old_idx]
                if mark_cooldown:
                    self.mark_key_cooldown(curr)
                next_idx = self._select_best_key_index_locked(exclude_idx=old_idx)
                self.active_key_index = next_idx
                return self.api_keys[next_idx]
            return self.api_key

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
        disable_fallback_chain: bool = False,
        emit_status_notes: bool = True,
    ) -> Dict[str, Any]:
        if not self.api_keys:
            error_msg = "Error: Gemini API Key is missing. Please enter your Gemini API Key in Settings or set the GEMINI_API_KEY environment variable."
            if emit_status_notes and on_text_chunk:
                on_text_chunk(f"\n> [!WARNING]\n> {error_msg}\n")
            return {"text": error_msg, "thought": "", "tool_calls": [], "error": True, "error_code": 401}

        # Build real model candidates list (always try the requested model first without mutating self.model_name)
        requested_model = normalize_model_name(model_override or self.model_name)
        candidates = [requested_model]
        allow_auto_bypass = getattr(self, "auto_bypass_429", True)
        if not disable_fallback_chain and allow_auto_bypass:
            all_fallbacks = self.fallback_models if getattr(self, "fallback_models", None) else [
                "gemini-flash-lite-latest",
                "gemini-3.6-flash",
                "gemini-3.5-flash",
                "gemini-3.5-flash-lite",
                "gemini-3.1-flash-lite",
                "gemini-3-flash-preview",
            ]
            for c in all_fallbacks:
                if c not in candidates:
                    candidates.append(c)

        effective_system_instruction = system_instruction or ""
        req_timeout = (15, getattr(self, "request_timeout", 90))
        api_base = getattr(self, "base_url", self.DEFAULT_BASE_URL) or self.DEFAULT_BASE_URL

        last_error_code = 0
        last_error_message = ""

        for idx, model_id in enumerate(candidates):
            # Acquire least-loaded healthy key via header only (prevents credential leakage in URL logs)
            curr_key = self.acquire_api_key()
            endpoint = f"{api_base}/v1beta/models/{model_id}:streamGenerateContent?alt=sse"
            headers = {
                "Content-Type": "application/json",
                "x-goog-api-key": curr_key,
                "Accept": "text/event-stream"
            }

            eff_temp = self.temperature if temperature_override is None else float(temperature_override)
            eff_max_tokens = getattr(self, "max_output_tokens", 0) if max_output_tokens_override is None else int(max_output_tokens_override or 0)
            gen_cfg: Dict[str, Any] = {
                "temperature": eff_temp,
            }
            if eff_max_tokens > 0:
                gen_cfg["maxOutputTokens"] = int(eff_max_tokens)

            payload: Dict[str, Any] = {
                "contents": contents,
                "generationConfig": gen_cfg,
            }

            # Thinking config: Gemini 4 Hydrogen/Neon use official thinkingLevel (never default silently to heavy 'high' when user picks low/off)
            budget = self.thinking_budget if thinking_budget_override is None else int(thinking_budget_override)
            m_lower = model_id.lower()
            if "hydrogen" in m_lower or "neon" in m_lower:
                t_level = "low" if budget <= 1024 else ("medium" if budget <= 2048 else "high")
                payload["generationConfig"]["thinkingConfig"] = {
                    "thinkingLevel": t_level,
                    "includeThoughts": budget > 0,
                }
            elif budget > 0 and any(k in m_lower for k in ["argon", "carbon", "pro", "flash", "thinking"]):
                payload["generationConfig"]["thinkingConfig"] = {
                    "thinkingBudget": budget,
                    "includeThoughts": True
                }
            elif budget == 0 and any(k in m_lower for k in ["argon", "carbon", "flash"]) and "thinking" not in m_lower:
                payload["generationConfig"]["thinkingConfig"] = {
                    "thinkingBudget": 0,
                    "includeThoughts": False,
                }

            if effective_system_instruction:
                payload["system_instruction"] = {
                    "parts": [{"text": effective_system_instruction}]
                }

            if tools:
                payload["tools"] = [{
                    "function_declarations": tools
                }]

            accumulated_text: List[str] = []
            accumulated_thought: List[str] = []
            tool_calls: List[Dict[str, Any]] = []
            raw_model_parts: List[Dict[str, Any]] = []
            latest_thought_signature: Optional[str] = None
            finish_reason: Optional[str] = None
            usage_meta: Optional[Dict[str, Any]] = None

            active_resp = None
            try:
                active_resp = requests.post(endpoint, json=payload, headers=headers, stream=True, timeout=req_timeout)
                if active_resp.status_code != 200:
                    last_error_code = active_resp.status_code
                    try:
                        err_json = active_resp.json()
                        last_error_message = err_json.get("error", {}).get("message", active_resp.text)
                    except Exception:
                        last_error_message = active_resp.text

                    # Auto-heal: If 400 caused by missing/mismatched thought_signature in history, sanitize and retry
                    if active_resp.status_code == 400 and re.search(r"thought[_\s]?signature", last_error_message or "", re.IGNORECASE):
                        active_resp.close()
                        payload["contents"] = sanitize_contents_for_thought_signature(payload["contents"])
                        active_resp = requests.post(endpoint, json=payload, headers=headers, stream=True, timeout=req_timeout)
                        if active_resp.status_code == 200:
                            last_error_code = 0
                            last_error_message = ""
                        else:
                            last_error_code = active_resp.status_code
                            last_error_message = active_resp.text[:400]
                            if idx < len(candidates) - 1:
                                continue
                            break
                    # If 429 or auth key failure (401/403): rotate through healthy backup keys in key pool
                    elif active_resp.status_code in (401, 403, 429) and len(self.api_keys) > 1:
                        key_recovered = False
                        trigger_code = active_resp.status_code
                        for _ in range(len(self.api_keys) - 1):
                            active_resp.close()
                            old_key_idx = self.api_keys.index(curr_key) if curr_key in self.api_keys else self.active_key_index
                            self.release_api_key(curr_key)
                            curr_key = self.rotate_api_key(mark_cooldown=True, current_key=curr_key)
                            with self._pool_lock:
                                self._ensure_key_stat_locked(curr_key)["in_flight"] += 1
                            if emit_status_notes and on_text_chunk:
                                on_text_chunk(f"> [!TIP]\n> Key #{old_key_idx + 1} returned HTTP {trigger_code}. Rotating to Key #{self.active_key_index + 1}...\n\n")
                            headers["x-goog-api-key"] = curr_key
                            active_resp = requests.post(endpoint, json=payload, headers=headers, stream=True, timeout=req_timeout)
                            if active_resp.status_code == 200:
                                last_error_code = 0
                                last_error_message = ""
                                key_recovered = True
                                break
                            elif active_resp.status_code not in (401, 403, 429):
                                last_error_code = active_resp.status_code
                                last_error_message = active_resp.text[:400]
                                break

                        if not key_recovered:
                            if active_resp.status_code in (401, 403, 429):
                                self.mark_key_cooldown(curr_key)
                                if idx < len(candidates) - 1:
                                    next_model = candidates[idx + 1]
                                    if emit_status_notes and on_text_chunk:
                                        on_text_chunk(f"> [!NOTE]\n> Quota/key issue for `{model_id}` across all API keys. Switching automatically to `{next_model}`...\n\n")
                                    continue
                            elif idx < len(candidates) - 1:
                                continue
                            break
                    elif active_resp.status_code == 429:
                        # Respect brief server Retry-After (<= 3s) for transient per-second/RPM spikes
                        raw_hdrs = getattr(active_resp, "headers", None)
                        retry_hdr = raw_hdrs.get("Retry-After") if (raw_hdrs is not None and hasattr(raw_hdrs, "get")) else None
                        retry_recovered = False
                        if isinstance(retry_hdr, (str, int, float)) and "limit: 0" not in (last_error_message or ""):
                            try:
                                wait_s = float(retry_hdr)
                                if 0.0 < wait_s <= 3.0:
                                    active_resp.close()
                                    time.sleep(wait_s)
                                    active_resp = requests.post(endpoint, json=payload, headers=headers, stream=True, timeout=req_timeout)
                                    if active_resp.status_code == 200:
                                        last_error_code = 0
                                        last_error_message = ""
                                        retry_recovered = True
                            except (ValueError, TypeError):
                                pass
                        if not retry_recovered:
                            self.mark_key_cooldown(curr_key)
                            if idx < len(candidates) - 1:
                                next_model = candidates[idx + 1]
                                if emit_status_notes and on_text_chunk:
                                    if "limit: 0" in (last_error_message or ""):
                                        on_text_chunk(f"> [!IMPORTANT]\n> Model `{model_id}` requires Google Cloud Billing Tier 1 (Free limit: 0). Switching to `{next_model}`...\n\n")
                                    else:
                                        on_text_chunk(f"> [!NOTE]\n> Quota or server limit on `{model_id}` (HTTP {active_resp.status_code}). Switching to `{next_model}`...\n\n")
                                continue
                            break
                    # Brief jittered retry once on transient 503 overload before failing over
                    elif active_resp.status_code == 503:
                        active_resp.close()
                        time.sleep(0.35)
                        active_resp = requests.post(endpoint, json=payload, headers=headers, stream=True, timeout=req_timeout)
                        if active_resp.status_code == 200:
                            last_error_code = 0
                            last_error_message = ""
                        elif idx < len(candidates) - 1:
                            last_error_code = active_resp.status_code
                            next_model = candidates[idx + 1]
                            if emit_status_notes and on_text_chunk:
                                on_text_chunk(f"> [!NOTE]\n> Temporary server load on `{model_id}` (HTTP {active_resp.status_code}). Switching to `{next_model}`...\n\n")
                            continue
                        else:
                            last_error_code = active_resp.status_code
                            break
                    # If 400/404/429, try next fallback candidate transparently
                    elif active_resp.status_code in [400, 404, 429] and idx < len(candidates) - 1:
                        next_model = candidates[idx + 1]
                        if emit_status_notes and on_text_chunk:
                            if "limit: 0" in (last_error_message or ""):
                                on_text_chunk(f"> [!IMPORTANT]\n> Model `{model_id}` requires Google Cloud Billing Tier 1 (Free limit: 0). Switching to `{next_model}`...\n\n")
                            else:
                                on_text_chunk(f"> [!NOTE]\n> Quota or server limit on `{model_id}` (HTTP {active_resp.status_code}). Switching to `{next_model}`...\n\n")
                        continue
                    else:
                        break

                for raw_line in active_resp.iter_lines(decode_unicode=True):
                    if not raw_line or not raw_line.startswith("data: "):
                        continue

                    data_str = raw_line[6:].strip()
                    if not data_str:
                        continue

                    try:
                        chunk_obj = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    if isinstance(chunk_obj.get("usageMetadata"), dict):
                        um = chunk_obj["usageMetadata"]
                        prompt_t = int(um.get("promptTokenCount") or 0)
                        cand_t = int(um.get("candidatesTokenCount") or 0)
                        thought_t = int(um.get("thoughtsTokenCount") or 0)
                        cached_t = int(um.get("cachedContentTokenCount") or 0)
                        total_t = int(um.get("totalTokenCount") or (prompt_t + cand_t + thought_t))
                        usage_meta = {
                            "prompt_tokens": prompt_t,
                            "output_tokens": cand_t + thought_t,
                            "thoughts_tokens": thought_t,
                            "cached_tokens": cached_t,
                            "total_tokens": total_t,
                            "exact": True,
                        }

                    candidates_list = chunk_obj.get("candidates", [])
                    if not candidates_list:
                        continue

                    if candidates_list[0].get("finishReason"):
                        finish_reason = candidates_list[0].get("finishReason")

                    parts = candidates_list[0].get("content", {}).get("parts", [])
                    for part in parts:
                        ts_found = (
                            part.get("thoughtSignature")
                            or part.get("thought_signature")
                            or (part.get("functionCall", {}).get("thoughtSignature") if isinstance(part.get("functionCall"), dict) else None)
                            or (part.get("functionCall", {}).get("thought_signature") if isinstance(part.get("functionCall"), dict) else None)
                        )
                        if ts_found:
                            latest_thought_signature = ts_found

                        thought_field = part.get("thought")
                        if isinstance(thought_field, str) and thought_field:
                            accumulated_thought.append(thought_field)
                            if on_thought_chunk:
                                on_thought_chunk(thought_field)
                        elif thought_field is True:
                            thought_val = part.get("text", "")
                            if thought_val:
                                accumulated_thought.append(thought_val)
                                if on_thought_chunk:
                                    on_thought_chunk(thought_val)
                        elif "text" in part and part["text"]:
                            text_val = part["text"]
                            accumulated_text.append(text_val)
                            if on_text_chunk:
                                on_text_chunk(text_val)

                        if "functionCall" in part:
                            fn_call = part["functionCall"]
                            tc_item = {
                                "name": fn_call.get("name"),
                                "args": fn_call.get("args") if isinstance(fn_call.get("args"), dict) else {},
                                "raw_part": dict(part)
                            }
                            if "id" in fn_call:
                                tc_item["id"] = fn_call["id"]

                            # Preserve cryptographic thought signature required by Gemini 3.x/4 for tool calls
                            ts = ts_found or latest_thought_signature
                            if ts:
                                tc_item["thought_signature"] = ts
                                tc_item["thoughtSignature"] = ts
                                tc_item["raw_part"]["thoughtSignature"] = ts
                                tc_item["raw_part"]["thought_signature"] = ts

                            tool_calls.append(tc_item)
                            raw_model_parts.append(tc_item["raw_part"])

                # Backfill thoughtSignature across all tool calls strictly at Part level
                effective_sig = latest_thought_signature or "skip_thought_signature_validator"
                for tc_item in tool_calls:
                    tc_item["thoughtSignature"] = tc_item.get("thoughtSignature") or effective_sig
                    tc_item.pop("thought_signature", None)
                    if "raw_part" in tc_item:
                        tc_item["raw_part"]["thoughtSignature"] = tc_item["thoughtSignature"]
                        tc_item["raw_part"].pop("thought_signature", None)
                        if isinstance(tc_item["raw_part"].get("functionCall"), dict):
                            tc_item["raw_part"]["functionCall"] = {
                                k: v for k, v in tc_item["raw_part"]["functionCall"].items()
                                if k in ["name", "args", "id"]
                            }
                for p in raw_model_parts:
                    if "functionCall" in p:
                        if not p.get("thoughtSignature"):
                            p["thoughtSignature"] = effective_sig
                        p.pop("thought_signature", None)
                        if isinstance(p.get("functionCall"), dict):
                            p["functionCall"] = {
                                k: v for k, v in p["functionCall"].items()
                                if k in ["name", "args", "id"]
                            }

                final_raw_parts: List[Dict[str, Any]] = []
                full_text = "".join(accumulated_text).strip()
                if full_text:
                    final_raw_parts.append({"text": "".join(accumulated_text)})
                for p in raw_model_parts:
                    final_raw_parts.append(p)

                # If stream ended completely empty with no text and no tools, try fallback candidate or signal error
                if not full_text and not tool_calls:
                    if idx < len(candidates) - 1:
                        continue
                    last_error_code = 502
                    last_error_message = f"Empty response from `{model_id}` (finishReason={finish_reason})."
                    break

                self.record_key_success(curr_key)
                return {
                    "text": "".join(accumulated_text),
                    "thought": "".join(accumulated_thought),
                    "tool_calls": tool_calls,
                    "raw_parts": final_raw_parts if final_raw_parts else None,
                    "finish_reason": finish_reason,
                    "model_used": model_id,
                    "usage": usage_meta,
                }

            except requests.exceptions.RequestException as e:
                last_error_message = str(e)
                if idx < len(candidates) - 1:
                    continue
                break
            finally:
                self.release_api_key(curr_key)
                if active_resp is not None:
                    try:
                        active_resp.close()
                    except Exception:
                        pass

        # If all candidates failed, provide detailed actionable error advice
        if last_error_code == 429:
            if "limit: 0" in (last_error_message or ""):
                err_msg = (
                    f"Gemini API - Model Memerlukan Billing Account Google Cloud (HTTP 429 - Limit: 0):\n\n"
                    f"> Model yang Anda panggil (`{requested_model}`) memiliki batas kuota **0 request/hari** pada paket Free Tier Google AI Studio.\n>\n"
                    f"> Google mengalokasikan kuota model ini khusus untuk akun berbayar (Tier 1).\n>\n"
                    f"> **Solusi & Rekomendasi:**\n"
                    f"> 1. **Failover ke Model Free Tier yang Online**: Pilih model **Gemini 3.1 Flash Lite** (`gemini-3.1-flash-lite`), **Gemini 3.5 Flash-Lite** (`gemini-3.5-flash-lite`), atau **Gemini Flash Lite Latest**.\n"
                    f"> 2. **Multi-Key Pool**: Masukkan beberapa API Key di Settings (pisahkan dengan koma atau baris baru) untuk failover otomatis.\n"
                    f"> 3. **Tautkan Billing Google Cloud**: Buka console.cloud.google.com dan aktifkan Billing Account (Pay-As-You-Go) untuk membuka kuota Tier 1."
                )
            else:
                err_msg = (
                    f"Gemini API Quota Exceeded (HTTP 429):\n\n"
                    f"> Kuota request API Key Google AI Studio Anda saat ini telah mencapai batas per menit / harian.\n>\n"
                    f"> **Solusi:**\n"
                    f"> 1. **Multi-Key Pool**: Masukkan beberapa API Key di Settings (pisahkan dengan koma atau baris baru) untuk failover otomatis.\n"
                    f"> 2. **Pindah ke Model Online**: Cek status kuota model di Quota & Model Monitor dan pilih model yang tersedia.\n"
                    f"> 3. **Aktifkan Billing Google Cloud**: Buka console.cloud.google.com dan tautkan Billing Account untuk membuka kuota Tier 1."
                )
        elif last_error_code == 404:
            err_msg = (
                f"Gemini API Model Not Found (HTTP 404):\n\n"
                f"> Model yang diminta tidak ditemukan pada versi API saat ini.\n"
                f"> Detail: {last_error_message}"
            )
        else:
            err_msg = f"Gemini API Error ({last_error_code or 'Network'}): {last_error_message}"

        if on_text_chunk:
            on_text_chunk(f"\n> [!CAUTION]\n> {err_msg}\n")

        return {
            "text": err_msg,
            "thought": "",
            "tool_calls": [],
            "error": True,
            "error_code": last_error_code or 500,
        }
