"""
Autonomous Test-and-Repair Engine for GemCode.
Runs test suites, captures failure traces, pinpoints root causes, and autonomously
applies surgical code fixes in an iterative self-healing loop until all tests pass.
"""

import importlib.util
import subprocess
from pathlib import Path
from typing import Callable, Dict, Any, Optional

from .engine import AgentEngine


class AutonomousRepairRunner:
    def __init__(
        self,
        agent: AgentEngine,
        workspace_root: str,
        event_callback: Optional[Callable[[Dict[str, Any]], None]] = None
    ):
        self.agent = agent
        self.workspace_root = workspace_root
        self.event_callback = event_callback or (lambda evt: None)
        self.is_running = False
        self._cancel_requested = False

    def detect_default_test_command(self) -> str:
        if not self.workspace_root or not Path(self.workspace_root).is_dir():
            return "python -m unittest discover -v"
        ws = Path(self.workspace_root)
        if (ws / "pytest.ini").exists() or (ws / "tests").exists() or (ws / "pyproject.toml").exists():
            if importlib.util.find_spec("pytest") is not None:
                return "python -m pytest"
            return "python -m unittest discover tests -v"
        if (ws / "package.json").exists():
            return "npm test"
        if (ws / "Cargo.toml").exists():
            return "cargo test"
        if (ws / "go.mod").exists():
            return "go test ./..."
        if any(ws.glob("*.sln")) or any(ws.glob("*.csproj")):
            return "dotnet test"
        if (ws / "pom.xml").exists():
            return "mvn test"
        if (ws / "build.gradle").exists() or (ws / "build.gradle.kts").exists():
            return "gradle test"
        return "python -m unittest discover -v"

    def cancel(self):
        self._cancel_requested = True
        self.agent.stop()

    def run_repair_loop(self, test_command: Optional[str] = None, max_iterations: int = 5) -> Dict[str, Any]:
        if self.is_running:
            return {"success": False, "error": "Repair loop is already in progress"}
        if not self.workspace_root or not Path(self.workspace_root).is_dir():
            return {"success": False, "error": "No active workspace directory is open."}

        cmd = (test_command or "").strip()
        if not cmd or cmd == "auto":
            cmd = self.detect_default_test_command()

        self.is_running = True
        self._cancel_requested = False

        self.event_callback({
            "type": "repair_start",
            "data": {
                "command": cmd,
                "max_iterations": max_iterations,
                "message": f"Starting Autonomous Test & Repair loop for '{cmd}' (Max {max_iterations} iterations)"
            }
        })

        try:
            prev_error_sig: Optional[str] = None
            repeated_error_count = 0
            for iteration in range(1, max_iterations + 1):
                if self._cancel_requested:
                    self.event_callback({
                        "type": "repair_complete",
                        "data": {
                            "success": False,
                            "iteration": iteration,
                            "message": "Autonomous repair loop cancelled by user."
                        }
                    })
                    return {"success": False, "cancelled": True}

                # 1. Execute the test command
                self.event_callback({
                    "type": "repair_step",
                    "data": {
                        "iteration": iteration,
                        "max_iterations": max_iterations,
                        "stage": "running_test",
                        "command": cmd,
                        "message": f"[Iteration {iteration}/{max_iterations}] Running test command: {cmd}"
                    }
                })

                try:
                    res = subprocess.run(
                        cmd,
                        shell=True,
                        cwd=self.workspace_root,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=90
                    )
                    output_log = (res.stdout or "") + ("\n" + res.stderr if res.stderr else "")
                    exit_code = res.returncode
                except subprocess.TimeoutExpired as tex:
                    partial_out = (tex.stdout or "") + "\n" + (tex.stderr or "")
                    output_log = f"[Command timed out after 90s]\n{partial_out}".strip()
                    exit_code = -1

                # 2. Check if tests passed (guard against empty 0-test false pass in unittest/pytest)
                zero_tests_ran = (
                    "Ran 0 tests" in output_log
                    or "collected 0 items" in output_log
                )
                if exit_code == 0 and zero_tests_ran and not (test_command and test_command.strip()):
                    self.event_callback({
                        "type": "repair_complete",
                        "data": {
                            "success": False,
                            "iteration": iteration,
                            "command": cmd,
                            "output": output_log[-2000:],
                            "message": f"No runnable tests were discovered by '{cmd}'. Specify an explicit test command.",
                        }
                    })
                    return {"success": False, "error": "No tests discovered", "command": cmd, "output": output_log}

                if exit_code == 0:
                    self.event_callback({
                        "type": "repair_complete",
                        "data": {
                            "success": True,
                            "iteration": iteration,
                            "command": cmd,
                            "output": output_log[-2000:],
                            "message": f"✅ All tests passed cleanly on attempt {iteration}/{max_iterations}!"
                        }
                    })
                    return {
                        "success": True,
                        "iteration": iteration,
                        "command": cmd,
                        "output": output_log
                    }

                # Detect identical back-to-back failures so credit isn't burned on stuck repair loops
                err_sig = (output_log[-1000:].strip(), exit_code)
                if prev_error_sig == err_sig:
                    repeated_error_count += 1
                else:
                    prev_error_sig = err_sig
                    repeated_error_count = 1
                if repeated_error_count >= 3:
                    self.event_callback({
                        "type": "repair_complete",
                        "data": {
                            "success": False,
                            "iteration": iteration,
                            "command": cmd,
                            "output": output_log[-2000:],
                            "message": f"Autonomous repair halted after {repeated_error_count} identical consecutive failures.",
                        }
                    })
                    return {"success": False, "error": "Repeated identical failure", "command": cmd, "output": output_log}

                # 3. Tests failed -> Analyze and formulate surgical fix
                self.event_callback({
                    "type": "repair_step",
                    "data": {
                        "iteration": iteration,
                        "max_iterations": max_iterations,
                        "stage": "fixing",
                        "command": cmd,
                        "error_snippet": output_log[-1200:],
                        "message": f"[Iteration {iteration}/{max_iterations}] Tests failed (exit code {exit_code}). Formulating fix with Gemini..."
                    }
                })

                # Prompt Gemini agent with specific surgical instruction
                fix_prompt = (
                    f"AUTONOMOUS TEST-AND-REPAIR MODE (Attempt {iteration}/{max_iterations})\n"
                    f"Test Command: `{cmd}`\n"
                    f"Exit Code: {exit_code}\n\n"
                    f"FAILURE TRACEBACK / TEST OUTPUT:\n"
                    f"```\n{output_log[-3500:]}\n```\n\n"
                    f"INSTRUCTIONS:\n"
                    f"1. Analyze the exact traceback/failure above.\n"
                    f"2. Use `read_file` to inspect the failing file and relevant test code.\n"
                    f"3. Use `edit_file` to fix the bug so the test passes. Do not break unrelated code.\n"
                    f"4. State concisely what was wrong and how you resolved it."
                )

                # Temporarily enable auto-approve edits & commands so repair loop doesn't deadlock awaiting prompt
                orig_auto_edits = self.agent.auto_approve_edits
                orig_auto_cmds = self.agent.auto_approve_commands
                orig_policy = getattr(self.agent, "execution_policy", "default")
                self.agent.auto_approve_edits = True
                self.agent.auto_approve_commands = True
                if orig_policy == "request-review":
                    self.agent.execution_policy = "auto"
                try:
                    self.agent.run(fix_prompt)
                finally:
                    self.agent.auto_approve_edits = orig_auto_edits
                    self.agent.auto_approve_commands = orig_auto_cmds
                    self.agent.execution_policy = orig_policy

            # Reached max iterations without passing
            self.event_callback({
                "type": "repair_complete",
                "data": {
                    "success": False,
                    "iteration": max_iterations,
                    "command": cmd,
                    "message": f"⚠️ Autonomous repair reached max iterations ({max_iterations}) without all tests passing. Please inspect terminal output."
                }
            })
            return {"success": False, "iteration": max_iterations, "command": cmd}

        except Exception as e:
            self.event_callback({
                "type": "repair_complete",
                "data": {
                    "success": False,
                    "error": str(e),
                    "message": f"Error in autonomous repair loop: {e}"
                }
            })
            return {"success": False, "error": str(e)}
        finally:
            self.is_running = False
