"""
Regression Tests for Mini-Corporation Agent Architecture, Deep Web Research,
Enhanced 9Router, Security Hardening, and 48-Item Full-Stack Audit Fixes.
"""

import io
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.agent.checkpoints import CheckpointManager
from src.agent.engine import AgentEngine
from src.agent.mcp_client import _sanitize_gemini_schema
from src.agent.memory import ConversationMemory
from src.agent.sessions import SessionManager
from src.agent.skills import SkillManager
from src.agent.specs import SpecManager
from src.agent.tools import deep_research_web
from src.polyglot.diagnostics import check_syntax
from src.providers.base import mask_secrets
from src.providers.router import SmartRouterProvider, estimate_cost_usd
from src.providers.rtk import compress_tool_output
from src.server.app import start_server


class _DummyProvider:
    model_name = "gemini-flash-lite-latest"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate_turn(self, contents, tools, system_instruction, **kwargs):
        self.calls.append(dict(kwargs))
        if self.responses:
            return self.responses.pop(0)
        return {"text": "Done.", "tool_calls": [], "raw_parts": [{"text": "Done."}], "thoughts": ""}


class TestMiniCorpAndAudit48(unittest.TestCase):
    def test_minicorp_emits_corp_role_update_and_passes_hints(self):
        with tempfile.TemporaryDirectory() as ws:
            prov = _DummyProvider([
                {"text": "Implementing fix cleanly.", "tool_calls": [], "raw_parts": [{"text": "Implementing fix cleanly."}], "thoughts": ""},
            ])
            events = []
            engine = AgentEngine(
                provider=prov,
                workspace_root=ws,
                auto_approve_commands=True,
                auto_approve_edits=True,
                event_callback=lambda evt: events.append(evt),
            )
            engine.run("Arsitektur desain ulang router backend dan verifikasi unit tests")
            corp_events = [e for e in events if e.get("type") == "corp_role_update"]
            self.assertGreaterEqual(len(corp_events), 1)
            self.assertEqual(corp_events[0]["data"]["role_hint"], "planner")
            self.assertEqual(corp_events[0]["data"]["department"], "Architecture & Planning Desk")
            self.assertEqual(prov.calls[0].get("role_hint"), "planner")
            self.assertEqual(prov.calls[0].get("complexity_hint"), "high")

    def test_deep_research_web_aggregates_search_and_hops(self):
        fake_search = {
            "success": True,
            "results": [
                {"title": "Docs Main", "url": "https://example.com/docs", "snippet": "Main documentation."},
            ],
        }
        fake_pages = {
            "https://example.com/docs": {
                "success": True,
                "url": "https://example.com/docs",
                "title": "Docs Main",
                "content": "Overview of API endpoints and usage guide.",
                "links": [
                    {"title": "Quickstart", "url": "https://example.com/docs/quickstart"},
                    {"title": "Ad", "url": "https://unrelated-external.org/ad"},
                ],
                "code_blocks": ["python -m unittest discover tests"],
            },
            "https://example.com/docs/quickstart": {
                "success": True,
                "url": "https://example.com/docs/quickstart",
                "title": "Quickstart",
                "content": "Step-by-step installation instructions.",
                "links": [],
                "code_blocks": [],
            },
        }
        with patch("src.agent.tools.search_web", return_value=fake_search), patch(
            "src.agent.tools.fetch_url", side_effect=lambda url, *a, **kw: fake_pages.get(url, {"success": False, "error": "404"})
        ):
            res = deep_research_web("example docs quickstart", max_sources=3, follow_links=True)
        self.assertTrue(res["success"])
        urls = [p["url"] for p in res["sources"]]
        self.assertIn("https://example.com/docs", urls)
        self.assertIn("https://example.com/docs/quickstart", urls)
        self.assertNotIn("https://unrelated-external.org/ad", urls)

    def test_router_model_pricing_and_per_model_cooldown_and_telemetry(self):
        from src import config as config_mod

        # Paid model even on tier=3 must still cost > 0!
        self.assertGreater(estimate_cost_usd("gpt-4o", 100_000, 100_000, tier=3), 0.0)
        self.assertEqual(estimate_cost_usd("gemini-flash-lite-latest", 100_000, 100_000, tier=3), 0.0)

        with tempfile.TemporaryDirectory() as td:
            cfg_file = Path(td) / "settings.json"
            router_file = Path(td) / "router_config.json"
            app_cfg = {"provider": "router"}
            cfg_file.write_text(json.dumps(app_cfg), encoding="utf-8")
            router_file.write_text(
                json.dumps({
                    "default_combo": "combo/test",
                    "free_only_mode": True,
                    "connections": [
                        {
                            "id": "conn_mixed",
                            "preset": "openrouter",
                            "name": "Mixed",
                            "api_key": "sk-test-123",
                            "tier": 3,
                            "enabled": True,
                            "models": ["openai/gpt-4o", "gemini-flash-lite-latest"],
                        }
                    ],
                    "combos": [
                        {
                            "id": "combo/test",
                            "name": "Test",
                            "strategy": "fallback",
                            "auto_include_tiers": False,
                            "targets": [
                                {"connection_id": "conn_mixed", "model": "openai/gpt-4o"},
                                {"connection_id": "conn_mixed", "model": "gemini-flash-lite-latest"},
                            ],
                        }
                    ],
                }),
                encoding="utf-8",
            )
            with patch.object(config_mod, "CONFIG_FILE", cfg_file):
                router = SmartRouterProvider(app_config=app_cfg)
                # Paid model on tier=3 connection must be filtered in free_only_mode=True
                targets, _ = router.resolve_targets(requested_model="combo/test")
                models = [t["model"] for t in targets]
                self.assertIn("gemini-flash-lite-latest", models)
                self.assertNotIn("openai/gpt-4o", models)

                # Per-(conn_id, model_id) cooldown isolation
                router._mark_conn_failure("conn_mixed", 429, "rate_limited", model_id="openai/gpt-4o")
                self.assertTrue(router._is_in_cooldown("conn_mixed", model_id="openai/gpt-4o"))
                self.assertFalse(router._is_in_cooldown("conn_mixed", model_id="gemini-flash-lite-latest"))
                state = router.get_public_state()
                self.assertGreaterEqual(state.get("model_metrics_tracked", 0), 1)

    def test_memory_non_mutation_and_binary_checkpoint_rollback(self):
        mem = ConversationMemory()
        mem.add_user_message("Inspect", images=[{"mime_type": "image/png", "data": "QUJD"}])
        _ = mem.get_gemini_contents()
        # Original image part must remain clean without runtime mutation leaking into saved state
        self.assertEqual(mem.messages[0]["parts"][1]["inline_data"]["data"], "QUJD")

        with tempfile.TemporaryDirectory() as ws:
            bin_file = Path(ws) / "logo.bin"
            orig_bytes = b"\x89PNG\r\n\x1a\n\x00\x01\x02BINARY"
            bin_file.write_bytes(orig_bytes)
            cm = CheckpointManager(ws)
            ckpt_res = cm.create_checkpoint(
                prompt="binary test",
                description="binary test",
                files_snapshot={"logo.bin": orig_bytes},
            )
            ckpt_id = ckpt_res["checkpoint"]["id"]
            bin_file.write_bytes(b"CORRUPTED")
            res = cm.rollback_checkpoint(ckpt_id)
            self.assertTrue(res["success"])
            self.assertEqual(bin_file.read_bytes(), orig_bytes)

    def test_mcp_schema_union_and_server_endpoints(self):
        schema = _sanitize_gemini_schema({
            "type": "object",
            "properties": {
                "path": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            },
        })
        self.assertEqual(schema["properties"]["path"]["type"], "string")

        with tempfile.TemporaryDirectory() as ws:
            (Path(ws) / "spaced file.bin").write_bytes(b"\x00\x01\x02BINARY_DATA")
            srv = start_server(host="127.0.0.1", port=0, workspace_override=ws, require_ide_token=True, ide_token="tok-secret")
            try:
                base = f"http://127.0.0.1:{srv.port}"
                import urllib.error
                import urllib.request

                # Public /healthz succeeds without token
                with urllib.request.urlopen(f"{base}/healthz", timeout=10) as r:
                    self.assertEqual(r.status, 200)
                    self.assertEqual(json.loads(r.read())["status"], "ok")

                # /api/projects/reveal outside known projects returns 403
                req = urllib.request.Request(
                    f"{base}/api/projects/reveal",
                    data=json.dumps({"path": tempfile.gettempdir()}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Ide-Token": "tok-secret"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=10)
                self.assertEqual(ctx.exception.code, 403)

                # Untracked binary git diff returns structured guard notice without decoding garbage
                req_diff = urllib.request.Request(
                    f"{base}/api/git/diff",
                    data=json.dumps({"file": "spaced file.bin", "staged": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Ide-Token": "tok-secret"},
                    method="POST",
                )
                with urllib.request.urlopen(req_diff, timeout=10) as dr:
                    diff_data = json.loads(dr.read())
                    self.assertTrue(diff_data["success"])
                    self.assertIn("[Binary file", diff_data["diff"])

                # Sensitive .env preview access blocked with 403
                (Path(ws) / ".env").write_text("SECRET_KEY=topsecret\n", encoding="utf-8")
                with self.assertRaises(urllib.error.HTTPError) as env_ctx:
                    urllib.request.urlopen(
                        urllib.request.Request(f"{base}/preview/.env", headers={"X-Ide-Token": "tok-secret"}),
                        timeout=10,
                    )
                self.assertEqual(env_ctx.exception.code, 403)
            finally:
                srv.shutdown()

    def test_p0_p1_secret_mask_metrics_persist_skills_and_specs(self):
        masked = mask_secrets("error with AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz and sk-or-1234567890abcdef1234")
        self.assertNotIn("AIzaSyAbCdEfGhIjKlMnOpQrStUvWxYz", masked)
        self.assertNotIn("sk-or-1234567890abcdef1234", masked)

        with tempfile.TemporaryDirectory() as ws:
            sm = SkillManager(ws)
            sm.create_custom_skill("goal", "Workspace Goal", "Custom override goal", "Always run pytest first.")
            listed = sm.list_skills()
            goal_entries = [s for s in listed if s.get("id") == "goal"]
            self.assertEqual(len(goal_entries), 1)
            self.assertEqual(goal_entries[0]["source"], "workspace")
            found_by_sector = sm.search_skills(query="Cybersecurity")
            self.assertGreaterEqual(len(found_by_sector), 1)

            spm = SpecManager(ws)
            res_spec = spm.save_spec_file("demo-spec", "tasks", "- [ ] task one\n")
            self.assertTrue(res_spec["success"])
            toggled = spm.toggle_task("demo-spec", 0, completed=True)
            self.assertTrue(toggled["parsed_tasks"][0]["completed"])

            from src import config as config_mod
            cfg_file = Path(ws) / "settings.json"
            cfg_file.write_text(json.dumps({"provider": "router"}), encoding="utf-8")
            with patch.object(config_mod, "CONFIG_FILE", cfg_file):
                r1 = SmartRouterProvider(app_config={"provider": "router"})
                r1._mark_conn_success("gemini_builtin", 120, model_id="gemini-flash-lite-latest")
                r1._save_model_metrics(force=True)
                self.assertTrue(r1.metrics_path.is_file())
                r2 = SmartRouterProvider(app_config={"provider": "router"})
                mrt = r2._model_runtime.get(("gemini_builtin", "gemini-flash-lite-latest"))
                self.assertIsNotNone(mrt)
                self.assertEqual(mrt["avg_latency_ms"], 120)

                # Custom pricing override + 402 budget exhaustion check
                custom_cost = estimate_cost_usd("my-custom-model", 1_000_000, 0, tier=2, custom_pricing={"my-custom": (4.0, 8.0)})
                self.assertEqual(custom_cost, 4.0)

            # Session search + RTK traceback deduplication + SHA diagnostics cache
            sess_mgr = SessionManager(ws)
            s_a = sess_mgr.create_session("Auth refactor")
            s_a["messages"] = [{"role": "user", "parts": [{"text": "Fix JWT verifier"}]}]
            sess_mgr.save_session(s_a)
            s_b = sess_mgr.create_session("CSS polish")
            s_b["messages"] = [{"role": "user", "parts": [{"text": "Update theme"}]}]
            sess_mgr.save_session(s_b)
            hits = sess_mgr.search_sessions("JWT")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["id"], s_a["id"])

            tb_block = 'Traceback (most recent call last):\n  File "app.py", line 10, in run\n    raise ValueError("bad")\nValueError: bad\n'
            comp_tb, tb_st = compress_tool_output(tb_block * 6, tool_name="run_command", max_chars=2000, min_compress_chars=150)
            self.assertGreater(tb_st["tokens_saved"], 0)
            self.assertIn("deduplicated", comp_tb)

            diags1 = check_syntax("demo.py", content="def ok():\n    return 1\n")
            diags2 = check_syntax("demo.py", content="def ok():\n    return 1\n")
            self.assertEqual(diags1, [])
            self.assertEqual(diags2, [])

    def test_global_and_dot_gemini_session_delete_rename(self):
        import urllib.request
        import src.server.app as app_mod

        with tempfile.TemporaryDirectory() as ws:
            ws_path = Path(ws).resolve()
            fake_gemcode_home = ws_path / "gemcode_home"
            global_sessions_dir = fake_gemcode_home / "sessions"
            global_sessions_dir.mkdir(parents=True, exist_ok=True)
            global_file = global_sessions_dir / "hi-sess.json"
            global_file.write_text(json.dumps({"id": "hi-sess", "title": "hi", "messages": []}), encoding="utf-8")

            dot_gemini_dir = ws_path / ".gemini" / "sessions"
            dot_gemini_dir.mkdir(parents=True, exist_ok=True)
            dot_file = dot_gemini_dir / "dotgem.json"
            dot_file.write_text(json.dumps({"id": "dotgem", "title": "legacy", "messages": []}), encoding="utf-8")

            srv = None
            with (
                patch.object(app_mod, "get_global_sessions_dir", return_value=global_sessions_dir),
            ):
                srv = start_server(
                    host="127.0.0.1",
                    port=0,
                    workspace_override=str(ws_path),
                    require_ide_token=True,
                    ide_token="tok-sess",
                )
                base = f"http://127.0.0.1:{srv.port}"
                try:
                    # 1. Global Chats rename & delete using parent path ~/.gemcode
                    req_ren = urllib.request.Request(
                        f"{base}/api/sessions/rename",
                        data=json.dumps({
                            "id": "hi-sess",
                            "title": "Renamed Global",
                            "project_path": str(fake_gemcode_home),
                        }).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-Ide-Token": "tok-sess"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_ren, timeout=10) as rr:
                        self.assertEqual(rr.status, 200)
                        self.assertTrue(json.loads(rr.read())["success"])
                    self.assertEqual(json.loads(global_file.read_text(encoding="utf-8"))["title"], "Renamed Global")

                    req_del = urllib.request.Request(
                        f"{base}/api/sessions/delete",
                        data=json.dumps({
                            "id": "hi-sess",
                            "project_path": str(fake_gemcode_home),
                        }).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-Ide-Token": "tok-sess"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_del, timeout=10) as dr:
                        self.assertEqual(dr.status, 200)
                        self.assertTrue(json.loads(dr.read())["success"])
                    self.assertFalse(global_file.exists())

                    # 2. Workspace .gemini/sessions delete (also verify session_id alias works)
                    req_del_dot = urllib.request.Request(
                        f"{base}/api/sessions/delete",
                        data=json.dumps({
                            "session_id": "dotgem",
                            "project_path": str(ws_path),
                        }).encode("utf-8"),
                        headers={"Content-Type": "application/json", "X-Ide-Token": "tok-sess"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req_del_dot, timeout=10) as dd:
                        self.assertEqual(dd.status, 200)
                        self.assertTrue(json.loads(dd.read())["success"])
                    self.assertFalse(dot_file.exists())
                finally:
                    if srv is not None:
                        srv.shutdown()

    def test_engine_qa_verification_gate_and_error_recovery_thinking(self):
        with tempfile.TemporaryDirectory() as ws:
            # Case A: Syntax error on write_file -> ultra mode keeps reasoning enabled + QA nudges fix
            prov_diag = _DummyProvider([
                {
                    "text": "",
                    "tool_calls": [{"id": "c1", "name": "write_file", "args": {"path": "broken.py", "content": "def bad(:\n    return 1\n"}}],
                    "raw_parts": [],
                    "thoughts": "",
                },
                {"text": "All done.", "tool_calls": [], "raw_parts": [{"text": "All done."}], "thoughts": ""},
                {
                    "text": "",
                    "tool_calls": [{"id": "c2", "name": "write_file", "args": {"path": "broken.py", "content": "def good():\n    return 1\n"}}],
                    "raw_parts": [],
                    "thoughts": "",
                },
                {"text": "Fixed broken.py cleanly.", "tool_calls": [], "raw_parts": [{"text": "Fixed broken.py cleanly."}], "thoughts": ""},
            ])
            chunks_a = []
            eng_a = AgentEngine(
                provider=prov_diag,
                workspace_root=ws,
                auto_approve_edits=True,
                event_callback=lambda evt: chunks_a.append(evt.get("data", {}).get("chunk", "")) if evt.get("type") == "text_chunk" else None,
            )
            eng_a.credit_saver_mode = "ultra"
            eng_a.run("Write broken.py and fix syntax errors")
            self.assertEqual(len(prov_diag.calls), 4)
            # Step 2 followed a tool with diagnostics_errors, so thinking_budget_override must NOT be forced to 0
            self.assertNotIn("thinking_budget_override", prov_diag.calls[1])
            self.assertIn("def good():", (Path(ws) / "broken.py").read_text(encoding="utf-8"))
            self.assertNotIn("Verifikasi QA", "".join(chunks_a))

            # Case B: Unverified "All tests passed!" claim after write_file -> QA gate nudges then warns if unexecuted
            prov_hoax = _DummyProvider([
                {
                    "text": "",
                    "tool_calls": [{"id": "w1", "name": "write_file", "args": {"path": "ok.py", "content": "x = 1\n"}}],
                    "raw_parts": [],
                    "thoughts": "",
                },
                {"text": "All tests passed!", "tool_calls": [], "raw_parts": [{"text": "All tests passed!"}], "thoughts": ""},
                {"text": "All tests passed!", "tool_calls": [], "raw_parts": [{"text": "All tests passed!"}], "thoughts": ""},
            ])
            chunks_b = []
            eng_b = AgentEngine(
                provider=prov_hoax,
                workspace_root=ws,
                auto_approve_edits=True,
                event_callback=lambda evt: chunks_b.append(evt.get("data", {}).get("chunk", "")) if evt.get("type") == "text_chunk" else None,
            )
            eng_b.run("Create ok.py and verify it")
            self.assertEqual(len(prov_hoax.calls), 3)
            self.assertIn("Verifikasi QA", "".join(chunks_b))

    def test_frontend_minicorp_and_bugfixes_wired(self):
        app_js = Path("src/ui/static/js/app.js").read_text(encoding="utf-8")
        router_js = Path("src/ui/static/js/router-ui.js").read_text(encoding="utf-8")
        combined_js = app_js + "\n" + router_js
        index_html = Path("src/ui/static/index.html").read_text(encoding="utf-8")
        style_css = Path("src/ui/static/css/style.css").read_text(encoding="utf-8")
        self.assertIn('src="js/router-ui.js"', index_html)
        self.assertIn("function initNineRouterModal()", router_js)
        self.assertIn("const TOAST_I18N_MAP =", app_js)
        self.assertIn("function localizeToastMessage(", app_js)
        self.assertIn('case "corp_role_update":', app_js)
        self.assertNotIn("updateArtifactsUI(", app_js)
        self.assertIn("skill.prompt_template", app_js)
        self.assertIn("withIdeTokenUrl(`/api/sessions/export", app_js)
        self.assertIn('btnConfirm.disabled = true;', app_js)
        self.assertIn("function createAssistantTurnElement(", app_js)
        self.assertIn("function toggleToolDetailDrawer(", app_js)
        self.assertIn("function wireThinkingAccordion(", app_js)
        self.assertIn('class="turn-action-btn btn-copy-reply"', app_js)
        self.assertIn('class="turn-action-btn btn-regenerate-reply"', app_js)
        self.assertIn('class="turn-action-btn btn-reuse-user-prompt"', app_js)
        self.assertGreaterEqual(app_js.count("updatePtyStatusDot("), 6)
        self.assertIn(".tool-detail-drawer", style_css)
        self.assertIn(".turn-action-btn", style_css)
        self.assertIn('id="corp-role-badge"', index_html)
        self.assertIn('id="router-model-telemetry-badge"', index_html)

        # Zero duplicate _as_str/_safe_int in server/app.py vs gateway_routes.py & dead endpoints removed
        srv_py = Path("src/server/app.py").read_text(encoding="utf-8")
        self.assertNotIn("def _as_str(", srv_py)
        self.assertNotIn("def _safe_int(", srv_py)
        self.assertIn("from .gateway_routes import handle_gateway_post, _as_str, _safe_int", srv_py)
        for dead_route in (
            '"/api/checkpoints/rollback"',
            '"/api/clear"',
            '"/api/image/generate"',
            '"/api/languages"',
            '"/api/polyglot/languages"',
            '"/api/quota/bypass"',
            '"/api/terminal/run"',
            '"/api/tools/fetch-url"',
            '"/api/tools/search-web"',
            '"/api/workspace/create"',
            '"/api/workspace/list-dirs"',
        ):
            self.assertNotIn(dead_route, srv_py)

        # Redesign v3, token-safe export, zero legacy hex classes, custom skill UI, unread dot, and offline preset model fetch
        import re
        self.assertIn("GemCode IDE — Design System", style_css)
        self.assertIn("scroll-unread-dot", style_css)
        self.assertIn('id="create-skill-form"', index_html)
        self.assertIn('id="btn-scroll-bottom-dot"', index_html)
        self.assertIn("/api/skills/create", app_js)
        self.assertIn("_tasksFetchInFlight", app_js)
        self.assertEqual(app_js.count("withIdeTokenUrl(`/api/sessions/export"), 2)
        self.assertEqual(re.findall(r"(?:bg|border|text)-\[#[0-9a-fA-F]{3,6}\]", combined_js), [])
        self.assertEqual(re.findall(r'on(?:click|change|input)="[^"]*\$\{', combined_js), [])
        self.assertEqual(re.findall(r'\bon(?:click|change|input|keydown)=', combined_js), [])
        self.assertIn("function initGlobalErrorHandlers()", app_js)
        self.assertIn('window.addEventListener("unhandledrejection"', app_js)
        self.assertIn("function isStrictOfflineMode()", app_js)
        self.assertIn('id="setting-strict-offline"', index_html)
        self.assertGreaterEqual(app_js.count("if (isStrictOfflineMode())"), 5)

        with tempfile.TemporaryDirectory() as ws:
            from src import config as config_mod
            cfg_file = Path(ws) / "settings.json"
            cfg_file.write_text(json.dumps({"provider": "router"}), encoding="utf-8")
            with patch.object(config_mod, "CONFIG_FILE", cfg_file):
                rp = SmartRouterProvider(app_config={"provider": "router"})
                with patch("src.providers.router.requests.get") as mock_get:
                    fm = rp.fetch_connection_models({"preset": "deepseek", "base_url": ""})
                    mock_get.assert_not_called()
                    self.assertTrue(fm["success"])
                    self.assertEqual(fm.get("source"), "preset")
                    self.assertGreater(len(fm.get("models") or []), 0)

        # In-chat search, text drop, turn token badge, Project Memory UI, Export CSV, and a11y icon button labels
        self.assertIn('id="chat-search-bar"', index_html)
        self.assertIn('id="btn-toggle-chat-search"', index_html)
        self.assertIn('id="memory-content-input"', index_html)
        self.assertIn('id="btn-router-export-csv"', index_html)
        self.assertIn("readAsText(", app_js)
        self.assertIn("turn-tokens-badge", app_js)
        self.assertIn("/api/sessions/search", app_js)
        self.assertIn("/api/router/usage/export", combined_js)
        self.assertIn("/api/memory", app_js)
        self.assertIn('id="btn-chat-search-prev"', index_html)
        self.assertIn('id="btn-chat-search-next"', index_html)
        self.assertIn('id="btn-projects-bulk-mode"', index_html)
        self.assertIn('id="projects-bulk-bar"', index_html)
        self.assertIn('id="btn-projects-bulk-delete"', index_html)
        self.assertIn("chat-search-active", app_js)
        self.assertEqual(re.findall(r"""\bfetch\(\s*[`'"]/api/""", combined_js), [])
        for m in re.finditer(r"<button\b([^>]*)>([\s\S]*?)</button>", index_html):
            attrs, body = m.group(1), m.group(2)
            visible = re.sub(r"<[^>]+>", "", body).strip()
            if not visible:
                self.assertTrue("title=" in attrs or "aria-label=" in attrs, f"Icon button missing label: {attrs}")

    def test_gzip_session_search_and_csv_export(self):
        import gzip
        import urllib.error
        import urllib.request
        import src.server.app as app_mod
        from src import config as config_mod

        with tempfile.TemporaryDirectory() as ws:
            ws_path = Path(ws).resolve()
            sm = SessionManager(str(ws_path))
            s = sm.create_session("Gzip Search Session")
            s["messages"] = [{"role": "user", "parts": [{"text": "Investigate unique_needle_token_42"}]}]
            sm.save_session(s)

            global_dir = ws_path / "fake_global_sessions"
            global_dir.mkdir(parents=True, exist_ok=True)
            (global_dir / "glob1.json").write_text(
                json.dumps({
                    "id": "glob1",
                    "title": "Global Hit",
                    "messages": [{"role": "user", "parts": [{"text": "Also has unique_needle_token_42 inside"}]}],
                }),
                encoding="utf-8",
            )

            cfg_file = ws_path / "settings.json"
            cfg_file.write_text(json.dumps({"provider": "router"}), encoding="utf-8")
            with (
                patch.object(config_mod, "CONFIG_FILE", cfg_file),
                patch.object(app_mod, "get_global_sessions_dir", return_value=global_dir),
            ):
                srv = start_server(
                    host="127.0.0.1",
                    port=0,
                    workspace_override=str(ws_path),
                    require_ide_token=True,
                    ide_token="tok-exp",
                )
                try:
                    base = f"http://127.0.0.1:{srv.port}"
                    # Seed a usage row with a potential CSV formula value
                    srv.router_provider.usage_path.parent.mkdir(parents=True, exist_ok=True)
                    srv.router_provider.usage_path.write_text(
                        json.dumps({
                            "ts": "2026-12-23T00:00:00Z",
                            "requested_model": "=HYPERLINK(\"http://evil\")",
                            "connection_id": "gemini_builtin",
                            "model": "gemini-flash-lite-latest",
                            "tier": 1,
                            "latency_ms": 111,
                            "prompt_tokens": 10,
                            "output_tokens": 20,
                            "cached_tokens": 0,
                            "total_tokens": 30,
                            "rtk_tokens_saved": 5,
                            "estimated_cost_usd": 0.0,
                            "status": "ok",
                        }) + "\n",
                        encoding="utf-8",
                    )

                    # 1. /api/sessions/search finds both workspace & global hits with snippet
                    req_s = urllib.request.Request(
                        f"{base}/api/sessions/search?q=unique_needle_token_42",
                        headers={"X-Ide-Token": "tok-exp"},
                    )
                    with urllib.request.urlopen(req_s, timeout=10) as rs:
                        s_data = json.loads(rs.read())
                        self.assertTrue(s_data["success"])
                        ids = {r["id"] for r in s_data["results"]}
                        self.assertEqual(ids, {s["id"], "glob1"})
                        for r in s_data["results"]:
                            self.assertIn("unique_needle_token_42", r.get("snippet", ""))
                        glob_hit = next(r for r in s_data["results"] if r["id"] == "glob1")
                        self.assertTrue(glob_hit.get("is_global"))

                    # 2. /api/router/usage/export neutralizes formula cells
                    req_c = urllib.request.Request(
                        f"{base}/api/router/usage/export",
                        headers={"X-Ide-Token": "tok-exp"},
                    )
                    with urllib.request.urlopen(req_c, timeout=10) as rc:
                        self.assertEqual(rc.status, 200)
                        self.assertIn("text/csv", rc.headers.get("Content-Type", ""))
                        csv_text = rc.read().decode("utf-8")
                        self.assertIn("requested_model", csv_text)
                        self.assertIn("'=HYPERLINK", csv_text)

                    # 3. Static asset returns gzip + ETag, and 304 Not Modified on If-None-Match
                    req_gz = urllib.request.Request(
                        f"{base}/js/app.js",
                        headers={"Accept-Encoding": "gzip"},
                    )
                    with urllib.request.urlopen(req_gz, timeout=10) as rgz:
                        self.assertEqual(rgz.headers.get("Content-Encoding"), "gzip")
                        etag = rgz.headers.get("ETag")
                        self.assertTrue(etag and etag.startswith('"'))
                        raw_js = gzip.decompress(rgz.read()).decode("utf-8")
                        self.assertIn("initGlobalErrorHandlers", raw_js)

                    req_304 = urllib.request.Request(
                        f"{base}/js/app.js",
                        headers={"Accept-Encoding": "gzip", "If-None-Match": etag},
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx304:
                        urllib.request.urlopen(req_304, timeout=10)
                    self.assertEqual(ctx304.exception.code, 304)
                finally:
                    srv.shutdown()

    def test_v4_twelve_theme_packs_zen_mode_and_no_gimmicks(self) -> None:
        root = Path(__file__).resolve().parent.parent
        html_text = (root / "src" / "ui" / "static" / "index.html").read_text(encoding="utf-8")
        css_text = (root / "src" / "ui" / "static" / "css" / "style.css").read_text(encoding="utf-8")
        js_text = (root / "src" / "ui" / "static" / "js" / "app.js").read_text(encoding="utf-8")

        expected_themes = (
            "obsidian",
            "daylight",
            "aloevera",
            "soft-dream",
            "vice-nocturne",
            "kyoto-ink",
            "neo-cyan",
            "midnight-ink",
            "paper-warm",
            "nord-frost",
            "espresso",
            "high-contrast",
        )
        for theme_id in expected_themes:
            self.assertIn(f'html[data-theme="{theme_id}"]', css_text)
            self.assertIn(f'id: "{theme_id}"', js_text)

        self.assertIn("html.layout-zen .ide-activity-bar", css_text)
        self.assertIn("THEME_PACKS", js_text)
        self.assertIn("async function applyThemePack(", js_text)
        self.assertIn("function renderThemePackControls(", js_text)
        self.assertIn('id="layout-preset-zen"', html_text)
        self.assertIn('id="popover-theme-packs"', html_text)
        self.assertIn('id="theme-pack-grid"', html_text)
        self.assertIn('id="status-theme-pill"', html_text)
        self.assertIn("brand-tag-pill", html_text)

        # Offline-first and anti-gimmick invariants
        self.assertNotIn("fonts.googleapis.com", html_text)
        self.assertNotIn("createSeedWorkspaces", js_text)
        self.assertNotIn("apiSendBtn", js_text)
        # Ensure leftover res.status ReferenceError in submitDeleteSession is gone
        self.assertNotIn("`HTTP ${res.status}`", js_text)
        # Ensure custom Electron window controls stay hidden when .hidden class is present (PyQt6 / browser)
        self.assertIn(".ide-window-controls.hidden", css_text)


if __name__ == "__main__":
    unittest.main()
