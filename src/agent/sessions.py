"""
Multi-Session Chat History & Persistence Manager.
Saves and loads chat sessions from local disk (sessions/*.json).
"""

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Dict, Any, List, Optional


def get_global_sessions_dir() -> Path:
    return Path.home() / ".gemcode" / "sessions"


class SessionManager:
    def __init__(self, workspace_root: str = ""):
        self._lock = threading.RLock()
        self.active_session_id: Optional[str] = None
        self.set_workspace(workspace_root)

    def set_workspace(self, workspace_root: str = ""):
        if workspace_root and str(workspace_root).strip():
            self.workspace_root = Path(workspace_root)
            self.sessions_dir = self.workspace_root / "sessions"
        else:
            self.workspace_root = Path.home() / ".gemcode"
            self.sessions_dir = get_global_sessions_dir()
        self.sessions_dir.mkdir(parents=True, exist_ok=True)

    def sanitize_session_id(self, session_id: str) -> str:
        return re.sub(r"[^a-zA-Z0-9_\-]", "", str(session_id))[:64]

    def create_session(self, title: str = "New Chat") -> Dict[str, Any]:
        session_id = str(uuid.uuid4())[:8]
        now = time.time()
        session_data = {
            "id": session_id,
            "title": title,
            "created_at": now,
            "updated_at": now,
            "messages": [],
            "artifacts": []
        }
        self.save_session(session_data)
        self.active_session_id = session_id
        return session_data

    def get_session_file(self, session_id: str) -> Path:
        clean_id = self.sanitize_session_id(session_id)
        if not clean_id:
            clean_id = "default"
        return self.sessions_dir / f"{clean_id}.json"

    def list_sessions(self) -> List[Dict[str, Any]]:
        sessions = []
        if not self.sessions_dir.exists():
            return []

        for f in self.sessions_dir.glob("*.json"):
            try:
                with open(f, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                    sessions.append({
                        "id": data.get("id", f.stem),
                        "title": data.get("title", "Untitled Session"),
                        "created_at": data.get("created_at", f.stat().st_ctime),
                        "updated_at": data.get("updated_at", f.stat().st_mtime),
                        "message_count": len(data.get("messages", []))
                    })
            except Exception:
                continue

        # Sort newest first
        sessions.sort(key=lambda s: s.get("updated_at", 0), reverse=True)
        return sessions

    def load_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        clean_id = self.sanitize_session_id(session_id)
        if not clean_id:
            return None
        sfile = self.get_session_file(clean_id)
        if not sfile.exists():
            return None
        try:
            with self._lock:
                with open(sfile, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                    self.active_session_id = clean_id
                    return data
        except Exception:
            return None

    def save_session(self, session_data: Dict[str, Any]) -> bool:
        if not isinstance(session_data, dict):
            return False
        session_id = session_data.get("id")
        clean_id = self.sanitize_session_id(session_id) if session_id else ""
        if not clean_id:
            return False
        payload = dict(session_data)
        payload["updated_at"] = time.time()
        sfile = self.get_session_file(clean_id)
        tmp_file = sfile.with_suffix(".json.tmp")
        try:
            with self._lock:
                with open(tmp_file, "w", encoding="utf-8") as fp:
                    json.dump(payload, fp, indent=2)
                os.replace(tmp_file, sfile)
            return True
        except Exception:
            try:
                if tmp_file.exists():
                    tmp_file.unlink()
            except Exception:
                pass
            return False

    def delete_session(self, session_id: str) -> bool:
        sfile = self.get_session_file(session_id)
        if sfile.exists():
            try:
                sfile.unlink()
                if self.active_session_id == session_id:
                    self.active_session_id = None
                return True
            except Exception:
                return False
        return False

    def rename_session(self, session_id: str, new_title: str) -> bool:
        clean_title = new_title.strip()
        if not clean_title:
            return False
        sess = self.load_session(session_id)
        if not sess:
            return False
        sess["title"] = clean_title[:64]
        return self.save_session(sess)

    @staticmethod
    def search_sessions_in_dir(sessions_dir: Path, query: str, limit: int = 30) -> List[Dict[str, Any]]:
        """Fast case-insensitive search across session JSON files in a given directory."""
        q = (query or "").strip().lower()
        if not q or not sessions_dir.exists():
            return []
        matches: List[Dict[str, Any]] = []
        for f in sessions_dir.glob("*.json"):
            try:
                raw_txt = f.read_text(encoding="utf-8", errors="replace")
                if q not in raw_txt.lower():
                    continue
                data = json.loads(raw_txt)
                title = str(data.get("title") or "Untitled Session")
                snippet = ""
                for msg in data.get("messages", []) or []:
                    if not isinstance(msg, dict):
                        continue
                    candidate_texts: List[str] = []
                    if isinstance(msg.get("content"), str):
                        candidate_texts.append(msg["content"])
                    for part in msg.get("parts") or []:
                        if isinstance(part, dict) and isinstance(part.get("text"), str):
                            candidate_texts.append(part["text"])
                    for ct in candidate_texts:
                        pos = ct.lower().find(q)
                        if pos >= 0:
                            start = max(0, pos - 24)
                            end = min(len(ct), pos + len(q) + 48)
                            snippet = ct[start:end].replace("\n", " ").strip()
                            break
                    if snippet:
                        break
                if not snippet and q in title.lower():
                    snippet = title
                if not snippet:
                    continue
                matches.append({
                    "id": data.get("id", f.stem),
                    "title": title,
                    "snippet": snippet,
                    "created_at": data.get("created_at", f.stat().st_ctime),
                    "updated_at": data.get("updated_at", f.stat().st_mtime),
                    "message_count": len(data.get("messages", [])),
                })
            except Exception:
                continue
        matches.sort(key=lambda s: s.get("updated_at", 0), reverse=True)
        return matches[:max(1, int(limit or 30))]

    def search_sessions(self, query: str, limit: int = 30) -> List[Dict[str, Any]]:
        """Fast case-insensitive search across stored session titles and message contents."""
        if not (query or "").strip():
            return self.list_sessions()[:limit]
        return self.search_sessions_in_dir(self.sessions_dir, query, limit=limit)
