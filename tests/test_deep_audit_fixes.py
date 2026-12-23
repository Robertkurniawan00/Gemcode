import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests
from http.server import ThreadingHTTPServer

import src.config as config_mod
from src.agent.checkpoints import CheckpointManager
from src.agent.engine import AgentEngine
from src.agent.hooks import HookManager
from src.agent.memory import ConversationMemory
from src.agent.prompts import REACT_SYSTEM_PROMPT
from src.agent.sessions import SessionManager
from src.agent.skills import SkillManager
from src.agent.specs import SpecManager, _slugify
from src.agent.tools import search_code
from src.polyglot.runner import PolyglotRunner
from src.providers.base import BaseLLMProvider
from src.providers.ollama_provider import OllamaProvider
from src.providers.openai_compat import OpenAICompatProvider
from src.providers.rtk import apply_rtk_to_contents, compress_tool_output
from src.server.app import GemCodeServer, create_handler_class
from src.server.pty_server import _clamp_term_dim
from src.server.workspace_picker import scaffold_project


class TestDeepAuditFixes(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_config_does_not_persist_env_gemini_key(self):
        cfg_file = self.tmp_path / "settings.json"
        cfg_file.write_text(json.dumps({"model": "gemini-3.6-flash"}), encoding="utf-8")
        with patch.object(config_mod, "CONFIG_FILE", cfg_file), \
             patch.dict(os.environ, {"GEMINI_API_KEY": "env-only-secret-key"}):
            loaded = config_mod.load_config()
            self.assertEqual(loaded["gemini_api_key"], "env-only-secret-key")
            config_mod.save_config({"thinking_budget": 1024})
            raw = json.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertEqual(raw.get("gemini_api_key", ""), "")
            self.assertEqual(raw.get("thinking_budget"), 1024)

    def test_memory_auto_compact_starts_recent_slice_on_user_turn(self):
        mem = ConversationMemory(max_turns=6)
        for i in range(6):
            mem.add_user_message(f"User turn {i}")
            mem.add_model_message(raw_parts=[{"functionCall": {"name": "read_file", "args": {"path": "a.py"}, "id": f"c{i}"}}])
            mem.add_tool_response("read_file", {"success": True, "raw_content": "x"}, call_id=f"c{i}")
            mem.add_model_message(text=f"Model answer {i}")

        compacted = mem.auto_compact_extractive(keep_recent_msgs=4)
        self.assertTrue(compacted.get("compacted"))
        # Summary user + model ack + recent turns: recent slice must never start on function/model
        self.assertEqual(mem.messages[2]["role"], "user")
        self.assertFalse(any("functionResponse" in p for p in mem.messages[2].get("parts", [])))

    def test_checkpoints_same_leaf_name_no_collision_and_pruned(self):
        ws = self.tmp_path / "ws_ckpt"
        (ws / "src").mkdir(parents=True)
        (ws / "tests").mkdir(parents=True)
        f1 = ws / "src" / "main.py"
        f2 = ws / "tests" / "main.py"
        f1.write_text("src_v1", encoding="utf-8")
        f2.write_text("tests_v1", encoding="utf-8")

        cm = CheckpointManager(str(ws))
        res = cm.create_checkpoint(
            prompt="Edit both mains",
            files_snapshot={"src/main.py": "src_v1", "tests/main.py": "tests_v1"},
        )
        self.assertTrue(res["success"])
        f1.write_text("src_v2", encoding="utf-8")
        f2.write_text("tests_v2", encoding="utf-8")

        rb = cm.rollback_checkpoint(res["checkpoint"]["id"])
        self.assertTrue(rb["success"])
        self.assertEqual(f1.read_text(encoding="utf-8"), "src_v1")
        self.assertEqual(f2.read_text(encoding="utf-8"), "tests_v1")

        # Pruning > 50 checkpoints also removes older ckpt_* directories from disk
        for i in range(52):
            cm.create_checkpoint(prompt=f"snap {i}", files_snapshot={"src/main.py": "src_v1"})
        on_disk = [d for d in (ws / ".gemini" / "checkpoints").iterdir() if d.is_dir() and d.name.startswith("ckpt_")]
        self.assertLessEqual(len(on_disk), 50)

    def test_hooks_missing_id_and_specs_unicode_and_skills_bom_and_prompts_escape(self):
        ws = self.tmp_path / "ws_sub"
        ws.mkdir()

        # Hooks without id/name must not raise KeyError
        hm = HookManager(str(ws))
        hm.save_hooks([{"event": "on_file_save", "pattern": "*.py", "command": "echo ok", "enabled": True}])
        out = hm.trigger_event("on_file_save", file_path="app.py")
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]["success"])

        # Specs non-ASCII slugs must stay distinct
        s1 = _slugify("你好世界")
        s2 = _slugify("こんにちは")
        self.assertNotEqual(s1, s2)
        self.assertTrue(s1.startswith("spec-"))

        # Skills UTF-8 BOM stripped cleanly
        sk_dir = ws / ".gemini" / "skills" / "bom-skill"
        sk_dir.mkdir(parents=True)
        (sk_dir / "SKILL.md").write_bytes(
            b"\xef\xbb\xbf---\nname: BomSkill\ndescription: BOM test\n---\nFollow instructions.\n"
        )
        skm = SkillManager(str(ws))
        sk = skm.get_skill("/bom-skill")
        self.assertIsNotNone(sk)
        self.assertEqual(sk["name"], "BomSkill")

        # No accidental Form Feed \f control char in REACT_SYSTEM_PROMPT
        self.assertNotIn("\x0c", REACT_SYSTEM_PROMPT)

    def test_tools_empty_search_and_rtk_cr_and_code_preservation(self):
        res = search_code("   ", workspace_root=str(self.tmp_path))
        self.assertFalse(res["success"])

        cleaned, _ = compress_tool_output(
            "Progress 10%\rProgress 50%\rDone!\nNext line",
            tool_name="run_command",
            min_compress_chars=10,
        )
        self.assertEqual(cleaned, "Done!\nNext line")

        sample_html = "<html>" + ("<div class='foo'>hello</div>\n" * 10) + "<script>console.log(1);</script></html>"
        comp_read, _ = compress_tool_output(sample_html, tool_name="read_file", min_compress_chars=10)
        self.assertIn("<script>console.log(1);</script>", comp_read)

        contents_diff = [
            {"role": "function", "parts": [{"functionResponse": {"name": "git_diff", "response": {"diff": ("a" * 700) + "\n\n\n\nend"}}}]}
        ]
        comp_contents, stats = apply_rtk_to_contents(contents_diff, min_compress_chars=100)
        self.assertEqual(stats["items_compressed"], 1)
        self.assertNotIn("\n\n\n", comp_contents[0]["parts"][0]["functionResponse"]["response"]["diff"])

    def test_engine_aborted_tool_loop_flushes_synthetic_responses(self):
        class TwoToolStopProvider(BaseLLMProvider):
            def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None):
                return {
                    "text": "",
                    "thought": "",
                    "tool_calls": [
                        {"name": "list_directory", "args": {"path": "."}, "id": "tc_1"},
                        {"name": "list_directory", "args": {"path": "."}, "id": "tc_2"},
                    ],
                }

        ws = self.tmp_path / "ws_abort"
        ws.mkdir()
        eng_ref: list = []

        def on_evt(evt):
            if evt.get("type") == "tool_result" and eng_ref:
                eng_ref[0].stop()

        eng = AgentEngine(
            provider=TwoToolStopProvider(),
            workspace_root=str(ws),
            auto_approve_commands=True,
            auto_approve_edits=True,
            event_callback=on_evt,
        )
        eng_ref.append(eng)
        eng.run("Run two tools")

        fn_resps = []
        for msg in eng.memory.messages:
            if msg["role"] == "function":
                fn_resps.extend(p["functionResponse"] for p in msg["parts"] if "functionResponse" in p)
        self.assertEqual(len(fn_resps), 2)
        out2 = fn_resps[1]["response"]["output"]
        self.assertFalse(out2["success"])
        self.assertIn("cancel", out2["error"].lower())

    def test_providers_anthropic_coalesce_and_ollama_braces_format(self):
        oai = OpenAICompatProvider(base_url="https://api.example.com/v1", api_key="k1, k1", model_name="claude-test")
        self.assertEqual(oai.api_keys, ["k1"])
        contents = [
            {"role": "user", "parts": [{"text": "First"}]},
            {"role": "user", "parts": [{"text": "Second"}]},
            {"role": "model", "parts": [{"functionCall": {"name": "read_file", "args": "bad_str", "id": "c1"}}]},
        ]
        anth = oai._to_anthropic_messages(contents)
        self.assertEqual(len(anth), 2)
        self.assertEqual(anth[0]["role"], "user")
        self.assertEqual(len(anth[0]["content"]), 2)
        self.assertEqual(anth[1]["content"][0]["input"], {})

        # Ollama system prompt with braces in workspace path must not raise ValueError/KeyError
        ol = OllamaProvider(workspace_root=str(self.tmp_path / "proj_{v1}"))
        with patch("src.providers.ollama_provider.requests.post") as m_post:
            resp = MagicMock()
            resp.status_code = 200
            resp.iter_lines.return_value = iter([json.dumps({"choices": [{"message": {"content": "ok"}}]})])
            m_post.return_value.__enter__.return_value = resp
            turn = ol.generate_turn([{"role": "user", "parts": [{"text": "hi"}]}], [], "System {template}")
            self.assertFalse(turn.get("error"))
            self.assertEqual(turn["text"], "ok")

    def test_polyglot_imports_and_pty_clamp_and_scaffold_escaping(self):
        captured_cs = []

        def fake_run_process(cmd, cwd=None, timeout=10):
            # Capture the generated Program.cs before TemporaryDirectory exits
            for part in cmd:
                if isinstance(part, str) and Path(part).is_dir() and (Path(part) / "Program.cs").exists():
                    captured_cs.append((Path(part) / "Program.cs").read_text(encoding="utf-8"))
            return {"success": True, "output": "ok"}

        with patch.object(PolyglotRunner, "_find_csharp_compiler", return_value="dotnet"), \
             patch.object(PolyglotRunner, "_run_process", side_effect=fake_run_process):
            cs_res = PolyglotRunner.execute_code("csharp", 'using System.Text;\nConsole.WriteLine("hi");', workspace_root=str(self.tmp_path))
            self.assertTrue(cs_res["success"])
            self.assertTrue(captured_cs)
            self.assertLess(captured_cs[0].index("using System.Text;"), captured_cs[0].index("class Program"))

        self.assertEqual(_clamp_term_dim("abc", 80, 10, 500), 80)
        self.assertEqual(_clamp_term_dim(9999, 80, 10, 500), 500)
        self.assertEqual(_clamp_term_dim(1, 24, 4, 200), 4)

        sc_dir = self.tmp_path / "sc_web"
        scaffold_project(sc_dir, 'My <App> "1"', template="web")
        idx_html = (sc_dir / "index.html").read_text(encoding="utf-8")
        self.assertIn("&lt;App&gt;", idx_html)
        self.assertNotIn("<App>", idx_html)

        ts_dir = self.tmp_path / "sc_ts"
        scaffold_project(ts_dir, 'Bad "Name"\nHere', template="typescript")
        pkg = json.loads((ts_dir / "package.json").read_text(encoding="utf-8"))
        self.assertIn("name", pkg)

    def test_server_security_json_validation_gateway_errors_and_kill_task(self):
        cfg_file = self.tmp_path / "settings_srv.json"
        ws = self.tmp_path / "ws_srv"
        ws.mkdir()
        outside = self.tmp_path / "secret_outside.txt"
        outside.write_text("TOP_SECRET", encoding="utf-8")
        untracked_dir = self.tmp_path / "external" / "untracked_folder"
        untracked_dir.mkdir(parents=True)

        cfg_file.write_text(json.dumps({
            "gemini_api_key": "",
            "model": "gemini-flash-lite-latest",
            "workspace_dir": str(ws),
            "restore_last_workspace": True,
        }), encoding="utf-8")

        with patch.object(config_mod, "CONFIG_FILE", cfg_file), \
             patch("src.server.app.CONFIG_FILE", cfg_file):
            srv = GemCodeServer(host="127.0.0.1", port=0, workspace_override=str(ws))
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), create_handler_class(srv))
            httpd.daemon_threads = True
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{port}"
            try:
                # 1. Invalid JSON and non-dict JSON return 400
                r_bad = requests.post(f"{base}/api/chat", data="{not-json", headers={"Content-Type": "application/json"}, timeout=5)
                self.assertEqual(r_bad.status_code, 400)
                r_arr = requests.post(f"{base}/api/chat", json=["not", "an", "object"], timeout=5)
                self.assertEqual(r_arr.status_code, 400)

                # 2. HTTP file/save/revert containment blocks outside paths with 403
                r_read_out = requests.get(f"{base}/api/file", params={"path": str(outside)}, timeout=5)
                self.assertEqual(r_read_out.status_code, 403)
                r_save_out = requests.post(f"{base}/api/save-file", json={"path": str(outside), "content": "pwn"}, timeout=5)
                self.assertEqual(r_save_out.status_code, 403)
                self.assertEqual(outside.read_text(encoding="utf-8"), "TOP_SECRET")
                r_rev_out = requests.post(f"{base}/api/revert-diff", json={"path": "../secret_outside.txt", "original_content": "pwn"}, timeout=5)
                self.assertEqual(r_rev_out.status_code, 403)

                # 3. Unrecognized folder cannot be wiped via /api/projects/remove
                r_rm_unk = requests.post(f"{base}/api/projects/remove", json={"path": str(untracked_dir), "delete_from_disk": True}, timeout=5)
                self.assertEqual(r_rm_unk.status_code, 403)
                self.assertTrue(untracked_dir.exists())

                # 4. Non-streaming gateway errors propagate 4xx/5xx instead of HTTP 200
                class ErrProvider(BaseLLMProvider):
                    model_name = "gemini-flash-lite-latest"
                    def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None, **kwargs):
                        return {"error": True, "error_code": 503, "text": "Upstream unavailable", "tool_calls": []}

                srv.provider = ErrProvider()
                r_oai = requests.post(f"{base}/v1/chat/completions", json={"model": "gemini-flash-lite-latest", "messages": [{"role": "user", "content": "hi"}]}, timeout=5)
                self.assertEqual(r_oai.status_code, 503)
                r_ant = requests.post(f"{base}/v1/messages", json={"model": "gemini-flash-lite-latest", "messages": [{"role": "user", "content": "hi"}]}, timeout=5)
                self.assertEqual(r_ant.status_code, 503)

                # 5. kill_task runs kill_fn outside lock (reentrant list_tasks must not deadlock)
                reentrant_ok = []
                with srv._tasks_lock:
                    srv.background_tasks["t1"] = {
                        "id": "t1",
                        "name": "Test Task",
                        "type": "shell",
                        "status": "running",
                        "started_at": 1.0,
                        "details": {},
                        "kill_fn": lambda: reentrant_ok.append(len(srv.list_tasks())),
                    }
                self.assertTrue(srv.kill_task("t1"))
                self.assertEqual(reentrant_ok, [1])
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_frontend_a11y_light_theme_and_xss_hardening(self):
        html = Path("src/ui/static/index.html").read_text(encoding="utf-8")
        css = Path("src/ui/static/css/style.css").read_text(encoding="utf-8")
        js = Path("src/ui/static/js/app.js").read_text(encoding="utf-8")
        router_js = Path("src/ui/static/js/router-ui.js").read_text(encoding="utf-8")
        combined_js = js + "\n" + router_js

        self.assertIn('role="tablist"', html)
        self.assertIn('role="tabpanel"', html)
        self.assertIn('id="toast-container" role="status" aria-live="polite"', html)
        self.assertIn('id="modal-settings" role="dialog" aria-modal="true"', html)

        self.assertIn("html.light-theme select", css)
        self.assertIn("html.light-theme .quota-model-card", css)
        self.assertIn("focus-visible", css)
        self.assertIn("@media (max-width: 768px)", css)
        self.assertIn(".ide-hero-emblem", css)
        self.assertIn(".matte-modal-card", css)

        self.assertIn('id="btn-header-theme"', html)
        self.assertIn('id="layout-preset-split"', html)
        self.assertIn("function syncLayoutPresetButtons()", js)
        self.assertIn("function applyLayoutPreset(", js)

        self.assertIn("function initModalA11yFocusTrap()", js)
        self.assertIn("async function apiJson(", js)
        self.assertIn("async function copyTextSafe(", js)
        self.assertIn("menu_help:", js)
        self.assertIn("escapeHtml((c.models || [])", combined_js)

    def test_start_server_port_fallback_on_winerror_10013(self):
        from src.server import app as server_app

        cfg_file = self.tmp_path / "settings_port.json"
        cfg_file.write_text(json.dumps({"model": "gemini-flash-lite-latest"}), encoding="utf-8")

        real_http_srv = server_app._GemCodeHTTPServer
        seen_ports = []

        class MockPermHTTPServer:
            def __init__(self, server_address, handler_cls):
                host, req_port = server_address
                seen_ports.append(req_port)
                if req_port == 8765:
                    raise PermissionError(13, "WinError 10013 socket access forbidden")
                self._inner = real_http_srv((host, 0), handler_cls)
                self.server_address = self._inner.server_address
                self.daemon_threads = True

            def __getattr__(self, item):
                return getattr(self._inner, item)

        with patch.object(config_mod, "CONFIG_FILE", cfg_file), \
             patch("src.server.app.CONFIG_FILE", cfg_file), \
             patch("src.server.app._GemCodeHTTPServer", MockPermHTTPServer), \
             patch("src.server.app.start_pty_server", side_effect=OSError("skip pty in unit test")):
            srv = server_app.start_server(host="127.0.0.1", port=8765)
            try:
                self.assertEqual(seen_ports[0], 8765)
                self.assertGreater(srv.port, 0)
                self.assertNotEqual(srv.port, 8765)
            finally:
                if getattr(srv, "httpd", None):
                    srv.httpd.shutdown()
                    srv.httpd.server_close()


if __name__ == "__main__":
    unittest.main()
