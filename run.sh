#!/usr/bin/env bash
# GemCode IDE Launcher for Linux / macOS / Git Bash

set -euo pipefail

echo "========================================================"
echo "  Launching GemCode IDE..."
echo "  Default Model: gemini-flash-lite-latest (Multi-Model Ready)"
echo "  Polyglot Architecture: Python • JS • C • C++ • Node • Go"
echo "========================================================"
echo ""

if [ -x ".venv/bin/python" ]; then
    exec ".venv/bin/python" main.py "$@"
elif [ -x "venv/bin/python" ]; then
    exec "venv/bin/python" main.py "$@"
elif command -v python3 >/dev/null 2>&1; then
    exec python3 main.py "$@"
else
    exec python main.py "$@"
fi
