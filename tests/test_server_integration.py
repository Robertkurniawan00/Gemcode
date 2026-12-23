import json
import os
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch, MagicMock

import requests

import src.config as config_mod
from src.agent.engine import AgentEngine
from src.agent.sessions import SessionManager, get_global_sessions_dir
from src.providers.base import BaseLLMProvider
from src.providers.gemini_api import GeminiAPIProvider
from src.server.app import GemCodeServer, create_handler_class


class MultiWriteProvider(BaseLLMProvider):
    def __init__(self, target_dir: Path):
        self.target_dir = target_dir
        self.turn = 0

    def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None):
        self.turn += 1
        if self.turn == 1:
            return {
                "text": "",
                "thought": "",
                "tool_calls": [
                    {
                        "name": "write_file",
                        "args": {"path": str(self.target_dir / "a.txt"), "content": "alpha"},
                        "id": "call_a",
                    },
                    {
                        "name": "write_file",
                        "args": {"path": str(self.target_dir / "b.txt"), "content": "beta"},
                        "id": "call_b",
                    },
                ],
                "model_used": "gemini-3.5-flash",
                "finish_reason": "STOP",
            }
        return {
            "text": "Both files written.",
            "thought": "",
            "tool_calls": [],
            "model_used": "gemini-3.5-flash",
            "finish_reason": "STOP",
        }


class TestServerIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.cfg_file = self.tmp_path / "settings.json"
        self.cfg_file.write_text(
            json.dumps({
                "provider": "gemini_api",
                "model": "gemini-4-carbon",
                "gemini_api_key": "",
                "workspace_dir": "",
                "restore_last_workspace": False,
                "auto_approve_commands": False,
                "auto_approve_file_edits": False,
                "recent_workspaces": [],
            }),
            encoding="utf-8",
        )
        self.patcher = patch.object(config_mod, "CONFIG_FILE", self.cfg_file)
        self.patcher.start()

        self.server = GemCodeServer(host="127.0.0.1", port=0, workspace_override=None)
        handler_cls = create_handler_class(self.server)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = self.httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.patcher.stop()
        self.tmp_dir.cleanup()

    def test_clean_startup_and_global_sessions_dir(self):
        resp = requests.get(f"{self.base_url}/api/state", timeout=5)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["workspace"], "")
        self.assertFalse(data["has_workspace"])
        self.assertEqual(data["git_branch"], "no-workspace")
        self.assertEqual(self.server.session_manager.sessions_dir, get_global_sessions_dir())

    def test_workspace_switch_and_close_syncs_agent_and_sessions(self):
        proj_dir = self.tmp_path / "my_office_proj"
        proj_dir.mkdir(parents=True, exist_ok=True)

        sw_resp = requests.post(
            f"{self.base_url}/api/workspace/switch",
            json={"path": str(proj_dir)},
            timeout=5,
        )
        self.assertEqual(sw_resp.status_code, 200)
        self.assertTrue(sw_resp.json()["success"])
        self.assertEqual(Path(self.server.workspace_root).resolve(), proj_dir.resolve())
        self.assertEqual(Path(self.server.agent.workspace_root).resolve(), proj_dir.resolve())
        self.assertEqual(self.server.session_manager.sessions_dir.resolve(), (proj_dir / "sessions").resolve())

        st_resp = requests.get(f"{self.base_url}/api/state", timeout=5).json()
        self.assertTrue(st_resp["has_workspace"])

        cl_resp = requests.post(f"{self.base_url}/api/workspace/close", json={}, timeout=5)
        self.assertEqual(cl_resp.status_code, 200)
        self.assertTrue(cl_resp.json()["success"])
        self.assertEqual(self.server.workspace_root, "")
        self.assertEqual(self.server.agent.workspace_root, "")
        self.assertEqual(self.server.session_manager.sessions_dir, get_global_sessions_dir())

    def test_allow_all_turn_approval_via_http_endpoint(self):
        proj_dir = self.tmp_path / "batch_proj"
        proj_dir.mkdir(parents=True, exist_ok=True)

        events = []
        self.server.agent = AgentEngine(
            provider=MultiWriteProvider(proj_dir),
            workspace_root=str(proj_dir),
            auto_approve_commands=False,
            auto_approve_edits=False,
            event_callback=lambda evt: events.append(evt),
        )

        worker = threading.Thread(target=lambda: self.server.agent.run("create a.txt and b.txt"), daemon=True)
        worker.start()

        req_id = None
        deadline = time.time() + 5.0
        while time.time() < deadline:
            for evt in list(events):
                if evt["type"] == "approval_required":
                    req_id = evt["data"]["request_id"]
                    break
            if req_id:
                break
            time.sleep(0.05)

        self.assertIsNotNone(req_id, "Expected approval_required event for first write_file")

        app_resp = requests.post(
            f"{self.base_url}/api/approve",
            json={"request_id": req_id, "approved": True, "allow_all_turn": True},
            timeout=5,
        )
        self.assertEqual(app_resp.status_code, 200)
        self.assertTrue(app_resp.json()["success"])
        self.assertTrue(app_resp.json()["allow_all_turn"])

        worker.join(timeout=5.0)
        self.assertFalse(worker.is_alive())

        # Both files must be written with only 1 approval prompt
        self.assertEqual((proj_dir / "a.txt").read_text(encoding="utf-8"), "alpha")
        self.assertEqual((proj_dir / "b.txt").read_text(encoding="utf-8"), "beta")
        approval_events = [e for e in events if e["type"] == "approval_required"]
        self.assertEqual(len(approval_events), 1)
        self.assertFalse(self.server.agent._turn_auto_approve_edits)

        step_done_events = [e for e in events if e["type"] == "step_done"]
        self.assertTrue(any(e["data"].get("model_used") == "gemini-3.5-flash" for e in step_done_events))

    def test_provider_sets_include_thoughts_when_budget_positive(self):
        captured_payloads = []
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.iter_lines.return_value = iter([
            'data: {"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]}'
        ])
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False

        def fake_post(url, json=None, **kwargs):
            captured_payloads.append(json)
            return mock_resp

        prov = GeminiAPIProvider(api_key="test-key", model_name="gemini-4-argon", thinking_budget=2048)
        with patch("src.providers.gemini_api.requests.post", side_effect=fake_post):
            res = prov.generate_turn(
                contents=[{"role": "user", "parts": [{"text": "hi"}]}],
                tools=[],
                system_instruction="sys",
            )

        self.assertEqual(res["text"], "ok")
        self.assertEqual(res["model_used"], "gemini-4-argon")
        tc = captured_payloads[0]["generationConfig"]["thinkingConfig"]
        self.assertEqual(tc["thinkingBudget"], 2048)
        self.assertTrue(tc["includeThoughts"])

    def test_session_manager_explicit_empty_uses_global_dir(self):
        sm = SessionManager("")
        self.assertEqual(sm.sessions_dir, get_global_sessions_dir())

    def test_projects_hub_exposes_global_chats_and_loads_them(self):
        fake_global = self.tmp_path / "global_home" / "sessions"
        fake_global.mkdir(parents=True, exist_ok=True)
        (fake_global / "g123.json").write_text(
            json.dumps({
                "id": "g123",
                "title": "Global Test Chat",
                "updated_at": 1000.0,
                "messages": [{"role": "user", "parts": [{"text": "hello global"}]}],
            }),
            encoding="utf-8",
        )
        proj_dir = self.tmp_path / "proj_active"
        proj_dir.mkdir(parents=True, exist_ok=True)
        requests.post(f"{self.base_url}/api/workspace/switch", json={"path": str(proj_dir)}, timeout=5)

        with patch("src.server.app.get_global_sessions_dir", return_value=fake_global):
            proj_resp = requests.get(f"{self.base_url}/api/projects", timeout=5)
            self.assertEqual(proj_resp.status_code, 200)
            projects = proj_resp.json()["projects"]
            global_entries = [p for p in projects if p.get("is_global")]
            self.assertEqual(len(global_entries), 1)
            self.assertEqual(global_entries[0]["sessions"][0]["id"], "g123")

            sess_resp = requests.get(f"{self.base_url}/api/session?id=g123", timeout=5)
            self.assertEqual(sess_resp.status_code, 200)
            self.assertEqual(sess_resp.json()["session"]["title"], "Global Test Chat")

    def test_git_and_rules_endpoints_guard_empty_workspace_and_traversal(self):
        # Empty workspace should not mutate IDE directory
        rules_resp = requests.post(f"{self.base_url}/api/rules", json={"rules": "hacked"}, timeout=5)
        self.assertEqual(rules_resp.status_code, 400)
        self.assertFalse(rules_resp.json()["success"])

        git_status = requests.get(f"{self.base_url}/api/git/status", timeout=5).json()
        self.assertEqual(git_status["branch"], "no-workspace")

        # Open a workspace and verify /api/git/diff blocks traversal
        proj_dir = self.tmp_path / "git_proj"
        proj_dir.mkdir(parents=True, exist_ok=True)
        secret_file = self.tmp_path / "outside_secret.txt"
        secret_file.write_text("TOP_SECRET_DATA", encoding="utf-8")
        requests.post(f"{self.base_url}/api/workspace/switch", json={"path": str(proj_dir)}, timeout=5)

        diff_resp = requests.post(
            f"{self.base_url}/api/git/diff",
            json={"file": "../outside_secret.txt"},
            timeout=5,
        )
        self.assertEqual(diff_resp.status_code, 403)
        self.assertNotIn("TOP_SECRET_DATA", diff_resp.text)

    def test_empty_workspace_guards_preview_files_search_and_repomap(self):
        # Preview must not leak IDE files when no workspace is open
        preview_leak = requests.get(f"{self.base_url}/preview/main.py", timeout=5)
        self.assertEqual(preview_leak.status_code, 404)

        preview_index = requests.get(f"{self.base_url}/preview/index.html", timeout=5)
        self.assertEqual(preview_index.status_code, 200)
        self.assertIn("Live Web Browser Preview", preview_index.text)

        search_resp = requests.post(f"{self.base_url}/api/search", json={"query": "GemCode"}, timeout=5)
        self.assertEqual(search_resp.status_code, 400)

        create_resp = requests.post(f"{self.base_url}/api/files/create", json={"path": "x.txt", "type": "file"}, timeout=5)
        self.assertEqual(create_resp.status_code, 400)

        repomap_resp = requests.get(f"{self.base_url}/api/repomap", timeout=5)
        self.assertEqual(repomap_resp.status_code, 400)

        ckpt_resp = requests.post(f"{self.base_url}/api/checkpoints/create", json={"description": "x"}, timeout=5)
        self.assertEqual(ckpt_resp.status_code, 400)

    def test_global_session_export_rename_delete_with_active_workspace(self):
        fake_global = self.tmp_path / "global_sess_ops"
        fake_global.mkdir(parents=True, exist_ok=True)
        (fake_global / "g999.json").write_text(
            json.dumps({
                "id": "g999",
                "title": "Old Global Title",
                "updated_at": 1000.0,
                "messages": [{"role": "user", "parts": [{"text": "hi global"}]}],
            }),
            encoding="utf-8",
        )
        proj_dir = self.tmp_path / "proj_other"
        proj_dir.mkdir(parents=True, exist_ok=True)
        requests.post(f"{self.base_url}/api/workspace/switch", json={"path": str(proj_dir)}, timeout=5)

        with patch("src.server.app.get_global_sessions_dir", return_value=fake_global):
            exp_resp = requests.get(f"{self.base_url}/api/sessions/export?id=g999&format=markdown", timeout=5)
            self.assertEqual(exp_resp.status_code, 200)
            self.assertIn("Old Global Title", exp_resp.text)

            ren_resp = requests.post(
                f"{self.base_url}/api/sessions/rename",
                json={"id": "g999", "title": "Renamed Global", "project_path": ""},
                timeout=5,
            )
            self.assertTrue(ren_resp.json()["success"])
            self.assertEqual(json.loads((fake_global / "g999.json").read_text(encoding="utf-8"))["title"], "Renamed Global")

            del_resp = requests.post(
                f"{self.base_url}/api/sessions/delete",
                json={"id": "g999", "project_path": ""},
                timeout=5,
            )
            self.assertTrue(del_resp.json()["success"])
            self.assertFalse((fake_global / "g999.json").exists())

    def test_projects_remove_hide_delete_and_readonly_folder_delete(self):
        projects_parent = self.tmp_path / "projects_root"
        projects_parent.mkdir()
        ws_a = projects_parent / "proj_alpha"
        ws_b = projects_parent / "proj_beta"
        ws_a.mkdir()
        ws_b.mkdir()

        # Put a read-only nested file inside proj_beta to simulate .git/objects
        ro_dir = ws_b / ".git" / "objects"
        ro_dir.mkdir(parents=True)
        ro_file = ro_dir / "obj1"
        ro_file.write_text("readonly-object", encoding="utf-8")
        os.chmod(ro_file, stat.S_IREAD)

        # Open proj_alpha so proj_beta shows up as sibling in /api/projects
        sw = requests.post(
            f"{self.base_url}/api/workspace/switch",
            json={"path": str(ws_a)},
            timeout=5,
        )
        self.assertTrue(sw.json()["success"])

        listed = requests.get(f"{self.base_url}/api/projects", timeout=5).json()["projects"]
        names = [p["name"] for p in listed]
        self.assertIn("proj_alpha", names)
        self.assertIn("proj_beta", names)

        # 1. Hide proj_beta from Projects Hub without deleting files on disk
        hide_resp = requests.post(
            f"{self.base_url}/api/projects/remove",
            json={"path": str(ws_b), "delete_from_disk": False},
            timeout=5,
        )
        self.assertEqual(hide_resp.status_code, 200)
        self.assertTrue(hide_resp.json()["success"])
        self.assertTrue(ws_b.exists())

        listed_after_hide = requests.get(f"{self.base_url}/api/projects", timeout=5).json()["projects"]
        self.assertNotIn("proj_beta", [p["name"] for p in listed_after_hide])

        # Re-opening proj_beta explicitly un-hides it
        sw_b = requests.post(
            f"{self.base_url}/api/workspace/switch",
            json={"path": str(ws_b)},
            timeout=5,
        )
        self.assertTrue(sw_b.json()["success"])
        listed_after_reopen = requests.get(f"{self.base_url}/api/projects", timeout=5).json()["projects"]
        self.assertIn("proj_beta", [p["name"] for p in listed_after_reopen])

        # 2. Delete active workspace proj_beta permanently from disk (even with read-only file)
        del_resp = requests.post(
            f"{self.base_url}/api/projects/remove",
            json={"path": str(ws_b), "delete_from_disk": True},
            timeout=5,
        )
        self.assertEqual(del_resp.status_code, 200)
        del_data = del_resp.json()
        self.assertTrue(del_data["success"])
        self.assertTrue(del_data["deleted_from_disk"])
        self.assertTrue(del_data["workspace_cleared"])
        self.assertFalse(ws_b.exists())
        self.assertEqual(self.server.workspace_root, "")

        # 3. Guard root deletion
        root_resp = requests.post(
            f"{self.base_url}/api/projects/remove",
            json={"path": str(self.tmp_path.anchor or "/"), "delete_from_disk": True},
            timeout=5,
        )
        self.assertEqual(root_resp.status_code, 403)

    def test_files_delete_folder_with_readonly_file(self):
        ws = self.tmp_path / "ws_del"
        ws.mkdir()
        sub = ws / "locked_dir"
        sub.mkdir()
        f = sub / "read_only.txt"
        f.write_text("locked", encoding="utf-8")
        os.chmod(f, stat.S_IREAD)

        requests.post(f"{self.base_url}/api/workspace/switch", json={"path": str(ws)}, timeout=5)
        res = requests.post(f"{self.base_url}/api/files/delete", json={"path": "locked_dir"}, timeout=5)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["success"])
        self.assertFalse(sub.exists())

    def test_advanced_settings_validation_propagation_and_reset(self):
        # 1. Invalid custom base URL rejected with 400
        bad = requests.post(
            f"{self.base_url}/api/settings",
            json={"settings": {"gemini_base_url": "ftp://invalid.local"}},
            timeout=5,
        )
        self.assertEqual(bad.status_code, 400)

        # 2. Save valid clamped advanced settings
        resp = requests.post(
            f"{self.base_url}/api/settings",
            json={
                "settings": {
                    "gemini_api_key": "AIzaSecretKeepMe123456",
                    "max_steps": 999,  # clamped to 50
                    "command_timeout_seconds": 120,
                    "api_timeout_seconds": 180,
                    "max_output_tokens": 8192,
                    "gemini_base_url": "https://custom-proxy.local/",
                    "fallback_models": "gemini-3.5-flash-lite, gemini-2.5-flash",
                    "custom_system_prompt": "Always keep diffs minimal.",
                    "strict_grounding": False,
                }
            },
            timeout=5,
        )
        self.assertEqual(resp.status_code, 200)
        cfg = resp.json()["config"]
        self.assertEqual(cfg["max_steps"], 50)
        self.assertEqual(cfg["command_timeout_seconds"], 120)
        self.assertEqual(cfg["api_timeout_seconds"], 180)
        self.assertEqual(cfg["max_output_tokens"], 8192)
        self.assertEqual(cfg["gemini_base_url"], "https://custom-proxy.local")
        self.assertFalse(cfg["strict_grounding"])
        self.assertEqual(self.server.agent.default_max_steps, 50)
        self.assertEqual(self.server.agent.command_timeout_seconds, 120)
        self.assertIn("Always keep diffs minimal.", self.server.agent.get_effective_system_instruction())
        self.assertEqual(self.server.provider.max_output_tokens, 8192)
        self.assertEqual(self.server.provider.base_url, "https://custom-proxy.local")
        self.assertEqual(self.server.provider.fallback_models, ["gemini-3.5-flash-lite", "gemini-2.5-flash"])

        # 3. /api/state exposes runtime endpoint details
        state = requests.get(f"{self.base_url}/api/state", timeout=5).json()
        self.assertIn("runtime", state)
        self.assertIn("port", state["runtime"])

        # 4. /v1/models lists official free-tier IDs cleanly
        models_ids = [m["id"] for m in requests.get(f"{self.base_url}/v1/models", timeout=5).json()["data"]]
        self.assertIn("gemini-3.5-flash-lite", models_ids)
        self.assertNotIn("gemini-4-argon", models_ids)

        # 5. Reset tunables preserves API key while restoring defaults
        reset_resp = requests.post(f"{self.base_url}/api/settings/reset", json={}, timeout=5)
        self.assertEqual(reset_resp.status_code, 200)
        rcfg = reset_resp.json()["config"]
        self.assertTrue(rcfg["has_api_key"])
        self.assertEqual(rcfg["max_steps"], 25)
        self.assertEqual(rcfg["max_output_tokens"], 0)
        self.assertTrue(rcfg["strict_grounding"])
        self.assertEqual(self.server.agent.default_max_steps, 25)

    def test_local_permissions_modes_enforce_exact_approval_rules(self):
        # 1. Request Review requires approval for edits and commands even if auto flags are True
        self.server.agent.execution_policy = "request-review"
        self.server.agent.auto_approve_commands = True
        self.server.agent.auto_approve_edits = True
        self.assertTrue(self.server.agent._requires_approval("write_file", {"path": "a.py"}))
        self.assertTrue(self.server.agent._requires_approval("run_command", {"command": "git status"}))

        # 2. Auto approves workspace edits & safe commands, asks for destructive commands
        resp = requests.post(
            f"{self.base_url}/api/settings",
            json={"settings": {"execution_policy": "auto"}},
            timeout=5,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.server.agent.execution_policy, "auto")
        self.assertFalse(self.server.agent._requires_approval("write_file", {"path": "a.py"}))
        self.assertFalse(self.server.agent._requires_approval("run_command", {"command": "pytest -q"}))
        self.assertTrue(self.server.agent._requires_approval("run_command", {"command": "rm -rf ./tmp"}))
        self.assertTrue(self.server.agent._requires_approval("run_command", {"command": "git reset --hard"}))

        # 3. Turbo executes all commands without restrictions
        resp_turbo = requests.post(
            f"{self.base_url}/api/settings",
            json={"settings": {"execution_policy": "turbo"}},
            timeout=5,
        )
        self.assertEqual(resp_turbo.status_code, 200)
        self.assertFalse(self.server.agent._requires_approval("run_command", {"command": "rm -rf ./tmp"}))
        self.assertFalse(self.server.agent._requires_approval("write_file", {"path": "a.py"}))

        # 4. Default asks before sensitive operations when auto_approve is off
        requests.post(
            f"{self.base_url}/api/settings",
            json={"settings": {"execution_policy": "default"}},
            timeout=5,
        )
        self.assertEqual(self.server.agent.execution_policy, "default")
        self.assertTrue(self.server.agent._requires_approval("run_command", {"command": "echo hi"}))
        self.assertTrue(self.server.agent._requires_approval("write_file", {"path": "a.py"}))

    def test_undo_command_restores_files_removes_created_dir_and_rewinds_session(self):
        ws = self.tmp_path / "ws_undo"
        ws.mkdir()
        existing_file = ws / "existing.txt"
        existing_file.write_text("original line\n", encoding="utf-8")

        requests.post(f"{self.base_url}/api/workspace/switch", json={"path": str(ws)}, timeout=5)
        sess_res = requests.post(f"{self.base_url}/api/sessions/new", json={"title": "Undo Test"}, timeout=5).json()
        sess_id = sess_res["session"]["id"]

        class UndoScriptProvider(BaseLLMProvider):
            def __init__(self):
                self.step = 0

            def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None):
                self.step += 1
                if self.step == 1:
                    return {
                        "text": "",
                        "thought": "",
                        "tool_calls": [
                            {"name": "make_directory", "args": {"path": "sub/nested"}, "id": "u1"},
                            {"name": "write_file", "args": {"path": "sub/nested/new.txt", "content": "new file"}, "id": "u2"},
                            {"name": "edit_file", "args": {"path": "existing.txt", "target_block": "original line", "replacement_block": "edited line"}, "id": "u3"},
                        ],
                        "finish_reason": "STOP",
                    }
                return {"text": "Perintah selesai.", "thought": "", "tool_calls": [], "finish_reason": "STOP"}

        self.server.agent = AgentEngine(
            provider=UndoScriptProvider(),
            workspace_root=str(ws),
            auto_approve_commands=True,
            auto_approve_edits=True,
        )
        self.server.agent.execution_policy = "turbo"
        self.server.agent.run("buat folder sub/nested dan ubah existing.txt")

        self.assertTrue((ws / "sub" / "nested" / "new.txt").is_file())
        self.assertIn("edited line", existing_file.read_text(encoding="utf-8"))

        # Confirm /api/state reports undo available
        st = requests.get(f"{self.base_url}/api/state", timeout=5).json()
        self.assertTrue(st["can_undo"])
        self.assertEqual(st["undo_count"], 1)

        # Call /api/agent/undo -> should restore existing.txt, delete new.txt, remove sub/nested & sub, and empty memory
        undo_resp = requests.post(f"{self.base_url}/api/agent/undo", json={}, timeout=5)
        self.assertEqual(undo_resp.status_code, 200)
        ud = undo_resp.json()
        self.assertTrue(ud["success"])
        self.assertEqual(ud["undone_prompt"], "buat folder sub/nested dan ubah existing.txt")
        self.assertFalse(ud["can_undo"])
        self.assertEqual(existing_file.read_text(encoding="utf-8"), "original line\n")
        self.assertFalse((ws / "sub").exists())
        self.assertEqual(len(self.server.agent.memory.messages), 0)

        saved_sess = requests.get(f"{self.base_url}/api/session?id={sess_id}", timeout=5).json()["session"]
        self.assertEqual(len(saved_sess["messages"]), 0)

    def test_search_replace_dry_run_regex_and_binary_skip(self):
        ws = self.tmp_path / "ws_search_replace"
        ws.mkdir(parents=True, exist_ok=True)
        requests.post(f"{self.base_url}/api/workspace/switch", json={"path": str(ws)}, timeout=5)
        f_txt = ws / "notes.txt"
        f_py = ws / "code.py"
        f_bin = ws / "blob.bin"
        f_txt.write_text("hello world\nHELLO again\n", encoding="utf-8")
        f_py.write_text("val = 'hello_123'\n", encoding="utf-8")
        f_bin.write_bytes(b"\x00\x01hello\x00world\xff")

        # 1. Dry-run plain case-insensitive
        dry = requests.post(
            f"{self.base_url}/api/search/replace",
            json={"query": "hello", "replacement": "hi", "file_pattern": "*.txt", "case_sensitive": False, "use_regex": False, "dry_run": True},
            timeout=5,
        ).json()
        self.assertTrue(dry["success"])
        self.assertTrue(dry["dry_run"])
        self.assertEqual(dry["total_matches"], 2)
        self.assertEqual(dry["files_count"], 1)
        # File must remain untouched after dry_run
        self.assertEqual(f_txt.read_text(encoding="utf-8"), "hello world\nHELLO again\n")

        # 2. Apply regex replacement across .py only
        applied_py = requests.post(
            f"{self.base_url}/api/search/replace",
            json={"query": r"hello_(\d+)", "replacement": r"bye_\1", "file_pattern": "*.py", "case_sensitive": True, "use_regex": True, "dry_run": False},
            timeout=5,
        ).json()
        self.assertTrue(applied_py["success"])
        self.assertFalse(applied_py["dry_run"])
        self.assertEqual(applied_py["total_matches"], 1)
        self.assertEqual(f_py.read_text(encoding="utf-8"), "val = 'bye_123'\n")

        # 3. Binary file should be skipped even with wildcard
        applied_all = requests.post(
            f"{self.base_url}/api/search/replace",
            json={"query": "hello", "replacement": "yo", "file_pattern": "*", "case_sensitive": False, "use_regex": False, "dry_run": False},
            timeout=5,
        ).json()
        self.assertTrue(applied_all["success"])
        self.assertEqual(f_txt.read_text(encoding="utf-8"), "yo world\nyo again\n")
        self.assertEqual(f_bin.read_bytes(), b"\x00\x01hello\x00world\xff")

    def test_git_branches_checkout_and_discard(self):
        if shutil.which("git") is None:
            self.skipTest("git executable not installed")
        ws = self.tmp_path / "ws_git_branch"
        ws.mkdir(parents=True, exist_ok=True)
        requests.post(f"{self.base_url}/api/workspace/switch", json={"path": str(ws)}, timeout=5)
        subprocess.run(["git", "init", "-b", "main"], cwd=str(ws), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(ws), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(ws), check=True, capture_output=True)

        tracked = ws / "app.py"
        tracked.write_text("v1\n", encoding="utf-8")
        subprocess.run(["git", "add", "app.py"], cwd=str(ws), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=str(ws), check=True, capture_output=True)

        # Create & switch to feature branch
        co_new = requests.post(f"{self.base_url}/api/git/checkout", json={"branch": "feat/ui-polish", "create": True}, timeout=5)
        self.assertEqual(co_new.status_code, 200)
        self.assertEqual(co_new.json()["branch"], "feat/ui-polish")

        branches = requests.get(f"{self.base_url}/api/git/branches", timeout=5).json()
        self.assertTrue(branches["success"])
        self.assertTrue(branches["is_git"])
        self.assertEqual(branches["current"], "feat/ui-polish")
        self.assertIn("main", branches["branches"])
        self.assertIn("feat/ui-polish", branches["branches"])

        # Reject invalid branch name
        bad = requests.post(f"{self.base_url}/api/git/checkout", json={"branch": "bad branch;rm", "create": True}, timeout=5)
        self.assertEqual(bad.status_code, 400)
        self.assertFalse(bad.json()["success"])

        # Modify tracked file & create untracked file -> discard both
        tracked.write_text("v2-dirty\n", encoding="utf-8")
        untracked = ws / "temp_scratch.txt"
        untracked.write_text("temp", encoding="utf-8")

        d1 = requests.post(f"{self.base_url}/api/git/discard", json={"file": "app.py"}, timeout=5).json()
        self.assertTrue(d1["success"])
        self.assertEqual(tracked.read_text(encoding="utf-8"), "v1\n")

        d2 = requests.post(f"{self.base_url}/api/git/discard", json={"file": "temp_scratch.txt"}, timeout=5).json()
        self.assertTrue(d2["success"])
        self.assertFalse(untracked.exists())

    def test_prompt_snippets_save_and_delete(self):
        import src.server.app as server_app_mod
        temp_cfg = self.tmp_path / "ws_snippets" / ".test_cfg" / "config.json"
        temp_cfg.parent.mkdir(parents=True, exist_ok=True)

        with patch.object(server_app_mod, "CONFIG_FILE", temp_cfg):
            res_save = requests.post(
                f"{self.base_url}/api/prompts/snippets",
                json={"action": "save", "title": "Audit Security", "content": "Inspect auth & path checks"},
                timeout=5,
            ).json()
            self.assertTrue(res_save["success"])
            self.assertEqual(len(res_save["snippets"]), 1)
            snip_id = res_save["snippets"][0]["id"]

            res_get = requests.get(f"{self.base_url}/api/prompts/snippets", timeout=5).json()
            self.assertEqual(res_get["snippets"][0]["title"], "Audit Security")

            res_del = requests.post(
                f"{self.base_url}/api/prompts/snippets",
                json={"action": "delete", "id": snip_id},
                timeout=5,
            ).json()
            self.assertTrue(res_del["success"])
            self.assertEqual(len(res_del["snippets"]), 0)

    def test_context_inspect_and_session_import(self):
        ws = self.tmp_path / "ws_ctx_inspect"
        ws.mkdir(parents=True, exist_ok=True)
        requests.post(f"{self.base_url}/api/workspace/switch", json={"path": str(ws)}, timeout=5)
        rules_file = ws / ".gemini" / "rules.md"
        rules_file.parent.mkdir(parents=True, exist_ok=True)
        rules_file.write_text("Always verify tests.", encoding="utf-8")

        inspect_res = requests.get(f"{self.base_url}/api/context/inspect", timeout=5).json()
        self.assertTrue(inspect_res["success"])
        self.assertGreater(inspect_res["system_instruction_chars"], 0)
        self.assertEqual(inspect_res["rules_chars"], len("Always verify tests."))
        self.assertGreaterEqual(inspect_res["total_payload_chars"], inspect_res["rules_chars"])

        # Import portable session JSON
        imp_res = requests.post(
            f"{self.base_url}/api/sessions/import",
            json={
                "session": {
                    "title": "Portable Imported Session",
                    "messages": [
                        {"role": "user", "content": "Hello"},
                        {"role": "model", "content": "Hi there"},
                    ],
                }
            },
            timeout=5,
        ).json()
        self.assertTrue(imp_res["success"])
        imported_id = imp_res["session"]["id"]
        self.assertEqual(imp_res["session"]["title"], "Portable Imported Session")
        self.assertEqual(len(imp_res["session"]["messages"]), 2)

        loaded = requests.get(f"{self.base_url}/api/session?id={imported_id}", timeout=5).json()
        self.assertTrue(loaded["success"])
        self.assertEqual(loaded["session"]["title"], "Portable Imported Session")

    def test_studio_appearance_and_notification_settings_validation(self):
        # Valid appearance & notification updates persist and return sanitized
        ok_resp = requests.post(
            f"{self.base_url}/api/settings",
            json={
                "settings": {
                    "theme": "light",
                    "contrast": "strong",
                    "ui_font": "inter",
                    "ui_font_size": 15,
                    "conversation_steps": "verbose",
                    "notify_sound": False,
                    "notify_desktop": True,
                }
            },
            timeout=5,
        )
        self.assertEqual(ok_resp.status_code, 200)
        cfg = ok_resp.json()["config"]
        self.assertEqual(cfg["theme"], "light")
        self.assertEqual(cfg["contrast"], "strong")
        self.assertEqual(cfg["ui_font"], "inter")
        self.assertEqual(cfg["ui_font_size"], 15)
        self.assertEqual(cfg["conversation_steps"], "verbose")
        self.assertFalse(cfg["notify_sound"])
        self.assertTrue(cfg["notify_desktop"])

        # Out-of-bounds ui_font_size clamps and invalid enum values are ignored safely
        clamp_resp = requests.post(
            f"{self.base_url}/api/settings",
            json={
                "settings": {
                    "theme": "neon_rainbow",
                    "contrast": "invalid",
                    "ui_font": "comic_sans",
                    "ui_font_size": 99,
                    "conversation_steps": "huge",
                }
            },
            timeout=5,
        )
        self.assertEqual(clamp_resp.status_code, 200)
        cfg2 = clamp_resp.json()["config"]
        self.assertEqual(cfg2["theme"], "light")
        self.assertEqual(cfg2["contrast"], "strong")
        self.assertEqual(cfg2["ui_font"], "inter")
        self.assertEqual(cfg2["conversation_steps"], "verbose")
        self.assertEqual(cfg2["ui_font_size"], 16)

    def test_openai_gateway_models_and_chat_completions_overrides(self):
        # /v1/models must expose free-tier models only (no credit-only models)
        models_res = requests.get(f"{self.base_url}/v1/models", timeout=5).json()
        model_ids = [m["id"] for m in models_res.get("data", [])]
        self.assertIn("gemini-3.6-flash", model_ids)
        self.assertNotIn("gemini-4-argon", model_ids)
        self.assertNotIn("gemini-4-carbon", model_ids)
        self.assertNotIn("gemini-3.1-pro-preview", model_ids)

        captured_calls = []

        class StubGeminiProvider(GeminiAPIProvider):
            def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None, **kwargs):
                captured_calls.append(kwargs)
                return {
                    "text": "gateway reply",
                    "thought": "",
                    "tool_calls": [],
                    "model_used": kwargs.get("model_override") or self.model_name,
                    "usage": {"prompt_tokens": 17, "output_tokens": 9, "total_tokens": 26},
                }

        orig_provider = self.server.provider
        self.server.provider = StubGeminiProvider(api_key="k1,k2", model_name="gemini-flash-lite-latest")
        try:
            chat_res = requests.post(
                f"{self.base_url}/v1/chat/completions",
                json={
                    "model": "gemini-3.6-flash",
                    "reasoning_effort": "medium",
                    "temperature": 0.4,
                    "max_tokens": 512,
                    "messages": [{"role": "user", "content": "hi"}],
                },
                timeout=5,
            ).json()
            self.assertEqual(chat_res["model"], "gemini-3.6-flash")
            self.assertEqual(chat_res["choices"][0]["message"]["content"], "gateway reply")
            self.assertEqual(chat_res["usage"], {"prompt_tokens": 17, "completion_tokens": 9, "total_tokens": 26})
            self.assertEqual(captured_calls[0]["model_override"], "gemini-3.6-flash")
            self.assertEqual(captured_calls[0]["thinking_budget_override"], 2048)
            self.assertEqual(captured_calls[0]["temperature_override"], 0.4)
            self.assertEqual(captured_calls[0]["max_output_tokens_override"], 512)

            # Header X-Gemini-Thinking-Level also overrides thinking budget on /v1/chat/completions & /v1/messages
            hdr_chat = requests.post(
                f"{self.base_url}/v1/chat/completions",
                headers={"X-Gemini-Thinking-Level": "low"},
                json={"model": "gemini-3.5-flash", "messages": [{"role": "user", "content": "hi"}]},
                timeout=5,
            )
            self.assertEqual(hdr_chat.status_code, 200)
            self.assertEqual(captured_calls[-1]["thinking_budget_override"], 1024)

            msg_res = requests.post(
                f"{self.base_url}/v1/messages",
                headers={"X-Gemini-Thinking-Level": "high"},
                json={"model": "gemini-3.8-flash", "messages": [{"role": "user", "content": "hello"}]},
                timeout=5,
            )
            self.assertEqual(msg_res.status_code, 200)
            msg_json = msg_res.json()
            self.assertEqual(msg_json["model"], "gemini-3.8-flash")
            self.assertEqual(msg_json["usage"], {"input_tokens": 17, "output_tokens": 9})
            self.assertEqual(captured_calls[-1]["model_override"], "gemini-3.8-flash")
            self.assertEqual(captured_calls[-1]["thinking_budget_override"], 4096)
        finally:
            self.server.provider = orig_provider

    def test_prunes_stale_recent_workspaces_and_single_settings_chrome(self):
        ghost_dir = str(self.tmp_path / "ghost_deleted_proj")
        live_dir = self.tmp_path / "live_real_proj"
        live_dir.mkdir(parents=True, exist_ok=True)
        config_mod.save_config({
            "workspace_dir": "",
            "recent_workspaces": [ghost_dir, str(live_dir)],
            "hidden_projects": [str(live_dir)],
        })
        self.server.reload_config()

        # Hidden or non-existent recents must not leak into /api/state, /api/workspace/recents, or /api/projects
        init_res = requests.get(f"{self.base_url}/api/state", timeout=5).json()
        self.assertEqual(init_res["config"]["recent_workspaces"], [])

        rec_res = requests.get(f"{self.base_url}/api/workspace/recents", timeout=5).json()
        self.assertEqual(rec_res["recents"], [])

        proj_res = requests.get(f"{self.base_url}/api/projects", timeout=5).json()
        non_global = [p for p in proj_res.get("projects", []) if not p.get("is_global")]
        self.assertEqual(non_global, [])

        html = Path("src/ui/static/index.html").read_text(encoding="utf-8")
        self.assertIn('id="act-btn-settings"', html)
        self.assertNotIn('id="btn-projects-bottom-settings"', html)
        self.assertNotIn('id="modal-new-project"', html)

    def test_fast_local_boot_assets_and_no_blocking_cdn(self):
        html = Path("src/ui/static/index.html").read_text(encoding="utf-8")
        self.assertNotIn("cdn.tailwindcss.com", html)
        self.assertNotIn("cdn.jsdelivr.net/npm/lucide", html)
        self.assertNotIn("cdn.jsdelivr.net/npm/marked", html)
        self.assertNotIn("cdn.jsdelivr.net/npm/dompurify", html)
        self.assertIn('href="css/tailwind.min.css"', html)
        self.assertIn('src="vendor/lucide.min.js"', html)

        js = Path("src/ui/static/js/app.js").read_text(encoding="utf-8")
        self.assertNotIn("setModel.value = currentModel", js)

        for asset_path, expected_mime in [
            ("/css/tailwind.min.css", "text/css"),
            ("/vendor/lucide.min.js", "application/javascript"),
            ("/vendor/marked.min.js", "application/javascript"),
            ("/vendor/purify.min.js", "application/javascript"),
        ]:
            resp = requests.get(f"{self.base_url}{asset_path}", timeout=5)
            self.assertEqual(resp.status_code, 200, asset_path)
            self.assertIn(expected_mime, resp.headers.get("Content-Type", ""))
            self.assertGreater(len(resp.content), 1024)


if __name__ == "__main__":
    unittest.main()
