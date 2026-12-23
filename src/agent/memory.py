"""
Memory and Conversation History Manager for GemCode.
Manages multi-turn history, tool calls, tool responses, and thinking traces.
"""

import copy
from pathlib import Path
from typing import List, Dict, Any, Optional


class ConversationMemory:
    def __init__(self, max_turns: int = 50):
        self.max_turns = max_turns
        self.messages: List[Dict[str, Any]] = []

    def add_user_message(self, text: str, images: Optional[List[Dict[str, str]]] = None):
        parts: List[Dict[str, Any]] = []
        if text:
            parts.append({"text": text})
        if images:
            for img in images:
                mime = img.get("mime_type", "image/png")
                b64_data = img.get("data", "")
                if b64_data.startswith("data:"):
                    if "," in b64_data:
                        b64_data = b64_data.split(",", 1)[1]
                parts.append({
                    "inline_data": {
                        "mime_type": mime,
                        "data": b64_data
                    }
                })
        self.messages.append({
            "role": "user",
            "parts": parts
        })

    def add_model_message(
        self,
        text: Optional[str] = None,
        tool_calls: Optional[List[Dict[str, Any]]] = None,
        thinking: Optional[str] = None,
        raw_parts: Optional[List[Dict[str, Any]]] = None
    ):
        if raw_parts:
            cleaned_parts = []
            for p in raw_parts:
                p_copy = dict(p)
                if "functionCall" in p_copy:
                    fc = p_copy["functionCall"]
                    if isinstance(fc, dict):
                        ts = p_copy.get("thoughtSignature") or fc.get("thoughtSignature") or fc.get("thought_signature")
                        p_copy["thoughtSignature"] = ts or "skip_thought_signature_validator"
                        p_copy["functionCall"] = {k: v for k, v in fc.items() if k in ["name", "args", "id"]}
                    p_copy.pop("thought_signature", None)
                cleaned_parts.append(p_copy)
            self.messages.append({
                "role": "model",
                "parts": cleaned_parts
            })
            return

        parts: List[Dict[str, Any]] = []
        if thinking:
            parts.append({"thought": thinking})
        if text:
            parts.append({"text": text})
        if tool_calls:
            for tc in tool_calls:
                fc_data: Dict[str, Any] = {
                    "name": tc["name"],
                    "args": tc.get("args", {})
                }
                if "id" in tc:
                    fc_data["id"] = tc["id"]
                ts = tc.get("thoughtSignature") or tc.get("thought_signature") or "skip_thought_signature_validator"
                parts.append({
                    "functionCall": fc_data,
                    "thoughtSignature": ts
                })

        self.messages.append({
            "role": "model",
            "parts": parts
        })

    def add_tool_response(self, tool_name: str, response_data: Dict[str, Any], call_id: Optional[str] = None):
        fn_resp: Dict[str, Any] = {
            "name": tool_name,
            "response": {"output": response_data}
        }
        if call_id:
            fn_resp["id"] = call_id
        self.messages.append({
            "role": "function",
            "parts": [{
                "functionResponse": fn_resp
            }]
        })

    def get_gemini_contents(self) -> List[Dict[str, Any]]:
        """
        Formats internal messages into clean Gemini API payload.
        Ensures cryptographic thought signatures are preserved for Gemini 3.x/4 reasoning models.
        If a historical tool call lacks a cryptographic thought signature (e.g. from restored sessions),
        it injects 'skip_thought_signature_validator' to prevent Gemini API 400 Bad Request validation errors.
        """
        contents: List[Dict[str, Any]] = []

        for msg in self.messages:
            gemini_parts = []
            role = msg.get("role", "user")

            for part in msg.get("parts", []):
                if "text" in part and part["text"]:
                    gemini_parts.append({"text": part["text"]})
                elif "inline_data" in part or "inlineData" in part:
                    data_obj = part.get("inline_data") or part.get("inlineData") or {}
                    mime = data_obj.get("mime_type") or data_obj.get("mimeType") or "image/png"
                    b64 = data_obj.get("data", "")
                    gemini_parts.append({
                        "inline_data": {
                            "mime_type": mime,
                            "data": b64
                        }
                    })
                elif "functionCall" in part:
                    fc = part.get("functionCall") or {}
                    ts = (
                        part.get("thoughtSignature")
                        or part.get("thought_signature")
                        or (fc.get("thoughtSignature") if isinstance(fc, dict) else None)
                        or (fc.get("thought_signature") if isinstance(fc, dict) else None)
                    )
                    effective_ts = ts if ts else "skip_thought_signature_validator"

                    if isinstance(fc, dict):
                        fc_clean = {k: v for k, v in fc.items() if k in ["name", "args", "id"]}
                    else:
                        fc_clean = {}

                    gemini_parts.append({
                        "functionCall": fc_clean,
                        "thoughtSignature": effective_ts
                    })

                elif "functionResponse" in part:
                    fr_orig = part.get("functionResponse")
                    gemini_parts.append(copy.deepcopy(part) if isinstance(fr_orig, dict) else dict(part))

            if gemini_parts:
                contents.append({
                    "role": "user" if role == "function" else role,
                    "parts": gemini_parts
                })

        return contents

    def clear(self):
        self.messages = []

    def compact(self, summary_text: str):
        """
        Replaces older verbose historical turns with a single milestone briefing,
        dramatically freeing up context tokens while preserving continuity.
        """
        compacted_msg = {
            "role": "user",
            "parts": [{
                "text": (
                    f"### 📦 Compacted Context Briefing\n"
                    f"The following is a condensed engineering summary of our previous session history:\n\n"
                    f"{summary_text}\n\n"
                    f"Please maintain full awareness of this milestone context for all subsequent tasks."
                )
            }]
        }
        ack_msg = {
            "role": "model",
            "parts": [{
                "text": "Understood. I have absorbed the compacted session context and am ready to proceed with the next task."
            }]
        }
        self.messages = [compacted_msg, ack_msg]

    def estimate_chars(self) -> int:
        total = 0
        for msg in self.messages:
            for p in msg.get("parts", []):
                if isinstance(p, dict):
                    if "text" in p:
                        total += len(str(p.get("text") or ""))
                    elif "functionResponse" in p:
                        total += len(str(p.get("functionResponse") or ""))
                    elif "functionCall" in p:
                        total += len(str(p.get("functionCall") or ""))
        return total

    def get_pruned_gemini_contents(
        self,
        keep_recent_msgs: int = 6,
        min_stub_chars: int = 420,
        block_align: int = 4,
    ) -> tuple[List[Dict[str, Any]], Dict[str, int]]:
        """
        Returns Gemini-formatted contents with stale historical tool outputs
        (older than `keep_recent_msgs`) replaced by concise 1-line stubs.
        Aligns the pruned prefix boundary in fixed blocks when large enough so
        upstream prefix caches remain stable across consecutive turns.
        Does NOT mutate `self.messages`, preserving full session replay/export.
        """
        contents = self.get_gemini_contents()
        stats = {"evicted_outputs": 0, "chars_saved": 0, "tokens_saved": 0}
        raw_cutoff = max(0, len(contents) - max(2, int(keep_recent_msgs)))
        if block_align > 1 and raw_cutoff >= block_align:
            cutoff = (raw_cutoff // block_align) * block_align
        else:
            cutoff = raw_cutoff
        if cutoff <= 0:
            return contents, stats

        for idx in range(cutoff):
            msg = contents[idx]
            parts = msg.get("parts") or []
            for p in parts:
                if not isinstance(p, dict) or "functionResponse" not in p:
                    continue
                fr = p["functionResponse"]
                if not isinstance(fr, dict):
                    continue
                tool_name = str(fr.get("name") or "tool")
                resp = fr.get("response")
                raw_len = len(str(resp or ""))
                if raw_len < min_stub_chars:
                    continue
                if isinstance(resp, str) and resp.startswith("[Credit Saver:"):
                    continue
                if isinstance(resp, dict) and str(resp.get("output", "")).startswith("[Credit Saver:"):
                    continue
                stub = f"[Credit Saver: omitted older {tool_name} output ({raw_len} chars); re-read if needed]"
                fr["response"] = {"output": stub}
                saved = max(0, raw_len - len(stub))
                if saved > 0:
                    stats["evicted_outputs"] += 1
                    stats["chars_saved"] += saved
                    stats["tokens_saved"] += max(1, saved // 4)
        return contents, stats

    def auto_compact_extractive(self, keep_recent_msgs: int = 6) -> Dict[str, Any]:
        """
        Zero-cost extractive compaction: summarizes older messages locally without
        spending an extra LLM API call, keeping the latest `keep_recent_msgs` intact.
        """
        if len(self.messages) <= keep_recent_msgs + 2:
            return {"compacted": False, "chars_saved": 0, "tokens_saved": 0}

        before_chars = self.estimate_chars()
        cutoff = max(2, len(self.messages) - keep_recent_msgs)

        def _is_safe_compact_start(idx: int) -> bool:
            if idx <= 1 or idx >= len(self.messages):
                return False
            role = self.messages[idx].get("role")
            if role == "user":
                return True
            if role == "model":
                # Safe only when preceded by tool output or user turn (never splitting model->function pairs)
                prev_role = self.messages[idx - 1].get("role")
                return prev_role in ("function", "user")
            return False

        while cutoff > 1 and not _is_safe_compact_start(cutoff):
            cutoff -= 1
        if not _is_safe_compact_start(cutoff):
            cutoff = max(2, len(self.messages) - keep_recent_msgs)
            while cutoff < len(self.messages) and not _is_safe_compact_start(cutoff):
                cutoff += 1
        if not _is_safe_compact_start(cutoff):
            return {"compacted": False, "chars_saved": 0, "tokens_saved": 0}
        older = self.messages[:cutoff]
        recent = self.messages[cutoff:]

        user_goals: List[str] = []
        tools_used: List[str] = []
        for msg in older:
            role = msg.get("role")
            for p in msg.get("parts", []):
                if not isinstance(p, dict):
                    continue
                if role == "user" and p.get("text"):
                    txt = str(p["text"]).strip().splitlines()[0][:140]
                    if txt and not txt.startswith("### 📦 Compacted"):
                        user_goals.append(txt)
                elif "functionCall" in p and isinstance(p["functionCall"], dict):
                    fc = p["functionCall"]
                    tname = str(fc.get("name") or "")
                    args = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                    target = args.get("path") or args.get("command") or args.get("query") or ""
                    entry = f"{tname}({str(target)[:60]})" if target else tname
                    if entry and entry not in tools_used:
                        tools_used.append(entry)

        summary_lines = ["### 📦 Auto-Compacted Session Context (Credit Saver)"]
        if user_goals:
            summary_lines.append("Earlier user requests:")
            for g in user_goals[-6:]:
                summary_lines.append(f"- {g}")
        if tools_used:
            summary_lines.append("Earlier tool actions:")
            summary_lines.append("- " + ", ".join(tools_used[-16:]))

        compacted_msg = {"role": "user", "parts": [{"text": "\n".join(summary_lines)}]}
        ack_msg = {"role": "model", "parts": [{"text": "Context absorbed. Continuing."}]}
        self.messages = [compacted_msg, ack_msg] + recent
        after_chars = self.estimate_chars()
        saved = max(0, before_chars - after_chars)
        return {
            "compacted": True,
            "removed_messages": len(older),
            "chars_saved": saved,
            "tokens_saved": max(1, saved // 4) if saved >= 4 else 0,
        }

    def export_history(self) -> List[Dict[str, Any]]:
        return self.messages

    def import_history(self, history: List[Dict[str, Any]]):
        self.messages = history


def load_project_memory(workspace_root: str, max_chars: int = 1500) -> str:
    """Loads verified workspace notes/commands from `.gemini/project_memory.md`."""
    if not workspace_root or not str(workspace_root).strip():
        return ""
    try:
        ws = Path(workspace_root)
        if not ws.is_dir():
            return ""
        mem_file = ws / ".gemini" / "project_memory.md"
        if not mem_file.is_file():
            return ""
        txt = mem_file.read_text(encoding="utf-8", errors="replace").strip()
        if len(txt) > max_chars:
            txt = txt[:max_chars].rsplit("\n", 1)[0] + "\n... (truncated)"
        return txt
    except Exception:
        return ""


def append_project_memory(workspace_root: str, note: str, max_entries: int = 25) -> Dict[str, Any]:
    """Appends a deduplicated learned fact/command into `.gemini/project_memory.md`."""
    if not workspace_root or not str(workspace_root).strip():
        return {"success": False, "error": "No active workspace is open."}
    ws = Path(workspace_root)
    if not ws.is_dir():
        return {"success": False, "error": "Workspace directory does not exist."}
    clean_note = " ".join(str(note or "").splitlines()).strip()
    if not clean_note:
        return {"success": False, "error": "Memory note cannot be empty."}
    mem_dir = ws / ".gemini"
    mem_dir.mkdir(parents=True, exist_ok=True)
    mem_file = mem_dir / "project_memory.md"
    existing_lines: List[str] = []
    if mem_file.is_file():
        existing_lines = [
            ln.strip() for ln in mem_file.read_text(encoding="utf-8", errors="replace").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
    bullet = clean_note if clean_note.startswith("- ") else f"- {clean_note}"
    if bullet not in existing_lines:
        existing_lines.append(bullet)
    kept = existing_lines[-max_entries:]
    body = "# Project Learned Memory\n\n" + "\n".join(kept) + "\n"
    mem_file.write_text(body, encoding="utf-8")
    return {"success": True, "path": ".gemini/project_memory.md", "entries": len(kept), "content": body}
