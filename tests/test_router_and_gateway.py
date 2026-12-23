import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import config as config_mod
from src.agent.engine import AgentEngine
from src.providers.base import BaseLLMProvider
from src.providers.openai_compat import OpenAICompatProvider, ProviderHTTPError
from src.providers.router import SmartRouterProvider
from src.providers.rtk import apply_rtk_to_contents, compress_tool_output
from src.server.app import GemCodeServer, create_handler_class


class TestNineRouterAndMatteUI(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.cfg_file = self.tmp_path / "settings.json"
        self.cfg_file.write_text(
            json.dumps({
                "provider": "router",
                "model": "combo/smart-3tier",
                "gemini_api_key": "",
                "workspace_dir": "",
                "restore_last_workspace": False,
                "rtk_enabled": True,
                "rtk_max_tool_chars": 2000,
                "matte_accent": "sage",
            }),
            encoding="utf-8",
        )
        self.patcher = patch.object(config_mod, "CONFIG_FILE", self.cfg_file)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.tmp_dir.cleanup()

    def test_rtk_compresses_noisy_tool_output_and_contents(self):
        noisy = "\x1b[32mDownloading package\x1b[0m\n" * 40 + ("diff --git a/x.py b/x.py\nindex 111..222 100644\n+ok\n")
        compressed, stats = compress_tool_output(noisy, tool_name="run_command", max_chars=900, min_compress_chars=200)
        self.assertGreater(stats["chars_saved"], 0)
        self.assertGreater(stats["tokens_saved"], 0)
        self.assertNotIn("\x1b[32m", compressed)

        contents = [{
            "role": "user",
            "parts": [{"functionResponse": {"name": "git_diff", "response": {"output": noisy * 2}}}],
        }]
        comp_contents, cstats = apply_rtk_to_contents(contents, max_chars=900)
        self.assertEqual(cstats["items_compressed"], 1)
        self.assertLess(
            len(comp_contents[0]["parts"][0]["functionResponse"]["response"]["output"]),
            len(noisy * 2),
        )

    def test_smart_router_tier_fallback_cooldown_and_round_robin(self):
        router = SmartRouterProvider(app_config=config_mod.load_config())
        router.upsert_connection({
            "id": "tier1_openai",
            "name": "Tier 1 OpenAI",
            "preset": "openai",
            "tier": 1,
            "priority": 10,
            "api_key": "sk-test-t1",
            "models": ["gpt-4o-mini"],
            "enabled": True,
        })
        router.upsert_connection({
            "id": "tier2_deepseek",
            "name": "Tier 2 DeepSeek",
            "preset": "deepseek",
            "tier": 2,
            "priority": 20,
            "api_key": "sk-test-t2",
            "models": ["deepseek-chat"],
            "enabled": True,
        })
        router.upsert_combo({
            "id": "combo/test-stack",
            "name": "Test Stack",
            "strategy": "fallback",
            "targets": ["tier1_openai/gpt-4o-mini", "tier2_deepseek/deepseek-chat"],
        })

        def fake_build(conn, model_id):
            cid = conn["id"]
            prov = OpenAICompatProvider(api_key=conn.get("api_key", ""), base_url=conn.get("base_url", ""), model_name=model_id)

            def fake_turn(**kwargs):
                if cid == "tier1_openai":
                    raise ProviderHTTPError(429, "Rate limit reached", retry_after=15.0)
                return {
                    "text": "Recovered from tier2!",
                    "thought": "",
                    "tool_calls": [],
                    "model_used": model_id,
                    "usage": {"prompt_tokens": 120, "output_tokens": 30, "total_tokens": 150},
                }

            prov.generate_turn = fake_turn
            return prov

        with patch.object(router, "_build_adapter", side_effect=fake_build):
            res = router.generate_turn(
                contents=[{"role": "user", "parts": [{"text": "hello"}]}],
                tools=[],
                system_instruction="sys",
                model_override="combo/test-stack",
                emit_failover_notes=False,
            )

        self.assertFalse(res.get("error"))
        self.assertEqual(res["text"], "Recovered from tier2!")
        self.assertEqual(res["route_meta"]["connection_id"], "tier2_deepseek")
        self.assertEqual(res["route_meta"]["hops"], 2)
        self.assertTrue(router._is_in_cooldown("tier1_openai"))
        self.assertTrue(router.reset_connection_cooldown("tier1_openai"))
        self.assertFalse(router._is_in_cooldown("tier1_openai"))

        # Round-robin strategy rotates starting hop
        router.upsert_combo({
            "id": "combo/rr-test",
            "name": "RR Test",
            "strategy": "round-robin",
            "targets": ["tier1_openai/gpt-4o-mini", "tier2_deepseek/deepseek-chat"],
        })
        t_first, _ = router.resolve_targets("combo/rr-test")
        t_second, _ = router.resolve_targets("combo/rr-test")
        self.assertEqual(t_first[0]["connection_id"], "tier1_openai")
        self.assertEqual(t_second[0]["connection_id"], "tier2_deepseek")

    def test_server_router_endpoints_gateway_auth_and_matte_settings(self):
        server = GemCodeServer(host="127.0.0.1", port=0, workspace_override=None)
        handler_cls = create_handler_class(server)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        base_url = f"http://127.0.0.1:{httpd.server_address[1]}"
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            st = requests.get(f"{base_url}/api/state", timeout=5).json()
            self.assertEqual(st["provider"], "router")
            self.assertIn("router_summary", st)
            self.assertEqual(st["config"]["matte_accent"], "sage")

            rstate = requests.get(f"{base_url}/api/router/state", timeout=5).json()
            self.assertTrue(rstate["success"])
            self.assertTrue(any(c["id"] == "combo/smart-3tier" for c in rstate["combos"]))

            # Upsert connection & combo via REST
            conn_res = requests.post(
                f"{base_url}/api/router/connections",
                json={"id": "custom_ds", "preset": "deepseek", "api_key": "sk-ds-1234567890", "tier": 2},
                timeout=5,
            ).json()
            self.assertTrue(conn_res["success"])
            self.assertEqual(conn_res["connection"]["id"], "custom_ds")

            # Gateway Models exposes combos and custom connections
            v1_models = requests.get(f"{base_url}/v1/models", timeout=5).json()
            v1_ids = [m["id"] for m in v1_models["data"]]
            self.assertIn("combo/smart-3tier", v1_ids)
            self.assertIn("custom_ds/deepseek-chat", v1_ids)

            # Gateway Key Enforcement
            key_res = requests.post(f"{base_url}/api/router/keys", json={"label": "Cursor IDE"}, timeout=5).json()
            token = key_res["key"]["token"]
            self.assertTrue(token.startswith("sk-9r-"))
            requests.post(f"{base_url}/api/router/settings", json={"require_gateway_key": True}, timeout=5)

            unauth = requests.get(f"{base_url}/v1/models", timeout=5)
            self.assertEqual(unauth.status_code, 401)
            auth_ok = requests.get(f"{base_url}/v1/models", headers={"Authorization": f"Bearer {token}"}, timeout=5)
            self.assertEqual(auth_ok.status_code, 200)

            # Matte accent setting validation
            s_res = requests.post(
                f"{base_url}/api/settings",
                json={"settings": {"matte_accent": "terracotta", "rtk_enabled": False}},
                timeout=5,
            ).json()
            self.assertEqual(s_res["config"]["matte_accent"], "terracotta")
            self.assertFalse(s_res["config"]["rtk_enabled"])
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_matte_ui_and_9router_assets_present(self):
        html = Path("src/ui/static/index.html").read_text(encoding="utf-8")
        css = Path("src/ui/static/css/style.css").read_text(encoding="utf-8")
        js = Path("src/ui/static/js/app.js").read_text(encoding="utf-8")
        gitignore = Path(".gitignore").read_text(encoding="utf-8").splitlines()

        self.assertIn("router_config.json", [l.strip() for l in gitignore])
        self.assertIn("router_usage.jsonl", [l.strip() for l in gitignore])
        self.assertIn('id="modal-9router"', html)
        self.assertIn('id="act-btn-router"', html)
        self.assertIn('id="btn-header-9router"', html)
        self.assertIn('id="btn-router-fetch-models"', html)
        self.assertIn('id="seg-matte-accent"', html)
        self.assertIn('data-matte-accent="sage"', css)
        self.assertIn("--bg-primary: #13151a;", css)
        self.assertIn("studio-matte", js)
        self.assertIn("initNineRouterModal", js)

    def test_dpapi_secret_protection_at_rest_and_reload(self):
        router = SmartRouterProvider(app_config=config_mod.load_config())
        router.upsert_connection({
            "id": "dpapi_ds",
            "preset": "deepseek",
            "api_key": "sk-secret-plain-998877",
        })
        key_entry = router.create_gateway_key("TestDPAPI")
        raw_disk = router.config_path.read_text(encoding="utf-8")
        self.assertNotIn("sk-secret-plain-998877", raw_disk)
        self.assertNotIn(key_entry["token"], raw_disk)
        if sys.platform == "win32":
            self.assertIn("dpapi:v1:", raw_disk)

        reloaded = SmartRouterProvider(app_config=config_mod.load_config())
        ok, lbl = reloaded.validate_gateway_key(f"Bearer {key_entry['token']}")
        self.assertTrue(ok)
        self.assertEqual(lbl, "TestDPAPI")
        conn = reloaded._get_connection("dpapi_ds")
        self.assertEqual(conn["api_key"], "sk-secret-plain-998877")

    def test_direct_provider_rtk_and_gateway_streaming_reasoning_and_fetch_models(self):
        class StubDirectProvider(BaseLLMProvider):
            model_name = "stub-direct"

            def __init__(self):
                self.seen_contents = []

            def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None, **kwargs):
                self.seen_contents.append(contents)
                if on_thought_chunk:
                    on_thought_chunk("step thought ")
                if on_text_chunk:
                    on_text_chunk("final answer")
                return {
                    "text": "final answer",
                    "thought": "step thought ",
                    "tool_calls": [],
                    "model_used": "stub-direct",
                    "usage": {"prompt_tokens": 10, "output_tokens": 42, "total_tokens": 52},
                }

        events = []
        stub = StubDirectProvider()
        engine = AgentEngine(provider=stub, workspace_root="", event_callback=lambda e: events.append(e))
        engine.rtk_enabled = True
        engine.rtk_max_tool_chars = 900
        big_tool = "\x1b[33mDownloading item\x1b[0m\n" * 60 + "done"
        engine.memory.add_user_message("check logs")
        engine.memory.add_model_message(text="", tool_calls=[{"id": "t1", "name": "run_command", "args": {}}])
        engine.memory.add_tool_response("run_command", {"output": big_tool}, call_id="t1")
        engine.run("summarize")

        self.assertTrue(any(e.get("type") == "route_meta" and e["data"]["rtk"]["tokens_saved"] > 0 for e in events))
        sent_out = stub.seen_contents[0][-2]["parts"][0]["functionResponse"]["response"]["output"]["output"]
        self.assertLess(len(sent_out), len(big_tool))

        server = GemCodeServer(host="127.0.0.1", port=0, workspace_override=None)
        server.provider = stub
        handler_cls = create_handler_class(server)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        base_url = f"http://127.0.0.1:{httpd.server_address[1]}"
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            # Fetch models fallback returns preset models cleanly when offline/no key
            fm = requests.post(
                f"{base_url}/api/router/connections/models",
                json={"preset": "deepseek", "base_url": ""},
                timeout=5,
            ).json()
            self.assertIn("models", fm)

            # Streaming /v1/chat/completions forwards reasoning_content
            oai_stream = requests.post(
                f"{base_url}/v1/chat/completions",
                json={"model": "stub-direct", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
                timeout=5,
            ).text
            self.assertIn('"reasoning_content": "step thought "', oai_stream)
            self.assertIn('"content": "final answer"', oai_stream)

            # Streaming /v1/messages uses real output_tokens (42) in message_delta
            anth_stream = requests.post(
                f"{base_url}/v1/messages",
                json={"model": "stub-direct", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
                timeout=5,
            ).text
            self.assertIn('"output_tokens": 42', anth_stream)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_credit_saver_prompt_pruning_cache_and_extractive_compaction(self):
        ws = self.tmp_path / "ws_saver"
        ws.mkdir(parents=True, exist_ok=True)
        (ws / ".gemini").mkdir(parents=True, exist_ok=True)
        (ws / ".gemini" / "rules.md").write_text("Keep functions pure.", encoding="utf-8")
        sample = ws / "app.py"
        sample.write_text("def hello():\n    return 'world'\n" * 30, encoding="utf-8")

        class MultiStepStub(BaseLLMProvider):
            model_name = "stub-saver"

            def __init__(self):
                self.step = 0
                self.seen_thinking_overrides = []

            def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None, **kwargs):
                self.step += 1
                self.seen_thinking_overrides.append(kwargs.get("thinking_budget_override"))
                if self.step == 1:
                    return {
                        "text": "",
                        "thought": "",
                        "tool_calls": [{"id": "c1", "name": "read_file", "args": {"path": "app.py"}}],
                        "model_used": "stub-saver",
                    }
                if self.step == 2:
                    # Re-read the exact same file in the same turn -> should hit in-turn read cache!
                    return {
                        "text": "",
                        "thought": "",
                        "tool_calls": [{"id": "c2", "name": "read_file", "args": {"path": "app.py"}}],
                        "model_used": "stub-saver",
                    }
                return {
                    "text": "Completed.",
                    "thought": "",
                    "tool_calls": [],
                    "model_used": "stub-saver",
                }

        stub = MultiStepStub()
        engine = AgentEngine(provider=stub, workspace_root=str(ws))

        # Balanced/Ultra compact system prompt must be substantially smaller than Off while keeping rules.md
        engine.credit_saver_mode = "off"
        full_sys = engine.get_effective_system_instruction()
        engine.credit_saver_mode = "ultra"
        ultra_sys = engine.get_effective_system_instruction()
        self.assertLess(len(ultra_sys), len(full_sys) * 0.65)
        self.assertIn("Keep functions pure.", ultra_sys)

        events = []
        engine.event_callback = lambda e: events.append(e)
        engine.run("inspect app.py")

        self.assertGreaterEqual(engine.credit_saver_totals["cache_hits"], 1)
        self.assertGreater(engine.credit_saver_totals["tokens_saved"], 0)
        # In ultra mode on step >= 2, adaptive thinking override is 0
        self.assertEqual(stub.seen_thinking_overrides[0], None)
        self.assertEqual(stub.seen_thinking_overrides[1], 0)
        # Stored memory must NOT retain raw_content bloat
        mem_dump = json.dumps(engine.memory.messages)
        self.assertNotIn("raw_content", mem_dump)

        # Historical pruning & zero-cost extractive compaction
        for i in range(6):
            engine.memory.add_user_message(f"task {i}")
            engine.memory.add_model_message(text="", tool_calls=[{"id": f"x{i}", "name": "run_command", "args": {"command": "echo hi"}}])
            engine.memory.add_tool_response("run_command", {"output": "verbose line\n" * 80}, call_id=f"x{i}")

        pruned, pstats = engine.memory.get_pruned_gemini_contents(keep_recent_msgs=4)
        self.assertGreater(pstats["evicted_outputs"], 0)
        self.assertGreater(pstats["tokens_saved"], 0)

        comp_res = engine.memory.auto_compact_extractive(keep_recent_msgs=4)
        self.assertTrue(comp_res["compacted"])
        self.assertGreater(comp_res["tokens_saved"], 0)

    def test_router_free_only_daily_budget_guard_and_smart_downgrade(self):
        router = SmartRouterProvider(app_config=config_mod.load_config())
        router.upsert_connection({
            "id": "paid_t1",
            "name": "Paid Tier 1",
            "preset": "openai",
            "tier": 1,
            "priority": 5,
            "api_key": "sk-paid-test",
            "models": ["gpt-4o"],
            "enabled": True,
        })
        router.upsert_connection({
            "id": "free_t3",
            "name": "Free Tier 3",
            "preset": "groq",
            "tier": 3,
            "priority": 10,
            "api_key": "gsk-free-test",
            "models": ["llama-3.3-70b-versatile"],
            "enabled": True,
        })
        router.upsert_combo({
            "id": "combo/smart-3tier",
            "name": "Smart 3-Tier",
            "strategy": "fallback",
            "auto_include_tiers": False,
            "targets": ["paid_t1/gpt-4o", "free_t3/llama-3.3-70b-versatile"],
        })

        # Normal fallback puts Tier 1 first
        t_normal, _ = router.resolve_targets("combo/smart-3tier", prefer_free_first=False)
        self.assertEqual(t_normal[0]["connection_id"], "paid_t1")

        # Smart downgrade puts Tier 3 free first
        t_downgrade, _ = router.resolve_targets("combo/smart-3tier", prefer_free_first=True)
        self.assertEqual(t_downgrade[0]["connection_id"], "free_t3")

        # Free-only mode removes Tier 1 paid completely
        router.update_settings({"free_only_mode": True})
        t_free, _ = router.resolve_targets("combo/smart-3tier", prefer_free_first=False)
        self.assertEqual([t["connection_id"] for t in t_free], ["free_t3"])

        # Daily budget guard triggers once today's spend >= cap
        router.update_settings({"free_only_mode": False, "daily_budget_usd": 0.50})
        import time as _time
        router._record_usage({"ts": _time.time(), "estimated_cost_usd": 0.65, "status": "ok"})
        self.assertTrue(router.is_budget_exceeded())
        t_budget, _ = router.resolve_targets("combo/smart-3tier", prefer_free_first=False)
        self.assertEqual([t["connection_id"] for t in t_budget], ["free_t3"])

        # Verify UI elements for Credit Saver exist
        html = Path("src/ui/static/index.html").read_text(encoding="utf-8")
        self.assertIn('id="setting-credit-saver-mode"', html)
        self.assertIn('id="router-credit-saver-mode"', html)
        self.assertIn('id="router-free-only-mode"', html)
        self.assertIn('id="router-daily-budget"', html)
        self.assertIn('id="router-smart-downgrade"', html)

    def test_read_file_auto_cap_circuit_breaker_ultra_tool_filter_and_cached_cost(self):
        from src.providers.router import estimate_cost_usd

        # 1. Cached token cost discount (75% discount on cached input tokens)
        full_cost = estimate_cost_usd("gpt-4o", prompt_tokens=1_000_000, output_tokens=0, tier=1, cached_tokens=0)
        cached_cost = estimate_cost_usd("gpt-4o", prompt_tokens=1_000_000, output_tokens=0, tier=1, cached_tokens=800_000)
        self.assertEqual(full_cost, 2.5)
        self.assertLess(cached_cost, full_cost)
        self.assertAlmostEqual(cached_cost, 1.0, places=5)

        # 2. Unbounded read_file auto-cap & Ultra tool schema filtering
        ws = self.tmp_path / "ws_adv"
        ws.mkdir(parents=True, exist_ok=True)
        big_file = ws / "big.py"
        big_file.write_text("\n".join(f"line_{i} = {i}" for i in range(1, 501)), encoding="utf-8")

        class LoopStub(BaseLLMProvider):
            model_name = "stub-loop"

            def __init__(self):
                self.calls = 0

            def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None, **kwargs):
                self.calls += 1
                return {
                    "text": "",
                    "thought": "",
                    "tool_calls": [{"id": f"r{self.calls}", "name": "search_code", "args": {"query": "missing_symbol_xyz"}}],
                    "model_used": "stub-loop",
                }

        stub = LoopStub()
        events = []
        engine = AgentEngine(provider=stub, workspace_root=str(ws), event_callback=lambda e: events.append(e))

        engine.credit_saver_mode = "balanced"
        capped = engine._dispatch_tool("read_file", {"path": "big.py"})
        self.assertTrue(capped["success"])
        self.assertTrue(capped.get("truncated"))
        self.assertEqual(capped["end_line"], 350)
        self.assertEqual(capped["total_lines"], 500)

        engine.credit_saver_mode = "ultra"
        capped_ultra = engine._dispatch_tool("read_file", {"path": "big.py"})
        self.assertEqual(capped_ultra["end_line"], 250)

        # Ultra tool filtering omits generate_image/search_web on plain coding prompt, includes when asked
        plain_tools = [t["name"] for t in engine._select_tools_for_turn("fix bug in big.py", "ultra")]
        self.assertIn("read_file", plain_tools)
        self.assertNotIn("generate_image", plain_tools)
        self.assertNotIn("search_web", plain_tools)
        img_tools = [t["name"] for t in engine._select_tools_for_turn("buatkan gambar logo app", "ultra")]
        self.assertIn("generate_image", img_tools)

        # 3. Circuit breaker stops identical repeated tool calls at 3x instead of max_steps=10
        engine.run("find missing symbol", max_steps=10)
        self.assertEqual(stub.calls, 3)
        self.assertTrue(any(
            e.get("type") == "tool_result" and e["data"].get("result", {}).get("circuit_breaker")
            for e in events
        ))

    def test_search_code_skips_minified_truncates_long_lines_and_syncs_assets(self):
        from src.agent.tools import search_code

        ws = self.tmp_path / "ws_search"
        ws.mkdir(parents=True, exist_ok=True)
        (ws / "bundle.min.js").write_text("var target_token = 1;" + ("x" * 600), encoding="utf-8")
        (ws / "vendor").mkdir(exist_ok=True)
        (ws / "vendor" / "lib.js").write_text("var target_token = 2;", encoding="utf-8")
        (ws / "main.py").write_text("target_token = '" + ("a" * 500) + "'\n", encoding="utf-8")

        res = search_code("target_token", path=".", file_pattern="*", workspace_root=str(ws))
        self.assertTrue(res["success"])
        files_hit = [m["file"] for m in res["matches"]]
        self.assertEqual(files_hit, ["main.py"])
        self.assertLessEqual(len(res["matches"][0]["match"]), 220)
        self.assertTrue(res["matches"][0]["match"].endswith("... [truncated]"))

        electron_src = Path("src_ts/electron/main.ts").read_text(encoding="utf-8")
        self.assertIn("backgroundColor:", electron_src)
        self.assertIn('"#13151a"', electron_src)
        self.assertIn('"#ece9e1"', electron_src)

        example_cfg = json.loads(Path("settings.example.json").read_text(encoding="utf-8"))
        for k in ("matte_accent", "credit_saver_mode", "rtk_enabled", "free_only_mode", "daily_budget_usd", "smart_tier_downgrade"):
            self.assertIn(k, example_cfg)


if __name__ == "__main__":
    unittest.main()
