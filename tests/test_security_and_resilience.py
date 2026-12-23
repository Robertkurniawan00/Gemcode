import os
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from src.agent.engine import AgentEngine
from src.agent.hooks import HookManager
from src.agent.repair import AutonomousRepairRunner
from src.agent.sessions import get_global_sessions_dir
from src.agent.tools import list_directory, run_command
from src.polyglot.runner import PolyglotRunner
from src.providers.base import BaseLLMProvider
from src.providers.gemini_api import GeminiAPIProvider, check_single_model_quota
from src.server.pty_server import PTYSession


class CrashingProvider(BaseLLMProvider):
    def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None):
        raise RuntimeError("Simulated unexpected provider crash")


class TestSecurityAndResilience(unittest.TestCase):
    def test_gitignore_excludes_settings_and_checkpoints(self):
        gitignore_path = Path(__file__).resolve().parent.parent / ".gitignore"
        content = gitignore_path.read_text(encoding="utf-8")
        lines = [line.strip() for line in content.splitlines()]
        self.assertIn("settings.json", lines)
        self.assertIn(".gemini/checkpoints/", lines)

        example_path = Path(__file__).resolve().parent.parent / "settings.example.json"
        self.assertTrue(example_path.is_file())
        self.assertIn('"gemini_api_key": ""', example_path.read_text(encoding="utf-8"))

    def test_agent_engine_resets_is_running_and_emits_finished_on_exception(self):
        events = []
        engine = AgentEngine(
            provider=CrashingProvider(),
            workspace_root="",
            event_callback=lambda evt: events.append(evt),
        )
        engine._turn_auto_approve_edits = True
        engine._turn_auto_approve_commands = True

        engine.run("trigger crash")

        self.assertFalse(engine.is_running)
        self.assertFalse(engine._turn_auto_approve_edits)
        self.assertFalse(engine._turn_auto_approve_commands)
        self.assertTrue(any(e["type"] == "agent_finished" for e in events))
        err_text = "".join(e["data"]["chunk"] for e in events if e["type"] == "text_chunk")
        self.assertIn("Simulated unexpected provider crash", err_text)

    def test_run_command_handles_empty_workspace_root_without_winerror_267(self):
        res = run_command("echo HELLO_SAFE_CWD", workspace_root="", auto_approve=True)
        self.assertTrue(res["success"], f"Expected success with empty workspace_root, got: {res}")
        self.assertIn("HELLO_SAFE_CWD", res["output"])

    def test_polyglot_runner_handles_empty_workspace_root(self):
        res = PolyglotRunner.execute_code("python", "print('POLYGLOT_SAFE_CWD')", workspace_root="")
        self.assertTrue(res["success"], f"Expected success with empty workspace_root, got: {res}")
        self.assertIn("POLYGLOT_SAFE_CWD", res["output"])

    def test_pty_session_resolves_home_when_workspace_empty(self):
        with patch("winpty.PTY") as mock_pty_cls:
            mock_pty = MagicMock()
            mock_pty_cls.return_value = mock_pty
            sess = PTYSession(workspace_root="")
            self.assertTrue(os.path.isdir(sess.workspace_root))
            self.assertEqual(sess.workspace_root, str(Path.home()))
            mock_pty.spawn.assert_called_once()
            _, kwargs = mock_pty.spawn.call_args
            self.assertEqual(kwargs.get("cwd"), str(Path.home()))

    def test_quota_check_does_not_fake_gemini_4_status(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_resp.text = "limit: 0"
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False

        with patch("src.providers.gemini_api.requests.post", return_value=mock_resp):
            res = check_single_model_quota(
                {"id": "gemini-4-argon", "title": "Gemini 4 Argon", "type": "Flagship Reasoning"},
                "dummy-key",
            )
        self.assertEqual(res["code"], 429)
        self.assertEqual(res["status"], "billing_required")

    def test_provider_fallback_does_not_mutate_model_name_and_closes_resp(self):
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.text = "rate limit"
        resp_429.json.return_value = {"error": {"message": "rate limit"}}

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.iter_lines.return_value = iter([
            'data: {"candidates": [{"content": {"parts": [{"text": "fallback ok"}]}, "finishReason": "STOP"}]}'
        ])

        prov = GeminiAPIProvider(api_key="key1", model_name="gemini-4-carbon")
        with patch("src.providers.gemini_api.requests.post", side_effect=[resp_429, resp_200]):
            res = prov.generate_turn(
                contents=[{"role": "user", "parts": [{"text": "hi"}]}],
                tools=[],
                system_instruction="sys",
            )

        self.assertEqual(res["text"], "fallback ok")
        self.assertEqual(res["model_used"], "gemini-flash-lite-latest")
        self.assertEqual(prov.model_name, "gemini-4-carbon")
        resp_429.close.assert_called_once()
        resp_200.close.assert_called_once()

    def test_list_directory_handles_empty_workspace_cleanly(self):
        res = list_directory(".", workspace_root="")
        self.assertFalse(res["success"])
        self.assertIn("No workspace", res["error"])

        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "hello.py").write_text("x = 1\n", encoding="utf-8")
            abs_res = list_directory(tmpdir, workspace_root="")
            self.assertTrue(abs_res["success"])
            self.assertEqual(abs_res["tree"]["children"][0]["name"], "hello.py")

    def test_global_sessions_dir_rebranded_to_gemcode(self):
        self.assertEqual(get_global_sessions_dir(), Path.home() / ".gemcode" / "sessions")

    def test_hook_manager_windows_safe_quoting_and_env(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            hm = HookManager(workspace_root=tmpdir)
            hm.save_hooks([
                {
                    "id": "h1",
                    "name": "Echo Hook",
                    "event": "on_file_save",
                    "pattern": "*.py",
                    "command": "python -c \"import os; print(os.environ.get('GEMCODE_FILE', ''))\"",
                    "enabled": True,
                }
            ])
            results = hm.trigger_event("on_file_save", file_path="src/app & test.py")
            self.assertEqual(len(results), 1)
            self.assertTrue(results[0]["success"], f"Hook failed: {results[0]}")
            self.assertIn("src/app & test.py", results[0]["output"])

    def test_repair_runner_rejects_empty_workspace(self):
        runner = AutonomousRepairRunner(
            agent=AgentEngine(provider=CrashingProvider(), workspace_root=""),
            workspace_root="",
        )
        res = runner.run_repair_loop()
        self.assertFalse(res["success"])
        self.assertIn("No active workspace", res["error"])

    def test_no_credit_only_models_in_quota_probe_or_ui_dropdowns(self):
        from src.providers.gemini_api import check_all_model_quotas
        paid_or_retired = {
            "gemini-4-argon",
            "gemini-4-carbon",
            "gemini-4-neon",
            "gemini-3.1-pro-preview",
            "gemini-pro-latest",
            "gemini-2.5-pro",
            "gemini-2.5-flash",
        }
        probed_ids = []

        def fake_probe(item, api_key):
            probed_ids.append(item["id"])
            return {"id": item["id"], "status": "online", "code": 200, "latency_ms": 10, "title": item["title"], "type": item["type"], "label": "Online", "details": "ok"}

        with patch("src.providers.gemini_api.check_single_model_quota", side_effect=fake_probe):
            check_all_model_quotas("dummy-key")
        self.assertTrue(len(probed_ids) > 0)
        for mid in probed_ids:
            self.assertNotIn(mid, paid_or_retired)

        html = Path("src/ui/static/index.html").read_text(encoding="utf-8")
        for mid in paid_or_retired:
            self.assertNotIn(f'value="{mid}"', html)

    def test_key_pool_cooldown_and_503_retry_recovery(self):
        prov = GeminiAPIProvider(api_key="keyA, keyB, keyC", model_name="gemini-3.6-flash")
        self.assertEqual(prov.get_current_api_key(), "keyA")
        stats0 = prov.get_key_pool_stats()
        self.assertEqual(stats0["total_keys"], 3)
        self.assertEqual(stats0["healthy_keys"], 3)
        self.assertEqual(stats0["cooldown_keys"], 0)
        self.assertEqual(len(stats0["per_key"]), 3)

        # Rotating with mark_cooldown moves keyA into cooldown and selects healthy keyB
        rotated = prov.rotate_api_key(mark_cooldown=True)
        self.assertEqual(rotated, "keyB")
        self.assertTrue(prov.is_key_in_cooldown("keyA"))
        stats1 = prov.get_key_pool_stats()
        self.assertEqual(stats1["total_keys"], 3)
        self.assertEqual(stats1["healthy_keys"], 2)
        self.assertEqual(stats1["cooldown_keys"], 1)

        # Simulated transient HTTP 503 followed by HTTP 200 recovery on retry
        resp_503 = MagicMock()
        resp_503.status_code = 503
        resp_503.text = "overloaded"
        resp_503.json.return_value = {"error": {"message": "overloaded"}}

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.iter_lines.return_value = iter([
            'data: {"candidates": [{"content": {"parts": [{"text": "recovered 503"}]}, "finishReason": "STOP"}]}'
        ])

        with patch("src.providers.gemini_api.time.sleep", return_value=None), \
             patch("src.providers.gemini_api.requests.post", side_effect=[resp_503, resp_200]):
            out = prov.generate_turn(
                contents=[{"role": "user", "parts": [{"text": "ping"}]}],
                tools=[],
                system_instruction="sys",
            )
        self.assertEqual(out["text"], "recovered 503")
        self.assertEqual(out["model_used"], "gemini-3.6-flash")

    def test_least_loaded_key_scheduling_and_escalating_cooldown(self):
        prov = GeminiAPIProvider(api_key="kAlpha_1234567890, kBeta_1234567890", model_name="gemini-3.6-flash")
        # Acquiring kAlpha increases its in_flight so concurrent request gets kBeta
        k1 = prov.acquire_api_key()
        self.assertEqual(k1, "kAlpha_1234567890")
        k2 = prov.acquire_api_key()
        self.assertEqual(k2, "kBeta_1234567890")
        prov.release_api_key(k1)
        prov.release_api_key(k2)

        # Consecutive 429 cooldowns escalate 30s -> 60s
        prov.mark_key_cooldown(k1)
        rem1 = prov.get_key_pool_stats()["per_key"][0]["cooldown_remaining_s"]
        self.assertGreaterEqual(rem1, 25)
        self.assertLessEqual(rem1, 32)
        prov.mark_key_cooldown(k1)
        rem2 = prov.get_key_pool_stats()["per_key"][0]["cooldown_remaining_s"]
        self.assertGreaterEqual(rem2, 55)
        # Success clears cooldown and resets consecutive 429 escalation
        prov.record_key_success(k1)
        self.assertFalse(prov.is_key_in_cooldown(k1))
        self.assertEqual(prov.get_key_pool_stats()["per_key"][0]["successes"], 1)

    def test_gemini_4_hydrogen_thinking_level_and_retry_after_recovery(self):
        captured = []
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.headers = {"Retry-After": "1"}
        resp_429.text = "rate limit rpm"
        resp_429.json.return_value = {"error": {"message": "rate limit rpm"}}

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.iter_lines.return_value = iter([
            'data: {"candidates": [{"content": {"parts": [{"text": "hydrogen ok"}]}, "finishReason": "STOP"}]}'
        ])

        def fake_post(url, json=None, **kwargs):
            captured.append(json)
            return resp_429 if len(captured) == 1 else resp_200

        prov = GeminiAPIProvider(api_key="single-key", model_name="gemini-4-hydrogen", thinking_budget=0)
        with patch("src.providers.gemini_api.time.sleep", return_value=None) as slp, \
             patch("src.providers.gemini_api.requests.post", side_effect=fake_post):
            out = prov.generate_turn(
                contents=[{"role": "user", "parts": [{"text": "ping"}]}],
                tools=[],
                system_instruction="sys",
            )
        self.assertEqual(out["text"], "hydrogen ok")
        self.assertEqual(out["model_used"], "gemini-4-hydrogen")
        self.assertEqual(captured[0]["generationConfig"]["thinkingConfig"], {"thinkingLevel": "low", "includeThoughts": False})
        slp.assert_called_once_with(1.0)

        html = Path("src/ui/static/index.html").read_text(encoding="utf-8")
        self.assertIn('id="toggle-auto-quota-reload" type="checkbox"', html)
        self.assertNotIn('id="toggle-auto-quota-reload" type="checkbox" checked', html)


if __name__ == "__main__":
    unittest.main()
