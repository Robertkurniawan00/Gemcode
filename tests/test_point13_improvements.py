import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.agent.engine import AgentEngine
from src.agent.repomap import generate_repo_map, _SYMBOL_CACHE
from src.agent.tools import edit_file
from src.providers.base import BaseLLMProvider
from src.server.app import GemCodeServer, create_handler_class, start_server
from src.ui.desktop import _resolve_desktop_theme
from scripts.check_native_bins import inspect_native_binaries


class _ParallelProbeProvider(BaseLLMProvider):
    def __init__(self):
        self.calls = 0

    def generate_turn(self, contents, tools=None, system_instruction="", on_text_chunk=None, on_thought_chunk=None, **kwargs):
        self.calls += 1
        if self.calls == 1:
            return {
                "text": "",
                "thought": "",
                "tool_calls": [
                    {"id": "tc1", "name": "read_file", "args": {"path": "a.py"}},
                    {"id": "tc2", "name": "read_file", "args": {"path": "b.py"}},
                    {"id": "tc3", "name": "list_directory", "args": {"max_depth": 2}},
                ],
                "model_used": "probe",
                "finish_reason": "STOP",
            }
        return {"text": "Finished reading files.", "thought": "", "tool_calls": [], "model_used": "probe", "finish_reason": "STOP"}


class _SteerProvider(BaseLLMProvider):
    def __init__(self, first_step_entered: threading.Event, release_first_step: threading.Event):
        self.calls = 0
        self.seen_contents = []
        self.first_step_entered = first_step_entered
        self.release_first_step = release_first_step

    def generate_turn(self, contents, tools=None, system_instruction="", on_text_chunk=None, on_thought_chunk=None, **kwargs):
        self.calls += 1
        self.seen_contents.append(json.dumps(contents, default=str))
        if self.calls == 1:
            self.first_step_entered.set()
            self.release_first_step.wait(timeout=3.0)
            return {"text": "Initial answer", "thought": "", "tool_calls": [], "model_used": "steer-probe", "finish_reason": "STOP"}
        return {"text": "Steered follow-up answer", "thought": "", "tool_calls": [], "model_used": "steer-probe", "finish_reason": "STOP"}


class _StreamToolProvider(BaseLLMProvider):
    def __init__(self):
        self.model_name = "gemini-flash-lite-latest"

    def set_model(self, m: str):
        self.model_name = m

    def generate_turn(self, contents, tools=None, system_instruction="", on_text_chunk=None, on_thought_chunk=None, **kwargs):
        if on_text_chunk:
            on_text_chunk("Checking tool...")
        return {
            "text": "Checking tool...",
            "thought": "",
            "tool_calls": [
                {"id": "call_abc123", "name": "write_file", "args": {"path": "x.txt", "content": "a" * 110}},
            ],
            "usage": {"prompt_tokens": 25, "output_tokens": 14, "total_tokens": 39, "cached_tokens": 5},
            "model_used": "gemini-flash-lite-latest",
            "finish_reason": "STOP",
        }


class Point13ImprovementsTests(unittest.TestCase):
    def test_01_offline_vendor_kit_and_index_wiring(self):
        offline_js = ROOT_DIR / "src" / "ui" / "static" / "vendor" / "offline-addons.js"
        self.assertTrue(offline_js.is_file())
        content = offline_js.read_text(encoding="utf-8")
        self.assertIn("__GemCodeOfflineToolkit", content)
        self.assertIn("OfflineTerminal", content)
        self.assertIn("renderMermaidSvg", content)
        self.assertIn("renderMathToHtml", content)

        index_html = (ROOT_DIR / "src" / "ui" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("vendor/offline-addons.js", index_html)
        self.assertIn("btn-git-stage-all", index_html)
        self.assertIn("btn-git-pull", index_html)
        self.assertIn("composer-steering-pill", index_html)

    def test_02_ide_session_token_auth_and_pty_token_and_shutdown(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ws:
            srv = start_server(host="127.0.0.1", port=0, workspace_override=ws, require_ide_token=True)
            try:
                conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
                conn.request("GET", "/api/state")
                r_unauth = conn.getresponse()
                r_unauth.read()
                self.assertEqual(r_unauth.status, 401)

                conn2 = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
                conn2.request("GET", "/api/state", headers={"X-Ide-Token": srv.ide_token})
                r_auth = conn2.getresponse()
                payload = json.loads(r_auth.read().decode("utf-8"))
                self.assertEqual(r_auth.status, 200)
                self.assertTrue(payload["runtime"]["ide_token_required"])
                self.assertIn("native_binaries", payload)

                # Index HTML receives meta token injection and HttpOnly cookie
                conn3 = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
                conn3.request("GET", "/")
                r_idx = conn3.getresponse()
                idx_body = r_idx.read().decode("utf-8")
                self.assertEqual(r_idx.status, 200)
                self.assertIn(srv.ide_token, idx_body)

                # PTY WS enforces ?token= when expected_token is configured
                if getattr(srv, "pty_server", None):
                    pty_port = int(srv.pty_server.port)
                    import asyncio
                    import websockets

                    async def _probe_ws():
                        with self.assertRaises(Exception):
                            async with websockets.connect(f"ws://127.0.0.1:{pty_port}", open_timeout=2) as ws_bad:
                                await ws_bad.recv()
                        async with websockets.connect(f"ws://127.0.0.1:{pty_port}?token={srv.ide_token}", open_timeout=2) as ws_ok:
                            await ws_ok.send('{"type":"ping"}')
                            msg = await asyncio.wait_for(ws_ok.recv(), timeout=3)
                            self.assertIsNotNone(msg)

                    asyncio.run(_probe_ws())
            finally:
                srv.shutdown()

            # Watcher & server threads must stop cleanly after shutdown()
            self.assertTrue(srv._watcher_stop.is_set())

    def test_03_desktop_theme_resolution(self):
        with patch("src.config.load_config", return_value={"theme": "light"}):
            self.assertEqual(_resolve_desktop_theme(), "light")
        with patch("src.config.load_config", return_value={"theme": "dark"}):
            self.assertEqual(_resolve_desktop_theme(), "dark")

    def test_04_native_binaries_inspection(self):
        report = inspect_native_binaries()
        self.assertIn("all_fresh", report)
        self.assertIsInstance(report["binaries"], dict)
        self.assertIn("fast_search", report["binaries"])
        self.assertNotIn("diff_engine", report["binaries"])

    def test_05_parallel_read_only_tool_batch_execution(self):
        with tempfile.TemporaryDirectory() as ws:
            (Path(ws) / "a.py").write_text("print('alpha')\n", encoding="utf-8")
            (Path(ws) / "b.py").write_text("print('beta')\n", encoding="utf-8")
            events = []
            provider = _ParallelProbeProvider()
            engine = AgentEngine(
                provider=provider,
                workspace_root=ws,
                auto_approve_commands=True,
                auto_approve_edits=True,
                event_callback=lambda evt: events.append(evt),
            )
            engine.run("Inspect a.py and b.py in parallel", max_steps=4)
            tool_starts = [e["data"] for e in events if e.get("type") == "tool_start"]
            tool_results = [e["data"] for e in events if e.get("type") == "tool_result"]
            finished = [e["data"] for e in events if e.get("type") == "agent_finished"]
            self.assertEqual(len(finished), 1)
            self.assertEqual(len(tool_starts), 3)
            self.assertTrue(all(t.get("parallel_batch") for t in tool_starts))
            self.assertEqual([r["tool"] for r in tool_results], ["read_file", "read_file", "list_directory"])
            self.assertTrue(all(r["result"].get("success") for r in tool_results))

    def test_06_edit_file_crlf_preservation_and_ambiguity_guard(self):
        with tempfile.TemporaryDirectory() as ws:
            target = Path(ws) / "crlf_sample.py"
            raw = b"alpha = 1\r\nbeta = 2\r\nalpha = 1\r\n"
            target.write_bytes(raw)

            # Without replace_all, matching twice must fail safely
            ambiguous = edit_file(
                path="crlf_sample.py",
                target_block="alpha = 1",
                replacement_block="alpha = 9",
                workspace_root=ws,
                auto_approve=True,
                replace_all=False,
            )
            self.assertFalse(ambiguous["success"])
            self.assertIn("Ambiguous edit", ambiguous["error"])

            # Unique edit preserves CRLF line endings atomically
            ok_single = edit_file(
                path="crlf_sample.py",
                target_block="beta = 2",
                replacement_block="beta = 20",
                workspace_root=ws,
                auto_approve=True,
            )
            self.assertTrue(ok_single["success"])
            self.assertEqual(ok_single["line_ending"], "CRLF")
            self.assertEqual(target.read_bytes(), b"alpha = 1\r\nbeta = 20\r\nalpha = 1\r\n")

            # replace_all=True replaces every match while keeping CRLF
            ok_all = edit_file(
                path="crlf_sample.py",
                target_block="alpha = 1",
                replacement_block="alpha = 9",
                workspace_root=ws,
                auto_approve=True,
                replace_all=True,
            )
            self.assertTrue(ok_all["success"])
            self.assertEqual(ok_all["occurrences_replaced"], 2)
            self.assertEqual(target.read_bytes(), b"alpha = 9\r\nbeta = 20\r\nalpha = 9\r\n")

    def test_07_gateway_streaming_tool_call_deltas_and_usage(self):
        with tempfile.TemporaryDirectory() as ws:
            srv = GemCodeServer(host="127.0.0.1", port=0, workspace_override=ws, require_ide_token=False)
            srv.config["router_gateway_api_key"] = ""
            srv.provider = _StreamToolProvider()
            srv.router_provider.gemini_provider = srv.provider
            handler_cls = create_handler_class(srv)
            from src.server.app import _GemCodeHTTPServer
            httpd = _GemCodeHTTPServer(("127.0.0.1", 0), handler_cls)
            srv.httpd = httpd
            srv.port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                # OpenAI streaming format
                conn = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=4)
                body = json.dumps({
                    "model": "gemini-flash-lite-latest",
                    "stream": True,
                    "stream_options": {"include_usage": True},
                    "messages": [{"role": "user", "content": "hi"}],
                })
                conn.request("POST", "/v1/chat/completions", body=body, headers={"Content-Type": "application/json"})
                resp = conn.getresponse()
                raw_oai = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIn('"tool_calls"', raw_oai)
                self.assertIn('"prompt_tokens": 25', raw_oai)
                self.assertIn("data: [DONE]", raw_oai)

                # Anthropic streaming format
                conn2 = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=4)
                body2 = json.dumps({
                    "model": "gemini-flash-lite-latest",
                    "stream": True,
                    "messages": [{"role": "user", "content": "hi"}],
                })
                conn2.request("POST", "/v1/messages", body=body2, headers={"Content-Type": "application/json"})
                resp2 = conn2.getresponse()
                raw_ant = resp2.read().decode("utf-8")
                self.assertEqual(resp2.status, 200)
                self.assertIn("input_json_delta", raw_ant)
                self.assertIn('"input_tokens": 25', raw_ant)
                self.assertIn('"cache_read_input_tokens": 5', raw_ant)
            finally:
                srv.shutdown()

    def test_08_repomap_ts_ast_and_mtime_cache(self):
        with tempfile.TemporaryDirectory() as ws:
            ts_file = Path(ws) / "widget.ts"
            ts_file.write_text(
                "export interface Props { name: string }\n"
                "export class PanelWidget {\n  renderPanel() { return 1; }\n}\n"
                "export const buildTag = (id: string) => id;\n",
                encoding="utf-8",
            )
            _SYMBOL_CACHE.clear()
            res1 = generate_repo_map(ws)
            self.assertIn("widget.ts", res1["symbols_by_file"])
            sym_text = " | ".join(res1["symbols_by_file"]["widget.ts"])
            self.assertIn("interface Props", sym_text)
            self.assertIn("class PanelWidget", sym_text)
            # Second call hits mtime/size cache without error
            res2 = generate_repo_map(ws)
            self.assertEqual(res2["symbols_by_file"]["widget.ts"], res1["symbols_by_file"]["widget.ts"])

    def test_09_workspace_watcher_sse_event_broadcast(self):
        with tempfile.TemporaryDirectory() as ws:
            srv = GemCodeServer(host="127.0.0.1", port=0, workspace_override=ws, require_ide_token=False)
            q = srv.subscribe_events()
            try:
                # Let watcher capture baseline signature, then mutate workspace externally
                time.sleep(0.3)
                (Path(ws) / "watched_file.txt").write_text("changed\n", encoding="utf-8")
                found = False
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    try:
                        evt = q.get(timeout=0.5)
                        if evt.get("type") == "workspace_files_changed":
                            found = True
                            break
                    except Exception:
                        pass
                self.assertTrue(found, "Expected workspace_files_changed SSE event")
            finally:
                srv.unsubscribe_events(q)
                srv.shutdown()

    def test_10_git_stage_unstage_status_diff_and_commit_flow(self):
        if not shutil.which("git"):
            self.skipTest("git not available")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ws:
            srv = start_server(host="127.0.0.1", port=0, workspace_override=ws, require_ide_token=True)
            headers = {"Content-Type": "application/json", "X-Ide-Token": srv.ide_token}
            try:
                def post(path, payload):
                    c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
                    c.request("POST", path, body=json.dumps(payload), headers=headers)
                    r = c.getresponse()
                    return r.status, json.loads(r.read().decode("utf-8"))

                def get(path):
                    c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=5)
                    c.request("GET", path, headers={"X-Ide-Token": srv.ide_token})
                    r = c.getresponse()
                    return r.status, json.loads(r.read().decode("utf-8"))

                st, init_res = post("/api/git/init", {})
                self.assertEqual(st, 200)
                self.assertTrue(init_res["success"])
                subprocess.run(["git", "config", "user.email", "test@gemcode.local"], cwd=ws, check=True)
                subprocess.run(["git", "config", "user.name", "GemCode Test"], cwd=ws, check=True)

                (Path(ws) / "one.txt").write_text("v1\n", encoding="utf-8")
                (Path(ws) / "two.txt").write_text("v1\n", encoding="utf-8")

                # Stage only one.txt
                _, stg1 = post("/api/git/stage", {"file": "one.txt"})
                self.assertTrue(stg1["success"])
                _, gstat = get("/api/git/status")
                self.assertEqual([f["path"] for f in gstat["staged"]], ["one.txt"])
                self.assertIn("two.txt", [f["path"] for f in gstat["unstaged"]])

                # Staged diff works cleanly
                _, sdiff = post("/api/git/diff", {"file": "one.txt", "staged": True})
                self.assertTrue(sdiff["success"])
                self.assertIn("+v1", sdiff["diff"])

                # Commit commits ONLY staged one.txt when staged changes exist
                _, cmt = post("/api/git/commit", {"message": "feat: add one"})
                self.assertTrue(cmt["success"])
                _, gstat2 = get("/api/git/status")
                self.assertEqual(gstat2["staged"], [])
                unstaged_paths2 = [f["path"] for f in gstat2["unstaged"]]
                self.assertIn("two.txt", unstaged_paths2)
                self.assertNotIn("one.txt", unstaged_paths2)

                # Stage one file and unstage it cleanly
                post("/api/git/stage", {"file": "two.txt"})
                _, gstat_mid = get("/api/git/status")
                self.assertEqual([f["path"] for f in gstat_mid["staged"]], ["two.txt"])
                _, unst = post("/api/git/unstage", {"file": "two.txt"})
                self.assertTrue(unst["success"])
                _, gstat3 = get("/api/git/status")
                self.assertEqual(gstat3["staged"], [])
            finally:
                srv.shutdown()

    def test_11_mid_run_steering_endpoint_and_engine_queue(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ws:
            entered = threading.Event()
            release = threading.Event()
            prov = _SteerProvider(entered, release)
            srv = start_server(host="127.0.0.1", port=0, workspace_override=ws, require_ide_token=True)
            srv.agent.provider = prov
            try:
                t = threading.Thread(target=lambda: srv.agent.run("Do step 1", max_steps=4), daemon=True)
                t.start()
                self.assertTrue(entered.wait(timeout=2.5))

                c = http.client.HTTPConnection("127.0.0.1", srv.port, timeout=3)
                c.request(
                    "POST",
                    "/api/chat/steer",
                    body=json.dumps({"prompt": "Switch priority to alpha"}),
                    headers={"Content-Type": "application/json", "X-Ide-Token": srv.ide_token},
                )
                r = c.getresponse()
                steer_res = json.loads(r.read().decode("utf-8"))
                self.assertEqual(r.status, 200)
                self.assertTrue(steer_res["queued"])
                release.set()
                t.join(timeout=4.0)
                self.assertEqual(prov.calls, 2)
                self.assertIn("[STEERING UPDATE]: Switch priority to alpha", prov.seen_contents[1])
            finally:
                release.set()
                srv.shutdown()

    def test_12_splitter_persistence_and_reset_layout_present(self):
        app_js = (ROOT_DIR / "src" / "ui" / "static" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn("gemcode_side_width", app_js)
        self.assertIn("gemcode_inspector_width", app_js)
        self.assertIn("gemcode_layout_preset", app_js)
        self.assertIn("resetWindowLayout", app_js)
        self.assertIn("View: Reset Window Layout", app_js)


if __name__ == "__main__":
    unittest.main()
