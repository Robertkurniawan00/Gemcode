"""
Terminal-First Agent CLI Mode (Interactive REPL).
Run via: `python main.py --cli`
"""

import threading
from pathlib import Path
from typing import Dict, Any

from .config import load_config
from .providers.gemini_api import GeminiAPIProvider
from .providers.ollama_provider import OllamaProvider
from .providers.router import SmartRouterProvider
from .agent.engine import AgentEngine
from .agent.repomap import generate_repo_map
from .agent.specs import SpecManager
from .agent.hooks import HookManager
from .agent.mcp_client import MCPManager


ANSI_RESET = "\033[0m"
ANSI_BOLD = "\033[1m"
ANSI_DIM = "\033[2m"
ANSI_CYAN = "\033[36m"
ANSI_GREEN = "\033[32m"
ANSI_YELLOW = "\033[33m"
ANSI_RED = "\033[31m"
ANSI_MAGENTA = "\033[35m"


def _build_provider(cfg: Dict[str, Any], workspace_root: str):
    ptype = cfg.get("provider", "gemini_api")
    if ptype == "router":
        return SmartRouterProvider(app_config=cfg, workspace_root=workspace_root)
    if ptype == "ollama":
        return OllamaProvider(
            endpoint=cfg.get("ollama_endpoint", "http://127.0.0.1:11434"),
            model_name=cfg.get("ollama_model", "qwen2.5-coder:7b"),
            temperature=cfg.get("temperature", 0.2),
            workspace_root=workspace_root,
        )
    return GeminiAPIProvider(
        api_key=cfg.get("gemini_api_key", ""),
        model_name=cfg.get("model", "gemini-flash-lite-latest"),
        temperature=cfg.get("temperature", 0.2),
        thinking_budget=cfg.get("thinking_budget", 0),
        max_output_tokens=cfg.get("max_output_tokens", 0),
        request_timeout=cfg.get("api_timeout_seconds", 90),
        fallback_models=cfg.get("fallback_models", ""),
        base_url=cfg.get("gemini_base_url", GeminiAPIProvider.DEFAULT_BASE_URL),
    )


def run_cli_repl(workspace_override: str = None):
    cfg = load_config()
    raw_ws = workspace_override if workspace_override is not None else cfg.get("workspace_dir", "")
    workspace_root = str(Path(raw_ws).resolve()) if str(raw_ws or "").strip() else ""
    provider = _build_provider(cfg, workspace_root)
    hooks = HookManager(workspace_root=workspace_root or ".")
    mcp = MCPManager(workspace_root=workspace_root or ".")
    if workspace_root and mcp.config_file.exists():
        mcp.reload_servers()
    specs = SpecManager(workspace_root=workspace_root or ".")
    from .agent.skills import SkillManager
    from .agent.sessions import SessionManager
    skills = SkillManager(workspace_root=workspace_root or str(Path.home() / ".gemcode"))
    session_mgr = SessionManager(workspace_root)
    active_session = session_mgr.create_session("CLI Session")
    stream_state = {"in_thought": False, "in_text": False}
    approval_gate = threading.Lock()

    def _persist_cli_session():
        try:
            active_session["messages"] = engine.memory.export_history()
            session_mgr.save_session(active_session)
        except Exception:
            pass

    def on_event(evt: Dict[str, Any]):
        etype = evt.get("type")
        data = evt.get("data", {})
        if etype == "thought_chunk":
            if not stream_state["in_thought"]:
                print(f"\n{ANSI_DIM}{ANSI_MAGENTA}[Thinking] ", end="", flush=True)
                stream_state["in_thought"] = True
                stream_state["in_text"] = False
            print(data.get("chunk", ""), end="", flush=True)
        elif etype == "text_chunk":
            if not stream_state["in_text"]:
                if stream_state["in_thought"]:
                    print(ANSI_RESET)
                print(f"\n{ANSI_CYAN}Gemini>{ANSI_RESET} ", end="", flush=True)
                stream_state["in_text"] = True
                stream_state["in_thought"] = False
            print(data.get("chunk", ""), end="", flush=True)
        elif etype == "corp_role_update":
            print(f"{ANSI_DIM}  [{data.get('department', 'Corp')}] {data.get('role_hint', 'agent')} (step {data.get('step', 1)}){ANSI_RESET}")
        elif etype == "status":
            msg = data.get("message") or ""
            if msg:
                print(f"\n{ANSI_DIM}[Status] {msg}{ANSI_RESET}")
        elif etype == "hook_executed":
            ok = data.get("success", True)
            print(f"\n{ANSI_GREEN if ok else ANSI_RED}[Hook] {data.get('name', 'hook')} -> rc={data.get('returncode')}{ANSI_RESET}")
        elif etype == "steering_applied":
            print(f"\n{ANSI_CYAN}[Steering] Applied update at step {data.get('step')}{ANSI_RESET}")
        elif etype == "checkpoint_rolled_back":
            print(f"\n{ANSI_YELLOW}[Rollback] Restored checkpoint {data.get('checkpoint_id', '')}{ANSI_RESET}")
        elif etype == "tool_start":
            if stream_state["in_thought"] or stream_state["in_text"]:
                print(ANSI_RESET)
                stream_state["in_thought"] = False
                stream_state["in_text"] = False
            print(f"{ANSI_YELLOW}  [TOOL] {data.get('tool')}{ANSI_RESET} {ANSI_DIM}{str(data.get('args', {}))[:120]}{ANSI_RESET}")
        elif etype == "tool_result":
            ok = data.get("result", {}).get("success", True)
            icon = f"{ANSI_GREEN}[OK]{ANSI_RESET}" if ok else f"{ANSI_RED}[ERR]{ANSI_RESET}"
            print(f"  {icon} {ANSI_DIM}done{ANSI_RESET}")
        elif etype == "approval_required":
            req_id = data.get("request_id")
            tool = data.get("tool")
            args = data.get("args", {})
            print(f"\n{ANSI_YELLOW}[!] Permission needed for {tool}: {str(args)[:180]}{ANSI_RESET}")

            def _ask():
                with approval_gate:
                    if req_id not in engine.pending_approvals:
                        return
                    try:
                        ans = input(f"{ANSI_BOLD}  Allow? [y]es / [n]o / [a]lways (this turn): {ANSI_RESET}").strip().lower()
                    except (EOFError, KeyboardInterrupt):
                        engine.resolve_approval(req_id, False)
                        return
                    if ans in {"a", "always"}:
                        engine.resolve_approval(req_id, True, allow_all_turn=True)
                    elif ans in {"y", "yes"}:
                        engine.resolve_approval(req_id, True)
                    else:
                        engine.resolve_approval(req_id, False)

            t_ask = threading.Thread(target=_ask, daemon=True)
            t_ask.start()
            t_ask.join()
        elif etype == "agent_finished":
            if stream_state["in_thought"] or stream_state["in_text"]:
                print(ANSI_RESET)
            stream_state["in_thought"] = False
            stream_state["in_text"] = False
            _persist_cli_session()
            print()

    engine = AgentEngine(
        provider=provider,
        workspace_root=workspace_root,
        auto_approve_commands=cfg.get("auto_approve_commands", False),
        auto_approve_edits=cfg.get("auto_approve_file_edits", False),
        event_callback=on_event,
        mcp_manager=mcp,
        hook_manager=hooks,
        skill_manager=skills,
    )
    engine.language = cfg.get("language", "id")
    engine.default_max_steps = max(5, min(50, int(cfg.get("max_steps", 25) or 25)))
    engine.command_timeout_seconds = max(10, min(300, int(cfg.get("command_timeout_seconds", 60) or 60)))
    engine.custom_system_prompt = str(cfg.get("custom_system_prompt", "") or "")
    engine.strict_grounding = bool(cfg.get("strict_grounding", True))
    engine.execution_policy = AgentEngine._normalize_execution_policy(cfg.get("execution_policy", "default"))
    engine.rtk_enabled = bool(cfg.get("rtk_enabled", True))
    engine.rtk_max_tool_chars = max(800, min(32000, int(cfg.get("rtk_max_tool_chars", 6000) or 6000)))
    engine.credit_saver_mode = AgentEngine._normalize_credit_saver_mode(cfg.get("credit_saver_mode", "balanced"))

    print(f"{ANSI_BOLD}{ANSI_CYAN}=== GemCode CLI (Autonomous AI Engine) ==={ANSI_RESET}")
    print(f"Workspace: {workspace_root or '(None)'}")
    print(f"Provider : {cfg.get('provider', 'gemini_api')} ({getattr(provider, 'model_name', 'model')})")
    print(f"MCP Tools: {len(mcp.tool_routing)} | Commands: /map, /spec <title>, /undo, /skills [q], /remember <note>, /compact, /clear, /exit\n")

    try:
        while True:
            try:
                user_in = input(f"{ANSI_GREEN}You>{ANSI_RESET} ").strip()
            except EOFError:
                break
            if not user_in:
                continue
            if user_in in {"/exit", "/quit", "exit", "quit"}:
                break
            if user_in == "/clear":
                engine.memory.clear()
                print(f"{ANSI_DIM}[Session cleared]{ANSI_RESET}")
                continue
            if user_in == "/remember" or user_in.startswith("/remember "):
                note = user_in[9:].strip()
                if not note:
                    print(f"{ANSI_YELLOW}Usage: /remember <note>{ANSI_RESET}\n")
                    continue
                from .agent.memory import append_project_memory
                r_res = append_project_memory(workspace_root or ".", note)
                print(f"{ANSI_GREEN if r_res.get('success') else ANSI_RED}[Memory]{ANSI_RESET} {r_res.get('path') or r_res.get('error')}\n")
                continue
            if user_in == "/undo":
                ures = engine.undo_turn()
                if ures.get("success"):
                    summary = ures.get("message") or f"Reverted checkpoint {ures.get('checkpoint_id', '')} ({len(ures.get('restored_files', []))} restored, {len(ures.get('deleted_files', []))} deleted)"
                    print(f"{ANSI_GREEN}[Undo]{ANSI_RESET} {summary}\n")
                else:
                    print(f"{ANSI_RED}[Undo]{ANSI_RESET} {ures.get('error', 'Nothing to undo')}\n")
                continue
            if user_in.startswith("/skills"):
                q = user_in[7:].strip()
                found = skills.search_skills(q, limit=12)
                for s in found:
                    print(f"  {s.get('command', '')} - {s.get('name', '')}")
                print()
                continue
            if user_in == "/map":
                rm = generate_repo_map(workspace_root or ".")
                print(f"\n{ANSI_CYAN}--- AST Repo Map ({rm.get('files_indexed', 0)} files) ---{ANSI_RESET}")
                print(rm.get("map", "(empty)") + "\n")
                continue
            if user_in == "/spec" or user_in.startswith("/spec "):
                title = user_in[5:].strip()
                if not title:
                    print(f"{ANSI_YELLOW}Usage: /spec <title>{ANSI_RESET}\n")
                    continue
                res = specs.generate_spec_with_provider(title=title, description=title, provider=provider, repo_map=generate_repo_map(workspace_root or ".").get("map", ""))
                print(f"{ANSI_GREEN}Spec created under .specs/{res.get('slug')}/{ANSI_RESET}\n")
                continue
            if user_in == "/compact":
                if len(engine.memory.messages) < 2:
                    print(f"{ANSI_DIM}[Context already minimal]{ANSI_RESET}")
                    continue
                contents = engine.memory.get_gemini_contents() + [{"role": "user", "parts": [{"text": "Summarize this session into a concise milestone briefing."}]}]
                res = provider.generate_turn(contents=contents, tools=[], system_instruction="Summarize session.")
                if res.get("error") or not (res.get("text") or "").strip():
                    print(f"{ANSI_RED}[Compact failed: {res.get('text') or 'empty response'}]{ANSI_RESET}\n")
                    continue
                engine.memory.compact(res.get("text", "Compacted."))
                print(f"{ANSI_GREEN}[Context compacted]{ANSI_RESET}\n")
                continue

            engine.run(user_in)
    except KeyboardInterrupt:
        print("\nExiting CLI.")
    finally:
        mcp.close_all()
