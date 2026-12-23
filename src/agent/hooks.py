"""
Event-Driven Agent Hooks Manager (.gemini/hooks.json).
Automatically triggers user-defined shell actions when workspace events occur:
  - on_file_save: Triggered when a file is saved or modified by the agent/editor
  - on_agent_finish: Triggered after an autonomous agent turn completes
"""

import fnmatch
import json
import os
import shlex
import subprocess
import time
import uuid
from pathlib import Path
from typing import Dict, Any, List, Optional, Callable


class HookManager:
    def __init__(self, workspace_root: str = ".", event_callback: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.workspace_root = Path(workspace_root).resolve()
        self.event_callback = event_callback or (lambda evt: None)

    @property
    def hooks_file(self) -> Path:
        return self.workspace_root / ".gemini" / "hooks.json"

    def set_workspace(self, workspace_root: str):
        self.workspace_root = Path(workspace_root).resolve()

    def load_hooks(self) -> List[Dict[str, Any]]:
        if not self.hooks_file.exists():
            return []
        try:
            data = json.loads(self.hooks_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("hooks"), list):
                return data["hooks"]
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def save_hooks(self, hooks: List[Dict[str, Any]]) -> Dict[str, Any]:
        self.hooks_file.parent.mkdir(parents=True, exist_ok=True)
        normalized = []
        for h in hooks:
            if not isinstance(h, dict):
                continue
            normalized.append({
                "id": str(h.get("id") or f"hook_{uuid.uuid4().hex[:6]}"),
                "name": str(h.get("name") or "Untitled Hook").strip(),
                "event": str(h.get("event") or "on_file_save"),
                "pattern": str(h.get("pattern") or "*").strip(),
                "command": str(h.get("command") or "").strip(),
                "enabled": bool(h.get("enabled", True)),
            })
        payload = {"hooks": normalized}
        self.hooks_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return {"success": True, "hooks": normalized, "path": ".gemini/hooks.json"}

    def _matches_pattern(self, file_path: str, pattern: str) -> bool:
        if not pattern or pattern == "*":
            return True
        norm_path = (file_path or "").replace("\\", "/")
        basename = norm_path.split("/")[-1]
        for pat in [p.strip() for p in pattern.split(",") if p.strip()]:
            if fnmatch.fnmatch(norm_path, pat) or fnmatch.fnmatch(basename, pat):
                return True
        return False

    def trigger_event(self, event_name: str, file_path: str = "", timeout_seconds: int = 20) -> List[Dict[str, Any]]:
        """Executes all enabled hooks matching `event_name` (and `pattern` for file events)."""
        if not self.workspace_root or not self.workspace_root.is_dir():
            return []

        hooks = self.load_hooks()
        results: List[Dict[str, Any]] = []
        for idx_h, h in enumerate(hooks):
            if not h.get("enabled", True):
                continue
            if h.get("event") != event_name:
                continue
            if event_name == "on_file_save" and file_path:
                if not self._matches_pattern(file_path, h.get("pattern", "*")):
                    continue

            raw_cmd = h.get("command", "").strip()
            if not raw_cmd:
                continue

            safe_file = file_path.replace("\r", "").replace("\n", "").replace("\x00", "")
            proc_env = os.environ.copy()
            if safe_file:
                proc_env["GEMCODE_FILE"] = safe_file

            if "{{file}}" in raw_cmd:
                # Reject dangerous cmd metacharacters inside {{file}} substitutions and pass safely
                clean_sub = re.sub(r'["&|<>^%`$;!]', "", safe_file)
                if os.name == "nt":
                    quoted_file = f'"{os.path.normpath(clean_sub)}"' if clean_sub else ""
                else:
                    quoted_file = shlex.quote(clean_sub) if clean_sub else ""
                cmd = raw_cmd.replace("{{file}}", quoted_file)
            else:
                cmd = raw_cmd

            t0 = time.time()
            try:
                proc = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=str(self.workspace_root),
                    env=proc_env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_seconds,
                )
                out_text = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[:2000]
                res = {
                    "id": h.get("id") or f"hook_{idx_h}",
                    "name": h.get("name") or "Hook",
                    "event": event_name,
                    "file": safe_file,
                    "command": cmd,
                    "success": proc.returncode == 0,
                    "returncode": proc.returncode,
                    "output": out_text,
                    "duration_ms": int((time.time() - t0) * 1000),
                }
            except Exception as ex:
                res = {
                    "id": h.get("id") or f"hook_{idx_h}",
                    "name": h.get("name") or "Hook",
                    "event": event_name,
                    "file": safe_file,
                    "command": cmd,
                    "success": False,
                    "returncode": -1,
                    "output": str(ex),
                    "duration_ms": int((time.time() - t0) * 1000),
                }

            results.append(res)
            self.event_callback({
                "type": "hook_executed",
                "timestamp": time.time(),
                "data": res,
            })
        return results
