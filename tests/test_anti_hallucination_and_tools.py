import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from src.agent.engine import AgentEngine
from src.agent.tools import make_directory, resolve_path, write_file
from src.providers.base import BaseLLMProvider
from src.providers.gemini_api import GeminiAPIProvider


class ScriptedProvider(BaseLLMProvider):
    def __init__(self, turns):
        self.turns = list(turns)
        self.calls = 0

    def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None):
        idx = min(self.calls, len(self.turns) - 1)
        self.calls += 1
        res = self.turns[idx]
        if res.get("text") and on_text_chunk:
            on_text_chunk(res["text"])
        return res


class TestAntiHallucinationAndTools(unittest.TestCase):
    def test_resolve_path_blocks_relative_when_no_workspace_open(self):
        with self.assertRaises(PermissionError):
            resolve_path("tester", "", allow_absolute=False)

        with tempfile.TemporaryDirectory() as tmpdir:
            abs_target = Path(tmpdir) / "tester"
            res = make_directory(str(abs_target), workspace_root="", auto_approve=True)
            self.assertTrue(res["success"])
            self.assertTrue(abs_target.is_dir())

            file_target = abs_target / "app.py"
            fres = write_file(str(file_target), "print('ok')\n", workspace_root="", auto_approve=True)
            self.assertTrue(fres["success"])
            self.assertTrue(file_target.is_file())

    def test_engine_nudges_and_recovers_from_unexecuted_chain_of_thought(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target_dir = str(Path(tmpdir) / "tester_project")
            provider = ScriptedProvider([
                {
                    "text": "Proses penalaran internal (Chain-of-Thought):\n1. Analisis permintaan membuat folder.",
                    "thought": "",
                    "tool_calls": [],
                    "finish_reason": "STOP",
                },
                {
                    "text": "",
                    "thought": "",
                    "tool_calls": [
                        {"name": "make_directory", "args": {"path": target_dir}, "id": "tc_1"}
                    ],
                    "finish_reason": "STOP",
                },
                {
                    "text": "Folder berhasil dibuat.",
                    "thought": "",
                    "tool_calls": [],
                    "finish_reason": "STOP",
                },
            ])
            events = []
            engine = AgentEngine(
                provider=provider,
                workspace_root="",
                auto_approve_commands=True,
                auto_approve_edits=True,
                event_callback=lambda evt: events.append(evt),
            )
            engine.run(f"buatkan saya folder {target_dir}")

            self.assertTrue(Path(target_dir).is_dir())
            self.assertEqual(provider.calls, 3)
            tool_results = [e for e in events if e["type"] == "tool_result"]
            self.assertEqual(len(tool_results), 1)
            self.assertTrue(tool_results[0]["data"]["result"]["success"])

    def test_engine_emits_warning_if_model_refuses_all_tools(self):
        provider = ScriptedProvider([
            {
                "text": "Folder telah dibuat secara otomatis.",
                "thought": "",
                "tool_calls": [],
                "finish_reason": "STOP",
            },
            {
                "text": "Sudah saya buatkan foldernya.",
                "thought": "",
                "tool_calls": [],
                "finish_reason": "STOP",
            },
            {
                "text": "Selesai dibuat.",
                "thought": "",
                "tool_calls": [],
                "finish_reason": "STOP",
            },
        ])
        events = []
        engine = AgentEngine(
            provider=provider,
            workspace_root="",
            auto_approve_commands=True,
            auto_approve_edits=True,
            event_callback=lambda evt: events.append(evt),
        )
        engine.run("buatkan saya folder D:\\tidak_ada")

        chunks = "".join(e["data"]["chunk"] for e in events if e["type"] == "text_chunk")
        self.assertIn("Verifikasi Sistem", chunks)
        self.assertEqual(provider.calls, 3)

    def test_engine_xml_tool_call_fallback(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target_dir = Path(tmpdir) / "xml_dir"
            provider = ScriptedProvider([
                {
                    "text": f'<tool_call name="make_directory">{{"path": "{target_dir.as_posix()}"}}</tool_call>',
                    "thought": "",
                    "tool_calls": [],
                    "finish_reason": "STOP",
                },
                {
                    "text": "Direktori dibuat via XML fallback.",
                    "thought": "",
                    "tool_calls": [],
                    "finish_reason": "STOP",
                },
            ])
            engine = AgentEngine(
                provider=provider,
                workspace_root=tmpdir,
                auto_approve_commands=True,
                auto_approve_edits=True,
            )
            engine.run("buat folder xml_dir")
            self.assertTrue(target_dir.is_dir())

    def test_gemini_provider_handles_boolean_thought_and_finish_reason(self):
        sse_lines = [
            'data: {"candidates": [{"content": {"parts": [{"thought": true, "text": "Merencanakan..."}]}}]}',
            'data: {"candidates": [{"content": {"parts": [{"text": "Membuat folder."}]}}]}',
            'data: {"candidates": [{"content": {"parts": []}, "finishReason": "MALFORMED_FUNCTION_CALL"}]}',
        ]
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.iter_lines.return_value = iter(sse_lines)
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False

        prov = GeminiAPIProvider(api_key="test-key", model_name="gemini-3.5-flash")
        thoughts = []
        texts = []
        with patch("src.providers.gemini_api.requests.post", return_value=mock_resp):
            res = prov.generate_turn(
                contents=[{"role": "user", "parts": [{"text": "hi"}]}],
                tools=[],
                system_instruction="sys",
                on_text_chunk=texts.append,
                on_thought_chunk=thoughts.append,
            )

        self.assertEqual(res["thought"], "Merencanakan...")
        self.assertEqual(res["text"], "Membuat folder.")
        self.assertEqual(res["finish_reason"], "MALFORMED_FUNCTION_CALL")
        self.assertEqual(thoughts, ["Merencanakan..."])
        self.assertEqual(texts, ["Membuat folder."])

    def test_gemini_provider_extracts_real_usage_and_advanced_transport_options(self):
        sse_lines = [
            'data: {"candidates": [{"content": {"parts": [{"text": "OK"}]}}], "usageMetadata": {"promptTokenCount": 42, "candidatesTokenCount": 10, "thoughtsTokenCount": 5, "totalTokenCount": 57}}',
        ]
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.iter_lines.return_value = iter(sse_lines)
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.__exit__.return_value = False

        prov = GeminiAPIProvider(
            api_key="test-key",
            model_name="gemini-2.5-flash",
            max_output_tokens=2048,
            request_timeout=45,
            base_url="https://proxy.example.com/",
            fallback_models=["gemini-3.5-flash-lite"],
        )
        with patch("src.providers.gemini_api.requests.post", return_value=mock_resp) as post_mock:
            res = prov.generate_turn(
                contents=[{"role": "user", "parts": [{"text": "ping"}]}],
                tools=[],
                system_instruction="sys",
            )

        called_url = post_mock.call_args[0][0]
        called_payload = post_mock.call_args[1]["json"]
        self.assertTrue(called_url.startswith("https://proxy.example.com/v1beta/models/gemini-2.5-flash:"))
        self.assertEqual(called_payload["generationConfig"]["maxOutputTokens"], 2048)
        self.assertEqual(post_mock.call_args[1]["timeout"], (15, 45))
        self.assertEqual(res["usage"]["total_tokens"], 57)
        self.assertEqual(res["usage"]["output_tokens"], 15)
        self.assertTrue(res["usage"]["exact"])

    def test_engine_honest_milestones_no_fake_completion_and_marks_failures(self):
        events = []
        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. Pure Q&A turn -> zero fake milestone checklist emitted
            qa_provider = ScriptedProvider([
                {"text": "Ini penjelasan konsepnya.", "thought": "", "tool_calls": [], "finish_reason": "STOP"}
            ])
            qa_engine = AgentEngine(provider=qa_provider, workspace_root=tmpdir, event_callback=events.append)
            qa_engine.run("apa itu Python?")
            self.assertEqual(qa_engine.current_milestones, [])
            self.assertFalse(any(e["type"] == "milestone_update" for e in events))

            # 2. Failed tool call -> milestone stays "failed", never marked "completed"
            events.clear()
            fail_provider = ScriptedProvider([
                {
                    "text": "",
                    "thought": "",
                    "tool_calls": [{"name": "read_file", "args": {"path": "does_not_exist.py"}, "id": "c1"}],
                    "finish_reason": "STOP",
                    "usage": {"prompt_tokens": 10, "output_tokens": 5, "thoughts_tokens": 0, "total_tokens": 15, "exact": True},
                },
                {"text": "File tidak ditemukan.", "thought": "", "tool_calls": [], "finish_reason": "STOP"},
            ])
            engine = AgentEngine(provider=fail_provider, workspace_root=tmpdir, event_callback=events.append)
            engine.run("baca does_not_exist.py")
            self.assertEqual(len(engine.current_milestones), 1)
            self.assertEqual(engine.current_milestones[0]["status"], "failed")
            self.assertTrue(any(e["type"] == "usage" and e["data"]["total_tokens"] == 15 for e in events))


if __name__ == "__main__":
    unittest.main()
