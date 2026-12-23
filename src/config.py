"""
Configuration settings for GemCode IDE.
Supports local persistence, model selection (Gemini 3.8, 3.1, 2.5),
workspace path, auto-approve permissions, and provider selection.
"""

import base64
import copy
import ctypes
import json
import os
import sys
import threading
from pathlib import Path
from typing import Dict, Any

_CONFIG_LOCK = threading.RLock()
_DPAPI_PREFIX = "dpapi:v1:"


class _DPAPIDataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def protect_secret(secret: str) -> str:
    """Encrypts sensitive credential strings at rest using Windows DPAPI when available."""
    raw = str(secret or "")
    if not raw or raw.startswith(_DPAPI_PREFIX) or sys.platform != "win32":
        return raw
    try:
        data = raw.encode("utf-8")
        buf = (ctypes.c_byte * len(data)).from_buffer_copy(data)
        blob_in = _DPAPIDataBlob(len(data), buf)
        blob_out = _DPAPIDataBlob()
        ok = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob_in), None, None, None, None, 1, ctypes.byref(blob_out)
        )
        if not ok:
            return raw
        try:
            enc_bytes = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        return _DPAPI_PREFIX + base64.b64encode(enc_bytes).decode("ascii")
    except Exception:
        return raw


def unprotect_secret(stored: str) -> str:
    """Decrypts DPAPI-protected strings, returning plaintext transparently."""
    raw = str(stored or "")
    if not raw.startswith(_DPAPI_PREFIX) or sys.platform != "win32":
        return raw
    try:
        enc_bytes = base64.b64decode(raw[len(_DPAPI_PREFIX):])
        buf = (ctypes.c_byte * len(enc_bytes)).from_buffer_copy(enc_bytes)
        blob_in = _DPAPIDataBlob(len(enc_bytes), buf)
        blob_out = _DPAPIDataBlob()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob_in), None, None, None, None, 1, ctypes.byref(blob_out)
        )
        if not ok:
            return ""
        try:
            dec_bytes = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(blob_out.pbData)
        return dec_bytes.decode("utf-8")
    except Exception:
        return ""

DEFAULT_CONFIG: Dict[str, Any] = {
    "provider": "gemini_api",
    "model": "gemini-flash-lite-latest",  # Free-tier Gemini Flash / Hydrogen models
    "gemini_api_key": "",
    "workspace_dir": "",
    "restore_last_workspace": False,
    "auto_approve_commands": False,
    "auto_approve_file_edits": False,
    "execution_policy": "default",  # 'request-review', 'default', 'auto', 'turbo'
    "theme": "dark",  # 'system', 'light', 'dark'
    "matte_accent": "slate",  # 'slate', 'sage', 'indigo', 'terracotta', 'ocean'
    "contrast": "default",  # 'default', 'strong'
    "ui_font": "system",  # 'system', 'inter', 'jetbrains', 'cascadia'
    "ui_font_size": 13,  # 12..16
    "conversation_steps": "default",  # 'default', 'verbose'
    "notify_sound": True,
    "notify_desktop": False,
    "port": 8765,
    "host": "127.0.0.1",
    "temperature": 0.2,
    "thinking_budget": 0,  # 0 = off, 1024 = low thinking budget, 4096 = deep thinking budget
    "max_output_tokens": 0,  # 0 = model default
    "max_steps": 25,
    "command_timeout_seconds": 60,
    "api_timeout_seconds": 90,
    "strict_grounding": True,
    "fallback_models": "",
    "gemini_base_url": "https://generativelanguage.googleapis.com",
    "ollama_endpoint": "http://127.0.0.1:11434",
    "ollama_model": "qwen2.5-coder:7b",
    "custom_system_prompt": "",
    "auto_bypass_429": True,
    "rtk_enabled": True,
    "rtk_max_tool_chars": 6000,
    "credit_saver_mode": "balanced",  # 'off', 'balanced', 'ultra'
    "free_only_mode": False,
    "daily_budget_usd": 0.0,
    "smart_tier_downgrade": True,
    "router_default_combo": "combo/smart-3tier",
    "router_require_key": False,
    "language": "id",  # 'id' (Indonesia), 'en' (English), 'zh' (Chinese), 'ja' (Japanese)
    "editor_fontsize": 12,
    "editor_wordwrap": True,
    "editor_minimap": False,
    "outbound_proxy": "",
    "recent_workspaces": [],
    "hidden_projects": []
}

CONFIG_FILE = Path(__file__).resolve().parent.parent / "settings.json"


def _load_disk_config() -> Dict[str, Any]:
    config = copy.deepcopy(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    config.update(saved)
        except Exception as e:
            print(f"[Warning] Failed to load settings.json: {e}")
    if isinstance(config.get("gemini_api_key"), str) and config["gemini_api_key"].startswith(_DPAPI_PREFIX):
        config["gemini_api_key"] = unprotect_secret(config["gemini_api_key"])
    return config


def load_config() -> Dict[str, Any]:
    with _CONFIG_LOCK:
        config = _load_disk_config()
    if not config.get("gemini_api_key"):
        config["gemini_api_key"] = os.environ.get("GEMINI_API_KEY", "")
    return config


def save_config(updates: Dict[str, Any]) -> Dict[str, Any]:
    with _CONFIG_LOCK:
        disk_cfg = _load_disk_config()
        if isinstance(updates, dict):
            disk_cfg.update(updates)
        to_write = copy.deepcopy(disk_cfg)
        if to_write.get("gemini_api_key"):
            to_write["gemini_api_key"] = protect_secret(str(to_write["gemini_api_key"]))
        try:
            CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp_file = CONFIG_FILE.with_suffix(".json.tmp")
            with open(tmp_file, "w", encoding="utf-8") as f:
                json.dump(to_write, f, indent=2)
            os.replace(tmp_file, CONFIG_FILE)
        except Exception as e:
            print(f"[Warning] Failed to save settings.json: {e}")
        effective = copy.deepcopy(disk_cfg)
    if not effective.get("gemini_api_key"):
        effective["gemini_api_key"] = os.environ.get("GEMINI_API_KEY", "")
    return effective
