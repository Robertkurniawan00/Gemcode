"""
Workspace Checkpoint & Rollback Manager for GemCode.
Provides persistent, point-in-time workspace snapshots and 1-click rollback,
supporting both Git-initialized repositories and standalone folder workspaces.
Snapshots are stored in .gemini/checkpoints/ with metadata index.
"""

import hashlib
import json
import shutil
import time
import uuid
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional


class CheckpointManager:
    def __init__(self, workspace_root: str = "."):
        self._has_workspace = False
        self.set_workspace(workspace_root)

    def _ensure_storage(self):
        if not self._has_workspace:
            return
        try:
            self.checkpoints_dir.mkdir(parents=True, exist_ok=True)
            if not self.index_file.exists():
                self.index_file.write_text(json.dumps([], indent=2), encoding="utf-8")
        except Exception:
            pass

    def set_workspace(self, new_workspace: str):
        self._has_workspace = bool(new_workspace and str(new_workspace).strip())
        if self._has_workspace:
            self.workspace_root = Path(new_workspace).resolve()
            self.checkpoints_dir = self.workspace_root / ".gemini" / "checkpoints"
            self.index_file = self.checkpoints_dir / "index.json"
            self._ensure_storage()
        else:
            self.workspace_root = Path.home() / ".gemcode"
            self.checkpoints_dir = self.workspace_root / "checkpoints"
            self.index_file = self.checkpoints_dir / "index.json"

    def _load_index(self) -> List[Dict[str, Any]]:
        if not self.index_file.exists():
            return []
        try:
            return json.loads(self.index_file.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _save_index(self, index_data: List[Dict[str, Any]]):
        try:
            self.index_file.write_text(json.dumps(index_data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _is_git_repo(self) -> bool:
        return (self.workspace_root / ".git").exists()

    def _get_git_commit(self) -> Optional[str]:
        if not self._is_git_repo():
            return None
        try:
            res = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=str(self.workspace_root),
                capture_output=True,
                text=True,
                timeout=3
            )
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception:
            pass
        return None

    def create_checkpoint(
        self,
        prompt: str = "",
        description: str = "",
        files_snapshot: Optional[Dict[str, Optional[str]]] = None,
        checkpoint_id: Optional[str] = None,
        created_dirs: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Creates and persists a new workspace checkpoint.
        files_snapshot maps relative_file_path -> original_content (or None if newly created).
        """
        checkpoint_id = checkpoint_id or f"ckpt_{int(time.time())}_{uuid.uuid4().hex[:6]}"
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        files = files_snapshot or {}
        dirs_list = list(created_dirs or [])

        ckpt_dir = self.checkpoints_dir / checkpoint_id
        if self._has_workspace:
            ckpt_dir.mkdir(parents=True, exist_ok=True)

        # Store file contents in checkpoint folder (preserving raw bytes for binaries and exact CRLF/LF for text)
        file_records = []
        max_blob_bytes = 4 * 1024 * 1024
        for rel_path, orig_content in files.items():
            is_binary = isinstance(orig_content, (bytes, bytearray))
            too_large = is_binary and len(orig_content) > max_blob_bytes
            record = {"path": rel_path, "existed": orig_content is not None, "binary": is_binary}
            if too_large:
                record["skipped_large_binary"] = True
            elif orig_content is not None and self._has_workspace:
                # Save collision-free backup filename safe across NTFS & MAX_PATH
                path_hash = hashlib.sha1(rel_path.encode("utf-8", errors="replace")).hexdigest()[:8]
                leaf = Path(rel_path).name.replace(":", "_")[:40] or "file"
                safe_name = f"{path_hash}_{leaf}"
                backup_path = ckpt_dir / safe_name
                if is_binary:
                    backup_path.write_bytes(bytes(orig_content))
                else:
                    with open(backup_path, "w", encoding="utf-8", errors="replace", newline="") as bf:
                        bf.write(str(orig_content))
                record["backup_name"] = safe_name
            file_records.append(record)

        git_sha = self._get_git_commit() if self._has_workspace else None
        clean_desc = description or (f"Turn: {prompt[:50]}..." if prompt else "Manual Workspace Snapshot")

        meta = {
            "id": checkpoint_id,
            "timestamp": timestamp,
            "description": clean_desc,
            "prompt": prompt,
            "file_count": len(files),
            "files": file_records,
            "created_dirs": dirs_list,
            "git_commit": git_sha
        }

        if self._has_workspace:
            # Save checkpoint metadata file
            (ckpt_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

            # Update index
            index_data = self._load_index()
            index_data.insert(0, {
                "id": checkpoint_id,
                "timestamp": timestamp,
                "description": clean_desc,
                "prompt": prompt[:60],
                "file_count": len(files),
                "git_commit": git_sha
            })
            # Keep maximum 50 checkpoints on index and prune orphaned dirs on disk
            kept = index_data[:50]
            stale = index_data[50:]
            self._save_index(kept)
            for old_entry in stale:
                old_id = old_entry.get("id")
                if old_id:
                    old_dir = self.checkpoints_dir / str(old_id)
                    if old_dir.is_dir():
                        shutil.rmtree(old_dir, ignore_errors=True)

        return {"success": True, "checkpoint": meta}

    def list_checkpoints(self) -> List[Dict[str, Any]]:
        """Returns the list of recorded checkpoints ordered newest first."""
        return self._load_index()

    def get_checkpoint(self, checkpoint_id: str) -> Optional[Dict[str, Any]]:
        meta_file = self.checkpoints_dir / checkpoint_id / "meta.json"
        if meta_file.exists():
            try:
                return json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return None

    def rollback_checkpoint(self, checkpoint_id: str) -> Dict[str, Any]:
        """
        Surgically restores files from the specified checkpoint back into the workspace.
        """
        meta = self.get_checkpoint(checkpoint_id)
        if not meta:
            return {"success": False, "error": f"Checkpoint '{checkpoint_id}' not found"}

        ckpt_dir = self.checkpoints_dir / checkpoint_id
        restored = []
        deleted = []
        errors = []

        for f_rec in meta.get("files", []):
            rel_path = f_rec.get("path")
            if not rel_path:
                continue

            target_path = Path(rel_path) if Path(rel_path).is_absolute() else (self.workspace_root / rel_path)

            if not f_rec.get("existed"):
                # File was newly created during the turn -> delete it to revert
                if target_path.exists():
                    try:
                        target_path.unlink()
                        deleted.append(rel_path)
                    except Exception as ex:
                        errors.append(f"Failed to delete {rel_path}: {ex}")
            else:
                # File existed -> restore from backup
                safe_name = f_rec.get("backup_name")
                if safe_name:
                    backup_file = ckpt_dir / safe_name
                    if backup_file.exists():
                        try:
                            target_path.parent.mkdir(parents=True, exist_ok=True)
                            if f_rec.get("binary"):
                                target_path.write_bytes(backup_file.read_bytes())
                            else:
                                with open(backup_file, "r", encoding="utf-8", errors="replace", newline="") as bf:
                                    raw_txt = bf.read()
                                with open(target_path, "w", encoding="utf-8", newline="") as tf:
                                    tf.write(raw_txt)
                            restored.append(rel_path)
                        except Exception as ex:
                            errors.append(f"Failed to restore {rel_path}: {ex}")

        removed_dirs = []
        for rel_dir in reversed(meta.get("created_dirs", [])):
            if not rel_dir:
                continue
            d_path = Path(rel_dir) if Path(rel_dir).is_absolute() else (self.workspace_root / rel_dir)
            if d_path.exists() and d_path.is_dir():
                try:
                    d_path.rmdir()
                    removed_dirs.append(rel_dir)
                except OSError:
                    # Directory still contains untracked files; keep safe
                    pass

        return {
            "success": True,
            "checkpoint_id": checkpoint_id,
            "description": meta.get("description", ""),
            "restored_files": restored,
            "deleted_files": deleted,
            "removed_dirs": removed_dirs,
            "errors": errors
        }
