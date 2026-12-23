import json
import subprocess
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
from src.agent.checkpoints import CheckpointManager
from src.agent.engine import AgentEngine
from src.agent.memory import ConversationMemory, append_project_memory, load_project_memory
from src.agent.prompts import filter_scoped_rules
from src.agent.repomap import generate_repo_map
from src.agent.skills import SkillManager
from src.agent.specs import SpecManager
from src.agent.tools import edit_file, search_code
from src.providers.base import BaseLLMProvider, extract_think_blocks, split_api_keys
from src.providers.router import SmartRouterProvider, estimate_cost_usd
from src.providers.rtk import apply_rtk_to_contents, compress_tool_output
from src.server.app import GemCodeServer, create_handler_class


class _StubProvider(BaseLLMProvider):
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def generate_turn(self, contents, tools, system_instruction, on_text_chunk=None, on_thought_chunk=None):
        idx = min(self.calls, len(self.responses) - 1)
        self.calls += 1
        return self.responses[idx]


class TestTenPointImprovements(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.cfg_file = self.root / "settings.json"
        self.cfg_file.write_text(
            json.dumps({"provider": "gemini_api", "gemini_api_key": "", "workspace_dir": "", "restore_last_workspace": False}),
            encoding="utf-8",
        )
        self.patcher = patch.object(config_mod, "CONFIG_FILE", self.cfg_file)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.tmp.cleanup()

    def test_edit_file_rejects_empty_target_and_search_code_relative_regex(self):
        ws = self.root / "ws_tools"
        ws.mkdir()
        f = ws / "sample.py"
        f.write_text("alpha = 1\nbeta = 2\n", encoding="utf-8")

        bad = edit_file("sample.py", "", "X", workspace_root=str(ws), auto_approve=True)
        self.assertFalse(bad["success"])
        self.assertIn("empty", bad["error"].lower())

        # Relative workspace path + regex alternation must use Python regex fallback cleanly
        import os
        old_cwd = os.getcwd()
        try:
            os.chdir(str(ws))
            res = search_code(r"alpha|beta", ".", "*", workspace_root=".")
        finally:
            os.chdir(old_cwd)
        self.assertTrue(res["success"])
        self.assertEqual(res["engine"], "python")
        self.assertEqual(res["count"], 2)

    def test_checkpoint_empty_ws_isolation_and_windows_abs_path(self):
        cm_empty = CheckpointManager("")
        self.assertFalse(cm_empty._has_workspace)
        res_empty = cm_empty.create_checkpoint(prompt="hi", files_snapshot={"a.py": "1"})
        self.assertTrue(res_empty["success"])

        ws = self.root / "ws_ckpt"
        ws.mkdir()
        abs_f = ws / "mod.py"
        abs_f.write_text("before = True\n", encoding="utf-8")
        cm = CheckpointManager(str(ws))
        created = cm.create_checkpoint(prompt="abs edit", files_snapshot={str(abs_f): "before = True\n"})
        self.assertTrue(created["success"])
        abs_f.write_text("after = True\n", encoding="utf-8")
        rb = cm.rollback_checkpoint(created["checkpoint"]["id"])
        self.assertTrue(rb["success"])
        self.assertEqual(abs_f.read_text(encoding="utf-8"), "before = True\n")

    def test_router_pricing_prefix_order_key_preserve_and_gateway_auth(self):
        # gpt-4o-mini must use mini pricing ($0.15/$0.60), not gpt-4o ($2.50/$10.00)
        mini_cost = estimate_cost_usd("openai/gpt-4o-mini", 1_000_000, 0, tier=2)
        full_cost = estimate_cost_usd("openai/gpt-4o", 1_000_000, 0, tier=1)
        self.assertAlmostEqual(mini_cost, 0.15, places=4)
        self.assertAlmostEqual(full_cost, 2.50, places=4)

        grok_mini = estimate_cost_usd("grok-3-mini", 1_000_000, 0, tier=2)
        self.assertAlmostEqual(grok_mini, 0.30, places=4)

        self.assertEqual(split_api_keys("k1, k2\nk3;k4"), ["k1", "k2", "k3", "k4"])
        cleaned, thought = extract_think_blocks("<think>step 1</think>\nFinal answer")
        self.assertEqual(thought, "step 1")
        self.assertEqual(cleaned, "Final answer")

        router = SmartRouterProvider(app_config=config_mod.load_config())
        router.upsert_connection({
            "id": "custom_k",
            "name": "Custom",
            "preset": "openai",
            "api_key": "sk-contains***literal-1234",
            "models": ["gpt-4o-mini"],
        })
        saved = router._get_connection("custom_k")
        self.assertEqual(saved["api_key"], "sk-contains***literal-1234")

    def test_rtk_test_html_compression_and_stable_prefix_pruning(self):
        test_log = "\n".join(f"test_fn_{i} (tests.Suite) ... ok" for i in range(20)) + "\nFAIL: test_real\nAssertionError: x\n"
        comp_log, st = compress_tool_output(test_log, tool_name="run_command", max_chars=2000, min_compress_chars=150)
        self.assertGreater(st["chars_saved"], 0)
        self.assertIn("compacted", comp_log)
        self.assertIn("AssertionError", comp_log)

        html_blob = "<html><nav>Menu " * 25 + "</nav><script>var a=1;</script><main>Important error stack</main></html>"
        comp_html, _ = compress_tool_output(html_blob, tool_name="fetch_url", max_chars=800, min_compress_chars=150)
        self.assertNotIn("<script>", comp_html)
        self.assertIn("Important error stack", comp_html)

        comp_empty, _ = apply_rtk_to_contents([{"role": "user", "parts": [{"text": "hello"}]}])
        self.assertEqual(comp_empty[0]["parts"][0]["text"], "hello")

        mem = ConversationMemory()
        for i in range(8):
            mem.add_user_message(f"u{i}")
            mem.add_model_message(text="", tool_calls=[{"id": f"c{i}", "name": "read_file", "args": {"path": "x.py"}}])
            mem.add_tool_response("read_file", {"output": "x" * 600}, call_id=f"c{i}")
        # Block alignment keeps cutoff aligned on multiples of 4 -> 24 messages - 4 recent = 20
        pruned, pstats = mem.get_pruned_gemini_contents(keep_recent_msgs=5, block_align=4)
        self.assertGreater(pstats["evicted_outputs"], 0)
        self.assertEqual(len(pruned), 24)

    def test_repomap_relevance_scoped_rules_project_memory_and_closed_loop_diagnostics(self):
        ws = self.root / "ws_ai"
        ws.mkdir()
        (ws / "alpha.py").write_text("def unrelated(): pass\n", encoding="utf-8")
        (ws / "zeta_auth.py").write_text("def verify_jwt_token(): pass\n", encoding="utf-8")
        rm = generate_repo_map(str(ws), max_files=1, focus_terms=["verify_jwt_token", "auth"])
        self.assertTrue(rm["success"])
        self.assertIn("zeta_auth.py", rm["map"])

        rules = "Global Rule 1\n<!-- scope: *.py -->\nPython Rule\n<!-- scope: *.ts -->\nTS Rule Only\n"
        py_only = filter_scoped_rules(rules, ["src/app.py"])
        self.assertIn("Global Rule 1", py_only)
        self.assertIn("Python Rule", py_only)
        self.assertNotIn("TS Rule Only", py_only)

        append_project_memory(str(ws), "Run tests with unittest discover")
        mem_txt = load_project_memory(str(ws))
        self.assertIn("Run tests with unittest discover", mem_txt)

        # Closed-loop diagnostics attaches syntax error on broken Python write_file
        tool_responses = []
        stub = _StubProvider([
            {
                "text": "",
                "thought": "",
                "tool_calls": [{"id": "w1", "name": "write_file", "args": {"path": "bad.py", "content": "def broken(:\n"}}],
            },
            {
                "text": "Fixed.",
                "thought": "",
                "tool_calls": [],
            },
        ])
        eng = AgentEngine(provider=stub, workspace_root=str(ws), auto_approve_edits=True)
        (ws / ".gemini").mkdir(exist_ok=True)
        (ws / ".gemini" / "rules.md").write_text(rules, encoding="utf-8")
        eng.event_callback = lambda evt: tool_responses.append(evt) if evt.get("type") == "tool_result" else None
        eng.run("write bad.py")
        self.assertEqual(len(tool_responses), 1)
        tr = tool_responses[0]["data"]["result"]
        self.assertIn("diagnostics_errors", tr)
        self.assertTrue(len(tr["diagnostics_errors"]) >= 1)

    def test_unified_skills_search_spec_autopilot_and_node_diagnostics(self):
        ws = self.root / "ws_specs"
        ws.mkdir()
        sm = SkillManager(str(ws))
        sm.create_custom_skill("my-custom-rule", "My Custom Skill", "Handles custom checks", "Do X cleanly")
        found = sm.search_skills("my-custom-rule")
        self.assertTrue(any(s["id"] == "my-custom-rule" for s in found))

        spm = SpecManager(str(ws))
        spm.save_spec_file("demo", "requirements", "Req 1")
        spm.save_spec_file("demo", "tasks", "- [x] Done step\n- [ ] Pending step A\n- [ ] Pending step B\n")
        pending = spm.get_pending_tasks("demo")
        self.assertEqual(len(pending), 2)
        prompt = spm.build_task_prompt("demo", pending[0]["text"])
        self.assertIn("Pending step A", prompt)

        node_helper = Path(__file__).resolve().parent.parent / "src" / "polyglot" / "node_helper.js"
        ts_sample = ws / "sample.ts"
        ts_sample.write_text("const x: number = 42;\n", encoding="utf-8")
        proc = subprocess.run(["node", str(node_helper), "diagnostics", str(ts_sample)], capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 0)
        parsed = json.loads(proc.stdout)
        self.assertIsInstance(parsed, list)

    def test_server_contracts_rules_git_diff_memory_cors_and_ipv6_host(self):
        ws = self.root / "ws_srv"
        ws.mkdir()
        (ws / ".gemini").mkdir()
        (ws / ".gemini" / "rules.md").write_text("Always verify tests.", encoding="utf-8")
        subprocess.run(["git", "init"], cwd=ws, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(["git", "config", "user.email", "dev@example.com"], cwd=ws, check=True)
        subprocess.run(["git", "config", "user.name", "Dev"], cwd=ws, check=True)
        (ws / "a.txt").write_text("v1\n", encoding="utf-8")
        subprocess.run(["git", "add", "a.txt"], cwd=ws, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=ws, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        (ws / "a.txt").write_text("v2\n", encoding="utf-8")

        srv = GemCodeServer(host="127.0.0.1", port=0, workspace_override=str(ws))
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), create_handler_class(srv))
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{port}"
        try:
            # 1. /api/rules returns both 'rules' and 'content', and POST accepts 'content' or 'rules'
            gr = requests.get(f"{base}/api/rules", timeout=5).json()
            self.assertEqual(gr["rules"], "Always verify tests.")
            self.assertEqual(gr["content"], "Always verify tests.")
            pr = requests.post(f"{base}/api/rules", json={"content": "Updated rule"}, timeout=5).json()
            self.assertTrue(pr["success"])
            self.assertEqual((ws / ".gemini" / "rules.md").read_text(encoding="utf-8"), "Updated rule")

            # 2. /api/git/diff returns original, modified, and diff
            gd = requests.post(f"{base}/api/git/diff", json={"file": "a.txt"}, timeout=5).json()
            self.assertTrue(gd["success"])
            self.assertEqual(gd["original"].strip(), "v1")
            self.assertEqual(gd["modified"].strip(), "v2")

            # 3. /api/memory GET & POST
            pm = requests.post(f"{base}/api/memory", json={"note": "Use unittest"}, timeout=5).json()
            self.assertTrue(pm["success"])
            gm = requests.get(f"{base}/api/memory", timeout=5).json()
            self.assertIn("Use unittest", gm["memory"])

            # 4. IPv6 [::1] Host header & CORS preflight headers
            opt = requests.options(f"{base}/v1/chat/completions", headers={"Host": "[::1]:8765"}, timeout=5)
            self.assertEqual(opt.status_code, 200)
            allow_hdrs = opt.headers.get("Access-Control-Allow-Headers", "")
            self.assertIn("Authorization", allow_hdrs)
            self.assertIn("x-api-key", allow_hdrs)
        finally:
            httpd.shutdown()
            httpd.server_close()
            if srv.pty_server:
                srv.pty_server.stop()


if __name__ == "__main__":
    unittest.main()
