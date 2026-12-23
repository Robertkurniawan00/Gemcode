"""
Local Backend Server for GemCode IDE.
Provides REST and SSE endpoints for:
- Live streaming agent execution (ReAct loops, thoughts, tools, diffs)
- Interactive human-in-the-loop approvals (/api/approve)
- File explorer & Monaco editor loading/saving (/api/save-file)
- Multi-session management & history persistence (/api/sessions)
- Interactive diff reverting (/api/revert-diff)
- Context file attachments (@mentions) in /api/chat
- Dynamic configuration management (API Key, Model, Workspace)
- Serving the GemCode Frontend GUI
"""

import fnmatch
import gzip
import hashlib
import html
import importlib.util
import json
import logging
import mimetypes
import os
import queue
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from ..config import DEFAULT_CONFIG, load_config, save_config, CONFIG_FILE
from ..providers.base import mask_secrets
from ..providers.gemini_api import GeminiAPIProvider, FREE_TIER_MODELS, check_all_model_quotas
from ..providers.gemini_image import generate_gemini_image
from ..providers.ollama_provider import OllamaProvider
from ..providers.router import SmartRouterProvider
from ..agent.engine import AgentEngine
from ..agent.tools import list_directory, read_file, write_file, resolve_path, search_code
from ..agent.sessions import SessionManager, get_global_sessions_dir
from ..agent.repair import AutonomousRepairRunner
from ..agent.memory import append_project_memory, load_project_memory
from ..agent.specs import SpecManager
from ..agent.hooks import HookManager
from ..agent.mcp_client import MCPManager
from ..agent.skills import SkillManager
from ..agent.repomap import generate_repo_map
from ..polyglot.runner import PolyglotRunner
from ..polyglot.diagnostics import check_syntax
from .gateway_routes import handle_gateway_post, _as_str, _safe_int
from .pty_server import start_pty_server, PTYWebSocketServer
from .workspace_picker import open_native_folder_dialog


def _norm_path_key(path_str: str) -> str:
    """Normalize a filesystem path for reliable cross-platform comparison."""
    try:
        resolved = str(Path(path_str).resolve())
    except Exception:
        resolved = os.path.abspath(path_str)
    return resolved.lower() if os.name == "nt" else resolved


def _safe_float(val: Any, default: float, lo: Optional[float] = None, hi: Optional[float] = None) -> float:
    """Safely coerce a JSON/config value to float with optional clamping."""
    if isinstance(val, bool):
        num = default
    else:
        try:
            num = float(val) if val not in (None, "") else default
        except (TypeError, ValueError):
            num = default
    if lo is not None:
        num = max(lo, num)
    if hi is not None:
        num = min(hi, num)
    return num


def _strip_code_fences(raw_text: str) -> str:
    """Remove leading/trailing markdown code fences around LLM code output."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)
    return text


def _apply_proxy_env(cfg: Dict[str, Any]) -> None:
    """Sync outbound HTTP(S)_PROXY environment variables from app config."""
    proxy = _as_str(cfg.get("outbound_proxy", ""))
    if proxy:
        os.environ["HTTP_PROXY"] = proxy
        os.environ["HTTPS_PROXY"] = proxy
    else:
        os.environ.pop("HTTP_PROXY", None)
        os.environ.pop("HTTPS_PROXY", None)


def _load_global_session(clean_id: str) -> Optional[Dict[str, Any]]:
    """Safely load a global session JSON from ~/.gemcode/sessions."""
    if not clean_id:
        return None
    global_base = get_global_sessions_dir().resolve()
    global_file = (global_base / f"{clean_id}.json").resolve()
    if not global_file.is_relative_to(global_base) or not global_file.is_file():
        return None
    try:
        data = json.loads(global_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _collect_known_project_keys(server_instance: "GemCodeServer", cfg: Dict[str, Any]) -> set:
    """Return normalized path keys for known active, recent, hidden, global, or sibling projects."""
    keys: set = set()
    try:
        keys.add(_norm_path_key(str(get_global_sessions_dir().parent.resolve())))
    except Exception:
        pass
    if server_instance.workspace_root:
        keys.add(_norm_path_key(server_instance.workspace_root))
    for r in _get_clean_recent_workspaces(cfg):
        keys.add(_norm_path_key(r))
    for h in cfg.get("hidden_projects", []) or []:
        if h:
            keys.add(_norm_path_key(str(h)))
    ref_candidates: List[Path] = []
    if server_instance.workspace_root and Path(server_instance.workspace_root).is_dir():
        ref_candidates.append(Path(server_instance.workspace_root))
    for r in _get_clean_recent_workspaces(cfg)[:1]:
        ref_candidates.append(Path(r))
    for ref_p in ref_candidates:
        try:
            parent_p = ref_p.resolve().parent
            if parent_p.is_dir():
                for sib in parent_p.iterdir():
                    if sib.is_dir() and not sib.name.startswith("."):
                        keys.add(_norm_path_key(str(sib.resolve())))
        except Exception:
            pass
    return keys


def _find_session_file_in_project(project_path: str, clean_id: str) -> Optional[Path]:
    """Locate a session JSON under `<project>/sessions` or `<project>/.gemini/sessions` safely."""
    if not project_path or not clean_id:
        return None
    proj_root = Path(project_path)
    for rel_sub in (("sessions",), (".gemini", "sessions")):
        sessions_base = proj_root.joinpath(*rel_sub).resolve()
        cand = (sessions_base / f"{clean_id}.json").resolve()
        if cand.is_relative_to(sessions_base) and cand.is_file():
            return cand
    return None


def _rmtree_force(target: Path) -> None:
    """Recursively remove a directory tree, clearing Windows read-only attributes."""
    def _clear_readonly(func, p, exc_info):
        try:
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)
            func(p)
        except Exception:
            raise

    if sys.version_info >= (3, 12):
        shutil.rmtree(target, onexc=lambda func, p, exc: _clear_readonly(func, p, exc))
    else:
        shutil.rmtree(target, onerror=_clear_readonly)


def _get_clean_recent_workspaces(cfg: Optional[Dict[str, Any]] = None) -> List[str]:
    """Return existing, non-hidden workspace paths from recent_workspaces (deduplicated)."""
    data = cfg if cfg is not None else load_config()
    hidden_keys = {_norm_path_key(h) for h in data.get("hidden_projects", []) if h}
    cleaned: List[str] = []
    seen: set = set()
    for r in data.get("recent_workspaces", []):
        if not r:
            continue
        rk = _norm_path_key(r)
        if rk in seen or rk in hidden_keys:
            continue
        try:
            p = Path(r)
            if p.is_dir():
                seen.add(rk)
                cleaned.append(str(p.resolve()))
        except Exception:
            continue
    return cleaned


def _record_recent_workspace(norm_path: str, updates: Optional[Dict[str, Any]] = None) -> None:
    """Promote norm_path to the top of recent_workspaces and unhide it if hidden."""
    cfg = load_config()
    norm_key = _norm_path_key(norm_path)
    hidden = [h for h in cfg.get("hidden_projects", []) if _norm_path_key(h) != norm_key]
    recents = [r for r in _get_clean_recent_workspaces(cfg) if _norm_path_key(r) != norm_key]
    recents.insert(0, norm_path)
    payload: Dict[str, Any] = {
        "workspace_dir": norm_path,
        "recent_workspaces": recents[:10],
        "hidden_projects": hidden,
    }
    if updates:
        payload.update(updates)
    save_config(payload)


def _sanitize_public_config(raw_cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy of config with API key credentials masked and stale recents pruned."""
    safe_conf = dict(raw_cfg or {})
    safe_conf["recent_workspaces"] = _get_clean_recent_workspaces(safe_conf)
    raw_key = str(safe_conf.get("gemini_api_key", "") or "")
    keys_list = [k.strip() for k in re.split(r"[\r\n,;]+", raw_key) if k.strip()]
    safe_conf["key_count"] = len(keys_list)
    if len(keys_list) > 1:
        first_k = keys_list[0]
        masked_first = (first_k[:6] + "..." + first_k[-4:]) if len(first_k) > 10 else "***"
        safe_conf["gemini_api_key"] = f"{len(keys_list)} Keys Configured (Primary: {masked_first})"
    else:
        safe_conf["gemini_api_key"] = (
            (raw_key[:6] + "..." + raw_key[-4:]) if len(raw_key) > 10 else ("***" if raw_key else "")
        )
    safe_conf["has_api_key"] = bool(raw_key)
    return safe_conf


def _get_native_binary_health() -> Dict[str, Any]:
    """Inspect native C binary freshness using scripts/check_native_bins.py if available."""
    script_path = Path(__file__).resolve().parent.parent.parent / "scripts" / "check_native_bins.py"
    if not script_path.is_file():
        return {"available": False, "all_fresh": True, "binaries": {}}
    try:
        spec = importlib.util.spec_from_file_location("_gemcode_native_bins", str(script_path))
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if hasattr(mod, "inspect_native_binaries"):
                return mod.inspect_native_binaries()
    except Exception as exc:
        return {"available": False, "all_fresh": False, "error": str(exc), "binaries": {}}
    return {"available": False, "all_fresh": True, "binaries": {}}


def get_git_branch(workspace_dir: str) -> str:
    if not workspace_dir or not Path(workspace_dir).is_dir():
        return "no-workspace"
    try:
        res = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=workspace_dir,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=2
        )
        if res.returncode == 0:
            branch = res.stdout.strip()
            return branch if branch else "main"
    except Exception:
        pass
    return "no-git"


class GemCodeServer:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        workspace_override: Optional[str] = None,
        require_ide_token: bool = False,
        ide_token: Optional[str] = None,
    ):
        self.host = host
        self.port = port
        self.ide_token: str = (ide_token or "").strip() or secrets.token_urlsafe(24)
        self.require_ide_token: bool = bool(require_ide_token)
        self.config = load_config()
        self._workspace_override: Optional[str] = (
            str(Path(workspace_override).resolve())
            if (workspace_override and Path(workspace_override).is_dir())
            else None
        )

        # Clean startup: start with empty workspace unless explicitly requested via CLI --workspace or restore_last_workspace config
        if self._workspace_override:
            self.workspace_root = self._workspace_override
        elif self.config.get("restore_last_workspace", False):
            ws_cfg = self.config.get("workspace_dir", "")
            self.workspace_root = str(Path(ws_cfg).resolve()) if (ws_cfg and Path(ws_cfg).is_dir()) else ""
        else:
            self.workspace_root = ""

        # Initialize LLM Provider (Google Gemini API, Ollama Local LLM, or 9Router Smart Gateway)
        self._gemini_provider = GeminiAPIProvider(
            api_key=self.config.get("gemini_api_key", ""),
            model_name=self.config.get("model", "gemini-flash-lite-latest"),
            temperature=_safe_float(self.config.get("temperature", 0.2), 0.2, 0.0, 2.0),
            thinking_budget=_safe_int(self.config.get("thinking_budget", 4096), 4096, 0, 32768),
            max_output_tokens=_safe_int(self.config.get("max_output_tokens", 0), 0, 0, 65536),
            request_timeout=_safe_int(self.config.get("api_timeout_seconds", 90), 90, 15, 300),
            base_url=self.config.get("gemini_base_url", GeminiAPIProvider.DEFAULT_BASE_URL),
            fallback_models=self.config.get("fallback_models", ""),
        )
        self._ollama_provider = OllamaProvider(
            endpoint=self.config.get("ollama_endpoint", "http://127.0.0.1:11434"),
            model_name=self.config.get("ollama_model") or self.config.get("model", "qwen2.5-coder:7b"),
            temperature=_safe_float(self.config.get("temperature", 0.2), 0.2, 0.0, 2.0),
            workspace_root=self.workspace_root,
        )
        self.router_provider = SmartRouterProvider(
            app_config=self.config,
            workspace_root=self.workspace_root,
            gemini_provider=self._gemini_provider,
            ollama_provider=self._ollama_provider,
        )

        provider_type = self.config.get("provider", "gemini_api")
        if provider_type == "router":
            self.provider = self.router_provider
        elif provider_type == "ollama":
            self._ollama_provider.set_model(self.config.get("model", "qwen2.5-coder:7b"))
            self.provider = self._ollama_provider
        else:
            self.provider = self._gemini_provider

        _apply_proxy_env(self.config)

        # Active event queues for SSE listeners and execution mutual exclusion lock
        self.event_subscribers: List[queue.Queue] = []
        self._sub_lock = threading.Lock()
        self._exec_lock = threading.Lock()
        self._exec_active: bool = False

        # Initialize Session Manager, Specs, Hooks, MCP, and Skill Manager
        self.session_manager = SessionManager(self.workspace_root)
        self.spec_manager = SpecManager(self.workspace_root or ".")
        self.hook_manager = HookManager(self.workspace_root or ".", event_callback=self.broadcast_event)
        self.mcp_manager = MCPManager(self.workspace_root or ".")
        self.skill_manager = SkillManager(self.workspace_root or ".")
        if self.mcp_manager.config_file.exists():
            threading.Thread(target=self.mcp_manager.reload_servers, daemon=True).start()

        # Initialize Agent Engine with auto_approve flags from config
        self.agent = AgentEngine(
            provider=self.provider,
            workspace_root=self.workspace_root,
            auto_approve_commands=bool(self.config.get("auto_approve_commands", False)),
            auto_approve_edits=bool(self.config.get("auto_approve_file_edits", False)),
            event_callback=self.broadcast_event,
            mcp_manager=self.mcp_manager,
            hook_manager=self.hook_manager,
            skill_manager=self.skill_manager,
        )
        self.agent.language = _as_str(self.config.get("language", "id"), "id") or "id"
        self.agent.default_max_steps = _safe_int(self.config.get("max_steps", 25), 25, 5, 50)
        self.agent.command_timeout_seconds = _safe_int(self.config.get("command_timeout_seconds", 60), 60, 10, 300)
        self.agent.custom_system_prompt = str(self.config.get("custom_system_prompt", "") or "")
        self.agent.strict_grounding = bool(self.config.get("strict_grounding", True))
        self.agent.execution_policy = AgentEngine._normalize_execution_policy(self.config.get("execution_policy", "default"))
        self.agent.rtk_enabled = bool(self.config.get("rtk_enabled", True))
        self.agent.rtk_max_tool_chars = _safe_int(self.config.get("rtk_max_tool_chars", 6000), 6000, 800, 32000)
        self.agent.credit_saver_mode = AgentEngine._normalize_credit_saver_mode(self.config.get("credit_saver_mode", "balanced"))

        # Initialize Autonomous Test & Repair Runner
        self.repair_runner = AutonomousRepairRunner(
            agent=self.agent,
            workspace_root=self.workspace_root,
            event_callback=self.broadcast_event
        )

        self.pty_server: Optional[PTYWebSocketServer] = None

        # Background task registry
        self.background_tasks: Dict[str, Dict[str, Any]] = {}
        self._tasks_lock = threading.Lock()

        # Restore latest session messages if available
        sessions = self.session_manager.list_sessions()
        if sessions:
            # Find newest session that has messages, or fallback to first session
            target_sess = None
            for s in sessions:
                s_data = self.session_manager.load_session(s["id"])
                if s_data and s_data.get("messages"):
                    target_sess = s_data
                    break
            if not target_sess:
                target_sess = self.session_manager.load_session(sessions[0]["id"])

            if target_sess:
                self.session_manager.active_session_id = target_sess["id"]
                if target_sess.get("messages"):
                    self.agent.memory.import_history(target_sess["messages"])
        else:
            self.session_manager.create_session("New Chat")

        self.static_dir = Path(__file__).resolve().parent.parent / "ui" / "static"
        self.httpd = None
        self._watcher_stop = threading.Event()
        self._last_watcher_sig: Optional[Tuple[str, int, float]] = None
        self._watcher_thread = threading.Thread(target=self._workspace_watch_loop, daemon=True)
        self._watcher_thread.start()

    def _compute_workspace_sig(self, ws_dir: str) -> Optional[Tuple[str, int, float]]:
        if not ws_dir or not Path(ws_dir).is_dir():
            return None
        skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".pytest_cache"}
        count = 0
        max_mtime = 0.0
        stack = [ws_dir]
        max_scan = 10000
        while stack and count < max_scan:
            cur = stack.pop()
            try:
                with os.scandir(cur) as it:
                    for entry in it:
                        name = entry.name
                        if entry.is_dir(follow_symlinks=False):
                            if name not in skip_dirs and not name.startswith("."):
                                stack.append(entry.path)
                        else:
                            count += 1
                            try:
                                mt = entry.stat(follow_symlinks=False).st_mtime
                                if mt > max_mtime:
                                    max_mtime = mt
                            except OSError:
                                pass
                        if count >= max_scan:
                            break
            except OSError:
                continue
        return (ws_dir, count, round(max_mtime, 3))

    def _workspace_watch_loop(self):
        idle_unchanged = 0
        while not self._watcher_stop.is_set():
            try:
                ws = self.workspace_root
                sig = self._compute_workspace_sig(ws)
                if sig is not None:
                    if self._last_watcher_sig is not None and sig[0] == self._last_watcher_sig[0] and sig != self._last_watcher_sig:
                        idle_unchanged = 0
                        self.broadcast_event({
                            "type": "workspace_files_changed",
                            "data": {"workspace": ws, "file_count": sig[1]}
                        })
                    else:
                        idle_unchanged += 1
                    self._last_watcher_sig = sig
                else:
                    self._last_watcher_sig = None
                    idle_unchanged += 1
            except Exception:
                pass
            agent_busy = bool(getattr(self, "agent", None) and getattr(self.agent, "is_running", False))
            wait_sec = 1.5 if agent_busy else (6.0 if idle_unchanged >= 8 else 2.0)
            if self._watcher_stop.wait(wait_sec):
                break

    def shutdown(self):
        """Gracefully stops background watcher, repair runner, agent engine, MCP servers, PTY, and HTTP server."""
        self._watcher_stop.set()
        try:
            if getattr(self, "_watcher_thread", None) and self._watcher_thread.is_alive():
                self._watcher_thread.join(timeout=1.0)
        except Exception:
            pass
        try:
            if getattr(self, "repair_runner", None):
                self.repair_runner.cancel()
        except Exception:
            pass
        try:
            if getattr(self, "agent", None):
                self.agent.stop()
        except Exception:
            pass
        try:
            if getattr(self, "mcp_manager", None):
                self.mcp_manager.close_all()
        except Exception:
            pass
        try:
            if getattr(self, "pty_server", None):
                self.pty_server.stop()
        except Exception:
            pass
        try:
            if getattr(self, "httpd", None):
                self.httpd.shutdown()
                self.httpd.server_close()
        except Exception:
            pass

    def broadcast_event(self, evt: Dict[str, Any]):
        # Auto-persist session state on user_message or agent_finished (supports workspace + global sessions)
        evt_type = evt.get("type")
        if evt_type in ("terminal_output", "status") and isinstance(evt.get("data"), dict):
            d = dict(evt["data"])
            for k in ("line", "message"):
                if isinstance(d.get(k), str) and d[k]:
                    d[k] = mask_secrets(d[k])
            evt = {**evt, "data": d}
        if evt_type in ["user_message", "agent_finished"] and self.session_manager.active_session_id:
            try:
                active_sid = self.session_manager.active_session_id
                sess = self.session_manager.load_session(active_sid)
                is_global = False
                if not sess:
                    clean_sid = self.session_manager.sanitize_session_id(active_sid)
                    sess = _load_global_session(clean_sid) if clean_sid else None
                    is_global = bool(sess)
                if sess:
                    if evt_type == "user_message" and sess.get("title") == "New Chat":
                        evt_data = evt.get("data") if isinstance(evt.get("data"), dict) else {}
                        raw_content = evt_data.get("content", "Chat")
                        content = raw_content if isinstance(raw_content, str) else str(raw_content or "Chat")
                        first_line = content.splitlines()[0] if content else "Chat"
                        clean_title = re.sub(r"\[Attached file:.*?\]", "", first_line).strip()
                        sess["title"] = (clean_title[:32].strip() or "Chat") + ("..." if len(clean_title) > 32 else "")
                    sess["messages"] = self.agent.memory.export_history()
                    if is_global:
                        sess["updated_at"] = time.time()
                        global_dir = get_global_sessions_dir()
                        global_dir.mkdir(parents=True, exist_ok=True)
                        clean_sid = self.session_manager.sanitize_session_id(active_sid)
                        if clean_sid:
                            (global_dir / f"{clean_sid}.json").write_text(json.dumps(sess, indent=2), encoding="utf-8")
                    else:
                        self.session_manager.save_session(sess)
            except Exception as exc:
                logging.getLogger(__name__).debug("Auto-persist session failed for %s: %s", self.session_manager.active_session_id, exc)

        with self._sub_lock:
            for q in self.event_subscribers:
                try:
                    q.put_nowait(evt)
                except queue.Full:
                    try:
                        q.get_nowait()
                        q.put_nowait(evt)
                    except Exception:
                        pass

    def subscribe_events(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=512)
        with self._sub_lock:
            self.event_subscribers.append(q)
        return q

    def unsubscribe_events(self, q: queue.Queue):
        with self._sub_lock:
            if q in self.event_subscribers:
                self.event_subscribers.remove(q)

    def reload_config(self):
        self.config = load_config()
        if getattr(self, "_workspace_override", None):
            self.workspace_root = self._workspace_override if Path(self._workspace_override).is_dir() else ""
        else:
            ws_cfg = self.config.get("workspace_dir", "")
            self.workspace_root = str(Path(ws_cfg).resolve()) if (ws_cfg and Path(ws_cfg).is_dir()) else ""
        provider_type = self.config.get("provider", "gemini_api")

        self._gemini_provider.set_model(self.config.get("model", "gemini-flash-lite-latest"))
        self._gemini_provider.set_api_key(self.config.get("gemini_api_key", ""))
        self._gemini_provider.thinking_budget = _safe_int(self.config.get("thinking_budget", 0), 0, 0, 32768)
        self._gemini_provider.max_output_tokens = _safe_int(self.config.get("max_output_tokens", 0), 0, 0, 65536)
        self._gemini_provider.request_timeout = _safe_int(self.config.get("api_timeout_seconds", 90), 90, 15, 300)
        self._gemini_provider.set_base_url(self.config.get("gemini_base_url", GeminiAPIProvider.DEFAULT_BASE_URL))
        self._gemini_provider.set_fallback_models(self.config.get("fallback_models", ""))

        ollama_target = _as_str(self.config.get("ollama_model")) or (
            _as_str(self.config.get("model")) if provider_type == "ollama" else "qwen2.5-coder:7b"
        )
        self._ollama_provider.endpoint = _as_str(self.config.get("ollama_endpoint", "http://127.0.0.1:11434"), "http://127.0.0.1:11434").rstrip("/")
        self._ollama_provider.set_model(ollama_target)
        self._ollama_provider.workspace_root = self.workspace_root

        self.router_provider.sync_app_config(
            app_cfg=self.config,
            workspace_root=self.workspace_root,
            gemini_provider=self._gemini_provider,
            ollama_provider=self._ollama_provider,
        )

        if provider_type == "router":
            self.provider = self.router_provider
        elif provider_type == "ollama":
            self._ollama_provider.set_model(_as_str(self.config.get("ollama_model")) or _as_str(self.config.get("model")) or "qwen2.5-coder:7b")
            self.provider = self._ollama_provider
        else:
            self.provider = self._gemini_provider

        self.agent.provider = self.provider

        new_temp = _safe_float(self.config.get("temperature", 0.2), 0.2, 0.0, 2.0)
        if hasattr(self.provider, "temperature"):
            self.provider.temperature = new_temp

        _apply_proxy_env(self.config)

        self.agent.set_workspace(self.workspace_root)
        self.agent.auto_approve_commands = bool(self.config.get("auto_approve_commands", False))
        self.agent.auto_approve_edits = bool(self.config.get("auto_approve_file_edits", False))
        self.agent.language = _as_str(self.config.get("language", "id"), "id") or "id"
        self.agent.default_max_steps = _safe_int(self.config.get("max_steps", 25), 25, 5, 50)
        self.agent.command_timeout_seconds = _safe_int(self.config.get("command_timeout_seconds", 60), 60, 10, 300)
        self.agent.custom_system_prompt = str(self.config.get("custom_system_prompt", "") or "")
        self.agent.strict_grounding = bool(self.config.get("strict_grounding", True))
        self.agent.execution_policy = AgentEngine._normalize_execution_policy(self.config.get("execution_policy", "default"))
        self.agent.rtk_enabled = bool(self.config.get("rtk_enabled", True))
        self.agent.rtk_max_tool_chars = _safe_int(self.config.get("rtk_max_tool_chars", 6000), 6000, 800, 32000)
        self.agent.credit_saver_mode = AgentEngine._normalize_credit_saver_mode(self.config.get("credit_saver_mode", "balanced"))
        self.session_manager.set_workspace(self.workspace_root)
        self.spec_manager.set_workspace(self.workspace_root or ".")
        self.hook_manager.set_workspace(self.workspace_root or ".")
        self.skill_manager.set_workspace(self.workspace_root or ".")
        ws_resolved = str(Path(self.workspace_root).resolve()) if self.workspace_root else str(Path(".").resolve())
        if str(self.mcp_manager.workspace_root) != ws_resolved:
            self.mcp_manager.set_workspace(self.workspace_root or ".")
            if self.mcp_manager.config_file.exists():
                threading.Thread(target=self.mcp_manager.reload_servers, daemon=True).start()
        self.repair_runner.workspace_root = self.workspace_root or "."
        if self.pty_server:
            self.pty_server.workspace_root = (
                self.workspace_root if (self.workspace_root and os.path.isdir(self.workspace_root)) else str(Path.home())
            )

    def list_tasks(self) -> List[Dict[str, Any]]:
        with self._tasks_lock:
            res = []
            for t in self.background_tasks.values():
                item = {k: v for k, v in t.items() if k != "kill_fn"}
                item["elapsed_s"] = int((item.get("completed_at") or time.time()) - item.get("started_at", time.time()))
                res.append(item)
            return sorted(res, key=lambda x: x.get("started_at", 0), reverse=True)

    def kill_task(self, task_id: str) -> bool:
        kill_fn = None
        with self._tasks_lock:
            task = self.background_tasks.get(task_id)
            if not task:
                return False
            kill_fn = task.get("kill_fn")
            task["status"] = "stopped"
            task["completed_at"] = time.time()
        if kill_fn:
            try:
                kill_fn()
            except Exception:
                pass
        self.broadcast_event({"type": "tasks_updated", "data": {"task_id": task_id, "status": "stopped"}})
        return True


def create_handler_class(server_instance: GemCodeServer):
    class RequestHandler(SimpleHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def is_origin_allowed(self) -> bool:
            """Validates Origin and Host headers to prevent cross-origin DNS rebinding and CSRF attacks."""
            host = self.headers.get("Host", "").strip()
            if host:
                try:
                    parsed_host = urllib.parse.urlsplit(f"//{host}")
                    h_name = (parsed_host.hostname or "").lower()
                except Exception:
                    return False
                if h_name not in ["127.0.0.1", "localhost", "::1"]:
                    return False
            origin = self.headers.get("Origin", "").strip()
            if not origin:
                return True
            parsed = urllib.parse.urlparse(origin)
            return (parsed.hostname or "").lower() in ["127.0.0.1", "localhost", "::1"]

        def send_cors_headers(self):
            origin = self.headers.get("Origin", "")
            if self.is_origin_allowed():
                allow_origin = origin if origin else f"http://127.0.0.1:{server_instance.port}"
                self.send_header("Access-Control-Allow-Origin", allow_origin)
                self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header(
                "Access-Control-Allow-Headers",
                "Content-Type, X-Ide-Token, Authorization, x-api-key, X-Gemini-Thinking-Level"
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")

        def do_OPTIONS(self):
            if not self.is_origin_allowed():
                self.send_response(403)
                self.end_headers()
                return
            self.send_response(200)
            self.send_cors_headers()
            self.end_headers()

        def is_ide_authorized(self) -> bool:
            """Validates local session token via X-Ide-Token header, ?token= query, or HttpOnly same-site cookie."""
            if not getattr(server_instance, "require_ide_token", False):
                return True
            expected = getattr(server_instance, "ide_token", "") or ""
            if not expected:
                return True
            hdr_tok = (self.headers.get("X-Ide-Token", "") or "").strip()
            if hdr_tok and secrets.compare_digest(hdr_tok, expected):
                return True
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            q_tok = (qs.get("token", [""])[0] or "").strip()
            if q_tok and secrets.compare_digest(q_tok, expected):
                return True
            cookie_hdr = self.headers.get("Cookie", "") or ""
            for part in cookie_hdr.split(";"):
                name, _, val = part.strip().partition("=")
                if name == "gemcode_ide_token" and val and secrets.compare_digest(val.strip(), expected):
                    return True
            return False

        def do_GET(self):
            if not self.is_origin_allowed():
                self.send_json({"error": "Forbidden cross-origin access"}, 403)
                return

            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)

            if path == "/healthz":
                self.send_json({"status": "ok", "port": server_instance.port})
                return

            if path.startswith("/api/") or path == "/preview" or path.startswith("/preview/"):
                if not self.is_ide_authorized():
                    self.send_json({"error": "Unauthorized: missing or invalid X-Ide-Token"}, 401)
                    return

            # 1. SSE Stream endpoint
            if path == "/api/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.send_cors_headers()
                self.end_headers()
                self.close_connection = True

                q = server_instance.subscribe_events()
                try:
                    init_data = json.dumps({"type": "connected", "data": {"status": "ready"}})
                    self.wfile.write(f"data: {init_data}\n\n".encode("utf-8"))
                    self.wfile.flush()

                    while True:
                        try:
                            evt = q.get(timeout=20.0)
                            try:
                                serialized = json.dumps(evt, default=str)
                            except (TypeError, ValueError):
                                continue
                            line = f"data: {serialized}\n\n".encode("utf-8")
                            self.wfile.write(line)
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": heartbeat\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    server_instance.unsubscribe_events(q)
                return

            # 2. Get App State & Settings
            if path == "/api/state":
                branch = get_git_branch(server_instance.workspace_root)
                safe_config = _sanitize_public_config(server_instance.config)
                has_ws = bool(server_instance.workspace_root and Path(server_instance.workspace_root).is_dir())
                self.send_json({
                    "config": safe_config,
                    "provider": safe_config.get("provider", "gemini_api"),
                    "workspace": server_instance.workspace_root if has_ws else "",
                    "has_workspace": has_ws,
                    "git_branch": branch if has_ws else "no-workspace",
                    "active_session_id": server_instance.session_manager.active_session_id,
                    "is_running": server_instance.agent.is_running,
                    "can_undo": len(getattr(server_instance.agent, "_turn_history", [])) > 0,
                    "undo_count": len(getattr(server_instance.agent, "_turn_history", [])),
                    "router_summary": server_instance.router_provider.get_quick_summary(),
                    "credit_saver": {
                        "mode": getattr(server_instance.agent, "credit_saver_mode", "balanced"),
                        **getattr(server_instance.agent, "credit_saver_totals", {}),
                    },
                    "native_binaries": _get_native_binary_health(),
                    "runtime": {
                        "host": server_instance.host,
                        "port": server_instance.port,
                        "pty_port": getattr(server_instance.pty_server, "port", server_instance.port + 1) if getattr(server_instance, "pty_server", None) else (server_instance.port + 1),
                        "config_file": str(CONFIG_FILE),
                        "ide_token_required": bool(getattr(server_instance, "require_ide_token", False)),
                    }
                })
                return

            # 3. Get Workspace File Tree
            if path == "/api/files":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": True, "tree": {"name": "", "path": "", "type": "directory", "children": []}})
                    return
                tree_res = list_directory(workspace_root=server_instance.workspace_root, max_depth=4)
                self.send_json(tree_res)
                return

            # 4. Read File Content
            if path == "/api/file":
                file_rel = query.get("path", [""])[0]
                if not file_rel:
                    self.send_json({"success": False, "error": "Missing path parameter"}, 400)
                    return
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                try:
                    resolved_file = resolve_path(file_rel, server_instance.workspace_root, allow_absolute=False)
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                    return
                except (OSError, ValueError) as ex:
                    self.send_json({"success": False, "error": str(ex)}, 400)
                    return
                read_res = read_file(str(resolved_file), workspace_root=server_instance.workspace_root)
                self.send_json(read_res, 200 if read_res.get("success") else 404)
                return

            # 4b. Serve Workspace Image Safely (for Image Studio & Image Artifacts)
            if path == "/api/workspace/raw-image":
                img_rel = query.get("path", [""])[0]
                if not img_rel:
                    self.send_json({"success": False, "error": "Missing path parameter"}, 400)
                    return
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No workspace directory active"}, 400)
                    return
                try:
                    target = resolve_path(img_rel, server_instance.workspace_root, allow_absolute=False)
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                    return
                except (OSError, ValueError) as ex:
                    self.send_json({"success": False, "error": str(ex)}, 400)
                    return
                if not target.exists() or not target.is_file():
                    self.send_json({"success": False, "error": "Image not found"}, 404)
                    return
                ext = target.suffix.lower()
                if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                    self.send_json({"success": False, "error": "Unsupported image extension"}, 400)
                    return
                mime_type, _ = mimetypes.guess_type(str(target))
                try:
                    img_bytes = target.read_bytes()
                except OSError as ex:
                    self.send_json({"success": False, "error": f"Failed to read image: {ex}"}, 500)
                    return
                self.send_response(200)
                self.send_header("Content-Type", mime_type or "image/png")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_cors_headers()
                self.send_header("Content-Length", str(len(img_bytes)))
                self.end_headers()
                self.wfile.write(img_bytes)
                return

            # 6. Get Chat Sessions List
            if path == "/api/sessions":
                sess_list = server_instance.session_manager.list_sessions()
                self.send_json({"success": True, "sessions": sess_list, "active_id": server_instance.session_manager.active_session_id})
                return

            # 6b. Full-Text Search Across Workspace & Global Sessions
            if path == "/api/sessions/search":
                q = query.get("q", [""])[0].strip()
                if not q:
                    self.send_json({"success": True, "results": [], "query": ""})
                    return
                hits = server_instance.session_manager.search_sessions(q)
                seen_ids = {str(h.get("id") or "") for h in hits}
                global_dir = get_global_sessions_dir()
                if global_dir.is_dir():
                    for gh in SessionManager.search_sessions_in_dir(global_dir, q):
                        gid = str(gh.get("id") or "")
                        if gid and gid not in seen_ids:
                            seen_ids.add(gid)
                            gh["is_global"] = True
                            hits.append(gh)
                hits.sort(key=lambda s: s.get("updated_at", 0), reverse=True)
                self.send_json({"success": True, "results": hits[:30], "query": q})
                return

            # 6c. Export 9Router Usage Telemetry CSV
            if path == "/api/router/usage/export":
                csv_bytes = server_instance.router_provider.export_usage_csv().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="router_usage.csv"')
                self.send_header("Content-Length", str(len(csv_bytes)))
                self.end_headers()
                self.wfile.write(csv_bytes)
                return

            # 7. Load Specific Chat Session
            if path == "/api/session":
                sess_id = query.get("id", [""])[0]
                if not sess_id:
                    self.send_json({"success": False, "error": "Missing session id"}, 400)
                    return
                if server_instance.agent.is_running or server_instance.repair_runner.is_running or server_instance._exec_active:
                    self.send_json({"success": False, "error": "Cannot switch session while agent is running"}, 409)
                    return
                clean_id = server_instance.session_manager.sanitize_session_id(sess_id)
                if not clean_id:
                    self.send_json({"success": False, "error": "Invalid session id"}, 400)
                    return
                sess_data = server_instance.session_manager.load_session(clean_id)
                if not sess_data:
                    sess_data = _load_global_session(clean_id)
                    if sess_data:
                        server_instance.session_manager.active_session_id = clean_id
                if sess_data:
                    server_instance.agent.memory.import_history(sess_data.get("messages", []))
                    server_instance.agent._turn_history.clear()
                    self.send_json({"success": True, "session": sess_data})
                else:
                    self.send_json({"success": False, "error": "Session not found"}, 404)
                return

            # 7a. Export Chat Session (Markdown / JSON)
            if path == "/api/sessions/export":
                sess_id = query.get("id", [""])[0] or server_instance.session_manager.active_session_id
                fmt = query.get("format", ["markdown"])[0].lower()
                if not sess_id:
                    self.send_json({"success": False, "error": "Missing session id"}, 400)
                    return
                clean_id = server_instance.session_manager.sanitize_session_id(sess_id)
                sess = server_instance.session_manager.load_session(clean_id) if clean_id else None
                if not sess and clean_id:
                    sess = _load_global_session(clean_id)
                if not sess:
                    self.send_json({"success": False, "error": "Session not found"}, 404)
                    return
                safe_disp_id = clean_id or "export"
                if fmt == "json":
                    raw_b = json.dumps(sess, indent=2).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="session_{safe_disp_id}.json"')
                    self.send_header("Content-Length", str(len(raw_b)))
                    self.end_headers()
                    self.wfile.write(raw_b)
                    return
                else:
                    lines = [f"# {sess.get('title', 'Chat Session')}\n"]
                    lines.append(f"> Date: {time.ctime(sess.get('created_at', time.time()))} | Session ID: `{safe_disp_id}`\n\n---\n")
                    for msg in sess.get("messages", []):
                        role = msg.get("role", "user")
                        parts = msg.get("parts", [])
                        role_name = "User" if role == "user" else ("Agent" if role in ["model", "assistant"] else "System/Tool")
                        lines.append(f"\n### {role_name}\n")
                        for p in parts:
                            if isinstance(p, dict):
                                if "thought" in p:
                                    lines.append(f"<details><summary>Reasoning Trace</summary>\n\n```\n{p['thought']}\n```\n</details>\n")
                                if "text" in p:
                                    lines.append(f"\n{p['text']}\n")
                                if "functionCall" in p:
                                    fc = p["functionCall"]
                                    lines.append(f"\n*Tool Call:* `{fc.get('name')}`\n```json\n{json.dumps(fc.get('args', {}), indent=2)}\n```\n")
                        if msg.get("content"):
                            lines.append(f"\n{msg['content']}\n")
                    md_bytes = "\n".join(lines).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/markdown; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="chat_{safe_disp_id}.md"')
                    self.send_header("Content-Length", str(len(md_bytes)))
                    self.end_headers()
                    self.wfile.write(md_bytes)
                    return

            # 7b. Time Machine Agent Checkpoints List
            if path in ["/api/agent/checkpoints", "/api/checkpoints"]:
                if hasattr(server_instance.agent, "checkpoint_manager"):
                    ckpts = server_instance.agent.checkpoint_manager.list_checkpoints()
                else:
                    ckpts = [{
                        "id": c["id"],
                        "timestamp": c["timestamp"],
                        "prompt": c.get("prompt", ""),
                        "file_count": len(c["files"]),
                        "files": list(c["files"].keys())
                    } for c in server_instance.agent.checkpoints]
                self.send_json({"success": True, "checkpoints": ckpts})
                return

            # 7c. Local Ollama Models Discovery
            if path == "/api/ollama/models":
                endpoint = query.get("endpoint", ["http://127.0.0.1:11434"])[0].rstrip("/")
                # Security: Enforce strict loopback containment against SSRF
                parsed_ep = urllib.parse.urlparse(endpoint)
                if parsed_ep.scheme not in ["http", "https"] or parsed_ep.hostname not in ["127.0.0.1", "localhost", "::1"]:
                    self.send_json({"success": False, "models": [], "available": False, "error": "Security Error: Ollama endpoint must resolve to localhost (127.0.0.1)"}, 403)
                    return
                try:
                    req = urllib.request.Request(f"{endpoint}/api/tags", headers={"User-Agent": "GemCode/2.0"})
                    with urllib.request.urlopen(req, timeout=2.0) as resp:
                        tags_data = json.loads(resp.read().decode("utf-8"))
                        model_names = [m.get("name") for m in tags_data.get("models", []) if m.get("name")]
                        self.send_json({"success": True, "models": model_names, "available": True})
                        return
                except Exception as e:
                    self.send_json({"success": False, "models": [], "available": False, "error": str(e)})
                    return

            # 8. Check Model & Quota Status
            if path == "/api/quota":
                active_prov_type = _as_str(server_instance.config.get("provider", "gemini_api"), "gemini_api")
                gem_prov = server_instance._gemini_provider
                current_k = (
                    gem_prov.get_current_api_key()
                    if hasattr(gem_prov, "get_current_api_key")
                    else getattr(gem_prov, "api_key", "")
                )
                if not current_k and hasattr(server_instance.provider, "get_current_api_key"):
                    current_k = server_instance.provider.get_current_api_key()
                base_u = getattr(gem_prov, "base_url", None) or server_instance.config.get("gemini_base_url")
                quota_results = check_all_model_quotas(current_k, base_url=base_u) if current_k else []
                has_online = any(m.get("status") == "online" for m in quota_results)
                online_models = [m for m in quota_results if m.get("status") == "online"]
                best_online_model = online_models[0]["id"] if online_models else None
                masked_key = ""
                if current_k:
                    masked_key = (current_k[:10] + "..." + current_k[-6:]) if len(current_k) > 16 else "***"
                key_count = len(gem_prov.api_keys) if hasattr(gem_prov, "api_keys") and gem_prov.api_keys else (1 if current_k else 0)
                pool_stats = (
                    gem_prov.get_key_pool_stats()
                    if hasattr(gem_prov, "get_key_pool_stats")
                    else {"total_keys": key_count, "healthy_keys": key_count, "cooldown_keys": 0}
                )
                self.send_json({
                    "success": True,
                    "provider": active_prov_type,
                    "models": quota_results,
                    "active_model": getattr(server_instance.provider, "model_name", "gemini-flash-lite-latest"),
                    "has_online": has_online,
                    "best_online_model": best_online_model,
                    "masked_key": masked_key,
                    "key_count": key_count,
                    "healthy_keys": pool_stats.get("healthy_keys", key_count),
                    "cooldown_keys": pool_stats.get("cooldown_keys", 0),
                    "key_pool": pool_stats.get("per_key", []),
                    "auto_bypass": server_instance.config.get("auto_bypass_429", True),
                    "timestamp": time.strftime("%H:%M:%S")
                })
                return

            # 8b. Multi-Sector Skill Ecosystem
            if path == "/api/skills":
                sector_filter = query.get("sector", [""])[0]
                q_filter = query.get("q", [""])[0]
                skills_list = server_instance.skill_manager.search_skills(query=q_filter, sector=sector_filter, limit=400)
                sectors = server_instance.skill_manager.get_sectors()
                self.send_json({
                    "success": True,
                    "total": len(skills_list),
                    "sectors": sectors,
                    "skills": skills_list
                })
                return

            if path == "/api/skills/sectors":
                sectors = server_instance.skill_manager.get_sectors()
                self.send_json({"success": True, "sectors": sectors})
                return

            # 8c. 9Router Gateway State
            if path == "/api/router/state":
                self.send_json({"success": True, **server_instance.router_provider.get_public_state()})
                return

            # OpenAI Compatible: List Models
            if path in ["/v1/models", "/models"]:
                auth_hdr = self.headers.get("Authorization") or self.headers.get("x-api-key") or ""
                ok, _ = server_instance.router_provider.validate_gateway_key(auth_hdr)
                if not ok:
                    self.send_json({"error": {"message": "Invalid 9Router Gateway API Key", "type": "authentication_error"}}, 401)
                    return
                if isinstance(server_instance.provider, SmartRouterProvider):
                    self.send_json({
                        "object": "list",
                        "data": server_instance.provider.list_gateway_models(),
                    })
                else:
                    base_models = [m["id"] for m in FREE_TIER_MODELS]
                    self.send_json({
                        "object": "list",
                        "data": [{"id": m, "object": "model", "owned_by": "google"} for m in base_models]
                    })
                return

            # 9. Get Recent Workspaces
            if path == "/api/workspace/recents":
                cfg = load_config()
                recents = _get_clean_recent_workspaces(cfg)
                if recents != cfg.get("recent_workspaces", []):
                    save_config({"recent_workspaces": recents})
                self.send_json({
                    "success": True,
                    "current": server_instance.workspace_root,
                    "name": Path(server_instance.workspace_root).name if server_instance.workspace_root else "",
                    "recents": recents
                })
                return

            # 9c. Get All Projects & Their Sessions (Projects Hub)
            if path == "/api/projects":
                cfg = load_config()
                recents = _get_clean_recent_workspaces(cfg)
                if recents != cfg.get("recent_workspaces", []):
                    save_config({"recent_workspaces": recents})
                hidden_keys = {_norm_path_key(h) for h in cfg.get("hidden_projects", []) if h}
                
                # Sibling projects only when an active workspace or existing recent project exists
                all_paths = []
                seen_keys = set()
                for r in recents:
                    rk = _norm_path_key(r)
                    if rk not in seen_keys and rk not in hidden_keys:
                        seen_keys.add(rk)
                        all_paths.append(r)
                
                try:
                    ref_p = None
                    if server_instance.workspace_root and Path(server_instance.workspace_root).is_dir():
                        ref_p = Path(server_instance.workspace_root)
                    elif recents:
                        ref_p = Path(recents[0])
                    if ref_p is not None:
                        parent_p = ref_p.resolve().parent
                        if parent_p.exists():
                            for sibling in parent_p.iterdir():
                                if sibling.is_dir() and not sibling.name.startswith("."):
                                    sp_str = str(sibling.resolve())
                                    sp_key = _norm_path_key(sp_str)
                                    if sp_key not in seen_keys and sp_key not in hidden_keys:
                                        seen_keys.add(sp_key)
                                        all_paths.append(sp_str)
                except Exception:
                    pass

                projects_data = []
                for p_str in all_paths:
                    p = Path(p_str)
                    if not p.exists() or not p.is_dir():
                        continue
                    
                    # Scan sessions for this project
                    proj_sessions = []
                    s_dirs = [p / "sessions", p / ".gemini" / "sessions"]
                    for s_dir in s_dirs:
                        if s_dir.is_dir():
                            for sf in s_dir.glob("*.json"):
                                try:
                                    s_json = json.loads(sf.read_text(encoding="utf-8"))
                                    if s_json.get("title"):
                                        proj_sessions.append({
                                            "id": s_json.get("id", sf.stem),
                                            "title": s_json.get("title", "Chat"),
                                            "updated_at": s_json.get("updated_at", sf.stat().st_mtime),
                                            "message_count": len(s_json.get("messages", []))
                                        })
                                except Exception:
                                    pass

                    proj_sessions.sort(key=lambda s: s.get("updated_at", 0), reverse=True)
                    
                    is_active = False
                    if server_instance.workspace_root:
                        try:
                            is_active = (str(p.resolve()).lower() == str(Path(server_instance.workspace_root).resolve()).lower())
                        except Exception:
                            pass
                    
                    projects_data.append({
                        "name": p.name,
                        "path": str(p.resolve()),
                        "is_active": is_active,
                        "is_global": False,
                        "sessions": proj_sessions,
                        "session_count": len(proj_sessions)
                    })

                # Include Global Chats (~/.gemcode/sessions) if any exist
                global_s_dir = get_global_sessions_dir()
                if global_s_dir.is_dir():
                    global_sessions = []
                    for sf in global_s_dir.glob("*.json"):
                        try:
                            s_json = json.loads(sf.read_text(encoding="utf-8"))
                            if s_json.get("title"):
                                global_sessions.append({
                                    "id": s_json.get("id", sf.stem),
                                    "title": s_json.get("title", "Chat"),
                                    "updated_at": s_json.get("updated_at", sf.stat().st_mtime),
                                    "message_count": len(s_json.get("messages", []))
                                })
                        except Exception:
                            pass
                    if global_sessions:
                        global_sessions.sort(key=lambda s: s.get("updated_at", 0), reverse=True)
                        projects_data.insert(0, {
                            "name": "Global Chats (No Workspace)",
                            "path": str(global_s_dir.parent.resolve()),
                            "is_active": not bool(server_instance.workspace_root),
                            "is_global": True,
                            "sessions": global_sessions,
                            "session_count": len(global_sessions)
                        })

                self.send_json({
                    "success": True,
                    "active_workspace": server_instance.workspace_root if server_instance.workspace_root else None,
                    "active_session_id": server_instance.session_manager.active_session_id if hasattr(server_instance, "session_manager") else None,
                    "projects": projects_data
                })
                return

            # 10. Get Git Repository Status (Branch, staged/unstaged files, ahead/behind)
            if path == "/api/git/status":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({
                        "success": True,
                        "is_git": False,
                        "branch": "no-workspace",
                        "files": [],
                        "staged": [],
                        "unstaged": [],
                        "ahead": 0,
                        "behind": 0,
                        "count": 0
                    })
                    return
                try:
                    res = subprocess.run(
                        ["git", "-c", "core.quotepath=false", "status", "--porcelain=v1", "-z"],
                        cwd=ws,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        timeout=3
                    )
                    if res.returncode == 0:
                        branch = get_git_branch(ws)
                        files = []
                        staged = []
                        unstaged = []
                        raw_entries = res.stdout.decode("utf-8", errors="replace").split("\x00")
                        idx_e = 0
                        while idx_e < len(raw_entries):
                            entry = raw_entries[idx_e]
                            idx_e += 1
                            if len(entry) < 4 or entry[2] != " ":
                                continue
                            x = entry[0]
                            y = entry[1]
                            st = entry[:2].strip()
                            fpath = entry[3:]
                            # Renames/Copies emit a second NUL-delimited source path
                            if x in ("R", "C") and idx_e < len(raw_entries):
                                idx_e += 1
                            files.append({"status": st, "path": fpath})
                            if x not in (" ", "?"):
                                staged.append({"status": x, "path": fpath})
                            if y != " ":
                                unstaged.append({"status": ("?" if (x == "?" and y == "?") else y), "path": fpath})
                        ahead = 0
                        behind = 0
                        try:
                            ab = subprocess.run(
                                ["git", "rev-list", "--left-right", "--count", "@{u}...HEAD"],
                                cwd=ws,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE,
                                text=True,
                                timeout=2,
                            )
                            if ab.returncode == 0 and ab.stdout.strip():
                                parts = ab.stdout.strip().split()
                                if len(parts) == 2:
                                    behind = int(parts[0])
                                    ahead = int(parts[1])
                        except Exception:
                            pass
                        self.send_json({
                            "success": True,
                            "is_git": True,
                            "branch": branch,
                            "files": files,
                            "staged": staged,
                            "unstaged": unstaged,
                            "ahead": ahead,
                            "behind": behind,
                            "count": len(files)
                        })
                    else:
                        self.send_json({
                            "success": True,
                            "is_git": False,
                            "branch": "no-git",
                            "files": [],
                            "staged": [],
                            "unstaged": [],
                            "ahead": 0,
                            "behind": 0,
                            "count": 0
                        })
                except Exception as ex:
                    self.send_json({
                        "success": True,
                        "is_git": False,
                        "branch": "no-git",
                        "files": [],
                        "staged": [],
                        "unstaged": [],
                        "ahead": 0,
                        "behind": 0,
                        "error": str(ex)
                    })
                return

            # 11. Get Workspace Rules (.gemini/rules.md)
            if path == "/api/rules":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({
                        "success": True,
                        "rules": "",
                        "exists": False,
                        "path": ".gemini/rules.md"
                    })
                    return
                ws = Path(server_instance.workspace_root)
                rf = ws / ".gemini" / "rules.md"
                alt_rf = ws / ".agents" / "rules.md"
                target_rf = rf if rf.exists() else (alt_rf if alt_rf.exists() else rf)
                content = ""
                if target_rf.exists():
                    try:
                        content = target_rf.read_text(encoding="utf-8", errors="replace")
                    except Exception:
                        pass
                self.send_json({
                    "success": True,
                    "rules": content,
                    "content": content,
                    "exists": target_rf.exists(),
                    "path": str(target_rf.relative_to(ws)) if target_rf.exists() else ".gemini/rules.md"
                })
                return

            # 11b. Get Project Learned Memory (.gemini/project_memory.md)
            if path == "/api/memory":
                ws = server_instance.workspace_root
                mem_text = load_project_memory(ws, max_chars=8000) if (ws and Path(ws).is_dir()) else ""
                self.send_json({
                    "success": True,
                    "memory": mem_text,
                    "exists": bool(mem_text),
                    "path": ".gemini/project_memory.md",
                })
                return

            # 12. Get Background Tasks & Processes
            if path == "/api/tasks":
                tasks = server_instance.list_tasks()
                if server_instance.agent.is_running and not any(t["id"] == "agent_turn" and t["status"] == "running" for t in tasks):
                    tasks.insert(0, {
                        "id": "agent_turn",
                        "name": "Gemini Agent Turn",
                        "type": "agent",
                        "status": "running",
                        "started_at": time.time(),
                        "elapsed_s": 1,
                        "details": {"model": getattr(server_instance.provider, "model_name", "gemini")}
                    })
                if server_instance.repair_runner.is_running and not any(t["id"] == "repair_loop" and t["status"] == "running" for t in tasks):
                    tasks.insert(0, {
                        "id": "repair_loop",
                        "name": "Autonomous Test & Repair",
                        "type": "repair",
                        "status": "running",
                        "started_at": time.time(),
                        "elapsed_s": 1,
                        "details": {}
                    })
                self.send_json({
                    "success": True,
                    "tasks": tasks,
                    "active_count": sum(1 for t in tasks if t["status"] == "running")
                })
                return

            # 12b. AST Workspace Repo Map
            if path == "/api/repomap":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                rm = generate_repo_map(ws)
                self.send_json(rm)
                return

            # 12c. Spec-Driven Development (.specs/)
            if path == "/api/specs":
                self.send_json({
                    "success": True,
                    "specs": server_instance.spec_manager.list_specs()
                })
                return

            if path == "/api/specs/detail":
                slug = query.get("slug", [""])[0]
                if not slug:
                    self.send_json({"success": False, "error": "Missing slug parameter"}, 400)
                    return
                self.send_json(server_instance.spec_manager.get_spec(slug))
                return

            # 12d. Event-Driven Agent Hooks (.gemini/hooks.json)
            if path == "/api/hooks":
                self.send_json({
                    "success": True,
                    "hooks": server_instance.hook_manager.load_hooks()
                })
                return

            # 12e. Model Context Protocol (MCP) Client Status (.gemini/mcp_config.json)
            if path == "/api/mcp":
                self.send_json({
                    "success": True,
                    **server_instance.mcp_manager.get_status()
                })
                return

            # 12f. Git Branches List
            if path == "/api/git/branches":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": True, "is_git": False, "current": "no-workspace", "branches": []})
                    return
                try:
                    cur = get_git_branch(ws)
                    res = subprocess.run(
                        ["git", "branch", "--format=%(refname:short)"],
                        cwd=ws,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        timeout=3
                    )
                    if res.returncode != 0:
                        self.send_json({"success": True, "is_git": False, "current": "no-git", "branches": []})
                        return
                    branches = [b.strip() for b in res.stdout.splitlines() if b.strip()]
                    self.send_json({"success": True, "is_git": True, "current": cur, "branches": branches})
                except Exception as ex:
                    self.send_json({"success": False, "is_git": False, "current": "no-git", "branches": [], "error": str(ex)})
                return

            # 12g. Persistent User Prompt Snippets
            if path == "/api/prompts/snippets":
                snippets_file = CONFIG_FILE.parent / "prompt_snippets.json"
                items = []
                if snippets_file.is_file():
                    try:
                        raw = json.loads(snippets_file.read_text(encoding="utf-8"))
                        if isinstance(raw, list):
                            items = raw
                    except Exception:
                        items = []
                self.send_json({"success": True, "snippets": items})
                return

            # 12h. Real Live Context Inspector
            if path == "/api/context/inspect":
                ws = server_instance.workspace_root
                has_ws = bool(ws and Path(ws).is_dir())
                sys_full = server_instance.agent.get_effective_system_instruction()
                msgs = server_instance.agent.memory.messages
                history_chars = sum(len(json.dumps(m)) for m in msgs)
                rules_chars = 0
                if has_ws:
                    for rf in (Path(ws) / ".gemini" / "rules.md", Path(ws) / ".agents" / "rules.md"):
                        if rf.is_file():
                            try:
                                rules_chars = len(rf.read_text(encoding="utf-8", errors="replace"))
                                break
                            except Exception:
                                pass
                self.send_json({
                    "success": True,
                    "active_model": getattr(server_instance.provider, "model_name", ""),
                    "workspace": ws if has_ws else "",
                    "system_instruction_chars": len(sys_full),
                    "rules_chars": rules_chars,
                    "history_messages": len(msgs),
                    "history_chars": history_chars,
                    "total_payload_chars": len(sys_full) + history_chars,
                    "undo_turns": len(getattr(server_instance.agent, "_turn_history", [])),
                    "session_id": server_instance.session_manager.active_session_id,
                })
                return

            # 13. Serve Workspace Files for Live Browser Preview
            if path == "/preview" or path.startswith("/preview/"):
                self.serve_workspace_preview(path)
                return

            if path.startswith("/api/"):
                self.send_json({"success": False, "error": f"Endpoint not found: {path}"}, 404)
                return

            # 14. Serve Static UI files
            self.serve_static(path)

        def do_POST(self):
            if not self.is_origin_allowed():
                self.send_json({"error": "Forbidden cross-origin access"}, 403)
                return

            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            gateway_paths = {"/v1/chat/completions", "/chat/completions", "/v1/messages", "/messages"}
            if path not in gateway_paths and not self.is_ide_authorized():
                self.send_json({"error": "Unauthorized: missing or invalid X-Ide-Token"}, 401)
                return

            try:
                content_length = int(self.headers.get("Content-Length", 0) or 0)
            except ValueError:
                self.send_json({"success": False, "error": "Invalid Content-Length header"}, 400)
                return
            large_payload_paths = gateway_paths | {
                "/api/chat",
                "/api/chat/steer",
                "/api/gemini/generate-image",
                "/api/save-file",
            }
            max_body_bytes = (25 * 1024 * 1024) if path in large_payload_paths else (4 * 1024 * 1024)
            if content_length < 0 or content_length > max_body_bytes:
                limit_mb = max_body_bytes // (1024 * 1024)
                self.send_json({"success": False, "error": f"Request payload too large (max {limit_mb} MB)"}, 413)
                return
            post_body = self.rfile.read(content_length).decode("utf-8", errors="replace") if content_length > 0 else "{}"
            try:
                body_json = json.loads(post_body)
            except json.JSONDecodeError as je:
                self.send_json({"success": False, "error": f"Invalid JSON request body: {je.msg}"}, 400)
                return
            if not isinstance(body_json, dict):
                self.send_json({"success": False, "error": "Request body must be a JSON object"}, 400)
                return

            try:
                self._dispatch_post(path, body_json)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:
                try:
                    self.send_json({"success": False, "error": str(exc)}, 500)
                except Exception:
                    pass

        def _dispatch_post(self, path: str, body_json: Dict[str, Any]):
            # 0. Graceful Authenticated Shutdown Endpoint (for Electron / Desktop wrappers)
            if path == "/api/shutdown":
                self.send_json({"success": True, "message": "Shutting down GemCode server"})
                threading.Thread(target=server_instance.shutdown, daemon=True).start()
                return

            # 1. Send Prompt to Agent (with @mention file context extraction & Multimodal Images)
            if path == "/api/chat":
                prompt = _as_str(body_json.get("prompt", ""))
                raw_images = body_json.get("images", [])
                images = raw_images if isinstance(raw_images, list) else []
                if not prompt and not images:
                    self.send_json({"success": False, "error": "Prompt or image cannot be empty"}, 400)
                    return
                if not prompt and images:
                    prompt = "Tolong analisis gambar/screenshot terlampir dan implementasikan solusi atau perbaikan kode yang sesuai."

                # Check if prompt triggers Autonomous Repair Loop (leading slash command only)
                lstrip_prompt = prompt.lstrip()
                repair_match = re.match(r"^/(?:repair|test-fix)(?:\s+(.*))?$", lstrip_prompt, re.IGNORECASE | re.DOTALL)
                if repair_match:
                    target_cmd = (repair_match.group(1) or "").strip() or None
                    with server_instance._exec_lock:
                        if server_instance._exec_active or server_instance.repair_runner.is_running or server_instance.agent.is_running:
                            self.send_json({"success": False, "error": "Agent or repair loop is already active"}, 409)
                            return
                        server_instance._exec_active = True

                        def run_repair_bg():
                            try:
                                server_instance.repair_runner.run_repair_loop(test_command=target_cmd)
                            finally:
                                with server_instance._exec_lock:
                                    server_instance._exec_active = False

                        threading.Thread(target=run_repair_bg, daemon=True).start()
                    self.send_json({"success": True, "message": "Autonomous repair loop started", "mode": "repair"})
                    return

                with server_instance._exec_lock:
                    if server_instance._exec_active or server_instance.agent.is_running or server_instance.repair_runner.is_running:
                        self.send_json({"success": False, "error": "Agent is already running an operation"}, 409)
                        return
                    server_instance._exec_active = True

                    # Synchronize selected model and language from client
                    client_model = _as_str(body_json.get("model"))
                    if client_model:
                        server_instance.provider.set_model(client_model)
                    client_lang = _as_str(body_json.get("language"))
                    if client_lang:
                        server_instance.agent.language = client_lang

                    # Check for active session, create if needed
                    if not server_instance.session_manager.active_session_id:
                        server_instance.session_manager.create_session("New Chat")

                    # Extract @file mentions and attach content automatically with strict path traversal containment
                    mentions = re.findall(r"@([a-zA-Z0-9_\-\./\\]+\.[a-zA-Z0-9]+)", prompt)
                    attachments = []
                    for m in mentions:
                        try:
                            m_path = resolve_path(m, server_instance.workspace_root, allow_absolute=False)
                            if m_path.exists() and m_path.is_file():
                                with open(m_path, "r", encoding="utf-8", errors="replace") as mf:
                                    ext = m_path.suffix.lstrip(".") or "txt"
                                    attachments.append(f"\n[Attached file: @{m}]\n```{ext}\n{mf.read()}\n```")
                        except (PermissionError, Exception):
                            pass

                    full_prompt = prompt
                    if attachments:
                        full_prompt = prompt + "\n" + "\n".join(attachments)

                    def run_worker():
                        try:
                            server_instance.agent.run(full_prompt, images=images)
                        finally:
                            with server_instance._exec_lock:
                                server_instance._exec_active = False

                    threading.Thread(target=run_worker, daemon=True).start()
                self.send_json({
                    "success": True,
                    "message": "Agent started",
                    "session_id": server_instance.session_manager.active_session_id,
                    "attachments_count": len(attachments),
                    "images_count": len(images),
                })
                return

            # 1b. Queue Mid-Run Steering Prompt while Agent is Running
            if path == "/api/chat/steer":
                prompt = _as_str(body_json.get("prompt", ""))
                raw_images = body_json.get("images", [])
                images = raw_images if isinstance(raw_images, list) else []
                if not prompt and not images:
                    self.send_json({"success": False, "error": "Steering prompt cannot be empty"}, 400)
                    return
                if not server_instance.agent.is_running:
                    self.send_json({"success": False, "error": "Agent is not currently running"}, 409)
                    return
                qlen = server_instance.agent.queue_steering_prompt(prompt, images=images)
                self.send_json({"success": True, "queued": True, "queue_length": qlen})
                return

            # 2. Create New Session
            if path == "/api/sessions/new":
                if server_instance.agent.is_running or server_instance.repair_runner.is_running or server_instance._exec_active:
                    self.send_json({"success": False, "error": "Cannot create or reset active session while agent is running"}, 409)
                    return
                new_title = _as_str(body_json.get("title"), "New Chat") or "New Chat"
                sess = server_instance.session_manager.create_session(new_title)
                server_instance.agent.memory.clear()
                server_instance.agent._turn_history.clear()
                self.send_json({"success": True, "session": sess})
                return

            # 3. Delete Session
            if path == "/api/sessions/delete":
                sess_id = body_json.get("id") or body_json.get("session_id")
                has_proj_key = "project_path" in body_json
                project_path = _as_str(body_json.get("project_path", ""))
                if not sess_id:
                    self.send_json({"success": False, "error": "Missing session id"}, 400)
                    return
                clean_id = re.sub(r"[^a-zA-Z0-9_\-]", "", str(sess_id))[:64]
                if not clean_id:
                    self.send_json({"success": False, "error": "Invalid session id"}, 400)
                    return
                if has_proj_key:
                    if project_path:
                        if not Path(project_path).is_dir() or _norm_path_key(project_path) not in _collect_known_project_keys(server_instance, load_config()):
                            self.send_json({"success": False, "error": "Forbidden or unknown project path"}, 403)
                            return
                        sfile = _find_session_file_in_project(project_path, clean_id)
                    else:
                        global_base = get_global_sessions_dir().resolve()
                        cand = (global_base / f"{clean_id}.json").resolve()
                        sfile = cand if (cand.is_relative_to(global_base) and cand.is_file()) else None
                    if sfile is not None and sfile.exists():
                        try:
                            sfile.unlink()
                            if server_instance.session_manager.active_session_id == clean_id:
                                server_instance.session_manager.active_session_id = None
                            self.send_json({"success": True})
                            return
                        except Exception as e:
                            self.send_json({"success": False, "error": str(e)}, 500)
                            return
                ok = server_instance.session_manager.delete_session(sess_id)
                if not ok:
                    global_base = get_global_sessions_dir().resolve()
                    gfile = (global_base / f"{clean_id}.json").resolve()
                    if gfile.is_relative_to(global_base) and gfile.is_file():
                        gfile.unlink()
                        if server_instance.session_manager.active_session_id == clean_id:
                            server_instance.session_manager.active_session_id = None
                        ok = True
                self.send_json({"success": ok})
                return

            # 3b. Rename Session
            if path == "/api/sessions/rename":
                sess_id = body_json.get("id") or body_json.get("session_id")
                new_title = _as_str(body_json.get("title", ""))
                has_proj_key = "project_path" in body_json
                project_path = _as_str(body_json.get("project_path", ""))
                if not sess_id or not new_title:
                    self.send_json({"success": False, "error": "Missing session id or title"}, 400)
                    return
                clean_id = re.sub(r"[^a-zA-Z0-9_\-]", "", str(sess_id))[:64]
                if not clean_id:
                    self.send_json({"success": False, "error": "Invalid session id"}, 400)
                    return
                if has_proj_key:
                    if project_path:
                        if not Path(project_path).is_dir() or _norm_path_key(project_path) not in _collect_known_project_keys(server_instance, load_config()):
                            self.send_json({"success": False, "error": "Forbidden or unknown project path"}, 403)
                            return
                        sfile = _find_session_file_in_project(project_path, clean_id)
                    else:
                        global_base = get_global_sessions_dir().resolve()
                        cand = (global_base / f"{clean_id}.json").resolve()
                        sfile = cand if (cand.is_relative_to(global_base) and cand.is_file()) else None
                    if sfile is not None and sfile.exists():
                        try:
                            s_data = json.loads(sfile.read_text(encoding="utf-8"))
                            s_data["title"] = new_title[:64]
                            sfile.write_text(json.dumps(s_data, indent=2), encoding="utf-8")
                            self.send_json({"success": True})
                            return
                        except Exception as e:
                            self.send_json({"success": False, "error": str(e)}, 500)
                            return
                ok = server_instance.session_manager.rename_session(sess_id, new_title)
                if not ok:
                    global_base = get_global_sessions_dir().resolve()
                    gfile = (global_base / f"{clean_id}.json").resolve()
                    if gfile.is_relative_to(global_base) and gfile.is_file():
                        s_data = json.loads(gfile.read_text(encoding="utf-8"))
                        s_data["title"] = new_title[:64]
                        gfile.write_text(json.dumps(s_data, indent=2), encoding="utf-8")
                        ok = True
                self.send_json({"success": ok})
                return

            # 4. Resolve Approval (Human-in-the-Loop)
            if path == "/api/approve":
                req_id = body_json.get("request_id")
                approved = bool(body_json.get("approved", False))
                allow_all_turn = bool(body_json.get("allow_all_turn", False))
                success = server_instance.agent.resolve_approval(req_id, approved, allow_all_turn=allow_all_turn)
                self.send_json({"success": success, "allow_all_turn": allow_all_turn})
                return

            # 5. Stop Agent & Autonomous Repair
            if path == "/api/stop":
                server_instance.repair_runner.cancel()
                server_instance.agent.stop()
                self.send_json({"success": True, "message": "Stop requested"})
                return

            # 6b. Quota 429 Failover / Model Switch
            if path == "/api/quota/failover":
                target_model = body_json.get("model")
                current_k = server_instance.provider.get_current_api_key() if hasattr(server_instance.provider, "get_current_api_key") else getattr(server_instance.provider, "api_key", "")
                if not target_model:
                    quota_results = check_all_model_quotas(current_k)
                    online = [m for m in quota_results if m.get("status") == "online"]
                    target_model = online[0]["id"] if online else "gemini-3.1-flash-lite"

                server_instance.provider.set_model(target_model)
                save_config({"model": target_model})
                server_instance.reload_config()
                server_instance.broadcast_event({
                    "type": "model_bypassed",
                    "data": {"model": target_model, "message": f"Failover 429 aktif: model dialihkan ke {target_model}"}
                })
                self.send_json({
                    "success": True,
                    "active_model": target_model,
                    "message": f"Model aktif dialihkan ke {target_model}."
                })
                return

            # 6c. Intelligent Context Compaction (/api/sessions/compact)
            if path == "/api/sessions/compact":
                current_msgs = server_instance.agent.memory.messages
                if len(current_msgs) < 2:
                    self.send_json({
                        "success": True,
                        "summary": "Session context is already minimal (less than 2 turns). No compaction required.",
                        "saved_turns": 0
                    })
                    return

                compaction_prompt = (
                    "You are the GemCode Context Compaction Engine. "
                    "Analyze our entire conversation history above and formulate an engineering milestone briefing:\n"
                    "1. **Primary Goal & Active Context**\n"
                    "2. **Key Files Created / Modified**\n"
                    "3. **Architectural Decisions & Technical Rules**\n"
                    "4. **Current Status & Pending Tasks**\n\n"
                    "Keep it concise and actionable so all subsequent turns retain full project context."
                )

                gemini_contents = server_instance.agent.memory.get_gemini_contents()
                gemini_contents.append({
                    "role": "user",
                    "parts": [{"text": compaction_prompt}]
                })

                original_count = len(current_msgs)
                try:
                    turn_res = server_instance.provider.generate_turn(
                        contents=gemini_contents,
                        tools=[],
                        system_instruction="You are an expert software architect synthesizing a project milestone briefing."
                    )
                    if turn_res.get("error"):
                        err_code = _safe_int(turn_res.get("error_code"), 502)
                        status_out = err_code if 400 <= err_code < 600 else 502
                        self.send_json({"success": False, "error": turn_res.get("text") or "Compaction provider error"}, status_out)
                        return
                    summary_text = (turn_res.get("text") or "").strip()
                    if not summary_text:
                        self.send_json({"success": False, "error": "Compaction returned an empty summary"}, 502)
                        return

                    server_instance.agent.memory.compact(summary_text)

                    if server_instance.session_manager.active_session_id:
                        sess = server_instance.session_manager.load_session(server_instance.session_manager.active_session_id)
                        if sess:
                            sess["messages"] = server_instance.agent.memory.export_history()
                            server_instance.session_manager.save_session(sess)

                    saved_turns = max(1, original_count - len(server_instance.agent.memory.messages))
                    server_instance.broadcast_event({
                        "type": "context_compacted",
                        "data": {
                            "summary": summary_text,
                            "saved_turns": saved_turns,
                            "message": f"Context window successfully compacted! ({saved_turns} turns saved)"
                        }
                    })

                    self.send_json({
                        "success": True,
                        "summary": summary_text,
                        "saved_turns": saved_turns,
                        "message": "Context window successfully compacted."
                    })
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 6d. Kill Background Task
            if path == "/api/tasks/kill":
                task_id = body_json.get("task_id")
                if not task_id:
                    self.send_json({"success": False, "error": "Missing task_id"}, 400)
                    return
                if task_id == "agent_turn":
                    server_instance.agent.stop()
                    self.send_json({"success": True, "message": "Agent execution stopped."})
                    return
                if task_id == "repair_loop":
                    server_instance.repair_runner.cancel()
                    self.send_json({"success": True, "message": "Repair loop stopped."})
                    return
                ok = server_instance.kill_task(task_id)
                self.send_json({"success": ok})
                return

            # 7. Save Settings
            if path == "/api/settings":
                updates = dict(body_json.get("settings", {}) or {})
                # If incoming key is masked or empty, preserve existing key
                if "gemini_api_key" in updates:
                    val = str(updates["gemini_api_key"]).strip()
                    if "..." in val or "***" in val or not val:
                        updates.pop("gemini_api_key", None)
                if "language" in updates:
                    lang_raw = str(updates["language"]).strip().lower()
                    lang_alias = {
                        "indonesia": "id",
                        "bahasa": "id",
                        "english": "en",
                        "chinese": "zh",
                        "mandarin": "zh",
                        "japanese": "ja"
                    }
                    lang_code = lang_alias.get(lang_raw, lang_raw)
                    if lang_code in ["id", "en", "zh", "ja"]:
                        updates["language"] = lang_code
                    else:
                        updates.pop("language", None)
                int_bounds = {
                    "max_steps": (5, 50),
                    "command_timeout_seconds": (10, 300),
                    "api_timeout_seconds": (15, 300),
                    "max_output_tokens": (0, 65536),
                    "thinking_budget": (0, 32768),
                    "editor_fontsize": (10, 24),
                    "ui_font_size": (12, 16),
                    "rtk_max_tool_chars": (800, 32000),
                }
                for key_name, (lo, hi) in int_bounds.items():
                    if key_name in updates:
                        try:
                            updates[key_name] = max(lo, min(hi, int(updates[key_name])))
                        except Exception:
                            updates.pop(key_name, None)
                if "provider" in updates and str(updates["provider"]) not in ("gemini_api", "ollama", "router"):
                    updates.pop("provider", None)
                if "theme" in updates and str(updates["theme"]) not in ("system", "light", "dark"):
                    updates.pop("theme", None)
                if "matte_accent" in updates and str(updates["matte_accent"]) not in ("slate", "sage", "indigo", "terracotta", "ocean"):
                    updates.pop("matte_accent", None)
                if "contrast" in updates and str(updates["contrast"]) not in ("default", "strong"):
                    updates.pop("contrast", None)
                if "ui_font" in updates and str(updates["ui_font"]) not in ("system", "inter", "jetbrains", "cascadia"):
                    updates.pop("ui_font", None)
                if "conversation_steps" in updates and str(updates["conversation_steps"]) not in ("default", "verbose"):
                    updates.pop("conversation_steps", None)
                for bool_key in ("notify_sound", "notify_desktop", "restore_last_workspace", "auto_bypass_429", "strict_grounding", "editor_wordwrap", "editor_minimap", "rtk_enabled", "router_require_key", "free_only_mode", "smart_tier_downgrade"):
                    if bool_key in updates:
                        updates[bool_key] = bool(updates[bool_key])
                if "credit_saver_mode" in updates:
                    updates["credit_saver_mode"] = AgentEngine._normalize_credit_saver_mode(updates["credit_saver_mode"])
                if "daily_budget_usd" in updates:
                    try:
                        updates["daily_budget_usd"] = round(max(0.0, min(10000.0, float(updates["daily_budget_usd"] or 0.0))), 4)
                    except Exception:
                        updates.pop("daily_budget_usd", None)
                if "router_default_combo" in updates:
                    updates["router_default_combo"] = str(updates["router_default_combo"] or "combo/smart-3tier").strip()
                if "temperature" in updates:
                    try:
                        updates["temperature"] = round(max(0.0, min(2.0, float(updates["temperature"]))), 2)
                    except Exception:
                        updates.pop("temperature", None)
                if "gemini_base_url" in updates:
                    burl = str(updates["gemini_base_url"] or "").strip().rstrip("/")
                    if burl and not (burl.startswith("https://") or burl.startswith("http://")):
                        self.send_json({"success": False, "error": "Base URL must start with http:// or https://"}, 400)
                        return
                    updates["gemini_base_url"] = burl or "https://generativelanguage.googleapis.com"
                if "custom_system_prompt" in updates:
                    updates["custom_system_prompt"] = str(updates["custom_system_prompt"] or "")[:8000]
                if "fallback_models" in updates:
                    updates["fallback_models"] = str(updates["fallback_models"] or "").strip()
                if "execution_policy" in updates:
                    ep = AgentEngine._normalize_execution_policy(str(updates["execution_policy"]))
                    updates["execution_policy"] = ep
                    if ep == "turbo":
                        updates.setdefault("auto_approve_commands", True)
                        updates.setdefault("auto_approve_file_edits", True)
                    elif ep == "request-review":
                        updates.setdefault("auto_approve_commands", False)
                        updates.setdefault("auto_approve_file_edits", False)
                    elif ep == "default":
                        updates.setdefault("auto_approve_commands", False)
                        updates.setdefault("auto_approve_file_edits", False)
                    elif ep == "auto":
                        updates.setdefault("auto_approve_file_edits", True)

                new_conf = save_config(updates)
                server_instance.reload_config()
                self.send_json({"success": True, "config": _sanitize_public_config(new_conf)})
                return

            # 7a. Reset Tunable Preferences to Safe Defaults
            if path == "/api/settings/reset":
                preserve_keys = {"gemini_api_key", "workspace_dir", "recent_workspaces", "hidden_projects"}
                reset_payload = {k: v for k, v in DEFAULT_CONFIG.items() if k not in preserve_keys}
                new_conf = save_config(reset_payload)
                server_instance.reload_config()
                self.send_json({"success": True, "config": _sanitize_public_config(new_conf)})
                return

            # 7a-router. 9Router Gateway Management Endpoints
            if path == "/api/router/settings":
                server_instance.router_provider.update_settings(body_json)
                sync_updates: Dict[str, Any] = {}
                if "rtk_enabled" in body_json:
                    sync_updates["rtk_enabled"] = bool(body_json["rtk_enabled"])
                if "rtk_max_tool_chars" in body_json:
                    sync_updates["rtk_max_tool_chars"] = max(800, min(32000, int(body_json["rtk_max_tool_chars"])))
                if "require_gateway_key" in body_json:
                    sync_updates["router_require_key"] = bool(body_json["require_gateway_key"])
                if "default_combo" in body_json and str(body_json["default_combo"]).strip():
                    sync_updates["router_default_combo"] = str(body_json["default_combo"]).strip()
                if "free_only_mode" in body_json:
                    sync_updates["free_only_mode"] = bool(body_json["free_only_mode"])
                if "daily_budget_usd" in body_json:
                    try:
                        sync_updates["daily_budget_usd"] = round(max(0.0, min(10000.0, float(body_json["daily_budget_usd"] or 0.0))), 4)
                    except Exception:
                        pass
                if "smart_tier_downgrade" in body_json:
                    sync_updates["smart_tier_downgrade"] = bool(body_json["smart_tier_downgrade"])
                if "credit_saver_mode" in body_json:
                    sync_updates["credit_saver_mode"] = AgentEngine._normalize_credit_saver_mode(body_json["credit_saver_mode"])
                if sync_updates:
                    save_config(sync_updates)
                    server_instance.reload_config()
                self.send_json({
                    "success": True,
                    "credit_saver": {
                        "mode": getattr(server_instance.agent, "credit_saver_mode", "balanced"),
                        **getattr(server_instance.agent, "credit_saver_totals", {}),
                    },
                    **server_instance.router_provider.get_public_state(),
                })
                return

            if path == "/api/router/connections":
                entry = server_instance.router_provider.upsert_connection(body_json)
                self.send_json({"success": True, "connection": entry, **server_instance.router_provider.get_public_state()})
                return

            if path == "/api/router/connections/toggle":
                cid = str(body_json.get("id") or "").strip()
                enabled = body_json.get("enabled")
                res = server_instance.router_provider.toggle_connection(cid, enabled=enabled)
                if not res:
                    self.send_json({"success": False, "error": "Connection not found"}, 404)
                    return
                self.send_json({"success": True, "connection": res, **server_instance.router_provider.get_public_state()})
                return

            if path == "/api/router/connections/test":
                cid = str(body_json.get("id") or "").strip()
                res = server_instance.router_provider.test_connection(cid)
                self.send_json(res)
                return

            if path == "/api/router/connections/models":
                res = server_instance.router_provider.fetch_connection_models(body_json)
                self.send_json(res)
                return

            if path == "/api/router/connections/reset-cooldown":
                cid = str(body_json.get("id") or "").strip()
                ok = server_instance.router_provider.reset_connection_cooldown(cid)
                self.send_json({"success": ok, **server_instance.router_provider.get_public_state()})
                return

            if path == "/api/router/connections/delete":
                cid = str(body_json.get("id") or "").strip()
                ok = server_instance.router_provider.delete_connection(cid)
                if not ok:
                    self.send_json({"success": False, "error": "Built-in connections cannot be deleted or connection not found"}, 400)
                    return
                self.send_json({"success": True, **server_instance.router_provider.get_public_state()})
                return

            if path == "/api/router/combos":
                entry = server_instance.router_provider.upsert_combo(body_json)
                self.send_json({"success": True, "combo": entry, **server_instance.router_provider.get_public_state()})
                return

            if path == "/api/router/combos/delete":
                cid = str(body_json.get("id") or "").strip()
                ok = server_instance.router_provider.delete_combo(cid)
                self.send_json({"success": ok, **server_instance.router_provider.get_public_state()})
                return

            if path == "/api/router/keys":
                label = str(body_json.get("label") or "IDE Client").strip()
                key_entry = server_instance.router_provider.create_gateway_key(label)
                self.send_json({"success": True, "key": key_entry, **server_instance.router_provider.get_public_state()})
                return

            if path == "/api/router/keys/delete":
                kid = str(body_json.get("id") or "").strip()
                ok = server_instance.router_provider.delete_gateway_key(kid)
                self.send_json({"success": ok, **server_instance.router_provider.get_public_state()})
                return

            if path == "/api/router/usage/clear":
                server_instance.router_provider.clear_usage()
                self.send_json({"success": True, **server_instance.router_provider.get_public_state()})
                return

            # 7b & 7c. OpenAI & Anthropic Compatible Gateway Endpoints (/v1/chat/completions, /v1/messages)
            if handle_gateway_post(self, server_instance, path, body_json):
                return

            # 8. Save File from Editor
            if path == "/api/save-file":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                rel_path = _as_str(body_json.get("path"))
                content = body_json.get("content", "")
                content_str = content if isinstance(content, str) else str(content or "")
                if not rel_path:
                    self.send_json({"success": False, "error": "Missing file path"}, 400)
                    return
                try:
                    resolved = resolve_path(rel_path, server_instance.workspace_root, allow_absolute=False)
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                    return
                except (OSError, ValueError) as ex:
                    self.send_json({"success": False, "error": str(ex)}, 400)
                    return
                res = write_file(str(resolved), content_str, overwrite=True, workspace_root=server_instance.workspace_root, auto_approve=True)
                if res.get("success"):
                    server_instance.broadcast_event({
                        "type": "artifact",
                        "data": {
                            "title": f"Saved: {rel_path}",
                            "type": "file",
                            "path": rel_path,
                            "content": content_str
                        }
                    })
                    threading.Thread(
                        target=server_instance.hook_manager.trigger_event,
                        args=("on_file_save", rel_path),
                        daemon=True
                    ).start()
                self.send_json(res, 200 if res.get("success") else 500)
                return

            # 9. Interactive Revert Diff (Reject Change)
            if path == "/api/revert-diff":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                rel_path = _as_str(body_json.get("path"))
                original_content = body_json.get("original_content", "")
                orig_str = original_content if isinstance(original_content, str) else str(original_content or "")
                if not rel_path:
                    self.send_json({"success": False, "error": "Missing file path"}, 400)
                    return
                try:
                    resolved = resolve_path(rel_path, server_instance.workspace_root, allow_absolute=False)
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                    return
                except (OSError, ValueError) as ex:
                    self.send_json({"success": False, "error": str(ex)}, 400)
                    return
                res = write_file(str(resolved), orig_str, overwrite=True, workspace_root=server_instance.workspace_root, auto_approve=True)
                if res.get("success"):
                    server_instance.broadcast_event({
                        "type": "terminal_output",
                        "data": {"line": f"[REVERTED] Changes to '{rel_path}' have been rejected and reverted."}
                    })
                self.send_json(res, 200 if res.get("success") else 500)
                return

            # 9b. Time Machine Agent Turn Rollback (Files Only)
            if path == "/api/agent/rollback":
                if server_instance.agent.is_running or server_instance.repair_runner.is_running or server_instance._exec_active:
                    self.send_json({"success": False, "error": "Agent sedang berjalan. Hentikan proses terlebih dahulu."}, 409)
                    return
                ckpt_id = body_json.get("checkpoint_id")
                res = server_instance.agent.rollback_checkpoint(ckpt_id)
                if res.get("success"):
                    server_instance.broadcast_event({
                        "type": "checkpoint_rolled_back",
                        "data": res
                    })
                self.send_json(res)
                return

            # 9b-2. Full Undo Command / Rewind Turn (Files + Created Dirs + Conversation Memory & Session)
            if path == "/api/agent/undo":
                if server_instance.agent.is_running or server_instance.repair_runner.is_running or server_instance._exec_active:
                    self.send_json({"success": False, "error": "Agent sedang berjalan. Hentikan proses terlebih dahulu."}, 409)
                    return
                ckpt_id = body_json.get("checkpoint_id")
                res = server_instance.agent.undo_turn(ckpt_id)
                if res.get("success"):
                    active_sid = server_instance.session_manager.active_session_id
                    if active_sid:
                        sess = server_instance.session_manager.load_session(active_sid)
                        if sess is not None:
                            sess["messages"] = server_instance.agent.memory.export_history()
                            server_instance.session_manager.save_session(sess)
                    res["session_id"] = active_sid
                status_code = 200 if res.get("success") else 400
                self.send_json(res, status_code)
                return

            # 9c. Manual Workspace Snapshot Creation
            if path == "/api/checkpoints/create":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                desc = body_json.get("description", "").strip() or "Manual Workspace Snapshot"
                if hasattr(server_instance.agent, "checkpoint_manager"):
                    res = server_instance.agent.checkpoint_manager.create_checkpoint(description=desc)
                else:
                    res = {"success": True, "message": "Snapshot saved"}
                self.send_json(res)
                return

            # 11. Execute Polyglot Code Snippet
            if path == "/api/polyglot/run":
                lang = _as_str(body_json.get("language", "python"), "python")
                raw_code = body_json.get("code", "")
                code = raw_code if isinstance(raw_code, str) else str(raw_code or "")
                if not code:
                    self.send_json({"success": False, "error": "Empty code payload"}, 400)
                    return

                server_instance.broadcast_event({
                    "type": "terminal_output",
                    "data": {"line": f"[{lang.upper()} EXEC] Running {len(code.splitlines())} lines..."}
                })

                res = PolyglotRunner.execute_code(lang, code, workspace_root=server_instance.workspace_root)
                server_instance.broadcast_event({
                    "type": "terminal_output",
                    "data": {"line": res.get("output", res.get("error", ""))}
                })
                self.send_json(res)
                return

            # 12. Autonomous Test & Repair Loop (Self-Healing Code)
            if path == "/api/repair":
                cmd = body_json.get("command")
                max_iter = _safe_int(body_json.get("max_iterations", 5), 5, 1, 20)
                with server_instance._exec_lock:
                    if server_instance._exec_active or server_instance.repair_runner.is_running or server_instance.agent.is_running:
                        self.send_json({"success": False, "error": "Autonomous repair loop or agent is already active"}, 409)
                        return
                    server_instance._exec_active = True

                    def run_repair_job():
                        try:
                            server_instance.repair_runner.run_repair_loop(test_command=cmd, max_iterations=max_iter)
                        finally:
                            with server_instance._exec_lock:
                                server_instance._exec_active = False

                    threading.Thread(target=run_repair_job, daemon=True).start()
                self.send_json({"success": True, "message": "Autonomous test-and-repair started"})
                return

            # 13. Open Native Windows Workspace Dialog
            if path == "/api/workspace/open-dialog":
                req_init = body_json.get("initial_dir", "").strip() or server_instance.workspace_root
                select_only = body_json.get("select_only", False)
                dialog_title = str(body_json.get("title") or ("Select Parent Location" if select_only else "Open Project Folder"))
                selected_dir = open_native_folder_dialog(
                    initial_dir=req_init,
                    title=dialog_title
                )
                if selected_dir and Path(selected_dir).is_dir():
                    norm_path = str(Path(selected_dir).resolve())
                    if not select_only:
                        _record_recent_workspace(norm_path)
                        server_instance.reload_config()
                    self.send_json({
                        "success": True,
                        "path": norm_path,
                        "workspace_dir": norm_path,
                        "name": Path(norm_path).name
                    })
                else:
                    self.send_json({"success": False, "cancelled": True})
                return

            # 14. Switch Workspace Path
            if path == "/api/workspace/switch":
                if server_instance.agent.is_running or server_instance.repair_runner.is_running or server_instance._exec_active:
                    self.send_json({"success": False, "error": "Cannot switch workspace while agent is running"}, 409)
                    return
                target_path = _as_str(body_json.get("path", ""))
                if not target_path or not Path(target_path).is_dir():
                    self.send_json({"success": False, "error": f"Invalid directory path: {target_path}"}, 400)
                    return
                norm_path = str(Path(target_path).resolve())
                server_instance._workspace_override = norm_path
                _record_recent_workspace(norm_path)
                server_instance.reload_config()
                self.send_json({
                    "success": True,
                    "path": norm_path,
                    "workspace_dir": norm_path,
                    "name": Path(norm_path).name
                })
                return

            # 14b. Close Workspace Path
            if path == "/api/workspace/close":
                if server_instance.agent.is_running or server_instance.repair_runner.is_running or server_instance._exec_active:
                    self.send_json({"success": False, "error": "Cannot close workspace while agent is running"}, 409)
                    return
                server_instance._workspace_override = None
                save_config({"workspace_dir": ""})
                server_instance.reload_config()
                self.send_json({"success": True})
                return

            # 15b. Remove Project from Hub or Delete Project Folder from Disk
            if path == "/api/projects/remove":
                target_path = _as_str(body_json.get("path", ""))
                delete_from_disk = bool(body_json.get("delete_from_disk", False))
                if not target_path:
                    self.send_json({"success": False, "error": "Project path cannot be empty"}, 400)
                    return

                try:
                    resolved = Path(target_path).resolve()
                except Exception as ex:
                    self.send_json({"success": False, "error": f"Invalid path: {str(ex)}"}, 400)
                    return

                target_key = _norm_path_key(str(resolved))
                global_parent_key = _norm_path_key(str(get_global_sessions_dir().parent.resolve()))
                home_key = _norm_path_key(str(Path.home().resolve()))
                app_root_key = _norm_path_key(str(Path(__file__).resolve().parent.parent.parent))

                if target_key == global_parent_key:
                    self.send_json({"success": False, "error": "Cannot remove global sessions store"}, 403)
                    return

                cfg = load_config()
                if delete_from_disk:
                    if len(resolved.parts) <= 1 or target_key in (home_key, app_root_key):
                        self.send_json({"success": False, "error": "Refusing to delete protected or active IDE root directory"}, 403)
                        return
                    known_keys = _collect_known_project_keys(server_instance, cfg)
                    if target_key not in known_keys:
                        self.send_json({"success": False, "error": "Refusing to delete unrecognized directory outside Projects Hub"}, 403)
                        return

                recents = [r for r in cfg.get("recent_workspaces", []) if _norm_path_key(r) != target_key]
                hidden = list(cfg.get("hidden_projects", []))
                active_key = _norm_path_key(server_instance.workspace_root) if server_instance.workspace_root else ""
                was_active = bool(active_key and active_key == target_key)

                deleted_on_disk = False
                if delete_from_disk and resolved.exists():
                    if not resolved.is_dir():
                        self.send_json({"success": False, "error": "Target path is not a directory"}, 400)
                        return
                    if was_active and server_instance.pty_server:
                        # Release PTY working directory handle before deleting active folder
                        server_instance.pty_server.workspace_root = str(Path.home())
                    try:
                        _rmtree_force(resolved)
                        deleted_on_disk = True
                    except Exception as ex:
                        self.send_json({"success": False, "error": f"Failed to delete folder: {str(ex)}"}, 500)
                        return
                    hidden = [h for h in hidden if _norm_path_key(h) != target_key]
                elif not delete_from_disk:
                    if not any(_norm_path_key(h) == target_key for h in hidden):
                        hidden.append(str(resolved))

                update_payload: Dict[str, Any] = {
                    "recent_workspaces": recents,
                    "hidden_projects": hidden,
                }
                if was_active:
                    update_payload["workspace_dir"] = ""
                save_config(update_payload)
                server_instance.reload_config()
                self.send_json({
                    "success": True,
                    "path": str(resolved),
                    "deleted_from_disk": deleted_on_disk,
                    "workspace_cleared": was_active,
                })
                return

            # 15c. Reveal Project Folder in OS Explorer
            if path == "/api/projects/reveal":
                target_path = _as_str(body_json.get("path") or "")
                if not target_path:
                    self.send_json({"success": False, "error": "Path cannot be empty"}, 400)
                    return
                try:
                    resolved = Path(target_path).resolve()
                    known_keys = _collect_known_project_keys(server_instance, load_config())
                    global_parent = str(get_global_sessions_dir().parent.resolve())
                    if _norm_path_key(str(resolved)) not in known_keys and _norm_path_key(str(resolved)) != _norm_path_key(global_parent):
                        self.send_json({"success": False, "error": "Forbidden: path is outside known project directories"}, 403)
                        return
                    if not resolved.exists() or not resolved.is_dir():
                        self.send_json({"success": False, "error": "Folder does not exist"}, 404)
                        return
                    if os.name == "nt":
                        subprocess.Popen(["explorer.exe", str(resolved)])
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", str(resolved)])
                    else:
                        subprocess.Popen(["xdg-open", str(resolved)])
                    self.send_json({"success": True})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 16. Create File or Folder in Explorer
            if path == "/api/files/create":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                rel_path = body_json.get("path", "").strip()
                item_type = body_json.get("type", "file")
                if not rel_path:
                    self.send_json({"success": False, "error": "Path cannot be empty"}, 400)
                    return
                try:
                    full_path = resolve_path(rel_path, server_instance.workspace_root)
                    if item_type == "directory":
                        full_path.mkdir(parents=True, exist_ok=True)
                    else:
                        full_path.parent.mkdir(parents=True, exist_ok=True)
                        if not full_path.exists():
                            full_path.write_text("", encoding="utf-8")
                    self.send_json({"success": True, "path": rel_path})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 17. Delete File or Folder in Explorer
            if path == "/api/files/delete":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                rel_path = body_json.get("path", "").strip()
                if not rel_path:
                    self.send_json({"success": False, "error": "Path cannot be empty"}, 400)
                    return
                try:
                    full_path = resolve_path(rel_path, server_instance.workspace_root)
                    if full_path == Path(server_instance.workspace_root).resolve():
                        self.send_json({"success": False, "error": "Cannot delete workspace root directory"}, 403)
                        return
                    if not full_path.exists():
                        self.send_json({"success": False, "error": "File or folder does not exist"}, 404)
                        return
                    if full_path.is_dir():
                        _rmtree_force(full_path)
                    else:
                        try:
                            full_path.unlink()
                        except PermissionError:
                            os.chmod(full_path, stat.S_IWRITE | stat.S_IREAD)
                            full_path.unlink()
                    self.send_json({"success": True})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 18. Rename File or Folder in Explorer
            if path == "/api/files/rename":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                old_rel = body_json.get("old_path", "").strip()
                new_rel = body_json.get("new_path", "").strip()
                if not old_rel or not new_rel:
                    self.send_json({"success": False, "error": "Paths cannot be empty"}, 400)
                    return
                try:
                    old_full = resolve_path(old_rel, server_instance.workspace_root)
                    new_full = resolve_path(new_rel, server_instance.workspace_root)
                    if old_full == Path(server_instance.workspace_root).resolve():
                        self.send_json({"success": False, "error": "Cannot rename workspace root directory"}, 403)
                        return
                    if not old_full.exists():
                        self.send_json({"success": False, "error": "Source path does not exist"}, 404)
                        return
                    new_full.parent.mkdir(parents=True, exist_ok=True)
                    old_full.rename(new_full)
                    self.send_json({"success": True, "path": new_rel})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 19. Reveal File in OS Explorer
            if path == "/api/files/reveal":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                rel_path = _as_str(body_json.get("path", ""))
                try:
                    full_path = str(resolve_path(rel_path, server_instance.workspace_root, allow_absolute=False)) if rel_path else server_instance.workspace_root
                    if os.name == "nt":
                        if Path(full_path).is_file():
                            subprocess.Popen(["explorer.exe", f"/select,{full_path}"])
                        else:
                            subprocess.Popen(["explorer.exe", full_path])
                    elif sys.platform == "darwin":
                        if Path(full_path).is_file():
                            subprocess.Popen(["open", "-R", full_path])
                        else:
                            subprocess.Popen(["open", full_path])
                    else:
                        target_dir = str(Path(full_path).parent) if Path(full_path).is_file() else full_path
                        subprocess.Popen(["xdg-open", target_dir])
                    self.send_json({"success": True})
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 20. Workspace Global Code Search (Fast Native C / Regex)
            if path == "/api/search":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open", "count": 0, "matches": []}, 400)
                    return
                query = _as_str(body_json.get("query", ""))
                sub_path = _as_str(body_json.get("path", ".")) or "."
                file_pat = _as_str(body_json.get("file_pattern", "*")) or "*"
                case_sensitive = bool(body_json.get("case_sensitive", False))
                use_regex = bool(body_json.get("use_regex", True))
                if not query:
                    self.send_json({"success": True, "count": 0, "matches": []})
                    return
                eff_query = query if use_regex else re.escape(query)
                if use_regex:
                    try:
                        compiled_q = re.compile(eff_query, 0 if case_sensitive else re.IGNORECASE)
                    except re.error as rex:
                        self.send_json({"success": False, "error": f"Invalid regex: {rex}", "count": 0, "matches": []}, 400)
                        return
                else:
                    compiled_q = None
                search_res = search_code(
                    query=eff_query,
                    path=sub_path,
                    file_pattern=file_pat,
                    workspace_root=server_instance.workspace_root
                )
                if case_sensitive and search_res.get("success") and isinstance(search_res.get("matches"), list):
                    filtered_matches = []
                    for m in search_res["matches"]:
                        line_txt = str(m.get("match") or "")
                        if compiled_q is not None:
                            if compiled_q.search(line_txt):
                                filtered_matches.append(m)
                        elif query in line_txt:
                            filtered_matches.append(m)
                    search_res["matches"] = filtered_matches
                    search_res["count"] = len(filtered_matches)
                self.send_json(search_res)
                return

            # 20b. Global Find & Replace Across Workspace Files (with Dry-Run Preview)
            if path == "/api/search/replace":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                query_str = str(body_json.get("query", "") or "")
                replacement_str = str(body_json.get("replacement", "") or "")
                file_pat = (body_json.get("file_pattern") or "*").strip() or "*"
                case_sensitive = bool(body_json.get("case_sensitive", False))
                use_regex = bool(body_json.get("use_regex", False))
                dry_run = bool(body_json.get("dry_run", True))

                if not query_str:
                    self.send_json({"success": False, "error": "Search query cannot be empty"}, 400)
                    return

                flags = 0 if case_sensitive else re.IGNORECASE
                try:
                    pattern = re.compile(query_str if use_regex else re.escape(query_str), flags)
                except re.error as rex:
                    self.send_json({"success": False, "error": f"Invalid regex: {str(rex)}"}, 400)
                    return

                ws_root = Path(ws).resolve()
                skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".gemini"}
                binary_exts = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".exe", ".dll", ".pyd", ".so", ".zip", ".pdf", ".woff", ".woff2"}
                patterns_list = [p.strip() for p in file_pat.split(",") if p.strip()] or ["*"]

                matched_files = []
                total_matches = 0
                for root_dir, dirs, filenames in os.walk(ws_root):
                    dirs[:] = [d for d in dirs if d not in skip_dirs]
                    for fname in filenames:
                        if not any(fnmatch.fnmatch(fname, pat) for pat in patterns_list):
                            continue
                        fpath = Path(root_dir) / fname
                        if fpath.suffix.lower() in binary_exts:
                            continue
                        try:
                            if fpath.stat().st_size > 2 * 1024 * 1024:
                                continue
                            raw_bytes = fpath.read_bytes()
                            if b"\x00" in raw_bytes[:2048]:
                                continue
                            text = raw_bytes.decode("utf-8")
                        except Exception:
                            continue

                        if use_regex:
                            new_text, count = pattern.subn(replacement_str, text)
                        else:
                            new_text, count = pattern.subn(lambda _m: replacement_str, text)

                        if count > 0:
                            rel = str(fpath.relative_to(ws_root)).replace("\\", "/")
                            matched_files.append({"path": rel, "count": count})
                            total_matches += count
                            if not dry_run and new_text != text:
                                fpath.write_bytes(new_text.encode("utf-8"))

                self.send_json({
                    "success": True,
                    "dry_run": dry_run,
                    "total_matches": total_matches,
                    "files_count": len(matched_files),
                    "files": matched_files[:200],
                })
                return

            # 21. GemCode In-Editor Inline Code Edit (Ctrl+I / Ctrl+K)
            if path == "/api/agent/inline-edit":
                file_path = body_json.get("file_path", "")
                selected_text = body_json.get("selected_text") or body_json.get("code", "")
                instruction = body_json.get("instruction", "").strip()
                language = body_json.get("language", "text")

                if not instruction:
                    self.send_json({"success": False, "error": "Instruction is required"}, 400)
                    return

                system_inst = (
                    "You are GemCode, an expert AI code editor executing an inline edit.\n"
                    "Your task is to modify the provided code strictly according to the user instruction.\n"
                    "CRITICAL RULES:\n"
                    "1. Return ONLY the replacement code. Do NOT wrap the code in markdown code blocks (```) or code fences.\n"
                    "2. Do NOT provide introductory or concluding text, explanations, or conversational markdown.\n"
                    "3. Preserve the exact indentation and coding conventions of the original code."
                )

                prompt_content = (
                    f"File: {file_path}\n"
                    f"Language: {language}\n\n"
                    f"Instruction:\n{instruction}\n\n"
                    f"Code to modify:\n{selected_text}"
                )

                contents = [
                    {"role": "user", "parts": [{"text": prompt_content}]}
                ]

                try:
                    res = server_instance.provider.generate_turn(
                        contents=contents,
                        tools=[],
                        system_instruction=system_inst
                    )
                    if res.get("error"):
                        err_code = _safe_int(res.get("error_code"), 502)
                        status_out = err_code if 400 <= err_code < 600 else 502
                        self.send_json({"success": False, "error": res.get("text") or "Inline edit provider error"}, status_out)
                        return
                    raw_text = _strip_code_fences(res.get("text", ""))

                    self.send_json({
                        "success": True,
                        "replacement": raw_text,
                        "edited_code": raw_text,
                        "file_path": file_path
                    })
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 21a. Passive AI Tab Autocomplete (Ghost Text Next-Intent Prediction)
            if path == "/api/agent/autocomplete":
                prefix = body_json.get("prefix", "")
                suffix = body_json.get("suffix", "")
                file_path = body_json.get("file_path", "")
                language = body_json.get("language", "text")

                if not prefix and not suffix:
                    self.send_json({"success": True, "completion": ""})
                    return

                system_inst = (
                    "You are a low-latency next-intent code autocompletion engine.\n"
                    "Given code prefix (before cursor) and suffix (after cursor), predict the immediate next lines to insert at the cursor.\n"
                    "CRITICAL RULES:\n"
                    "1. Return ONLY the code completion to be inserted at the cursor position.\n"
                    "2. Do NOT repeat code from prefix or suffix.\n"
                    "3. Do NOT use markdown code blocks or backticks.\n"
                    "4. If no completion is appropriate, return empty string."
                )

                prompt_content = f"Language: {language}\nFile: {file_path}\n\n[PREFIX]\n{prefix[-800:]}\n<CURSOR>\n[SUFFIX]\n{suffix[:300]}"
                contents = [{"role": "user", "parts": [{"text": prompt_content}]}]

                try:
                    res = server_instance.provider.generate_turn(
                        contents=contents,
                        tools=[],
                        system_instruction=system_inst
                    )
                    if res.get("error"):
                        self.send_json({"success": False, "completion": "", "error": res.get("text") or "Autocomplete provider error"}, 502)
                        return
                    completion = _strip_code_fences(res.get("text", ""))
                    self.send_json({"success": True, "completion": completion})
                    return
                except Exception as e:
                    self.send_json({"success": False, "completion": "", "error": str(e)})
                    return

            # 21b. Live LSP & Background Syntax Diagnostics
            if path == "/api/diagnostics/check":
                file_path = _as_str(body_json.get("file_path", ""))
                content = body_json.get("content")
                if file_path and server_instance.workspace_root and Path(server_instance.workspace_root).is_dir():
                    try:
                        resolved_diag = resolve_path(file_path, server_instance.workspace_root, allow_absolute=False)
                        file_path = str(resolved_diag)
                    except PermissionError as pe:
                        self.send_json({"success": False, "error": str(pe), "diagnostics": []}, 403)
                        return
                    except (OSError, ValueError) as ex:
                        self.send_json({"success": False, "error": str(ex), "diagnostics": []}, 400)
                        return
                elif content is None and file_path:
                    self.send_json({"success": False, "error": "No active workspace is open", "diagnostics": []}, 400)
                    return
                try:
                    diag_results = check_syntax(
                        file_path=file_path,
                        content=content,
                        workspace_root=server_instance.workspace_root
                    )
                    self.send_json({
                        "success": True,
                        "file_path": file_path,
                        "count": len(diag_results),
                        "diagnostics": diag_results
                    })
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex), "diagnostics": []}, 500)
                return

            # 21c. 1-Click Autonomous Diagnostic Auto-Fix with Gemini
            if path == "/api/diagnostics/autofix":
                file_path = body_json.get("file_path", "")
                diag_msg = body_json.get("message", "Syntax error")
                diag_line = body_json.get("line", 1)
                full_content = body_json.get("content", "")

                if not full_content and file_path:
                    try:
                        p = resolve_path(file_path, server_instance.workspace_root, allow_absolute=False)
                        if p.exists():
                            full_content = p.read_text(encoding="utf-8", errors="replace")
                    except Exception:
                        pass

                if not full_content:
                    self.send_json({"success": False, "error": "No file content to fix"}, 400)
                    return

                system_fix = (
                    "You are GemCode, an expert autonomous compiler and syntax surgeon.\n"
                    "Your task is to fix the compiler/syntax/lint error described by the user in the provided file.\n"
                    "CRITICAL RULES:\n"
                    "1. Return ONLY the complete, fully fixed file content. Do NOT wrap in markdown code fences (```).\n"
                    "2. Do NOT add any explanations, polite chat, or conversational text.\n"
                    "3. Make surgical corrections that resolve the diagnostic error while preserving all intended logic."
                )

                fix_prompt = (
                    f"File: {file_path}\n"
                    f"Diagnostic Error at Line {diag_line}: {diag_msg}\n\n"
                    f"Content:\n{full_content}"
                )

                try:
                    res = server_instance.provider.generate_turn(
                        contents=[{"role": "user", "parts": [{"text": fix_prompt}]}],
                        tools=[],
                        system_instruction=system_fix
                    )
                    if res.get("error"):
                        err_code = _safe_int(res.get("error_code"), 502)
                        status_out = err_code if 400 <= err_code < 600 else 502
                        self.send_json({"success": False, "error": res.get("text") or "Autofix provider error"}, status_out)
                        return
                    fixed_code = _strip_code_fences(res.get("text", ""))

                    # Re-verify syntax on the fixed code
                    new_diags = check_syntax(
                        file_path=file_path,
                        content=fixed_code,
                        workspace_root=server_instance.workspace_root
                    )

                    self.send_json({
                        "success": True,
                        "file_path": file_path,
                        "fixed_code": fixed_code,
                        "remaining_errors": len(new_diags),
                        "diagnostics": new_diags
                    })
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 22. Initialize Git Repository
            if path == "/api/git/init":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                try:
                    res = subprocess.run(["git", "init"], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
                    self.send_json({"success": res.returncode == 0, "output": res.stdout.strip() or res.stderr.strip()})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 23. Get Git Diff (supports unstaged or staged diff)
            if path == "/api/git/diff":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                target_file = body_json.get("file", "")
                staged = bool(body_json.get("staged", False))
                try:
                    cmd = ["git", "diff", "--cached"] if staged else ["git", "diff"]
                    safe_untracked = None
                    rel_target = ""
                    if target_file:
                        safe_untracked = resolve_path(target_file, ws, allow_absolute=False)
                        rel_target = str(safe_untracked.relative_to(Path(ws).resolve())).replace("\\", "/")
                        cmd.extend(["--", rel_target])
                    res = subprocess.run(cmd, cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
                    diff_out = res.stdout
                    if not diff_out and not staged and safe_untracked is not None:
                        if safe_untracked.exists() and safe_untracked.is_file():
                            raw_bytes = safe_untracked.read_bytes()[:1024 * 1024 + 1]
                            if b"\x00" in raw_bytes[:8192]:
                                diff_out = f"--- /dev/null\n+++ b/{target_file}\n[Binary file ({safe_untracked.stat().st_size} bytes)]"
                            elif len(raw_bytes) > 1024 * 1024:
                                diff_out = f"--- /dev/null\n+++ b/{target_file}\n[File too large to preview diff (>1 MB)]"
                            else:
                                diff_out = f"--- /dev/null\n+++ b/{target_file}\n" + raw_bytes.decode("utf-8", errors="replace")
                    original_text = ""
                    modified_text = ""
                    if safe_untracked is not None:
                        if rel_target:
                            head_res = subprocess.run(
                                ["git", "show", f"HEAD:{rel_target}"],
                                cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5
                            )
                            if head_res.returncode == 0 and b"\x00" not in head_res.stdout[:8192]:
                                original_text = head_res.stdout[:1024 * 1024].decode("utf-8", errors="replace")
                        if staged and rel_target:
                            idx_res = subprocess.run(
                                ["git", "show", f":{rel_target}"],
                                cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5
                            )
                            if idx_res.returncode == 0 and b"\x00" not in idx_res.stdout[:8192]:
                                modified_text = idx_res.stdout[:1024 * 1024].decode("utf-8", errors="replace")
                        elif safe_untracked.exists() and safe_untracked.is_file():
                            raw_mod = safe_untracked.read_bytes()[:1024 * 1024 + 1]
                            if b"\x00" not in raw_mod[:8192] and len(raw_mod) <= 1024 * 1024:
                                modified_text = raw_mod.decode("utf-8", errors="replace")
                    self.send_json({
                        "success": True,
                        "staged": staged,
                        "diff": diff_out,
                        "original": original_text,
                        "modified": modified_text,
                    })
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 23b. Git Stage Files
            if path == "/api/git/stage":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                target_file = _as_str(body_json.get("file", ""))
                stage_all = bool(body_json.get("all", False)) or not target_file
                try:
                    if stage_all:
                        res = subprocess.run(["git", "add", "-A"], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
                    else:
                        safe_p = resolve_path(target_file, ws, allow_absolute=False)
                        rel_p = str(safe_p.relative_to(Path(ws).resolve())).replace("\\", "/")
                        res = subprocess.run(["git", "add", "--", rel_p], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
                    self.send_json({"success": res.returncode == 0, "output": res.stdout.strip() or res.stderr.strip()})
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 23c. Git Unstage Files
            if path == "/api/git/unstage":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                target_file = _as_str(body_json.get("file", ""))
                unstage_all = bool(body_json.get("all", False)) or not target_file
                try:
                    has_head = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3).returncode == 0
                    if unstage_all:
                        cmd = ["git", "reset", "HEAD"] if has_head else ["git", "rm", "--cached", "-r", "--ignore-unmatch", "."]
                    else:
                        safe_p = resolve_path(target_file, ws, allow_absolute=False)
                        rel_p = str(safe_p.relative_to(Path(ws).resolve())).replace("\\", "/")
                        cmd = ["git", "reset", "HEAD", "--", rel_p] if has_head else ["git", "rm", "--cached", "--", rel_p]
                    res = subprocess.run(cmd, cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
                    self.send_json({"success": res.returncode == 0, "output": res.stdout.strip() or res.stderr.strip()})
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 23d. Git Sync (fetch / pull / push)
            if path == "/api/git/sync":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                action = _as_str(body_json.get("action", "fetch")).lower()
                if action == "fetch":
                    cmd = ["git", "fetch", "--prune"]
                elif action == "pull":
                    cmd = ["git", "pull", "--ff-only"]
                elif action == "push":
                    cmd = ["git", "push"]
                else:
                    self.send_json({"success": False, "error": f"Unsupported git sync action '{action}'"}, 400)
                    return
                try:
                    res = subprocess.run(cmd, cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
                    self.send_json({
                        "success": res.returncode == 0,
                        "action": action,
                        "output": (res.stdout or "") + ("\n" + res.stderr if res.stderr else ""),
                    }, 200 if res.returncode == 0 else 400)
                except subprocess.TimeoutExpired:
                    self.send_json({"success": False, "error": f"git {action} timed out after 20s"}, 504)
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 24. Git Commit (commits staged changes if present, otherwise stages all unless stage_all=false)
            if path == "/api/git/commit":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                msg = body_json.get("message", "").strip()
                if not msg:
                    self.send_json({"success": False, "error": "Commit message cannot be empty"}, 400)
                    return
                try:
                    staged_check = subprocess.run(
                        ["git", "diff", "--cached", "--name-only"],
                        cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5
                    )
                    has_staged = bool((staged_check.stdout or "").strip())
                    if body_json.get("stage_all") is True or (not has_staged and body_json.get("stage_all") is not False):
                        subprocess.run(["git", "add", "-A"], cwd=ws, check=True, timeout=10)
                    res = subprocess.run(["git", "commit", "-m", msg], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
                    self.send_json({"success": res.returncode == 0, "output": res.stdout.strip() or res.stderr.strip()})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 25. AI-Generated Git Commit Message (Conventional Commits)
            if path == "/api/git/ai-commit-msg":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                try:
                    diff_res = subprocess.run(["git", "diff", "HEAD"], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
                    diff_text = diff_res.stdout.strip()
                    if not diff_text:
                        staged_res = subprocess.run(["git", "diff", "--staged"], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
                        diff_text = staged_res.stdout.strip()
                    if not diff_text:
                        st_res = subprocess.run(["git", "status", "--short"], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
                        diff_text = st_res.stdout.strip()

                    if not diff_text:
                        self.send_json({"success": False, "error": "No changes found to generate commit message for."}, 400)
                        return

                    prompt = (
                        "Generate a single-line conventional commit message (max 72 chars, e.g. 'feat: add inline code editor', 'fix: resolve thought signature validation', 'refactor: clean up file tree') "
                        "summarizing the following git changes. Return ONLY the commit message string, with no quotes or explanations:\n\n"
                        f"{diff_text[:3000]}"
                    )
                    res = server_instance.provider.generate_turn(
                        contents=[{"role": "user", "parts": [{"text": prompt}]}],
                        tools=[],
                        system_instruction="You are a senior software engineer creating crisp Conventional Commit messages."
                    )
                    if res.get("error"):
                        self.send_json({"success": False, "error": res.get("text", "Failed to generate commit message.")}, 500)
                        return
                    lines = [ln.strip().strip('"').strip("'") for ln in (res.get("text") or "").splitlines() if ln.strip()]
                    gen_msg = lines[0] if lines else ""
                    if not gen_msg:
                        self.send_json({"success": False, "error": "Model returned an empty commit message."}, 500)
                        return
                    self.send_json({"success": True, "commit_message": gen_msg, "message": gen_msg})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 25b. Switch or Create Git Branch
            if path == "/api/git/checkout":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                branch_name = (body_json.get("branch") or "").strip()
                create_new = bool(body_json.get("create", False))
                if not branch_name or branch_name.startswith("-") or ".." in branch_name or not re.match(r"^[a-zA-Z0-9._/\-]+$", branch_name):
                    self.send_json({"success": False, "error": "Invalid branch name"}, 400)
                    return
                try:
                    cmd = ["git", "checkout", "-b", branch_name] if create_new else ["git", "checkout", branch_name]
                    res = subprocess.run(cmd, cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
                    if res.returncode != 0:
                        self.send_json({"success": False, "error": res.stderr.strip() or res.stdout.strip()}, 400)
                        return
                    self.send_json({"success": True, "branch": get_git_branch(ws)})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 25c. Discard Unstaged Git File Changes Safely
            if path == "/api/git/discard":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                rel_file = (body_json.get("file") or "").strip()
                if not rel_file:
                    self.send_json({"success": False, "error": "File path cannot be empty"}, 400)
                    return
                try:
                    safe_path = resolve_path(rel_file, ws, allow_absolute=False)
                    rel_posix = str(safe_path.relative_to(Path(ws).resolve())).replace("\\", "/")
                    st = subprocess.run(
                        ["git", "status", "--porcelain=v1", "--", rel_posix],
                        cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5
                    )
                    line = (st.stdout or "").strip()
                    if line.startswith("??"):
                        if safe_path.is_file():
                            safe_path.unlink()
                        elif safe_path.is_dir():
                            _rmtree_force(safe_path)
                    else:
                        res = subprocess.run(
                            ["git", "checkout", "--", rel_posix],
                            cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5
                        )
                        if res.returncode != 0:
                            self.send_json({"success": False, "error": res.stderr.strip() or "Failed to discard changes"}, 400)
                            return
                    self.send_json({"success": True, "file": rel_posix})
                except PermissionError as pe:
                    self.send_json({"success": False, "error": str(pe)}, 403)
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 25d. Manage Persistent Prompt Snippets
            if path == "/api/prompts/snippets":
                snippets_file = CONFIG_FILE.parent / "prompt_snippets.json"
                action = (body_json.get("action") or "save").strip().lower()
                try:
                    items = []
                    if snippets_file.is_file():
                        raw = json.loads(snippets_file.read_text(encoding="utf-8"))
                        if isinstance(raw, list):
                            items = raw
                    if action == "delete":
                        del_id = str(body_json.get("id") or "")
                        items = [s for s in items if str(s.get("id")) != del_id]
                    else:
                        title = (body_json.get("title") or "").strip()[:80]
                        content = str(body_json.get("content") or "").strip()
                        if not content:
                            self.send_json({"success": False, "error": "Snippet content cannot be empty"}, 400)
                            return
                        if not title:
                            title = content.splitlines()[0][:40]
                        new_item = {
                            "id": f"snip_{uuid.uuid4().hex[:8]}",
                            "title": title,
                            "content": content,
                            "created_at": time.time(),
                        }
                        items.insert(0, new_item)
                    snippets_file.parent.mkdir(parents=True, exist_ok=True)
                    snippets_file.write_text(json.dumps(items[:100], indent=2), encoding="utf-8")
                    self.send_json({"success": True, "snippets": items[:100]})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 25e. Import Portable Chat Session JSON
            if path == "/api/sessions/import":
                if server_instance.agent.is_running or server_instance.repair_runner.is_running or server_instance._exec_active:
                    self.send_json({"success": False, "error": "Cannot import session while agent is running"}, 409)
                    return
                sess_payload = body_json.get("session") if isinstance(body_json.get("session"), dict) else body_json
                raw_msgs = sess_payload.get("messages")
                if not isinstance(raw_msgs, list):
                    self.send_json({"success": False, "error": "Invalid session JSON: missing messages list"}, 400)
                    return
                cleaned_msgs = []
                for m in raw_msgs:
                    if not isinstance(m, dict) or m.get("role") not in ("user", "model", "assistant", "function"):
                        continue
                    role_norm = "model" if m["role"] == "assistant" else m["role"]
                    if isinstance(m.get("parts"), list):
                        cleaned_msgs.append({"role": role_norm, "parts": m["parts"]})
                    elif isinstance(m.get("content"), str):
                        cleaned_msgs.append({"role": role_norm, "parts": [{"text": m["content"]}]})
                title = str(sess_payload.get("title") or "Imported Chat")[:80]
                new_sess = server_instance.session_manager.create_session(title)
                new_sess["messages"] = cleaned_msgs
                server_instance.session_manager.save_session(new_sess)
                server_instance.agent.memory.import_history(cleaned_msgs)
                server_instance.agent._turn_history.clear()
                self.send_json({"success": True, "session": new_sess})
                return

            # 26. Save Workspace Rules (.gemini/rules.md)
            if path == "/api/rules":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                rules_text = body_json.get("rules", body_json.get("content", ""))
                ws = Path(server_instance.workspace_root)
                rf_dir = ws / ".gemini"
                rf_dir.mkdir(parents=True, exist_ok=True)
                target_file = rf_dir / "rules.md"
                try:
                    target_file.write_text(rules_text, encoding="utf-8")
                    self.send_json({"success": True, "path": str(target_file.relative_to(ws))})
                except Exception as ex:
                    self.send_json({"success": False, "error": str(ex)}, 500)
                return

            # 26b. Save/Append Project Learned Memory (.gemini/project_memory.md)
            if path == "/api/memory":
                ws = server_instance.workspace_root
                if not ws or not Path(ws).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                note = str(body_json.get("note") or "").strip()
                if note:
                    res = append_project_memory(ws, note)
                    self.send_json(res, 200 if res.get("success") else 400)
                    return
                raw_content = str(body_json.get("content", "") or "")
                mem_dir = Path(ws) / ".gemini"
                mem_dir.mkdir(parents=True, exist_ok=True)
                mem_file = mem_dir / "project_memory.md"
                mem_file.write_text(raw_content, encoding="utf-8")
                self.send_json({"success": True, "path": ".gemini/project_memory.md", "content": raw_content})
                return

            # 27. Spec-Driven Development Endpoints
            if path == "/api/specs/generate":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                title = body_json.get("title", "").strip()
                description = body_json.get("description", "").strip() or title
                use_ai = bool(body_json.get("use_ai", True))
                if not title:
                    self.send_json({"success": False, "error": "Spec title is required"}, 400)
                    return
                repo_map = generate_repo_map(server_instance.workspace_root, max_chars=1800).get("map", "")
                provider = server_instance.provider if use_ai else None
                res = server_instance.spec_manager.generate_spec_with_provider(
                    title=title,
                    description=description,
                    provider=provider,
                    repo_map=repo_map
                )
                self.send_json(res)
                return

            if path == "/api/specs/save":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                slug = body_json.get("slug", "")
                stage = body_json.get("stage", "")
                content = body_json.get("content", "")
                res = server_instance.spec_manager.save_spec_file(slug, stage, content)
                self.send_json(res, 200 if res.get("success") else 400)
                return

            if path == "/api/specs/toggle-task":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                slug = _as_str(body_json.get("slug", ""))
                line_index = _safe_int(body_json.get("line_index", -1), -1)
                completed = body_json.get("completed")
                res = server_instance.spec_manager.toggle_task(slug, line_index, completed=completed)
                self.send_json(res, 200 if res.get("success") else 400)
                return

            if path == "/api/specs/run-task":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                slug = _as_str(body_json.get("slug", ""))
                line_index = _safe_int(body_json.get("line_index", -1), -1)
                spec_data = server_instance.spec_manager.get_spec(slug)
                if not spec_data.get("success"):
                    self.send_json(spec_data, 404)
                    return
                task_item = next((t for t in spec_data.get("parsed_tasks", []) if t["line_index"] == line_index), None)
                if not task_item:
                    self.send_json({"success": False, "error": "Task item not found"}, 404)
                    return

                full_prompt = server_instance.spec_manager.build_task_prompt(slug, task_item["text"])
                with server_instance._exec_lock:
                    if server_instance._exec_active or server_instance.agent.is_running or server_instance.repair_runner.is_running:
                        self.send_json({"success": False, "error": "Agent is already running"}, 409)
                        return
                    server_instance._exec_active = True

                    def _run_spec_task():
                        try:
                            server_instance.agent.run(full_prompt)
                            if not getattr(server_instance.agent, "_stop_requested", False):
                                server_instance.spec_manager.toggle_task(slug, line_index, completed=True)
                                server_instance.broadcast_event({
                                    "type": "spec_task_completed",
                                    "data": {"slug": slug, "line_index": line_index}
                                })
                        finally:
                            with server_instance._exec_lock:
                                server_instance._exec_active = False

                    threading.Thread(target=_run_spec_task, daemon=True).start()
                self.send_json({"success": True, "message": "Spec task started", "task": task_item["text"]})
                return

            if path == "/api/specs/autopilot":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                slug = _as_str(body_json.get("slug", ""))
                max_tasks = _safe_int(body_json.get("max_tasks", 5), 5, 1, 20)
                pending = server_instance.spec_manager.get_pending_tasks(slug)
                if not pending:
                    spec_chk = server_instance.spec_manager.get_spec(slug)
                    if not spec_chk.get("success"):
                        self.send_json(spec_chk, 404)
                    else:
                        self.send_json({"success": True, "completed": 0, "message": "All spec tasks are already completed."})
                    return

                tasks_to_run = pending[:max_tasks]
                with server_instance._exec_lock:
                    if server_instance._exec_active or server_instance.agent.is_running or server_instance.repair_runner.is_running:
                        self.send_json({"success": False, "error": "Agent is already running"}, 409)
                        return
                    server_instance._exec_active = True

                    def _run_autopilot():
                        completed_cnt = 0
                        try:
                            for idx_run, item in enumerate(tasks_to_run, start=1):
                                if getattr(server_instance.agent, "_stop_requested", False):
                                    break
                                server_instance.broadcast_event({
                                    "type": "spec_autopilot_progress",
                                    "data": {
                                        "slug": slug,
                                        "index": idx_run,
                                        "total": len(tasks_to_run),
                                        "task": item["text"],
                                    },
                                })
                                prompt_txt = server_instance.spec_manager.build_task_prompt(slug, item["text"])
                                server_instance.agent.run(prompt_txt)
                                if getattr(server_instance.agent, "_stop_requested", False):
                                    break
                                server_instance.spec_manager.toggle_task(slug, item["line_index"], completed=True)
                                completed_cnt += 1
                                server_instance.broadcast_event({
                                    "type": "spec_task_completed",
                                    "data": {"slug": slug, "line_index": item["line_index"], "autopilot": True}
                                })
                            server_instance.broadcast_event({
                                "type": "spec_autopilot_finished",
                                "data": {"slug": slug, "completed": completed_cnt, "total": len(tasks_to_run)}
                            })
                        finally:
                            with server_instance._exec_lock:
                                server_instance._exec_active = False

                    threading.Thread(target=_run_autopilot, daemon=True).start()
                self.send_json({
                    "success": True,
                    "message": f"Spec Autopilot started ({len(tasks_to_run)} pending task(s))",
                    "queued_tasks": len(tasks_to_run),
                })
                return

            # 28. Event-Driven Agent Hooks Endpoints
            if path == "/api/hooks":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                hooks_list = body_json.get("hooks", [])
                res = server_instance.hook_manager.save_hooks(hooks_list)
                self.send_json(res)
                return

            if path == "/api/hooks/test":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                event_name = body_json.get("event", "on_file_save")
                file_path = body_json.get("file", "main.py")
                results = server_instance.hook_manager.trigger_event(event_name, file_path=file_path)
                self.send_json({"success": True, "results": results})
                return

            # 29. Model Context Protocol (MCP) Endpoints
            if path == "/api/mcp":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                cfg_obj = body_json.get("config")
                if not isinstance(cfg_obj, dict):
                    self.send_json({"success": False, "error": "Invalid config JSON object"}, 400)
                    return
                res = server_instance.mcp_manager.save_config(cfg_obj)
                self.send_json(res, 200 if res.get("success") else 400)
                return

            if path == "/api/mcp/reload":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                res = server_instance.mcp_manager.reload_servers()
                self.send_json(res)
                return

            # 30. Skills Engine: Create Custom Skill (.gemini/skills/<slug>/SKILL.md)
            if path == "/api/skills/create":
                if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                    self.send_json({"success": False, "error": "No active workspace is open"}, 400)
                    return
                slug = body_json.get("slug", "").strip()
                name = body_json.get("name", "").strip() or slug
                desc = body_json.get("description", "").strip()
                inst = body_json.get("instructions", "").strip()
                cat = body_json.get("category", "Custom")
                if not slug or not inst:
                    self.send_json({"success": False, "error": "Slug and instructions are required"}, 400)
                    return
                res = server_instance.skill_manager.create_custom_skill(
                    slug=slug, name=name, description=desc, instructions=inst, category=cat
                )
                self.send_json(res)
                return

            # 31. Gemini Nano Banana Image Studio (Text-to-Image & Iterative Editing)
            if path == "/api/gemini/generate-image":
                prompt = (body_json.get("prompt") or "").strip()
                model = (body_json.get("model") or "gemini-nano-banana-2.1").strip()
                aspect_ratio = (body_json.get("aspect_ratio") or "1:1").strip()
                image_size = (body_json.get("image_size") or "1K").strip()
                output_path = (body_json.get("output_path") or "").strip()
                previous_interaction_id = (body_json.get("previous_interaction_id") or "").strip() or None
                ref_rel = (body_json.get("reference_image_path") or "").strip() or None

                if not prompt:
                    self.send_json({"success": False, "error": "Prompt is required"}, 400)
                    return

                api_key = ""
                if hasattr(server_instance.provider, "api_keys") and getattr(server_instance.provider, "api_keys", None):
                    api_key = "\n".join(server_instance.provider.api_keys)
                elif hasattr(server_instance.provider, "api_key"):
                    api_key = getattr(server_instance.provider, "api_key", "") or ""
                if not api_key:
                    cfg = load_config()
                    api_key = cfg.get("gemini_api_key", "") or os.environ.get("GEMINI_API_KEY", "")

                ws_root = server_instance.workspace_root
                ref_path_obj: Optional[Path] = None
                if ref_rel:
                    if not ws_root or not Path(ws_root).is_dir():
                        self.send_json({"success": False, "error": "Active workspace required for reference_image_path"}, 400)
                        return
                    try:
                        ref_path_obj = resolve_path(ref_rel, ws_root, allow_absolute=False)
                    except PermissionError as pe:
                        self.send_json({"success": False, "error": str(pe)}, 403)
                        return

                target_path_obj: Optional[Path] = None
                if ws_root and Path(ws_root).is_dir():
                    rel_out = output_path or f"assets/gemini_{int(time.time())}.png"
                    try:
                        target_path_obj = resolve_path(rel_out, ws_root, allow_absolute=False)
                    except PermissionError as pe:
                        self.send_json({"success": False, "error": str(pe)}, 403)
                        return

                gen_res = generate_gemini_image(
                    api_key=api_key,
                    prompt=prompt,
                    model=model,
                    aspect_ratio=aspect_ratio,
                    image_size=image_size,
                    output_path=str(target_path_obj) if target_path_obj else output_path or "generated.png",
                    previous_interaction_id=previous_interaction_id,
                    reference_image_path=ref_path_obj,
                )
                if not gen_res.get("success"):
                    self.send_json(gen_res, 400)
                    return

                saved_rel = ""
                image_url = ""
                if target_path_obj is not None:
                    target_path_obj.parent.mkdir(parents=True, exist_ok=True)
                    target_path_obj.write_bytes(gen_res["image_bytes"])
                    try:
                        saved_rel = str(target_path_obj.relative_to(Path(ws_root).resolve())).replace("\\", "/")
                    except ValueError:
                        saved_rel = output_path.replace("\\", "/")
                    image_url = f"/api/workspace/raw-image?path={urllib.parse.quote(saved_rel)}"

                    server_instance.broadcast_event({
                        "type": "artifact",
                        "timestamp": time.time(),
                        "data": {
                            "title": f"Image: {saved_rel}",
                            "type": "image",
                            "path": saved_rel,
                            "mime_type": gen_res.get("mime_type", "image/png"),
                            "model": gen_res.get("model", model),
                            "aspect_ratio": gen_res.get("aspect_ratio", aspect_ratio),
                            "image_size": gen_res.get("image_size", image_size),
                            "interaction_id": gen_res.get("interaction_id"),
                            "image_url": image_url,
                            "content": f"Generated with {gen_res.get('model', model)}",
                        }
                    })

                mime_out = gen_res.get("mime_type", "image/png")
                data_url = f"data:{mime_out};base64,{gen_res['image_b64']}"
                self.send_json({
                    "success": True,
                    "path": str(target_path_obj) if target_path_obj else "",
                    "relative_path": saved_rel,
                    "mime_type": mime_out,
                    "model": gen_res.get("model", model),
                    "aspect_ratio": gen_res.get("aspect_ratio", aspect_ratio),
                    "image_size": gen_res.get("image_size", image_size),
                    "interaction_id": gen_res.get("interaction_id"),
                    "image_url": image_url or data_url,
                    "data_url": data_url,
                    "bytes_written": len(gen_res["image_bytes"]),
                    "text": gen_res.get("text", ""),
                })
                return

            self.send_json({"error": "Endpoint not found"}, 404)

        def send_json(self, data: Any, status: int = 200):
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_cors_headers()
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def serve_static(self, path: str):
            if path == "/" or path == "":
                path = "/index.html"

            clean_path = urllib.parse.unquote(path.lstrip("/"))
            try:
                static_root = server_instance.static_dir.resolve()
                file_path = (static_root / clean_path).resolve()
                file_path.relative_to(static_root)
            except (ValueError, OSError):
                file_path = server_instance.static_dir / "index.html"

            if not file_path.exists() or not file_path.is_file():
                asset_exts = {".js", ".css", ".map", ".png", ".svg", ".ico", ".jpg", ".jpeg", ".webp", ".woff", ".woff2", ".ttf", ".json"}
                if Path(clean_path).suffix.lower() in asset_exts:
                    self.send_response(404)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(b"404 Not Found")
                    return
                file_path = server_instance.static_dir / "index.html"

            if not file_path.exists():
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"404 Not Found")
                return

            mime_type, _ = mimetypes.guess_type(str(file_path))
            suffix = file_path.suffix.lower()
            if suffix == ".js":
                mime_type = "application/javascript; charset=utf-8"
            elif suffix == ".css":
                mime_type = "text/css; charset=utf-8"
            elif suffix == ".svg":
                mime_type = "image/svg+xml"
            mime_type = mime_type or "application/octet-stream"

            with open(file_path, "rb") as f:
                content = f.read()

            if file_path.name == "index.html":
                try:
                    html_text = content.decode("utf-8", errors="replace")
                    esc_token = html.escape(getattr(server_instance, "ide_token", "") or "", quote=True)
                    auth_flag = "1" if getattr(server_instance, "require_ide_token", False) else "0"
                    meta_block = (
                        f'  <meta name="gemcode-ide-token" content="{esc_token}">\n'
                        f'  <meta name="gemcode-ide-auth-required" content="{auth_flag}">\n'
                    )
                    if "</head>" in html_text:
                        html_text = html_text.replace("</head>", meta_block + "</head>", 1)
                    else:
                        html_text = meta_block + html_text
                    content = html_text.encode("utf-8")
                except Exception:
                    pass

            compressible_exts = {".html", ".js", ".css", ".svg", ".json", ".map", ".txt"}
            accept_enc = (self.headers.get("Accept-Encoding") or "").lower()
            use_gzip = suffix in compressible_exts and len(content) >= 1024 and "gzip" in accept_enc
            etag = f'"{hashlib.sha256(content).hexdigest()[:16]}{"-gz" if use_gzip else ""}"'
            cache_ctrl = "public, max-age=86400" if (clean_path.startswith("vendor/") or clean_path == "css/tailwind.min.css") else "no-cache"

            if_none_match = (self.headers.get("If-None-Match") or "").strip()
            if if_none_match and (if_none_match == "*" or etag in [t.strip() for t in if_none_match.split(",")]):
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", cache_ctrl)
                self.send_header("Vary", "Accept-Encoding")
                self.end_headers()
                return

            payload = gzip.compress(content, compresslevel=5) if use_gzip else content

            self.send_response(200)
            self.send_header("Content-Type", mime_type)
            self.send_header("ETag", etag)
            self.send_header("Vary", "Accept-Encoding")
            if use_gzip:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(payload)))
            if file_path.name == "index.html" and getattr(server_instance, "require_ide_token", False):
                tok = getattr(server_instance, "ide_token", "") or ""
                if tok:
                    self.send_header("Set-Cookie", f"gemcode_ide_token={tok}; Path=/; HttpOnly; SameSite=Strict")
            self.send_header("Cache-Control", cache_ctrl)
            self.end_headers()
            self.wfile.write(payload)

        def serve_workspace_preview(self, path: str):
            """Serves workspace files directly for Live Browser Preview."""
            rel_path = path[len("/preview"):].lstrip("/")
            if not rel_path or rel_path == "":
                rel_path = "index.html"

            # Parse query parameters or hash off if present
            if "?" in rel_path:
                rel_path = rel_path.split("?", 1)[0]
            if "#" in rel_path:
                rel_path = rel_path.split("#", 1)[0]

            rel_path = urllib.parse.unquote(rel_path)

            if not server_instance.workspace_root or not Path(server_instance.workspace_root).is_dir():
                if rel_path in ["index.html", ""]:
                    welcome_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Live Web Preview</title>
  <style>
    body { margin: 0; background-color: #000000; color: #a1a1aa; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; display: flex; align-items: center; justify-content: center; height: 100vh; text-align: center; }
    .card { max-width: 440px; padding: 2.2rem; border-radius: 12px; background: #09090b; border: 1px solid #1f1f23; box-shadow: 0 16px 40px rgba(0, 0, 0, 0.8); }
    h2 { color: #f4f4f5; font-size: 1.15rem; margin-top: 0; font-weight: 600; }
    p { font-size: 0.82rem; line-height: 1.6; color: #71717a; margin-bottom: 0; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Live Web Browser Preview</h2>
    <p>Belum ada workspace yang dibuka. Buka proyek atau masukkan URL server lokal pada address bar di atas.</p>
  </div>
</body>
</html>"""
                    encoded = welcome_html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(encoded)))
                    self.send_cors_headers()
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    self.wfile.write(encoded)
                    return
                self.send_response(404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<h3>404 Preview Unavailable</h3><p>No active workspace is open.</p>")
                return

            ws_root = Path(server_instance.workspace_root).resolve()
            try:
                target_path = (ws_root / rel_path).resolve()
                rel_parts = target_path.relative_to(ws_root).parts
            except (ValueError, OSError):
                self.send_response(403)
                self.end_headers()
                self.wfile.write(b"403 Forbidden: Invalid or path outside workspace")
                return

            # Block direct preview exposure of secrets/internal repo config (.env*, .git/, .gemini/, .specs/)
            if any(
                part.lower().startswith(".env")
                or part.lower() in {".git", ".gemini", ".specs"}
                for part in rel_parts
            ):
                self.send_response(403)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"403 Forbidden: Restricted workspace path")
                return

            try:
                if target_path.is_dir():
                    idx_path = target_path / "index.html"
                    if idx_path.exists() and idx_path.is_file():
                        target_path = idx_path
                    else:
                        self.send_response(404)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.end_headers()
                        safe_rel = html.escape(rel_path)
                        self.wfile.write(f"<h3>404 Directory Index Missing</h3><p>Directory <code>{safe_rel}</code> does not have an index.html file.</p>".encode("utf-8"))
                        return

                if not target_path.exists() or not target_path.is_file():
                    if rel_path in ["index.html", ""]:
                        welcome_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Live Web Preview</title>
  <style>
    body { margin: 0; background-color: #000000; color: #a1a1aa; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; display: flex; align-items: center; justify-content: center; height: 100vh; text-align: center; }
    .card { max-width: 440px; padding: 2.2rem; border-radius: 12px; background: #09090b; border: 1px solid #1f1f23; box-shadow: 0 16px 40px rgba(0, 0, 0, 0.8); }
    .icon { font-size: 2.2rem; margin-bottom: 0.75rem; }
    h2 { color: #f4f4f5; font-size: 1.15rem; margin-top: 0; font-weight: 600; }
    p { font-size: 0.82rem; line-height: 1.6; color: #71717a; margin-bottom: 0; }
    code { background: #18181b; padding: 2px 6px; border-radius: 4px; font-family: monospace; color: #818cf8; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Live Web Browser Preview</h2>
    <p>Belum ada <code>index.html</code> di ruang kerja ini. Minta Agent membuat halaman web atau masukkan URL server lokal (seperti <code>http://localhost:3000</code>) pada address bar di atas.</p>
  </div>
</body>
</html>"""
                        self.send_response(200)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Content-Length", str(len(welcome_html.encode("utf-8"))))
                        self.send_cors_headers()
                        self.send_header("Cache-Control", "no-cache")
                        self.end_headers()
                        self.wfile.write(welcome_html.encode("utf-8"))
                        return

                    self.send_response(404)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    safe_rel = html.escape(rel_path)
                    self.wfile.write(f"<h3>404 Preview Not Found</h3><p>File <code>{safe_rel}</code> not found in workspace.</p>".encode("utf-8"))
                    return
            except (OSError, ValueError):
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                safe_rel = html.escape(rel_path)
                self.wfile.write(f"<h3>400 Bad Request</h3><p>Invalid path syntax: <code>{safe_rel}</code></p>".encode("utf-8"))
                return

            mime_type, _ = mimetypes.guess_type(str(target_path))
            mime_type = mime_type or "application/octet-stream"
            if mime_type.startswith("text/") or mime_type in ["application/javascript", "application/json"]:
                mime_type += "; charset=utf-8"

            try:
                with open(target_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", mime_type)
                self.send_header("Content-Length", str(len(content)))
                self.send_cors_headers()
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.end_headers()
                self.wfile.write(content)
            except Exception as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"500 Internal Error: {e}".encode("utf-8"))

    return RequestHandler


class _GemCodeHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer tuned for Windows excluded-port safety and daemon workers."""

    allow_reuse_address = os.name != "nt"
    daemon_threads = True


def _create_http_server_with_fallback(host: str, preferred_port: int, handler_cls) -> Tuple[ThreadingHTTPServer, int]:
    """Bind preferred port or fall back cleanly on WinError 10013 / EADDRINUSE."""
    if preferred_port == 0:
        candidates = [0]
    else:
        raw_candidates = [preferred_port]
        raw_candidates.extend(preferred_port + offset for offset in range(2, 22, 2))
        raw_candidates.extend([18765, 28765, 38765, 48765, 0])
        candidates = []
        seen = set()
        for cand in raw_candidates:
            if cand == 0 or (1 <= cand <= 65535 and cand not in seen):
                seen.add(cand)
                candidates.append(cand)

    last_err: Optional[OSError] = None
    for cand in candidates:
        try:
            httpd = _GemCodeHTTPServer((host, cand), handler_cls)
            actual_port = int(httpd.server_address[1])
            return httpd, actual_port
        except OSError as exc:
            last_err = exc
            continue
    if last_err is not None:
        raise last_err
    raise OSError(f"Unable to bind HTTP server on {host}:{preferred_port}")


def start_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    workspace_override: Optional[str] = None,
    require_ide_token: bool = True,
    ide_token: Optional[str] = None,
) -> GemCodeServer:
    server = GemCodeServer(
        host=host,
        port=port,
        workspace_override=workspace_override,
        require_ide_token=require_ide_token,
        ide_token=ide_token,
    )
    handler_cls = create_handler_class(server)
    httpd, actual_port = _create_http_server_with_fallback(host, port, handler_cls)
    httpd.daemon_threads = True
    server.port = actual_port
    server.httpd = httpd

    if port and actual_port != port:
        print(f"[Notice] Port {port} unavailable/restricted by OS; switched GemCode Server to http://{host}:{actual_port}")

    # Start ConPTY WebSocket server on actual_port + 1 (with built-in fallback)
    pty_port = actual_port + 1
    try:
        server.pty_server = start_pty_server(
            host=host,
            port=pty_port,
            workspace_root=server.workspace_root,
            expected_token=(server.ide_token if require_ide_token else ""),
        )
        pty_port = int(getattr(server.pty_server, "port", pty_port) or pty_port)
    except Exception as e:
        print(f"[Notice] PTY server startup skipped: {e}")

    def serve_forever():
        print(f"[GemCode] Server running on http://{host}:{actual_port}")
        print(f"[GemCode] PTY Terminal running on ws://{host}:{pty_port}")
        httpd.serve_forever()

    thread = threading.Thread(target=serve_forever, daemon=True)
    thread.start()
    return server
