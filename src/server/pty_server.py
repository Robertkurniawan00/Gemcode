"""
Interactive WebSocket PTY (Pseudo-Terminal) Server.
Powers real-time interactive terminal sessions with full ANSI color, curses,
REPL, and resize support using pywinpty on Windows and xterm.js in the frontend.
"""

import asyncio
import contextlib
import json
import os
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse, parse_qs

from websockets.asyncio.server import serve


def _clamp_term_dim(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        num = int(val)
    except (TypeError, ValueError):
        num = default
    return max(lo, min(hi, num))


class PTYSession:
    def __init__(self, workspace_root: str, cols: int = 80, rows: int = 24):
        self.workspace_root = (
            workspace_root if (workspace_root and os.path.isdir(workspace_root)) else str(Path.home())
        )
        self.cols = _clamp_term_dim(cols, 80, 10, 500)
        self.rows = _clamp_term_dim(rows, 24, 4, 200)
        self.pty = None
        self._posix_proc = None
        self._posix_master_fd: Optional[int] = None
        self.alive = False
        self._spawn()

    def _spawn(self):
        safe_cwd = self.workspace_root if (self.workspace_root and os.path.isdir(self.workspace_root)) else str(Path.home())
        if os.name == "nt":
            try:
                import winpty
                shell_path = shutil.which("powershell.exe") or os.environ.get("COMSPEC", "C:\\Windows\\System32\\cmd.exe")
                self.pty = winpty.PTY(self.cols, self.rows)
                self.pty.spawn(shell_path, cwd=safe_cwd)
                self.alive = True
            except Exception as e:
                print(f"[PTY Server] Failed to spawn Windows PTY: {e}")
                self.pty = None
                self.alive = False
            return

        # POSIX fallback via standard library pty + subprocess
        try:
            import fcntl
            import pty
            import struct
            import subprocess
            import termios

            shell_path = os.environ.get("SHELL") or shutil.which("bash") or shutil.which("sh") or "/bin/sh"
            master_fd, slave_fd = pty.openpty()
            try:
                winsize = struct.pack("HHHH", self.rows, self.cols, 0, 0)
                fcntl.ioctl(slave_fd, termios.TIOCSWINSZ, winsize)
            except Exception:
                pass
            proc = subprocess.Popen(
                [shell_path],
                stdin=slave_fd,
                stdout=slave_fd,
                stderr=slave_fd,
                cwd=safe_cwd,
                start_new_session=True,
                close_fds=True,
            )
            os.close(slave_fd)
            os.set_blocking(master_fd, False)
            self._posix_master_fd = master_fd
            self._posix_proc = proc
            self.alive = True
        except Exception as e:
            print(f"[PTY Server] Failed to spawn POSIX PTY: {e}")
            self._posix_proc = None
            self._posix_master_fd = None
            self.alive = False

    def is_process_alive(self) -> bool:
        if not self.alive:
            return False
        if self.pty and hasattr(self.pty, "isalive"):
            try:
                return bool(self.pty.isalive())
            except Exception:
                return self.alive
        if self._posix_proc is not None:
            return self._posix_proc.poll() is None
        return self.alive

    def read_nonblocking(self) -> str:
        if not self.alive and self._posix_master_fd is None and not self.pty:
            return ""
        if self.pty is not None:
            try:
                return self.pty.read(blocking=False) or ""
            except Exception:
                self.alive = False
                return ""
        if self._posix_master_fd is not None:
            try:
                data = os.read(self._posix_master_fd, 8192)
                if not data:
                    self.alive = False
                    return ""
                return data.decode("utf-8", errors="replace")
            except BlockingIOError:
                return ""
            except OSError:
                self.alive = False
                return ""
        return ""

    def write(self, data: str):
        if not self.alive:
            return
        if self.pty is not None:
            try:
                self.pty.write(data)
            except Exception:
                self.alive = False
        elif self._posix_master_fd is not None:
            try:
                os.write(self._posix_master_fd, data.encode("utf-8", errors="replace"))
            except Exception:
                self.alive = False

    def resize(self, cols: int, rows: int):
        if not self.alive:
            return
        self.cols = _clamp_term_dim(cols, self.cols or 80, 10, 500)
        self.rows = _clamp_term_dim(rows, self.rows or 24, 4, 200)
        if self.pty is not None:
            try:
                self.pty.set_size(self.cols, self.rows)
            except Exception as e:
                print(f"[PTY Server] Resize error: {e}")
        elif self._posix_master_fd is not None:
            try:
                import fcntl
                import struct
                import termios
                winsize = struct.pack("HHHH", self.rows, self.cols, 0, 0)
                fcntl.ioctl(self._posix_master_fd, termios.TIOCSWINSZ, winsize)
            except Exception as e:
                print(f"[PTY Server] POSIX resize error: {e}")

    def close(self):
        self.alive = False
        if self.pty:
            try:
                self.pty.close()
            except Exception:
                pass
            self.pty = None
        if self._posix_master_fd is not None:
            with contextlib.suppress(OSError):
                os.close(self._posix_master_fd)
            self._posix_master_fd = None
        if self._posix_proc is not None:
            with contextlib.suppress(Exception):
                if self._posix_proc.poll() is None:
                    self._posix_proc.terminate()
            self._posix_proc = None


class PTYWebSocketServer:
    MAX_CONCURRENT_SESSIONS = 16

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8766,
        workspace_root: Optional[str] = None,
        expected_token: str = "",
    ):
        self.host = host
        self.port = port
        self.expected_token = str(expected_token or "")
        self.workspace_root = (
            workspace_root if (workspace_root and os.path.isdir(workspace_root)) else str(Path.home())
        )
        self._stop_event: Optional[asyncio.Event] = None
        self._stop_requested = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._server = None
        self._thread = None
        self._active_sessions: int = 0
        self._bound_event = threading.Event()
        self._start_error: Optional[BaseException] = None

    async def _handle_client(self, websocket):
        # Security: Prevent cross-origin WebSocket Hijacking / DNS Rebinding
        origin = None
        if hasattr(websocket, "request") and websocket.request:
            origin = websocket.request.headers.get("Origin", "")
        elif hasattr(websocket, "origin"):
            origin = websocket.origin or ""

        if origin:
            parsed_origin = urlparse(origin)
            if (parsed_origin.hostname or "").lower() not in ["127.0.0.1", "localhost", "::1"]:
                print(f"[PTY Server] Blocked unauthorized cross-origin connection from {origin}")
                await websocket.close(1008, "Cross-origin connection forbidden")
                return

        if self.expected_token:
            req_path = ""
            if hasattr(websocket, "request") and websocket.request:
                req_path = getattr(websocket.request, "path", "") or ""
            elif hasattr(websocket, "path"):
                req_path = getattr(websocket, "path", "") or ""
            qs = parse_qs(urlparse(req_path).query)
            supplied = (qs.get("token", [""])[0] or "").strip()
            if not supplied or not secrets.compare_digest(supplied, self.expected_token):
                await websocket.close(1008, "Unauthorized terminal token")
                return

        if self._active_sessions >= self.MAX_CONCURRENT_SESSIONS:
            await websocket.close(1013, "Maximum concurrent terminal sessions reached")
            return

        self._active_sessions += 1
        session = PTYSession(workspace_root=self.workspace_root, cols=80, rows=24)
        if not session.alive:
            with contextlib.suppress(Exception):
                await websocket.send("\r\n[PTY Server] Failed to start interactive shell.\r\n")
                await websocket.close(1011, "PTY spawn failed")
            session.close()
            self._active_sessions = max(0, self._active_sessions - 1)
            return

        # Background task to stream PTY output to the WebSocket
        async def output_pump():
            while session.alive:
                still_alive = session.is_process_alive()
                for _ in range(8):
                    chunk = session.read_nonblocking()
                    if not chunk:
                        break
                    try:
                        await websocket.send(chunk)
                    except Exception:
                        still_alive = False
                        session.alive = False
                        break
                if not still_alive:
                    session.alive = False
                    # Final drain so trailing prompt/error output isn't dropped
                    tail = session.read_nonblocking()
                    if tail:
                        with contextlib.suppress(Exception):
                            await websocket.send(tail)
                    break
                await asyncio.sleep(0.015)  # ~60 fps terminal polling
            if not session.alive:
                with contextlib.suppress(Exception):
                    await websocket.close(1000, "Shell process exited")

        pump_task = asyncio.create_task(output_pump())

        try:
            async for raw_frame in websocket:
                if isinstance(raw_frame, (bytes, bytearray)):
                    raw_msg = bytes(raw_frame).decode("utf-8", errors="replace")
                elif isinstance(raw_frame, str):
                    raw_msg = raw_frame
                else:
                    continue

                # Check for resize or control payload
                stripped = raw_msg.lstrip()
                if stripped.startswith("{") and '"type"' in stripped:
                    try:
                        payload = json.loads(stripped)
                        if isinstance(payload, dict):
                            msg_type = payload.get("type")
                            if msg_type == "resize":
                                session.resize(payload.get("cols", 80), payload.get("rows", 24))
                                continue
                            if msg_type == "ping":
                                await websocket.send('{"type":"pong"}')
                                continue
                    except (ValueError, TypeError):
                        pass

                # Raw user keystrokes / text -> write into PTY
                session.write(raw_msg)

        except Exception:
            pass
        finally:
            pump_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await pump_task
            session.close()
            self._active_sessions = max(0, self._active_sessions - 1)

    async def _run(self):
        self._stop_event = asyncio.Event()
        if self._stop_requested:
            self._stop_event.set()
        candidates = [0] if self.port == 0 else list(dict.fromkeys(
            p for p in (
                self.port,
                self.port + 2,
                self.port + 4,
                self.port + 6,
                self.port + 8,
                self.port + 10,
                18766,
                28766,
                0,
            )
            if p == 0 or (1 <= p <= 65535)
        ))
        last_err: Optional[BaseException] = None
        for cand in candidates:
            try:
                self._server = await serve(self._handle_client, self.host, cand)
                break
            except OSError as exc:
                last_err = exc
                self._server = None
        if self._server is None:
            self._start_error = last_err or OSError(f"Unable to bind PTY server on {self.host}:{self.port}")
            self._bound_event.set()
            return

        try:
            sockets = getattr(self._server, "sockets", None) or []
            if sockets:
                self.port = int(sockets[0].getsockname()[1])
        except Exception:
            pass
        self._bound_event.set()
        print(f"[PTY Server] Interactive ConPTY WebSocket running on ws://{self.host}:{self.port}")
        await self._stop_event.wait()
        self._server.close()
        await self._server.wait_closed()

    def start(self):
        self._bound_event.clear()
        self._start_error = None

        def thread_target():
            loop = asyncio.new_event_loop()
            self._loop = loop
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self._run())
            except Exception as exc:
                self._start_error = exc
                self._bound_event.set()
            finally:
                try:
                    pending = asyncio.all_tasks(loop)
                    for task in pending:
                        task.cancel()
                    if pending:
                        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                except Exception:
                    pass
                with contextlib.suppress(Exception):
                    loop.close()
                if self._loop is loop:
                    self._loop = None

        self._thread = threading.Thread(target=thread_target, daemon=True)
        self._thread.start()
        self._bound_event.wait(timeout=2.0)
        if self._start_error is not None:
            raise self._start_error

    def stop(self):
        self._stop_requested = True
        loop = self._loop
        if loop and self._stop_event and not loop.is_closed():
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)


def start_pty_server(
    host: str = "127.0.0.1",
    port: int = 8766,
    workspace_root: Optional[str] = None,
    expected_token: str = "",
) -> PTYWebSocketServer:
    server = PTYWebSocketServer(
        host=host,
        port=port,
        workspace_root=workspace_root,
        expected_token=expected_token,
    )
    server.start()
    return server
