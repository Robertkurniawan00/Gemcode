"""
GemCode IDE - Main Application Entrypoint
Launches the Agentic Server and Desktop GUI / Browser.
"""

import argparse
import os
import sys
import time
import webbrowser
from pathlib import Path

# Ensure root directory is on PYTHONPATH
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.server.app import start_server


def main():
    parser = argparse.ArgumentParser(description="GemCode IDE - Agentic Coding Assistant")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Server host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Server port (default: 8765)")
    parser.add_argument("--workspace", type=str, default=None, help="Target workspace path")
    parser.add_argument("--browser", action="store_true", help="Launch in default browser instead of native desktop window")
    parser.add_argument("--headless", action="store_true", help="Run background server only without opening GUI")
    parser.add_argument("--cli", action="store_true", help="Launch in interactive Terminal CLI REPL mode (Coding Agent REPL)")

    args = parser.parse_args()

    if args.cli:
        from src.cli import run_cli_repl
        run_cli_repl(workspace_override=args.workspace)
        return

    # Start local backend server (passes CLI --workspace override if given; otherwise starts clean on empty workspace)
    ws_override = str(Path(args.workspace).resolve()) if args.workspace else None
    ide_token = os.environ.get("GEMCODE_IDE_TOKEN") or None
    server = start_server(
        host=args.host,
        port=args.port,
        workspace_override=ws_override,
        ide_token=ide_token,
    )
    actual_port = int(getattr(server, "port", args.port) or args.port)
    connect_host = args.host.strip()
    if connect_host in ("0.0.0.0", ""):
        connect_host = "127.0.0.1"
    elif connect_host in ("::", "[::]"):
        connect_host = "::1"
    url_host = f"[{connect_host}]" if ":" in connect_host and not connect_host.startswith("[") else connect_host
    server_url = f"http://{url_host}:{actual_port}"
    print(f"\n========================================================")
    print(f"  GemCode IDE is running")
    print(f"  URL       : {server_url}")
    print(f"  Workspace : {server.workspace_root if server.workspace_root else 'None (Empty - Open Workspace from UI)'}")
    print(f"  Model     : {server.config.get('model', 'gemini-flash-lite-latest')}")
    print(f"========================================================\n")

    # Wait briefly until HTTP socket accepts connections (avoids blind sleep overhead)
    import socket
    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((connect_host, actual_port), timeout=0.05):
                break
        except OSError:
            time.sleep(0.02)

    try:
        if args.headless:
            print("[Info] Running in headless mode. Press Ctrl+C to terminate.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\nShutting down server.")
        elif args.browser:
            print(f"[Info] Opening browser at {server_url}...")
            webbrowser.open(server_url)
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\nShutting down server.")
        else:
            # Launch native desktop application
            from src.ui.desktop import run_desktop_app
            exit_code = run_desktop_app(server_url)
            if isinstance(exit_code, int) and exit_code != 0:
                sys.exit(exit_code)
    finally:
        if hasattr(server, "shutdown"):
            server.shutdown()


if __name__ == "__main__":
    main()
