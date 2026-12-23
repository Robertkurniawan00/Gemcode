"""
Agent Core Engine - ReAct Orchestrator with Interactive Approvals.
Coordinates model streaming, tool execution, multi-turn reasoning loops,
GUI event notifications, and human-in-the-loop permission checks.
"""

import inspect
import json
import logging
import re
import time
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Any, Optional, Callable, List
from ..providers.rtk import apply_rtk_to_contents
from .memory import ConversationMemory, load_project_memory
from .prompts import COMPACT_SYSTEM_INSTRUCTION, STUDIO_SYSTEM_INSTRUCTION, filter_scoped_rules
from .repomap import generate_repo_map
from .tools import (
    TOOL_DECLARATIONS,
    read_file,
    write_file,
    make_directory,
    edit_file,
    run_command,
    execute_code,
    list_directory,
    search_code,
    search_web,
    fetch_url,
    deep_research_web,
    generate_image_asset,
)
from .checkpoints import CheckpointManager
from ..providers.base import BaseLLMProvider


class AgentEngine:
    def __init__(
        self,
        provider: BaseLLMProvider,
        workspace_root: str = ".",
        auto_approve_commands: bool = False,
        auto_approve_edits: bool = False,
        event_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        mcp_manager: Optional[Any] = None,
        hook_manager: Optional[Any] = None,
        skill_manager: Optional[Any] = None,
    ):
        self.provider = provider
        self.workspace_root = workspace_root
        self.auto_approve_commands = auto_approve_commands
        self.auto_approve_edits = auto_approve_edits
        self.event_callback = event_callback or (lambda evt: None)
        self.mcp_manager = mcp_manager
        self.hook_manager = hook_manager
        self.skill_manager = skill_manager
        self.language = "id"
        self.default_max_steps = 25
        self.command_timeout_seconds = 60
        self.custom_system_prompt = ""
        self.strict_grounding = True
        self.execution_policy = "default"
        self.rtk_enabled = True
        self.rtk_max_tool_chars = 6000
        self.credit_saver_mode = "balanced"  # 'off', 'balanced', 'ultra'
        self._turn_read_cache: Dict[tuple, Dict[str, Any]] = {}
        self._turn_repomap_cache: Optional[str] = None
        self._turn_slash_active: bool = False
        self.credit_saver_totals: Dict[str, int] = {
            "tokens_saved": 0,
            "chars_saved": 0,
            "cache_hits": 0,
            "evicted_outputs": 0,
            "auto_compactions": 0,
        }
        self.memory = ConversationMemory()
        self.is_running = False
        self._stop_requested = False
        self._turn_auto_approve_edits = False
        self._turn_auto_approve_commands = False
        
        # Pending approval events mapping: request_id -> {"event": threading.Event, "approved": bool}
        self.pending_approvals: Dict[str, Dict[str, Any]] = {}
        self._approval_lock = threading.Lock()
        self._steering_lock = threading.Lock()
        self._steering_queue: List[Dict[str, Any]] = []

        # Time Machine Checkpoints for 1-Click Rollback
        self.checkpoint_manager = CheckpointManager(workspace_root=self.workspace_root)
        self.checkpoints: list = []
        self._turn_history: List[Dict[str, Any]] = []
        self._current_checkpoint: Optional[Dict[str, Any]] = None
        self.current_milestones: List[Dict[str, Any]] = []

    def _snapshot_dir_before_create(self, raw_dir_path: str):
        """Record newly created directories (including intermediate parents) for turn undo."""
        if not raw_dir_path or not self._current_checkpoint:
            return
        try:
            p = Path(raw_dir_path)
            if p.is_absolute():
                target = p
            elif self.workspace_root and str(self.workspace_root).strip():
                target = Path(self.workspace_root) / raw_dir_path
            else:
                return
            ws_res = Path(self.workspace_root).resolve() if (self.workspace_root and str(self.workspace_root).strip()) else None
            # Walk up to workspace root or first existing ancestor
            to_check = []
            cur = target
            for _ in range(16):
                if cur.exists():
                    break
                if ws_res and cur == ws_res:
                    break
                if len(cur.parts) <= 1:
                    break
                to_check.append(cur)
                cur = cur.parent
            # Store from shallowest to deepest so reverse() removes leaf first
            for d in reversed(to_check):
                d_str = str(d)
                if ws_res:
                    try:
                        d_str = str(d.resolve().relative_to(ws_res))
                    except Exception:
                        pass
                created = self._current_checkpoint.setdefault("created_dirs", [])
                if d_str not in created:
                    created.append(d_str)
        except Exception:
            pass

    def set_workspace(self, root: str):
        self.workspace_root = root
        if hasattr(self, "checkpoint_manager"):
            self.checkpoint_manager.set_workspace(root)

    def queue_steering_prompt(self, prompt: str, images: Optional[List[Dict[str, str]]] = None) -> int:
        """Queues a mid-run steering / follow-up user message while the agent loop is active."""
        clean_prompt = str(prompt or "").strip()
        if not clean_prompt and not images:
            return 0
        with self._steering_lock:
            self._steering_queue.append({
                "prompt": clean_prompt,
                "images": list(images) if images else [],
            })
            qlen = len(self._steering_queue)
        self.emit("steering_queued", {"prompt": clean_prompt, "queue_length": qlen})
        return qlen

    def _apply_queued_steering(self, step: int) -> bool:
        """Applies queued steering messages into conversation memory if any are waiting."""
        with self._steering_lock:
            if not self._steering_queue:
                return False
            pending = list(self._steering_queue)
            self._steering_queue.clear()
        for item in pending:
            p = item.get("prompt", "")
            imgs = item.get("images") or None
            if p or imgs:
                self.memory.add_user_message(f"[STEERING UPDATE]: {p}" if p else "[STEERING UPDATE]", images=imgs)
                self.emit("steering_applied", {"prompt": p, "step": step, "count": len(pending)})
        return bool(pending)

    _PARALLEL_READ_ONLY_TOOLS = frozenset({"read_file", "list_directory", "search_code", "search_web", "fetch_url", "deep_research_web"})

    @staticmethod
    def _determine_corp_phase(
        step: int,
        user_prompt: str,
        executed_tools_count: int,
        mutating_or_exec_count: int,
    ) -> Dict[str, str]:
        """Determines the active Mini-Corporation division, role_hint, and complexity_hint for routing & telemetry."""
        p_low = (user_prompt or "").lower()
        is_research = any(k in p_low for k in ("research", "cari di internet", "jelajahi", "doc", "benchmark", "web", "cari tau", "analisa"))
        is_plan_arch = any(k in p_low for k in ("/plan", "/architect", "/spec", "/grill-me", "/boost", "arsitektur", "design"))
        if is_plan_arch and step == 1:
            return {"department": "Architecture & Planning Desk", "role_hint": "planner", "complexity_hint": "high"}
        if is_research and executed_tools_count == 0:
            return {"department": "Web & Repo Research Desk", "role_hint": "researcher", "complexity_hint": "medium"}
        if step == 1 and executed_tools_count == 0:
            return {"department": "Recon & Triage Desk", "role_hint": "coder", "complexity_hint": "medium"}
        if mutating_or_exec_count > 0:
            return {"department": "Implementation & QA Desk", "role_hint": "reviewer" if step >= 4 else "coder", "complexity_hint": "high" if step >= 4 else "medium"}
        return {"department": "Engineering Desk", "role_hint": "coder", "complexity_hint": "medium"}

    def _canonical_ckpt_key(self, raw_path: str) -> str:
        raw = str(raw_path or "").strip()
        if not raw:
            return ""
        try:
            p = Path(raw)
            ws = Path(self.workspace_root).resolve() if (self.workspace_root and str(self.workspace_root).strip()) else None
            resolved = p.resolve() if p.is_absolute() else ((ws / p).resolve() if ws else p)
            if ws and resolved.is_relative_to(ws):
                return str(resolved.relative_to(ws)).replace("\\", "/")
            return str(resolved)
        except Exception:
            return raw.replace("\\", "/")

    def _snapshot_file_before_edit(self, rel_path: str):
        if not rel_path or not self._current_checkpoint:
            return
        ckpt_key = self._canonical_ckpt_key(rel_path)
        if not ckpt_key or ckpt_key in self._current_checkpoint["files"]:
            return
        try:
            p = Path(rel_path)
            if p.is_absolute():
                target = p
            elif self.workspace_root and str(self.workspace_root).strip():
                target = Path(self.workspace_root) / rel_path
            else:
                return
            if target.exists() and target.is_file():
                if target.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".pdf", ".zip", ".exe", ".dll"}:
                    self._current_checkpoint["files"][ckpt_key] = target.read_bytes()
                    return
                with open(target, "r", encoding="utf-8", errors="replace", newline="") as rf:
                    self._current_checkpoint["files"][ckpt_key] = rf.read()
            else:
                self._current_checkpoint["files"][ckpt_key] = None
        except Exception:
            self._current_checkpoint["files"][ckpt_key] = None

    def rollback_checkpoint(self, checkpoint_id: Optional[str] = None) -> Dict[str, Any]:
        """Restores all files modified during a specific turn/checkpoint to their pre-turn state."""
        # 1. Try persistent CheckpointManager
        if checkpoint_id and hasattr(self, "checkpoint_manager"):
            res = self.checkpoint_manager.rollback_checkpoint(checkpoint_id)
            if res.get("success"):
                self.emit("checkpoint_rolled_back", {
                    "checkpoint_id": checkpoint_id,
                    "restored_files": res.get("restored_files", []),
                    "deleted_files": res.get("deleted_files", []),
                    "removed_dirs": res.get("removed_dirs", []),
                })
                return res

        # 2. Fallback to in-memory checkpoint list
        if not self.checkpoints:
            return {"success": False, "error": "No checkpoints available to rollback"}

        target_ckpt = None
        if checkpoint_id:
            for ckpt in self.checkpoints:
                if ckpt["id"] == checkpoint_id:
                    target_ckpt = ckpt
                    break
        else:
            target_ckpt = self.checkpoints[-1]

        if not target_ckpt:
            return {"success": False, "error": f"Checkpoint '{checkpoint_id}' not found"}

        from pathlib import Path
        restored = []
        deleted = []
        removed_dirs = []
        for rel_path, orig_content in target_ckpt.get("files", {}).items():
            file_path = Path(rel_path) if Path(rel_path).is_absolute() else (Path(self.workspace_root) / rel_path)
            if orig_content is None:
                if file_path.exists():
                    try:
                        file_path.unlink()
                        deleted.append(rel_path)
                    except Exception:
                        pass
            else:
                try:
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    if isinstance(orig_content, (bytes, bytearray)):
                        file_path.write_bytes(bytes(orig_content))
                    else:
                        with open(file_path, "w", encoding="utf-8", newline="") as wf:
                            wf.write(str(orig_content))
                    restored.append(rel_path)
                except Exception:
                    pass

        for rel_dir in reversed(target_ckpt.get("created_dirs", [])):
            if not rel_dir:
                continue
            d_path = Path(rel_dir) if Path(rel_dir).is_absolute() else (Path(self.workspace_root) / rel_dir)
            if d_path.exists() and d_path.is_dir():
                try:
                    d_path.rmdir()
                    removed_dirs.append(rel_dir)
                except OSError:
                    pass

        self.emit("checkpoint_rolled_back", {
            "checkpoint_id": target_ckpt["id"],
            "restored_files": restored,
            "deleted_files": deleted,
            "removed_dirs": removed_dirs,
        })

        return {
            "success": True,
            "checkpoint_id": target_ckpt["id"],
            "restored": restored,
            "deleted": deleted,
            "restored_files": restored,
            "deleted_files": deleted,
            "removed_dirs": removed_dirs,
        }

    def undo_turn(self, checkpoint_id: Optional[str] = None) -> Dict[str, Any]:
        """Undo the latest (or specified) user command/turn: restores files, removes created dirs, and rewinds memory."""
        if self.is_running:
            return {"success": False, "error": "Cannot undo while agent is actively running. Stop execution first."}

        if not self._turn_history:
            return {"success": False, "error": "Tidak ada perintah yang dapat di-undo."}

        target_idx = len(self._turn_history) - 1
        if checkpoint_id:
            found_idx = next((i for i, t in enumerate(self._turn_history) if t.get("id") == checkpoint_id), -1)
            if found_idx == -1:
                return {"success": False, "error": f"Turn '{checkpoint_id}' tidak ditemukan pada riwayat sesi aktif."}
            target_idx = found_idx

        turns_to_undo = self._turn_history[target_idx:]
        target_turn = turns_to_undo[0]

        all_restored: List[str] = []
        all_deleted: List[str] = []
        all_removed_dirs: List[str] = []

        # Rewind newest turn back down to target turn so cascading file changes restore accurately
        for t in reversed(turns_to_undo):
            if t.get("files") or t.get("created_dirs"):
                rb = self.rollback_checkpoint(t["id"])
                if rb.get("success"):
                    all_restored.extend(rb.get("restored_files", rb.get("restored", [])))
                    all_deleted.extend(rb.get("deleted_files", rb.get("deleted", [])))
                    all_removed_dirs.extend(rb.get("removed_dirs", []))

        # Truncate conversation memory back before the undone prompt
        mem_idx = max(0, min(len(self.memory.messages), int(target_turn.get("memory_index", 0))))
        self.memory.messages = self.memory.messages[:mem_idx]

        undone_ids = {t["id"] for t in turns_to_undo}
        self._turn_history = self._turn_history[:target_idx]
        self.checkpoints = [c for c in self.checkpoints if c.get("id") not in undone_ids]

        result = {
            "success": True,
            "checkpoint_id": target_turn["id"],
            "undone_prompt": target_turn.get("raw_prompt", target_turn.get("prompt", "")),
            "undone_turns_count": len(turns_to_undo),
            "memory_length": len(self.memory.messages),
            "restored_files": list(dict.fromkeys(all_restored)),
            "deleted_files": list(dict.fromkeys(all_deleted)),
            "removed_dirs": list(dict.fromkeys(all_removed_dirs)),
            "can_undo": len(self._turn_history) > 0,
            "undo_count": len(self._turn_history),
        }
        self.emit("turn_undone", result)
        return result

    @staticmethod
    def _normalize_execution_policy(policy: Optional[str]) -> str:
        p = (policy or "default").strip().lower()
        mapping = {
            "request-review": "request-review",
            "strict": "request-review",
            "default": "default",
            "balanced": "default",
            "auto": "auto",
            "turbo": "turbo",
            "always-proceed": "turbo",
        }
        return mapping.get(p, "default")

    @staticmethod
    def _is_destructive_command(cmd: str) -> bool:
        c = (cmd or "").lower()
        destructive_patterns = [
            r"\brm\s+-[a-z]*[rf]",
            r"\brmdir\b",
            r"\bremove-item\b.*(-recurse|-force)",
            r"\bdel\s+/[sqf]",
            r"\bformat\b",
            r"\bshutdown\b",
            r"\bgit\s+reset\s+--hard\b",
            r"\bgit\s+clean\s+-[a-z]*[fd]",
            r"\bgit\s+push\s+.*(-f|--force)\b",
            r"(curl|wget|irm).*\|\s*(sh|bash|zsh|pwsh|powershell|iex)",
            r"\breg\s+delete\b",
            r"\bdiskpart\b",
        ]
        return any(re.search(pat, c) for pat in destructive_patterns)

    def _is_outside_workspace(self, tool_args: Dict[str, Any]) -> bool:
        raw = str(tool_args.get("path") or tool_args.get("output_path") or "").strip()
        if not raw:
            return False
        p = Path(raw)
        if not p.is_absolute():
            return False
        if not (self.workspace_root and str(self.workspace_root).strip()):
            return True
        try:
            ws = Path(self.workspace_root).resolve()
            return not p.resolve().is_relative_to(ws)
        except Exception:
            return True

    def _requires_approval(self, tool_name: str, tool_args: Dict[str, Any]) -> bool:
        if self._turn_auto_approve_commands and self._turn_auto_approve_edits:
            return False

        policy = self._normalize_execution_policy(getattr(self, "execution_policy", "default"))
        if policy == "turbo":
            return False

        mutating_tools = {"write_file", "edit_file", "make_directory", "generate_image"}
        exec_tools = {"run_command", "execute_code"}
        is_mcp = str(tool_name).startswith("mcp__")
        outside_ws = tool_name in mutating_tools and self._is_outside_workspace(tool_args)

        if not is_mcp and tool_name not in mutating_tools and tool_name not in exec_tools:
            return False

        if policy == "request-review":
            if (tool_name in exec_tools or is_mcp) and self._turn_auto_approve_commands:
                return False
            if tool_name in mutating_tools and self._turn_auto_approve_edits:
                return False
            return True

        if is_mcp:
            return not (self.auto_approve_commands or self._turn_auto_approve_commands)

        if policy == "auto":
            if tool_name in mutating_tools:
                if outside_ws:
                    return not (self.auto_approve_edits or self._turn_auto_approve_edits)
                return False
            if tool_name == "execute_code":
                return False
            # run_command: only require confirmation if command looks destructive
            cmd = str(tool_args.get("command", "") or "")
            return self._is_destructive_command(cmd) and not self._turn_auto_approve_commands

        # "default": Ask before sensitive operations (commands & unapproved file mutations)
        if tool_name in exec_tools:
            if tool_name == "run_command":
                cmd = str(tool_args.get("command", "") or "")
                if self._is_destructive_command(cmd):
                    return not self._turn_auto_approve_commands
            return not (self.auto_approve_commands or self._turn_auto_approve_commands)
        return not (self.auto_approve_edits or self._turn_auto_approve_edits)

    @staticmethod
    def _format_tool_milestone_title(tool_name: str, args: Dict[str, Any]) -> str:
        target = args.get("path") or args.get("output_path") or args.get("query") or args.get("url") or args.get("command") or args.get("language") or ""
        target_str = str(target).strip().splitlines()[0] if target else ""
        if len(target_str) > 48:
            target_str = target_str[:45] + "..."
        return f"{tool_name}({target_str})" if target_str else tool_name

    def _start_tool_milestone(self, tool_name: str, args: Dict[str, Any]):
        m = {
            "id": f"m_{len(self.current_milestones) + 1}",
            "title": self._format_tool_milestone_title(tool_name, args),
            "status": "in_progress",
        }
        self.current_milestones.append(m)
        self.emit("milestone_update", {"milestones": list(self.current_milestones)})

    def _finish_tool_milestone(self, succeeded: bool):
        if not self.current_milestones:
            return
        for m in reversed(self.current_milestones):
            if m.get("status") == "in_progress":
                m["status"] = "completed" if succeeded else "failed"
                self.emit("milestone_update", {"milestones": list(self.current_milestones)})
                break

    def emit(self, event_type: str, data: Dict[str, Any]):
        evt = {"type": event_type, "timestamp": time.time(), "data": data}
        self.event_callback(evt)

    def stop(self):
        self._stop_requested = True
        self.is_running = False
        self._turn_auto_approve_edits = False
        self._turn_auto_approve_commands = False
        # Unblock any pending approval waits
        with self._approval_lock:
            for req in self.pending_approvals.values():
                req["approved"] = False
                req["event"].set()
            self.pending_approvals.clear()
        self.emit("status", {"message": "Agent execution stopped by user."})

    def resolve_approval(self, request_id: str, approved: bool, allow_all_turn: bool = False) -> bool:
        with self._approval_lock:
            if request_id in self.pending_approvals:
                req = self.pending_approvals[request_id]
                req["approved"] = approved
                if approved and allow_all_turn:
                    tool_name = req.get("tool", "")
                    if tool_name in ["write_file", "edit_file", "make_directory", "generate_image"]:
                        self._turn_auto_approve_edits = True
                    elif tool_name in ["run_command", "execute_code"] or str(tool_name).startswith("mcp__"):
                        self._turn_auto_approve_commands = True
                req["event"].set()
                return True
        return False

    def request_approval(self, tool_name: str, args: Dict[str, Any]) -> bool:
        req_id = str(uuid.uuid4())[:8]
        wait_event = threading.Event()
        with self._approval_lock:
            self.pending_approvals[req_id] = {
                "event": wait_event,
                "approved": False,
                "tool": tool_name,
                "args": args
            }

        # Emit approval request to GUI
        self.emit("approval_required", {
            "request_id": req_id,
            "tool": tool_name,
            "args": args,
            "description": f"Tool '{tool_name}' requires confirmation before running."
        })

        # Wait up to 180 seconds for user action
        approved = False
        finished = wait_event.wait(timeout=180.0)
        if finished:
            with self._approval_lock:
                approved = self.pending_approvals.get(req_id, {}).get("approved", False)
                self.pending_approvals.pop(req_id, None)
        else:
            with self._approval_lock:
                self.pending_approvals.pop(req_id, None)
            self.emit("status", {"message": f"Approval timed out for tool '{tool_name}'."})

        return approved

    @staticmethod
    def _normalize_credit_saver_mode(mode: Optional[str]) -> str:
        val = str(mode or "balanced").strip().lower()
        return val if val in ("off", "balanced", "ultra") else "balanced"

    @staticmethod
    def _compact_tree_text(node: Dict[str, Any], indent: int = 0) -> str:
        if not isinstance(node, dict):
            return ""
        name = node.get("name") or node.get("path") or "."
        ntype = node.get("type")
        pad = "  " * indent
        if ntype == "directory":
            lines = [f"{pad}{name}/"]
            for ch in (node.get("children") or [])[:120]:
                sub = AgentEngine._compact_tree_text(ch, indent + 1)
                if sub:
                    lines.append(sub)
            return "\n".join(lines)
        size = node.get("size")
        size_s = f" ({size}B)" if isinstance(size, int) else ""
        return f"{pad}{name}{size_s}"

    def _select_tools_for_turn(self, user_prompt: str, saver_mode: str) -> List[Dict[str, Any]]:
        """In 'ultra' mode, omits rarely-used tool schemas unless prompt keywords indicate need."""
        if saver_mode != "ultra":
            all_tools = list(TOOL_DECLARATIONS)
            if self.mcp_manager:
                all_tools.extend(self.mcp_manager.get_tool_declarations())
            return all_tools

        p_low = (user_prompt or "").lower()
        core_names = {
            "read_file", "write_file", "edit_file", "make_directory",
            "list_directory", "search_code", "run_command", "execute_code",
        }
        allow_map = any(k in p_low for k in ("map", "arsitektur", "architecture", "struktur", "structure", "overview", "refactor"))
        allow_web = any(k in p_low for k in ("http", "url", "web", "docs", "dokumentasi", "search_web", "fetch", "cari online", "internet"))
        allow_img = any(k in p_low for k in ("image", "gambar", "logo", "icon", "mockup", "ilustrasi", "banner", "/imagine"))

        selected = []
        for decl in TOOL_DECLARATIONS:
            tname = decl.get("name", "")
            if tname in core_names:
                selected.append(decl)
            elif tname == "get_repo_map" and allow_map:
                selected.append(decl)
            elif tname in ("search_web", "fetch_url", "deep_research_web") and allow_web:
                selected.append(decl)
            elif tname == "generate_image" and allow_img:
                selected.append(decl)

        if self.mcp_manager and (any(k in p_low for k in ("mcp", "tool", "server", "/")) or getattr(self, "_turn_slash_active", False)):
            selected.extend(self.mcp_manager.get_tool_declarations())
        return selected

    def _format_tool_result_for_memory(self, tool_name: str, tool_result: Any) -> Any:
        """Strips UI-only blobs and compacts verbose tool structures before LLM memory storage."""
        if not isinstance(tool_result, dict):
            return tool_result
        cleaned = dict(tool_result)
        saver = self._normalize_credit_saver_mode(getattr(self, "credit_saver_mode", "balanced"))
        # Strip duplicate UI-only payloads that double token cost in LLM context
        for ui_only in ("raw_content", "original_content", "new_content"):
            if ui_only in cleaned:
                removed = len(str(cleaned.pop(ui_only) or ""))
                if removed > 0:
                    self.credit_saver_totals["chars_saved"] += removed
                    self.credit_saver_totals["tokens_saved"] += max(1, removed // 4)
        if saver != "off" and tool_name == "list_directory" and isinstance(cleaned.get("tree"), dict):
            tree_dict = cleaned.pop("tree")
            raw_len = len(json.dumps(tree_dict))
            tree_txt = self._compact_tree_text(tree_dict)
            cleaned["tree_text"] = tree_txt
            saved = max(0, raw_len - len(tree_txt))
            if saved > 0:
                self.credit_saver_totals["chars_saved"] += saved
                self.credit_saver_totals["tokens_saved"] += max(1, saved // 4)
        return cleaned

    def get_effective_system_instruction(self) -> str:
        saver = self._normalize_credit_saver_mode(getattr(self, "credit_saver_mode", "balanced"))
        base = STUDIO_SYSTEM_INSTRUCTION if saver == "off" else COMPACT_SYSTEM_INSTRUCTION
        has_ws = bool(self.workspace_root and Path(self.workspace_root).is_dir())
        if has_ws:
            base += (
                f"\n\n### Active Workspace Context:\n"
                f"Workspace Root: `{self.workspace_root}`\n"
                f"Relative paths operate inside this workspace root.\n"
            )
            try:
                ws = Path(self.workspace_root)
                rf = ws / ".gemini" / "rules.md"
                alt_rf = ws / ".agents" / "rules.md"
                target_rf = rf if rf.exists() else (alt_rf if alt_rf.exists() else None)
                if target_rf and target_rf.exists():
                    raw_rules = target_rf.read_text(encoding="utf-8", errors="replace").strip()
                    custom_rules = filter_scoped_rules(raw_rules, list(getattr(self, "_turn_touched_files", [])))
                    if custom_rules:
                        base += f"\n\n### Workspace-Specific Custom Rules & Guidelines ({target_rf.name}):\n{custom_rules}\n"
            except Exception:
                pass
            try:
                proj_mem = load_project_memory(self.workspace_root, max_chars=900 if saver != "off" else 1500)
                if proj_mem:
                    base += f"\n\n### Workspace Project Memory:\n{proj_mem}\n"
            except Exception:
                pass
            try:
                if self._turn_repomap_cache is None:
                    focus_terms = getattr(self, "_turn_focus_terms", None)
                    if saver == "off":
                        rm_chars, rm_files = 1800, 40
                    else:
                        rm_chars = 500 if saver == "ultra" else 900
                        rm_files = 20 if saver == "ultra" else 30
                    rm = generate_repo_map(
                        self.workspace_root,
                        max_chars=rm_chars,
                        max_files=rm_files,
                        focus_terms=focus_terms,
                    )
                    if rm.get("success") and rm.get("map"):
                        self._turn_repomap_cache = f"\n\n### AST Workspace Repo Map ({rm.get('files_indexed', 0)} files indexed):\n{rm['map']}\n"
                    else:
                        self._turn_repomap_cache = ""
                if self._turn_repomap_cache:
                    base += self._turn_repomap_cache
            except Exception:
                pass
        else:
            base += (
                "\n\n### Active Workspace Context:\n"
                "No workspace directory is currently open. "
                "When the user asks to create a folder or project at an absolute path (e.g. `D:\\tester`), "
                "immediately invoke `make_directory` and `write_file` using the full absolute path. "
                "Do NOT assume any existing local directory is the user's project.\n"
            )

        if getattr(self, "skill_manager", None) and (saver != "ultra" or getattr(self, "_turn_slash_active", False)):
            try:
                base += f"\n\n{self.skill_manager.format_skills_system_prompt()}\n"
            except Exception:
                pass

        lang = getattr(self, "language", "id") or "id"
        if saver == "off":
            lang_directives = {
                "id": (
                    "Indonesian (Bahasa Indonesia). "
                    "1. **Prinsip Action-First & Anti-Halusinasi (WAJIB):**\n"
                    "   - DILARANG KERAS mencetak 'Proses penalaran internal', 'Chain-of-Thought', rencana panjang, atau mengklaim folder/file sudah dibuat sebelum benar-benar memanggil tool (`make_directory`, `write_file`, `edit_file`, `run_command`) dan melihat hasil `success: true`.\n"
                    "   - Saat diminta membuat folder, membuat proyek, menulis/mengubah file, atau menjalankan perintah, LANGSUNG panggil tool (`make_directory`, `write_file`, dll.) pada giliran pertama.\n"
                    "   - Hanya laporkan file atau folder telah dibuat/diubah berdasarkan hasil aktual tool yang berhasil.\n"
                    "2. **Pemahaman Nuansa Perintah Rekayasa Software:**\n"
                    "   - Pahami secara akurat instruksi developer Indonesia: 'buatkan folder/proyek' (langsung panggil `make_directory` dan `write_file`), 'penalaran terhadap X' (analisis logis mengenai X), 'rapikan / tata ulang' (refactoring), 'hapus deadcode / sampah' (eliminasi kode tak terpakai), 'uji / tes' (verifikasi test suite), 'terapkan' (implementasi konkrit).\n"
                    "3. **Integritas Kode:**\n"
                    "   - Pertahankan sintaks kode, keyword (`def`, `class`, `import`, `async/await`), nama variabel/fungsi, path berkas, dan perintah CLI dalam bentuk aslinya tanpa diterjemahkan."
                ),
                "en": "English. Use direct, action-first, and professional English. Never output raw Chain-of-Thought plans or fake completion claims; invoke the relevant tool immediately and only report files/folders that returned success=True.",
                "zh": "Chinese (Simplified Chinese / 简体中文). 请直接调用工具执行文件/目录操作，严禁在未调用工具前输出纯文本计划或虚构已创建的结果。保持代码、变量名、文件路径和 CLI 命令准确无误。",
                "ja": "Japanese (日本語). ファイルやフォルダの作成・編集を指示された場合は直ちにツールを呼び出してください。ツールを実行せずに完了を主張したり、思考プロセスのみを出力して終了しないでください。"
            }
        else:
            lang_directives = {
                "id": "Indonesian (Bahasa Indonesia). Action-first: langsung panggil tool tanpa basa-basi, jangan mengklaim hasil sebelum tool sukses, pertahankan identifier/syntax kode asli.",
                "en": "English. Action-first, zero fluff, verify with tools before claiming results.",
                "zh": "Chinese (简体中文). 直接调用工具执行并验证结果，保持代码标识符原样。",
                "ja": "Japanese (日本語). ツールを即座に呼び出し検証した事実のみ報告してください。"
            }
        active_lang = "id" if getattr(self, "_force_indonesian", False) else lang
        if active_lang in lang_directives:
            base += f"\n\n### Primary User Language Preference:\n{lang_directives[active_lang]}\n"

        custom_prompt = (getattr(self, "custom_system_prompt", "") or "").strip()
        if custom_prompt:
            base += f"\n\n### User Custom System Instructions:\n{custom_prompt}\n"

        return base

    @staticmethod
    def _parse_xml_tool_calls_fallback(text: str) -> List[Dict[str, Any]]:
        """Parses XML <tool_call name="...">...</tool_call> blocks if a model emits XML instead of native functionCall."""
        if not text or "<tool_call" not in text:
            return []
        parsed: List[Dict[str, Any]] = []
        pattern = re.compile(r'<tool_call\s+name=["\']([^"\']+)["\']\s*>(.*?)</tool_call>', re.DOTALL | re.IGNORECASE)
        for idx, match in enumerate(pattern.finditer(text)):
            tool_name = match.group(1).strip()
            raw_body = match.group(2).strip()
            try:
                args = json.loads(raw_body) if raw_body else {}
                if not isinstance(args, dict):
                    args = {}
            except json.JSONDecodeError:
                continue
            parsed.append({
                "name": tool_name,
                "args": args,
                "id": f"xml_fallback_{idx}"
            })
        return parsed

    @staticmethod
    def _is_action_request(prompt: str) -> bool:
        """Detects prompts explicitly asking to create, build, modify, or execute on the filesystem."""
        p = (prompt or "").lower().strip()
        if not p:
            return False
        if p.startswith(("/repair", "/test", "/fix", "/create", "/build")):
            return True
        action_patterns = [
            r"\b(buat|buatkan|bikin|bikinkan|ciptakan|tulis|tuliskan|simpan|ubah|edit|perbaiki|hapus|jalankan|eksekusi|bangun|rapikan|refactor|mkdir)\b",
            r"\b(create|make|build|write|save|edit|modify|update|fix|delete|remove|run|execute|generate|setup|scaffold|init|initialize)\b",
        ]
        target_patterns = [
            r"\b(folder|direktori|directory|file|berkas|proyek|project|kode|code|script|skrip|app|aplikasi|program|sistem|system|server|api|database|drive)\b",
            r"[a-zA-Z]:\\",
            r"\.(py|js|ts|html|css|json|md|go|rs|java|cpp|c|cs|php|rb|sh|ps1|bat)\b",
        ]
        has_action = any(re.search(pat, p) for pat in action_patterns)
        has_target = any(re.search(pat, p) for pat in target_patterns)
        return has_action and has_target

    @staticmethod
    def _looks_like_fake_or_unexecuted_action(text: str) -> bool:
        """Detects unexecuted Chain-of-Thought plans or fake completion claims emitted without tool calls."""
        t = (text or "").lower()
        if not t:
            return False
        markers = [
            "proses penalaran internal",
            "chain-of-thought",
            "perumusan solusi & langkah eksekusi",
            "langkah pertama:",
            "saya akan membuat",
            "saya akan segera membuat",
            "berikut adalah struktur proyek",
            "telah berhasil dibuat",
            "sudah berhasil dibuat",
            "folder telah dibuat",
            "proyek telah dibuat",
            "successfully created",
            "has been created",
            "i have created the",
            "i've created the",
            "i will now create",
            "all tests pass",
            "all tests passed",
            "semua pengujian lulus",
            "semua test lulus",
        ]
        return any(m in t for m in markers)

    @staticmethod
    def _claims_test_or_build_success(text: str) -> bool:
        """Detects claims that tests, build, or typechecks passed so QA verification can ground them."""
        t = (text or "").lower()
        if not t:
            return False
        return bool(
            re.search(
                r"\b(?:all\s+tests?\s+pass(?:ed)?|tests?\s+passed|test\s+suite\s+passed|"
                r"build\s+(?:succeeded|passed)|typecheck\s+passed|compiled?\s+cleanly|"
                r"(?:zero|no)\s+syntax\s+errors|semua\s+(?:test|tes|pengujian)\s+(?:lulus|berhasil)|"
                r"lolos\s+semua\s+test)\b",
                t,
            )
        )

    def run(self, user_prompt: str, images: Optional[List[Dict[str, str]]] = None, max_steps: Optional[int] = None):
        if max_steps is None:
            max_steps = max(5, min(50, int(getattr(self, "default_max_steps", 25) or 25)))
        self.is_running = True
        self._stop_requested = False
        self._turn_auto_approve_edits = False
        self._turn_auto_approve_commands = False
        self._turn_read_cache = {}
        self._turn_repomap_cache = None
        self._turn_focus_terms = re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", user_prompt or "")[:12]
        self._turn_touched_files = set(re.findall(r"[\w./\\-]+\.[A-Za-z0-9]{1,8}", user_prompt or ""))
        self._turn_slash_active = bool(user_prompt and user_prompt.lstrip().startswith("/"))

        lang = getattr(self, "language", "id") or "id"
        indonesian_markers = [
            "penalaran", "tolong", "buatkan", "perbaiki", "rapikan", "tiru", "uji", "tes",
            "bersihkan", "ubah", "tampilkan", "jalankan", "cek", "coba", "jangan", "terapkan",
            "apakah", "bagaimana", "mengapa", "kenapa", "deadcode", "sampah", "bahasa", "indonesia"
        ]
        is_id = (lang == "id") or any(m in user_prompt.lower() for m in indonesian_markers)
        self._force_indonesian = is_id

        # Apply active Skill directive if prompt starts with slash command
        clean_prompt = str(user_prompt or "")
        effective_prompt = clean_prompt
        if getattr(self, "skill_manager", None) and clean_prompt.lstrip().startswith("/"):
            parts = clean_prompt.lstrip().split(maxsplit=1)
            cmd = parts[0].strip()
            matched_skill = self.skill_manager.get_skill(cmd)
            if matched_skill:
                directive = matched_skill.get("prompt_template", "")
                rest_prompt = parts[1].strip() if len(parts) > 1 else ""
                effective_prompt = f"[{matched_skill['name']} Skill Activated]\n{directive}\n\nTask: {rest_prompt if rest_prompt else clean_prompt}"

        # Initialize Time Machine Turn Checkpoint & Undo Record
        checkpoint_id = f"ckpt_{int(time.time())}_{str(uuid.uuid4())[:6]}"
        pre_turn_mem_idx = len(self.memory.messages)
        self._current_checkpoint = {
            "id": checkpoint_id,
            "timestamp": time.time(),
            "prompt": user_prompt[:80],
            "raw_prompt": user_prompt,
            "memory_index": pre_turn_mem_idx,
            "files": {},
            "created_dirs": [],
        }
        self._turn_history.append(self._current_checkpoint)

        # Only track real observed tool milestones (never fabricate static future/done checklists)
        self.current_milestones = []

        # Add user prompt & multimodal images to memory
        self.memory.add_user_message(effective_prompt, images=images)
        self.emit("user_message", {
            "content": user_prompt,
            "images": images,
            "checkpoint_id": checkpoint_id,
            "undo_count": len(self._turn_history),
        })

        step = 0
        executed_tools_count = 0
        mutating_or_exec_count = 0
        corrective_retries = 0
        turn_prompt_tokens = 0
        turn_output_tokens = 0
        turn_thoughts_tokens = 0
        turn_cached_tokens = 0
        last_tool_sig = None
        repeat_tool_count = 0
        circuit_broken = False
        effective_max_steps = max_steps
        steering_bonus_used = 0
        last_step_had_error = False
        diag_errors_by_file: Dict[str, List[Dict[str, Any]]] = {}
        cmd_passed_in_turn = False
        cmd_failed_in_turn = False
        qa_verification_retries = 0
        try:
            while step < effective_max_steps and self.is_running and not self._stop_requested and not circuit_broken:
                step += 1
                prev_step_had_error = last_step_had_error
                last_step_had_error = False
                if step > 1:
                    self._apply_queued_steering(step)
                corp_phase = self._determine_corp_phase(step, user_prompt, executed_tools_count, mutating_or_exec_count)
                self.emit("corp_role_update", {"step": step, **corp_phase})
                self.emit("step_start", {"step": step, "max_steps": effective_max_steps, "is_id": is_id, "department": corp_phase["department"]})

                # Stream hooks
                def on_thought(chunk: str):
                    self.emit("thought_chunk", {"chunk": chunk, "step": step})

                def on_text(chunk: str):
                    self.emit("text_chunk", {"chunk": chunk, "step": step})

                # Run turn (combine built-in tools + discovered MCP tools, filtered in ultra mode)
                saver_mode = self._normalize_credit_saver_mode(getattr(self, "credit_saver_mode", "balanced"))
                all_tools = self._select_tools_for_turn(user_prompt, saver_mode)
                if saver_mode != "off":
                    compact_threshold = 24000 if saver_mode == "ultra" else 48000
                    keep_n = 4 if saver_mode == "ultra" else 6
                    if self.memory.estimate_chars() > compact_threshold:
                        ac_res = self.memory.auto_compact_extractive(keep_recent_msgs=keep_n)
                        if ac_res.get("compacted"):
                            self.credit_saver_totals["auto_compactions"] += 1
                            self.credit_saver_totals["chars_saved"] += int(ac_res.get("chars_saved") or 0)
                            self.credit_saver_totals["tokens_saved"] += int(ac_res.get("tokens_saved") or 0)
                    turn_contents, prune_stats = self.memory.get_pruned_gemini_contents(keep_recent_msgs=keep_n)
                    if prune_stats.get("chars_saved", 0) > 0:
                        self.credit_saver_totals["evicted_outputs"] += int(prune_stats.get("evicted_outputs") or 0)
                        self.credit_saver_totals["chars_saved"] += int(prune_stats.get("chars_saved") or 0)
                        self.credit_saver_totals["tokens_saved"] += int(prune_stats.get("tokens_saved") or 0)
                else:
                    turn_contents = self.memory.get_gemini_contents()

                direct_rtk_stats = None
                if self.rtk_enabled and not hasattr(self.provider, "resolve_targets"):
                    eff_rtk_chars = 3000 if saver_mode == "ultra" else (5000 if saver_mode == "balanced" else int(self.rtk_max_tool_chars or 6000))
                    turn_contents, direct_rtk_stats = apply_rtk_to_contents(
                        turn_contents,
                        max_chars=max(800, eff_rtk_chars),
                    )
                    if direct_rtk_stats.get("tokens_saved", 0) > 0:
                        self.credit_saver_totals["chars_saved"] += int(direct_rtk_stats.get("chars_saved") or 0)
                        self.credit_saver_totals["tokens_saved"] += int(direct_rtk_stats.get("tokens_saved") or 0)

                extra_turn_kwargs: Dict[str, Any] = {}
                try:
                    sig = inspect.signature(self.provider.generate_turn)
                    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
                    if saver_mode == "ultra" and step >= 2 and not prev_step_had_error and ("thinking_budget_override" in sig.parameters or has_var_kw):
                        extra_turn_kwargs["thinking_budget_override"] = 0
                    if "role_hint" in sig.parameters or has_var_kw:
                        extra_turn_kwargs["role_hint"] = corp_phase["role_hint"]
                    if "complexity_hint" in sig.parameters or has_var_kw:
                        extra_turn_kwargs["complexity_hint"] = corp_phase["complexity_hint"]
                except Exception:
                    pass

                _t0_turn = time.time()
                turn_result = self.provider.generate_turn(
                    contents=turn_contents,
                    tools=all_tools,
                    system_instruction=self.get_effective_system_instruction(),
                    on_text_chunk=on_text,
                    on_thought_chunk=on_thought,
                    **extra_turn_kwargs,
                )
                _turn_ms = max(1, int((time.time() - _t0_turn) * 1000))

                text_output = turn_result.get("text", "")
                thought_output = turn_result.get("thought", "")
                tool_calls = turn_result.get("tool_calls", [])
                raw_parts = turn_result.get("raw_parts")
                finish_reason = turn_result.get("finish_reason")
                model_used = turn_result.get("model_used")
                step_usage = turn_result.get("usage")
                if isinstance(step_usage, dict):
                    latest_prompt_tok = int(step_usage.get("prompt_tokens") or 0)
                    turn_prompt_tokens += latest_prompt_tok
                    turn_output_tokens += int(step_usage.get("output_tokens") or 0)
                    turn_thoughts_tokens += int(step_usage.get("thoughts_tokens") or 0)
                    turn_cached_tokens += int(step_usage.get("cached_tokens") or 0)
                    self.emit("usage", {
                        "prompt_tokens": turn_prompt_tokens,
                        "context_tokens": latest_prompt_tok,
                        "output_tokens": turn_output_tokens,
                        "thoughts_tokens": turn_thoughts_tokens,
                        "cached_tokens": turn_cached_tokens,
                        "total_tokens": turn_prompt_tokens + turn_output_tokens,
                        "exact": True,
                    })
                route_meta = turn_result.get("route_meta")
                if isinstance(route_meta, dict):
                    rtk_tok = int((route_meta.get("rtk") or {}).get("tokens_saved") or 0)
                    if rtk_tok > 0:
                        self.credit_saver_totals["tokens_saved"] += rtk_tok
                        self.credit_saver_totals["chars_saved"] += int((route_meta.get("rtk") or {}).get("chars_saved") or 0)
                    self.emit("route_meta", route_meta)
                elif isinstance(direct_rtk_stats, dict) and direct_rtk_stats.get("tokens_saved", 0) > 0:
                    self.emit("route_meta", {
                        "connection_id": model_used or getattr(self.provider, "model_name", "direct"),
                        "tier": 3,
                        "hops": 1,
                        "latency_ms": _turn_ms,
                        "rtk": direct_rtk_stats,
                    })
                self.emit("credit_saver_stats", {
                    "mode": saver_mode,
                    **self.credit_saver_totals,
                })

                # Fallback: parse XML <tool_call> blocks if model emitted XML text instead of native functionCall
                if not tool_calls and text_output:
                    xml_tools = self._parse_xml_tool_calls_fallback(text_output)
                    if xml_tools:
                        tool_calls = xml_tools

                # Record model turn in memory (preserving thought signatures for Gemini 3.x/4)
                self.memory.add_model_message(
                    text=text_output,
                    tool_calls=tool_calls if tool_calls else None,
                    thinking=thought_output if thought_output else None,
                    raw_parts=raw_parts
                )

                # Enforce tool execution on action requests / malformed calls / unexecuted plans
                if not tool_calls:
                    is_error_text = (
                        bool(turn_result.get("error"))
                        or text_output.strip().startswith("Error:")
                        or "> [!CAUTION]" in text_output
                    )
                    if not is_error_text and not self._stop_requested and step < max_steps:
                        if finish_reason == "MALFORMED_FUNCTION_CALL" and corrective_retries < 2:
                            corrective_retries += 1
                            self.emit("step_done", {"step": step, "has_tools": False, "model_used": model_used})
                            self.emit("status", {"message": "Tool call malformed. Retrying execution..."})
                            self.memory.add_user_message(
                                "[SYSTEM VERIFICATION]: Your previous tool call failed with MALFORMED_FUNCTION_CALL. "
                                "Call the tool (`make_directory`, `write_file`, `edit_file`, or `run_command`) again cleanly with valid JSON arguments."
                            )
                            continue
                        elif (
                            getattr(self, "strict_grounding", True)
                            and mutating_or_exec_count == 0
                            and corrective_retries < 2
                            and (
                                self._looks_like_fake_or_unexecuted_action(text_output)
                                or (executed_tools_count == 0 and self._is_action_request(user_prompt))
                            )
                        ):
                            corrective_retries += 1
                            self.emit("step_done", {"step": step, "has_tools": False, "model_used": model_used})
                            self.emit("status", {"message": "Memastikan aksi dieksekusi langsung melalui tool..."})
                            self.memory.add_user_message(
                                "[SYSTEM VERIFICATION - NO MUTATION OR COMMAND EXECUTED]: You have NOT modified files, created directories, or run any command/test yet. "
                                "Do NOT output Chain-of-Thought plans, code blocks without saving, or fake completion/test-pass claims. "
                                "Invoke `make_directory`, `write_file`, `edit_file`, `execute_code`, or `run_command` IMMEDIATELY right now to actually execute the task."
                            )
                            continue
                        elif (
                            getattr(self, "strict_grounding", True)
                            and mutating_or_exec_count == 0
                            and (
                                finish_reason == "MALFORMED_FUNCTION_CALL"
                                or self._looks_like_fake_or_unexecuted_action(text_output)
                                or (executed_tools_count == 0 and self._is_action_request(user_prompt))
                            )
                        ):
                            honest_warning = (
                                "\n\n> [!WARNING]\n"
                                "> **Verifikasi Sistem:** Tidak ada tool tulis/eksekusi (`make_directory` / `write_file` / `edit_file` / `run_command`) yang berhasil dijalankan, "
                                "sehingga **belum ada perubahan file atau eksekusi perintah yang benar-benar terjadi**. "
                                "Silakan pastikan path target jelas atau coba ganti model.\n"
                            )
                            self.emit("text_chunk", {"chunk": honest_warning, "step": step})
                        elif getattr(self, "strict_grounding", True) and diag_errors_by_file:
                            diag_summary_lines = []
                            for dp, errs in list(diag_errors_by_file.items())[:3]:
                                first_err = errs[0] if errs else {}
                                line_num = first_err.get("line", "?")
                                msg = str(first_err.get("message") or "Syntax/type error")[:120]
                                diag_summary_lines.append(f"`{dp}:{line_num}` ({msg})")
                            diag_summary = "; ".join(diag_summary_lines)
                            if qa_verification_retries < 1:
                                qa_verification_retries += 1
                                last_step_had_error = True
                                self.emit("step_done", {"step": step, "has_tools": False, "model_used": model_used})
                                self.emit("status", {"message": "Memperbaiki error sintaks/diagnostik pasca-edit..."})
                                self.memory.add_user_message(
                                    f"[QA VERIFICATION GATE - UNRESOLVED DIAGNOSTICS]: Files you modified still have syntax/diagnostic errors: {diag_summary}. "
                                    "Fix the root cause with `edit_file` or `write_file` before finishing."
                                )
                                continue
                            honest_diag_warning = (
                                f"\n\n> [!WARNING]\n"
                                f"> **Verifikasi QA:** Masih terdapat error sintaks/diagnostik pada file yang diubah: {diag_summary}.\n"
                            )
                            self.emit("text_chunk", {"chunk": honest_diag_warning, "step": step})
                        elif (
                            getattr(self, "strict_grounding", True)
                            and not cmd_passed_in_turn
                            and self._claims_test_or_build_success(text_output)
                        ):
                            if qa_verification_retries < 1:
                                qa_verification_retries += 1
                                last_step_had_error = True
                                self.emit("step_done", {"step": step, "has_tools": False, "model_used": model_used})
                                self.emit("status", {"message": "Memverifikasi klaim test/build melalui eksekusi nyata..."})
                                self.memory.add_user_message(
                                    "[QA VERIFICATION GATE - UNVERIFIED PASS CLAIM]: You claimed tests, compilation, or build passed, "
                                    "but no command/test execution succeeded after your latest changes. "
                                    "Run the verification command via `run_command` or `execute_code` now and report only the exact observed output."
                                )
                                continue
                            honest_qa_warning = (
                                "\n\n> [!WARNING]\n"
                                "> **Verifikasi QA:** Tidak ada eksekusi command/test yang berhasil diamati setelah perubahan terakhir; "
                                "klaim kelulusan test/build di atas belum terverifikasi oleh tool.\n"
                            )
                            self.emit("text_chunk", {"chunk": honest_qa_warning, "step": step})

                    if self._apply_queued_steering(step):
                        if step >= effective_max_steps and steering_bonus_used < 3:
                            effective_max_steps += 1
                            steering_bonus_used += 1
                        self.emit("step_done", {"step": step, "has_tools": False, "model_used": model_used, "steered": True})
                        continue

                    self.emit("step_done", {"step": step, "has_tools": False, "model_used": model_used})
                    break

                self.emit("step_done", {"step": step, "has_tools": True, "tool_count": len(tool_calls), "model_used": model_used})

                # Execute tool calls (parallel batching for contiguous read-only calls, deterministic sequential order)
                tc_idx = 0
                while tc_idx < len(tool_calls):
                    if self._stop_requested:
                        for rem_tc in tool_calls[tc_idx:]:
                            self.memory.add_tool_response(
                                rem_tc.get("name", ""),
                                {"success": False, "error": "Execution cancelled by user."},
                                call_id=rem_tc.get("id"),
                            )
                        break

                    saver_mode_tool = self._normalize_credit_saver_mode(getattr(self, "credit_saver_mode", "balanced"))

                    # Check whether a contiguous run starting at tc_idx qualifies for parallel read-only execution
                    batch_specs = []
                    probe_idx = tc_idx
                    probe_last_sig = last_tool_sig
                    probe_repeat = repeat_tool_count
                    while probe_idx < len(tool_calls):
                        cand = tool_calls[probe_idx]
                        cand_raw = cand.get("name", "")
                        cand_clean = cand_raw.split(":")[-1] if cand_raw else ""
                        cand_args = cand.get("args") if isinstance(cand.get("args"), dict) else {}
                        if cand_clean not in self._PARALLEL_READ_ONLY_TOOLS or self._requires_approval(cand_clean, cand_args):
                            break
                        cand_sig = (cand_clean, json.dumps(cand_args or {}, sort_keys=True, default=str))
                        cand_repeat = (probe_repeat + 1) if cand_sig == probe_last_sig else 1
                        if saver_mode_tool != "off" and cand_repeat >= 3:
                            break
                        probe_last_sig = cand_sig
                        probe_repeat = cand_repeat
                        batch_specs.append((cand, cand_raw, cand_clean, cand_args, cand_sig))
                        probe_idx += 1

                    if len(batch_specs) >= 2:
                        last_tool_sig = probe_last_sig
                        repeat_tool_count = probe_repeat
                        results_by_slot: Dict[int, Dict[str, Any]] = {}
                        cached_flags: Dict[int, bool] = {}
                        pending_futures = []
                        in_batch_dup_source: Dict[int, int] = {}
                        in_batch_first_slot: Dict[tuple, int] = {}

                        for slot_i, (cand, cand_raw, cand_clean, cand_args, _) in enumerate(batch_specs):
                            self.emit("tool_start", {"tool": cand_clean, "args": cand_args, "parallel_batch": True})
                            self._start_tool_milestone(cand_clean, cand_args)
                            if saver_mode_tool != "off" and cand_clean == "read_file":
                                canon_p = self._canonical_ckpt_key(str(cand_args.get("path") or ""))
                                cache_k = (canon_p, cand_args.get("start_line"), cand_args.get("end_line"))
                                if cache_k in self._turn_read_cache:
                                    cached_chars = int((self._turn_read_cache.get(cache_k) or {}).get("chars") or 0)
                                    self.credit_saver_totals["cache_hits"] += 1
                                    self.credit_saver_totals["chars_saved"] += cached_chars
                                    self.credit_saver_totals["tokens_saved"] += max(1, cached_chars // 4) if cached_chars else 1
                                    results_by_slot[slot_i] = {
                                        "success": True,
                                        "path": cand_args.get("path", ""),
                                        "cached": True,
                                        "message": f"[Credit Saver] File '{cand_args.get('path')}' (lines {cand_args.get('start_line')}-{cand_args.get('end_line')}) was already read unchanged earlier in this turn; reuse the content already in context.",
                                    }
                                    cached_flags[slot_i] = True
                                    continue
                                if cache_k in in_batch_first_slot:
                                    in_batch_dup_source[slot_i] = in_batch_first_slot[cache_k]
                                    cached_flags[slot_i] = True
                                    continue
                                in_batch_first_slot[cache_k] = slot_i
                            cached_flags[slot_i] = False
                            pending_futures.append((slot_i, cand_clean, cand_args))

                        if pending_futures:
                            with ThreadPoolExecutor(max_workers=min(6, len(pending_futures))) as pool:
                                future_map = {
                                    slot_i: pool.submit(self._dispatch_tool, c_name, c_args)
                                    for slot_i, c_name, c_args in pending_futures
                                }
                                for slot_i, fut in future_map.items():
                                    try:
                                        results_by_slot[slot_i] = fut.result()
                                    except Exception as batch_exc:
                                        results_by_slot[slot_i] = {"success": False, "error": f"Parallel tool error: {batch_exc}"}

                        for slot_i, (cand, cand_raw, cand_clean, cand_args, _) in enumerate(batch_specs):
                            if self._stop_requested:
                                for rem_cand, rem_raw, _rc, _ra, _rs in batch_specs[slot_i:]:
                                    self._finish_tool_milestone(False)
                                    self.memory.add_tool_response(
                                        rem_raw,
                                        {"success": False, "error": "Execution cancelled by user."},
                                        call_id=rem_cand.get("id"),
                                    )
                                break
                            if slot_i in in_batch_dup_source:
                                src_res = results_by_slot.get(in_batch_dup_source[slot_i]) or {}
                                if isinstance(src_res, dict) and src_res.get("success"):
                                    raw_chars = len(str(src_res.get("content") or ""))
                                    self.credit_saver_totals["cache_hits"] += 1
                                    self.credit_saver_totals["chars_saved"] += raw_chars
                                    self.credit_saver_totals["tokens_saved"] += max(1, raw_chars // 4) if raw_chars else 1
                                    tool_result = {
                                        "success": True,
                                        "path": cand_args.get("path", ""),
                                        "cached": True,
                                        "message": f"[Credit Saver] File '{cand_args.get('path')}' (lines {cand_args.get('start_line')}-{cand_args.get('end_line')}) was already read in parallel in this step.",
                                    }
                                else:
                                    tool_result = dict(src_res) if isinstance(src_res, dict) else {"success": False, "error": "Duplicate read failed"}
                            else:
                                tool_result = results_by_slot.get(slot_i, {"success": False, "error": "Missing tool result"})
                            executed_tools_count += 1
                            if cand_clean == "read_file" and not cached_flags.get(slot_i) and isinstance(tool_result, dict) and tool_result.get("success"):
                                canon_p = self._canonical_ckpt_key(str(cand_args.get("path") or ""))
                                cache_k = (canon_p, cand_args.get("start_line"), cand_args.get("end_line"))
                                self._turn_read_cache[cache_k] = {"chars": len(str(tool_result.get("content") or ""))}
                            tool_ok = bool(tool_result.get("success", True)) if isinstance(tool_result, dict) else True
                            if isinstance(tool_result, dict) and (tool_result.get("exit_code") not in (None, 0) or tool_result.get("returncode") not in (None, 0)):
                                tool_ok = False
                            if not tool_ok:
                                last_step_had_error = True
                            self._finish_tool_milestone(tool_ok)
                            self.emit("tool_result", {"tool": cand_clean, "args": cand_args, "result": tool_result})
                            mem_tool_result = self._format_tool_result_for_memory(cand_clean, tool_result)
                            self.memory.add_tool_response(cand_raw, mem_tool_result, call_id=cand.get("id"))

                        tc_idx += len(batch_specs)
                        continue

                    tc = tool_calls[tc_idx]
                    raw_tool_name = tc.get("name", "")
                    call_id = tc.get("id")
                    # Normalize namespaced tools (e.g. default_api:execute_code -> execute_code)
                    clean_tool_name = raw_tool_name.split(":")[-1] if raw_tool_name else ""
                    tool_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                    self.emit("tool_start", {"tool": clean_tool_name, "args": tool_args})

                    # Check Local Permissions policy / interactive approval
                    needs_approval = self._requires_approval(clean_tool_name, tool_args)

                    if needs_approval:
                        approved = self.request_approval(clean_tool_name, tool_args)
                        if not approved:
                            reject_result = {"success": False, "error": f"Execution of '{clean_tool_name}' was rejected by user."}
                            self._start_tool_milestone(clean_tool_name, tool_args)
                            self._finish_tool_milestone(False)
                            self.emit("tool_result", {"tool": clean_tool_name, "args": tool_args, "result": reject_result})
                            self.memory.add_tool_response(raw_tool_name, reject_result, call_id=call_id)
                            tc_idx += 1
                            continue

                    self._start_tool_milestone(clean_tool_name, tool_args)

                    # Circuit breaker for repeated identical tool calls (prevents runaway credit burn)
                    tool_sig = (clean_tool_name, json.dumps(tool_args or {}, sort_keys=True, default=str))
                    if tool_sig == last_tool_sig:
                        repeat_tool_count += 1
                    else:
                        last_tool_sig = tool_sig
                        repeat_tool_count = 1
                    if saver_mode_tool != "off" and repeat_tool_count >= 3:
                        cb_err = {
                            "success": False,
                            "circuit_breaker": True,
                            "error": f"[Credit Saver Circuit Breaker] Stopped repeated identical call to '{clean_tool_name}' ({repeat_tool_count}x).",
                        }
                        self._finish_tool_milestone(False)
                        self.emit("tool_result", {"tool": clean_tool_name, "args": tool_args, "result": cb_err})
                        self.memory.add_tool_response(raw_tool_name, cb_err, call_id=call_id)
                        for rem_tc in tool_calls[tc_idx + 1:]:
                            self.memory.add_tool_response(
                                rem_tc.get("name", ""),
                                {"success": False, "error": "Skipped due to circuit breaker."},
                                call_id=rem_tc.get("id"),
                            )
                        cb_notice = (
                            f"\n\n> [!WARNING]\n"
                            f"> **Credit Saver Circuit Breaker:** Eksekusi dihentikan otomatis karena `{clean_tool_name}` "
                            f"dipanggil berulang kali dengan argumen identik ({repeat_tool_count}x).\n"
                        )
                        self.emit("text_chunk", {"chunk": cb_notice, "step": step})
                        self.memory.add_model_message(text=cb_notice)
                        circuit_broken = True
                        break

                    cache_hit_result = None
                    if saver_mode_tool != "off" and clean_tool_name == "read_file":
                        canon_p = self._canonical_ckpt_key(str(tool_args.get("path") or ""))
                        cache_k = (canon_p, tool_args.get("start_line"), tool_args.get("end_line"))
                        if cache_k in self._turn_read_cache:
                            cached_chars = int(self._turn_read_cache[cache_k].get("chars") or 0)
                            self.credit_saver_totals["cache_hits"] += 1
                            self.credit_saver_totals["chars_saved"] += cached_chars
                            self.credit_saver_totals["tokens_saved"] += max(1, cached_chars // 4)
                            cache_hit_result = {
                                "success": True,
                                "path": tool_args.get("path", ""),
                                "cached": True,
                                "message": f"[Credit Saver] File '{tool_args.get('path')}' (lines {tool_args.get('start_line')}-{tool_args.get('end_line')}) was already read unchanged earlier in this turn; reuse the content already in context.",
                            }

                    tool_result = cache_hit_result if cache_hit_result is not None else self._dispatch_tool(clean_tool_name, tool_args)
                    executed_tools_count += 1
                    if clean_tool_name in ("make_directory", "write_file", "edit_file", "generate_image", "run_command", "execute_code"):
                        mutating_or_exec_count += 1
                    if clean_tool_name == "read_file" and cache_hit_result is None and isinstance(tool_result, dict) and tool_result.get("success"):
                        canon_p = self._canonical_ckpt_key(str(tool_args.get("path") or ""))
                        cache_k = (canon_p, tool_args.get("start_line"), tool_args.get("end_line"))
                        self._turn_read_cache[cache_k] = {"chars": len(str(tool_result.get("content") or ""))}
                    elif clean_tool_name in ("write_file", "edit_file"):
                        canon_p = self._canonical_ckpt_key(str(tool_args.get("path") or ""))
                        self._turn_read_cache = {k: v for k, v in self._turn_read_cache.items() if k[0] != canon_p}
                        self._turn_repomap_cache = None
                    elif clean_tool_name in ("run_command", "execute_code") or str(clean_tool_name).startswith("mcp__"):
                        self._turn_read_cache.clear()
                        self._turn_repomap_cache = None
                    tool_ok = bool(tool_result.get("success", True)) if isinstance(tool_result, dict) else True
                    if isinstance(tool_result, dict) and (tool_result.get("exit_code") not in (None, 0) or tool_result.get("returncode") not in (None, 0)):
                        tool_ok = False
                    if clean_tool_name in ("write_file", "edit_file"):
                        canon_mut = self._canonical_ckpt_key(str(tool_args.get("path") or ""))
                        cmd_passed_in_turn = False
                        cmd_failed_in_turn = False
                        if isinstance(tool_result, dict) and tool_result.get("success"):
                            diags = tool_result.get("diagnostics_errors")
                            if diags:
                                diag_errors_by_file[canon_mut] = list(diags)[:4]
                                last_step_had_error = True
                            else:
                                diag_errors_by_file.pop(canon_mut, None)
                        else:
                            last_step_had_error = True
                    elif clean_tool_name in ("run_command", "execute_code"):
                        if tool_ok:
                            cmd_passed_in_turn = True
                        else:
                            cmd_failed_in_turn = True
                            last_step_had_error = True
                    elif not tool_ok:
                        last_step_had_error = True
                    self._finish_tool_milestone(tool_ok)

                    self.emit("tool_result", {
                        "tool": clean_tool_name,
                        "args": tool_args,
                        "result": tool_result
                    })

                    # Record stripped/compacted tool response in LLM memory
                    mem_tool_result = self._format_tool_result_for_memory(clean_tool_name, tool_result)
                    self.memory.add_tool_response(raw_tool_name, mem_tool_result, call_id=call_id)
                    tc_idx += 1
        except Exception as exc:
            err_notice = f"\n\n> [!CAUTION]\n> **Agent Error:** Eksekusi berhenti karena kesalahan internal: `{str(exc)}`\n"
            self.emit("text_chunk", {"chunk": err_notice, "step": step})
            self.memory.add_model_message(text=err_notice)
        finally:
            self.is_running = False
            self._turn_auto_approve_edits = False
            self._turn_auto_approve_commands = False
            with self._approval_lock:
                for req in self.pending_approvals.values():
                    req["approved"] = False
                    req["event"].set()
                self.pending_approvals.clear()
            with self._steering_lock:
                self._steering_queue.clear()

            # Never falsely mark unfinished milestones completed; mark dangling in_progress items failed
            if self.current_milestones:
                changed = False
                for m in self.current_milestones:
                    if m.get("status") == "in_progress":
                        m["status"] = "failed"
                        changed = True
                if changed:
                    self.emit("milestone_update", {"milestones": list(self.current_milestones)})
            
            # Finalize and persist Checkpoint (files or created dirs)
            if self._current_checkpoint and (self._current_checkpoint["files"] or self._current_checkpoint.get("created_dirs")):
                self.checkpoints.append(self._current_checkpoint)
                if hasattr(self, "checkpoint_manager") and self.workspace_root and Path(self.workspace_root).is_dir():
                    try:
                        self.checkpoint_manager.create_checkpoint(
                            prompt=user_prompt,
                            description=f"Turn: {user_prompt[:50]}",
                            files_snapshot=self._current_checkpoint["files"],
                            checkpoint_id=self._current_checkpoint["id"],
                            created_dirs=self._current_checkpoint.get("created_dirs", []),
                        )
                    except Exception as exc:
                        logging.getLogger(__name__).debug("Failed to persist checkpoint: %s", exc)
                self.emit("checkpoint_created", {
                    "checkpoint_id": self._current_checkpoint["id"],
                    "files": list(self._current_checkpoint["files"].keys()),
                    "created_dirs": list(self._current_checkpoint.get("created_dirs", [])),
                    "prompt": user_prompt[:60]
                })

            self.emit("agent_finished", {
                "total_steps": step,
                "checkpoint_id": self._current_checkpoint["id"] if self._current_checkpoint else None,
                "modified_files": list(self._current_checkpoint["files"].keys()) if (self._current_checkpoint and self._current_checkpoint["files"]) else [],
                "can_undo": len(self._turn_history) > 0,
                "undo_count": len(self._turn_history),
            })

            # Trigger on_agent_finish event hooks if configured
            if self.hook_manager:
                try:
                    self.hook_manager.trigger_event("on_agent_finish")
                except Exception as exc:
                    logging.getLogger(__name__).debug("on_agent_finish hook error: %s", exc)

    def _run_post_edit_feedback(self, rel_path: str, res: Dict[str, Any], content: Optional[str] = None):
        """
        Closed-loop post-edit feedback: triggers `on_file_save` hooks and runs fast
        syntax diagnostics on edited code files, attaching concise actionable feedback
        to the tool result so the agent can self-correct in the same turn.
        """
        if not rel_path or not isinstance(res, dict):
            return
        try:
            self._turn_touched_files.add(str(rel_path).replace("\\", "/"))
        except Exception:
            pass
        if self.hook_manager:
            try:
                hook_results = self.hook_manager.trigger_event("on_file_save", file_path=rel_path) or []
                failures = [
                    {
                        "name": h.get("name", "hook"),
                        "exit_code": h.get("returncode", h.get("exit_code")),
                        "output": str(h.get("output") or "")[:600],
                    }
                    for h in hook_results
                    if isinstance(h, dict) and not h.get("success", True)
                ]
                if failures:
                    res["hook_failures"] = failures
            except Exception as exc:
                logging.getLogger(__name__).debug("on_file_save hook error: %s", exc)

        try:
            ext = Path(rel_path).suffix.lower()
            if ext in {".py", ".pyw", ".json", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".c", ".cpp", ".cc", ".cxx", ".h", ".hpp", ".cs", ".rs", ".java"}:
                text_to_check = content
                if text_to_check is None and self.workspace_root:
                    fp = Path(rel_path)
                    full = fp if fp.is_absolute() else (Path(self.workspace_root) / fp)
                    if full.is_file():
                        text_to_check = full.read_text(encoding="utf-8", errors="replace")
                if isinstance(text_to_check, str) and text_to_check.strip():
                    from ..polyglot.diagnostics import check_syntax
                    diags = check_syntax(rel_path, content=text_to_check, workspace_root=self.workspace_root)
                    errs = [d for d in diags if d.get("severity") == "error"]
                    if errs:
                        res["diagnostics_errors"] = errs[:8]
        except Exception as exc:
            logging.getLogger(__name__).debug("Post-edit syntax diagnostic failed for %s: %s", rel_path, exc)

    def _dispatch_tool(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        clean_name = name.split(":")[-1] if name else ""
        try:
            if clean_name == "read_file":
                req_start = args.get("start_line")
                req_end = args.get("end_line")
                saver_mode = self._normalize_credit_saver_mode(getattr(self, "credit_saver_mode", "balanced"))
                auto_cap = None
                if saver_mode != "off" and req_start is None and req_end is None:
                    auto_cap = 250 if saver_mode == "ultra" else 350
                    req_start = 1
                    req_end = auto_cap
                res = read_file(
                    path=args.get("path", ""),
                    start_line=req_start,
                    end_line=req_end,
                    workspace_root=self.workspace_root
                )
                if auto_cap and isinstance(res, dict) and res.get("success") and int(res.get("total_lines") or 0) > auto_cap:
                    res["truncated"] = True
                    res["note"] = (
                        f"[Credit Saver] Showing lines 1-{auto_cap} of {res['total_lines']}. "
                        f"Use read_file with start_line/end_line or search_code for specific sections."
                    )
                return res
            elif clean_name == "make_directory":
                self._snapshot_dir_before_create(args.get("path", ""))
                res = make_directory(
                    path=args.get("path", ""),
                    workspace_root=self.workspace_root,
                    auto_approve=True # permission was checked in engine
                )
                if res.get("success"):
                    self.emit("artifact", {
                        "title": f"Directory: {args.get('path')}",
                        "type": "directory",
                        "path": args.get("path")
                    })
                return res
            elif clean_name == "write_file":
                target_raw = args.get("path", "")
                if target_raw:
                    try:
                        self._snapshot_dir_before_create(str(Path(target_raw).parent))
                    except Exception:
                        pass
                self._snapshot_file_before_edit(target_raw)
                res = write_file(
                    path=args.get("path", ""),
                    content=args.get("content", ""),
                    overwrite=args.get("overwrite", True),
                    workspace_root=self.workspace_root,
                    auto_approve=True # permission was checked in engine
                )
                if res.get("success"):
                    self.emit("artifact", {
                        "title": f"Created: {args.get('path')}",
                        "type": "file",
                        "path": args.get("path"),
                        "content": args.get("content", "")
                    })
                    self._run_post_edit_feedback(args.get("path", ""), res, content=args.get("content", ""))
                return res
            elif clean_name == "edit_file":
                self._snapshot_file_before_edit(args.get("path", ""))
                res = edit_file(
                    path=args.get("path", ""),
                    target_block=args.get("target_block", ""),
                    replacement_block=args.get("replacement_block", ""),
                    workspace_root=self.workspace_root,
                    auto_approve=True, # permission was checked in engine
                    replace_all=bool(args.get("replace_all", False)),
                )
                if res.get("success") and "diff" in res:
                    self.emit("artifact", {
                        "title": f"Diff: {args.get('path')}",
                        "type": "diff",
                        "path": args.get("path"),
                        "diff": res["diff"],
                        "original_content": res.get("original_content", ""),
                        "new_content": res.get("new_content", "")
                    })
                if res.get("success"):
                    self._run_post_edit_feedback(args.get("path", ""), res, content=res.get("new_content"))
                return res
            elif clean_name == "run_command":
                def on_stream(line: str):
                    self.emit("terminal_output", {"line": line})

                default_timeout = max(10, min(300, int(getattr(self, "command_timeout_seconds", 60) or 60)))
                return run_command(
                    command=args.get("command", ""),
                    workspace_root=self.workspace_root,
                    timeout_seconds=int(args.get("timeout_seconds") or default_timeout),
                    auto_approve=True, # permission was checked in engine
                    on_output=on_stream
                )
            elif clean_name == "execute_code":
                return execute_code(
                    language=args.get("language", "python"),
                    code=args.get("code", ""),
                    workspace_root=self.workspace_root
                )
            elif clean_name == "list_directory":
                return list_directory(
                    path=args.get("path", "."),
                    max_depth=args.get("max_depth", 2),
                    workspace_root=self.workspace_root
                )
            elif clean_name == "search_code":
                return search_code(
                    query=args.get("query", ""),
                    path=args.get("path", "."),
                    file_pattern=args.get("file_pattern", "*"),
                    workspace_root=self.workspace_root
                )
            elif clean_name == "get_repo_map":
                return generate_repo_map(
                    workspace_root=self.workspace_root,
                    max_chars=int(args.get("max_chars", 3500))
                )
            elif clean_name == "search_web":
                return search_web(
                    query=args.get("query", ""),
                    max_results=int(args.get("max_results", 5))
                )
            elif clean_name == "fetch_url":
                return fetch_url(
                    url=args.get("url", ""),
                    max_chars=int(args.get("max_chars", 6000))
                )
            elif clean_name == "deep_research_web":
                return deep_research_web(
                    topic=args.get("topic", ""),
                    queries=args.get("queries") if isinstance(args.get("queries"), list) else None,
                    max_sources=int(args.get("max_sources", 5)),
                    follow_links=bool(args.get("follow_links", True)),
                )
            elif clean_name == "generate_image":
                out_path = args.get("output_path", "assets/generated.png")
                self._snapshot_file_before_edit(out_path)
                api_key = ""
                prov = self.provider
                if hasattr(prov, "api_keys") and getattr(prov, "api_keys", None):
                    keys = [k for k in prov.api_keys if k and k != "ollama-local"]
                    api_key = "\n".join(keys)
                if not api_key:
                    raw_k = getattr(prov, "api_key", "") or ""
                    if raw_k and raw_k != "ollama-local":
                        api_key = raw_k
                if not api_key and hasattr(prov, "_builtin_gemini") and prov._builtin_gemini is not None:
                    bg = prov._builtin_gemini
                    api_key = "\n".join(getattr(bg, "api_keys", []) or []) or getattr(bg, "api_key", "") or ""
                if not api_key and hasattr(prov, "_get_connection"):
                    gconn = prov._get_connection("gemini_builtin") or {}
                    api_key = str(gconn.get("api_key") or "")
                if not api_key and hasattr(prov, "app_config") and isinstance(prov.app_config, dict):
                    api_key = str(prov.app_config.get("gemini_api_key") or "")
                if not api_key:
                    from .. import config as _cfg_mod
                    api_key = str(_cfg_mod.load_config().get("gemini_api_key") or "")
                res = generate_image_asset(
                    prompt=args.get("prompt", ""),
                    output_path=out_path,
                    api_key=api_key,
                    workspace_root=self.workspace_root,
                    aspect_ratio=args.get("aspect_ratio", "1:1"),
                    image_size=args.get("image_size", "1K"),
                    model=args.get("model", "gemini-nano-banana-2.1"),
                    reference_image_path=args.get("reference_image_path"),
                    previous_interaction_id=args.get("previous_interaction_id"),
                )
                if res.get("success"):
                    import urllib.parse
                    rel = res.get("relative_path", out_path)
                    self.emit("artifact", {
                        "title": f"Image: {rel}",
                        "type": "image",
                        "path": rel,
                        "mime_type": res.get("mime_type", "image/png"),
                        "model": res.get("model", "gemini-nano-banana-2.1"),
                        "aspect_ratio": res.get("aspect_ratio", "1:1"),
                        "image_size": res.get("image_size", "1K"),
                        "interaction_id": res.get("interaction_id"),
                        "image_url": f"/api/workspace/raw-image?path={urllib.parse.quote(rel)}",
                        "content": res.get("message", "")
                    })
                    if self.hook_manager:
                        try:
                            self.hook_manager.trigger_event("on_file_save", file_path=rel)
                        except Exception:
                            pass
                return res
            elif self.mcp_manager and clean_name in self.mcp_manager.tool_routing:
                mcp_res = self.mcp_manager.call_tool(clean_name, args)
                return mcp_res or {"success": False, "error": f"MCP execution failed for {clean_name}"}
            else:
                return {"success": False, "error": f"Unknown tool: {name}"}
        except Exception as exc:
            return {"success": False, "error": f"Tool execution failed: {str(exc)}"}
