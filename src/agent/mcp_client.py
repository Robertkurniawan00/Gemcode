"""
Lightweight Model Context Protocol (MCP) Client (Stdio JSON-RPC 2.0).
Reads `.gemini/mcp_config.json` to spawn external MCP servers (e.g. GitHub, Playwright,
Postgres, Filesystem), discover their tools, sanitize schemas for Gemini Function Calling,
and execute `tools/call` natively inside AgentEngine.
"""

from collections import deque
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional


def _sanitize_gemini_schema(schema: Any) -> Dict[str, Any]:
    """
    Converts arbitrary JSON Schema from an MCP server into a strict subset
    accepted by Gemini API FunctionDeclaration parameters.
    """
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}}

    allowed_types = {"string", "number", "integer", "boolean", "array", "object"}
    # Resolve anyOf / oneOf nullable union schemas by picking the first non-null branch
    for union_key in ("anyOf", "oneOf"):
        branches = schema.get(union_key)
        if isinstance(branches, list) and branches and "type" not in schema:
            non_null = [b for b in branches if isinstance(b, dict) and b.get("type") != "null"]
            chosen = non_null[0] if non_null else (branches[0] if isinstance(branches[0], dict) else {})
            merged = dict(chosen)
            if "description" in schema and "description" not in merged:
                merged["description"] = schema["description"]
            schema = merged
            break

    raw_type = schema.get("type", "object")
    if isinstance(raw_type, list):
        raw_type = next((t for t in raw_type if t in allowed_types), "string")
    if raw_type not in allowed_types:
        raw_type = "object"

    out: Dict[str, Any] = {"type": raw_type}
    if "description" in schema and isinstance(schema["description"], str):
        out["description"] = schema["description"][:400]

    if raw_type == "object":
        props = schema.get("properties", {})
        clean_props: Dict[str, Any] = {}
        if isinstance(props, dict):
            for k, v in props.items():
                clean_props[str(k)] = _sanitize_gemini_schema(v)
        out["properties"] = clean_props
        if isinstance(schema.get("required"), list):
            out["required"] = [str(r) for r in schema["required"] if str(r) in clean_props]
    elif raw_type == "array":
        items = schema.get("items")
        out["items"] = _sanitize_gemini_schema(items) if isinstance(items, dict) else {"type": "string"}

    if "enum" in schema and isinstance(schema["enum"], list) and raw_type == "string":
        out["enum"] = [str(x) for x in schema["enum"][:20]]

    return out


class MCPStdioConnection:
    """Manages a single stdio JSON-RPC 2.0 MCP server process."""

    def __init__(self, name: str, command: str, args: List[str], env: Optional[Dict[str, str]] = None, cwd: str = "."):
        self.name = name
        self.command = command
        self.args = args or []
        self.env = env or {}
        self.cwd = cwd
        self.proc: Optional[subprocess.Popen] = None
        self.tools: List[Dict[str, Any]] = []
        self.status: str = "disconnected"
        self.error: Optional[str] = None
        self._req_id = 0
        self._lock = threading.RLock()
        self._pending_lock = threading.Lock()
        self._pending: Dict[int, Dict[str, Any]] = {}
        self._stderr_lines: deque = deque(maxlen=100)
        self._stdout_thread: Optional[threading.Thread] = None
        self._stderr_thread: Optional[threading.Thread] = None

    def _drain_stderr(self, pipe):
        try:
            for line in pipe:
                txt = str(line or "").rstrip()
                if txt:
                    self._stderr_lines.append(txt)
        except Exception:
            pass

    def _dispatch_stdout(self, pipe):
        try:
            for raw_line in pipe:
                line = (raw_line or "").strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                rid = obj.get("id")
                if rid is not None:
                    with self._pending_lock:
                        waiter = self._pending.get(rid)
                    if waiter is not None:
                        waiter["response"] = obj
                        waiter["event"].set()
        except Exception:
            pass
        finally:
            with self._pending_lock:
                for waiter in self._pending.values():
                    if "response" not in waiter and "error" not in waiter:
                        waiter["error"] = "EOF from MCP server"
                    waiter["event"].set()

    def connect(self, timeout_seconds: float = 8.0) -> bool:
        self.close()
        proc_env = os.environ.copy()
        for k, v in self.env.items():
            proc_env[str(k)] = str(v)

        safe_cwd = self.cwd if (self.cwd and os.path.isdir(self.cwd)) else str(Path.home())
        resolved_cmd = shutil.which(self.command) or self.command
        self._stderr_lines.clear()
        with self._pending_lock:
            self._pending.clear()
        try:
            self.proc = subprocess.Popen(
                [resolved_cmd] + self.args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=safe_cwd,
                env=proc_env,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            self._stdout_thread = threading.Thread(target=self._dispatch_stdout, args=(self.proc.stdout,), daemon=True)
            self._stdout_thread.start()
            self._stderr_thread = threading.Thread(target=self._drain_stderr, args=(self.proc.stderr,), daemon=True)
            self._stderr_thread.start()

            init_resp = self._rpc("initialize", {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "gemcode", "version": "2.0.0"},
            }, timeout_seconds=timeout_seconds)

            if "error" in init_resp:
                raise RuntimeError(str(init_resp["error"]))

            self._notify("notifications/initialized", {})
            tools_resp = self._rpc("tools/list", {}, timeout_seconds=timeout_seconds)
            if "error" in tools_resp:
                raise RuntimeError(str(tools_resp["error"]))

            self.tools = tools_resp.get("result", {}).get("tools", [])
            self.status = "connected"
            self.error = None
            return True
        except Exception as ex:
            self.status = "error"
            self.error = str(ex)
            self.tools = []
            self.close(keep_status=True)
            return False

    def _notify(self, method: str, params: Dict[str, Any]):
        with self._lock:
            if not self.proc or not self.proc.stdin:
                return
            msg = json.dumps({"jsonrpc": "2.0", "method": method, "params": params}) + "\n"
            self.proc.stdin.write(msg)
            self.proc.stdin.flush()

    def _rpc(self, method: str, params: Dict[str, Any], timeout_seconds: float = 15.0) -> Dict[str, Any]:
        with self._lock:
            if not self.proc or not self.proc.stdin or not self.proc.stdout:
                raise RuntimeError(f"MCP server '{self.name}' is not running.")
            if self.proc.poll() is not None:
                stderr_out = "\n".join(self._stderr_lines)
                raise RuntimeError(f"MCP server exited ({self.proc.returncode}): {stderr_out[:200]}")

            self._req_id += 1
            rid = self._req_id
            wait_evt = threading.Event()
            waiter: Dict[str, Any] = {"event": wait_evt}
            with self._pending_lock:
                self._pending[rid] = waiter

            payload = json.dumps({
                "jsonrpc": "2.0",
                "id": rid,
                "method": method,
                "params": params,
            }) + "\n"
            self.proc.stdin.write(payload)
            self.proc.stdin.flush()

        try:
            if not wait_evt.wait(timeout=timeout_seconds):
                raise TimeoutError(f"MCP '{method}' timed out after {timeout_seconds}s")
            if "error" in waiter:
                raise RuntimeError(waiter["error"])
            return waiter.get("response", {})
        finally:
            with self._pending_lock:
                self._pending.pop(rid, None)

    def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        try:
            resp = self._rpc("tools/call", {"name": tool_name, "arguments": arguments or {}}, timeout_seconds=30.0)
            if "error" in resp:
                return {"success": False, "error": str(resp["error"])}
            res = resp.get("result", {})
            is_error = bool(res.get("isError", False))
            content_blocks = res.get("content", [])
            texts = []
            for blk in content_blocks:
                if isinstance(blk, dict) and blk.get("type") == "text":
                    texts.append(blk.get("text", ""))
                else:
                    texts.append(json.dumps(blk))
            return {
                "success": not is_error,
                "output": "\n".join(texts).strip(),
            }
        except Exception as ex:
            return {"success": False, "error": f"MCP tool call failed: {str(ex)}"}

    def close(self, keep_status: bool = False):
        with self._lock:
            with self._pending_lock:
                for waiter in self._pending.values():
                    waiter["error"] = "MCP connection closed"
                    waiter["event"].set()
                self._pending.clear()
            if self.proc:
                for pipe in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
                    if pipe:
                        try:
                            pipe.close()
                        except Exception:
                            pass
                try:
                    self.proc.terminate()
                    self.proc.wait(timeout=2)
                except Exception:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
                self.proc = None
            if not keep_status:
                self.status = "disconnected"


class MCPManager:
    """Manages configured MCP servers from `<workspace>/.gemini/mcp_config.json`."""

    def __init__(self, workspace_root: str = "."):
        self.workspace_root = Path(workspace_root).resolve()
        self.connections: Dict[str, MCPStdioConnection] = {}
        self.tool_routing: Dict[str, tuple] = {}  # full_tool_name -> (server_name, raw_tool_name)

    @property
    def config_file(self) -> Path:
        return self.workspace_root / ".gemini" / "mcp_config.json"

    def set_workspace(self, workspace_root: str):
        self.close_all()
        self.workspace_root = Path(workspace_root).resolve()

    def load_config(self) -> Dict[str, Any]:
        if not self.config_file.exists():
            return {"mcpServers": {}}
        try:
            data = json.loads(self.config_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("mcpServers"), dict):
                return data
        except Exception:
            pass
        return {"mcpServers": {}}

    def save_config(self, config_obj: Dict[str, Any]) -> Dict[str, Any]:
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        if "mcpServers" not in config_obj or not isinstance(config_obj["mcpServers"], dict):
            return {"success": False, "error": "Invalid config: missing 'mcpServers' object."}
        self.config_file.write_text(json.dumps(config_obj, indent=2), encoding="utf-8")
        return self.reload_servers()

    def reload_servers(self) -> Dict[str, Any]:
        self.close_all()
        cfg = self.load_config()
        servers = cfg.get("mcpServers", {})
        self.tool_routing = {}

        for name, spec in servers.items():
            if not isinstance(spec, dict):
                continue
            if spec.get("enabled", True) is False:
                continue
            cmd = spec.get("command", "")
            if not cmd:
                continue
            conn = MCPStdioConnection(
                name=name,
                command=cmd,
                args=spec.get("args", []),
                env=spec.get("env", {}),
                cwd=str(self.workspace_root),
            )
            ok = conn.connect()
            self.connections[name] = conn
            if ok:
                for t in conn.tools:
                    raw_t = t.get("name", "tool")
                    safe_srv = re.sub(r"[^a-zA-Z0-9_]", "_", name)
                    safe_t = re.sub(r"[^a-zA-Z0-9_]", "_", raw_t)
                    exposed = f"mcp__{safe_srv}__{safe_t}"
                    if exposed in self.tool_routing:
                        suffix = 2
                        while f"{exposed}_{suffix}" in self.tool_routing:
                            suffix += 1
                        exposed = f"{exposed}_{suffix}"
                    self.tool_routing[exposed] = (name, raw_t)

        return {"success": True, **self.get_status()}

    def get_tool_declarations(self) -> List[Dict[str, Any]]:
        """Returns Gemini-compatible FunctionDeclarations for all connected MCP tools."""
        decls: List[Dict[str, Any]] = []
        for full_name, (srv_name, raw_t) in self.tool_routing.items():
            conn = self.connections.get(srv_name)
            if not conn or conn.status != "connected":
                continue
            tool_meta = next((t for t in conn.tools if t.get("name") == raw_t), None)
            if not tool_meta:
                continue
            decls.append({
                "name": full_name,
                "description": f"[MCP:{srv_name}] {tool_meta.get('description', raw_t)}"[:500],
                "parameters": _sanitize_gemini_schema(tool_meta.get("inputSchema", {})),
            })
        return decls

    def call_tool(self, full_tool_name: str, args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if full_tool_name not in self.tool_routing:
            return None
        srv_name, raw_t = self.tool_routing[full_tool_name]
        conn = self.connections.get(srv_name)
        if not conn or conn.status != "connected":
            return {"success": False, "error": f"MCP server '{srv_name}' is not connected."}
        return conn.call_tool(raw_t, args)

    def get_status(self) -> Dict[str, Any]:
        cfg = self.load_config()
        servers_info = []
        for name, spec in cfg.get("mcpServers", {}).items():
            conn = self.connections.get(name)
            servers_info.append({
                "name": name,
                "command": spec.get("command", ""),
                "args": spec.get("args", []),
                "enabled": spec.get("enabled", True) is not False,
                "status": conn.status if conn else ("disabled" if spec.get("enabled", True) is False else "disconnected"),
                "error": conn.error if conn else None,
                "tools": [t.get("name") for t in conn.tools] if conn else [],
            })
        return {
            "config": cfg,
            "servers": servers_info,
            "total_tools": len(self.tool_routing),
        }

    def close_all(self):
        for conn in self.connections.values():
            conn.close()
        self.connections.clear()
        self.tool_routing.clear()
