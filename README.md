<p align="center">
  <img src="src/ui/static/assets/gemcode-logo.png" alt="GemCode Logo" width="84" height="84" />
</p>

# GemCode IDE

Local autonomous AI coding IDE built with Python, TypeScript, and Electron. It combines a ReAct coding agent, Monaco editor, interactive terminal (ConPTY WebSocket), diff review, multi-provider LLM routing (9Router), and token/cost controls in a single offline-first workspace.

---

## Features

- **Autonomous ReAct Agent Engine** (`src/agent/`): multi-step tool execution, streaming reasoning traces, approval cards for shell commands and file edits, checkpoint rollback, repo map indexing, spec-driven tasks (`.specs`), workspace rules, project memory, skills library, hooks, and MCP client integration.
- **9Router Multi-Provider Gateway** (`src/providers/router.py`): local OpenAI- and Anthropic-compatible proxy endpoints (`/v1/chat/completions`, `/v1/messages`, `/v1/models`) with tiered routing strategies (`fallback`, `round-robin`, `lowest-latency`, `cost-first`), live model discovery, Windows DPAPI secret storage, and usage CSV export.
- **AI Credit & Token Saver** (`src/providers/rtk.py`, `src/agent/memory.py`): `off` / `balanced` / `ultra` modes, tool output compression, per-turn `read_file` deduplication, extractive history compaction without extra LLM calls, repeated-loop circuit breaker, `Free-Only ($0)` mode, and daily budget guard.
- **Polyglot Execution & Diagnostics** (`src/polyglot/`): unified runner and syntax checks for Python, TypeScript, JavaScript, C, C++, Java, PowerShell, Bash, Go, Rust, C#, PHP, Ruby, and Lua (auto-detected when installed locally).
- **Native C File Search** (`src/polyglot/native_search.c`, `bin/fast_search.exe`): fast recursive file search with safe buffer bounds and binary detection.
- **Integrated Workbench**: Monaco editor, split/unified diff viewer, interactive ConPTY terminal, device preview, syntax diagnostics, Git staging/diff/branch actions, global & in-chat search, bulk session management, and 4 layout presets (`Split`, `Focus`, `Build`, `Zen`).
- **12 Theme Packs (Offline-First)**: 8 dark themes (`obsidian`, `aloevera`, `vice-nocturne`, `kyoto-ink`, `midnight-ink`, `nord-frost`, `espresso`, `high-contrast`) and 4 light themes (`daylight`, `soft-dream`, `neo-cyan`, `paper-warm`), with strict offline mode blocking optional external CDNs.

---

## Security Model

- **Workspace Boundary Containment**: file read/write/delete/search operations are validated against `workspace_root` using resolved path checks to block path traversal.
- **Origin & Token Enforcement**: requests are restricted to loopback origins (`localhost`, `127.0.0.1`, `::1`) and protected by an IDE session token (`gemcode_ide_token` cookie or `X-Ide-Token` header).
- **Credential Handling**: Gemini API keys are sent via HTTP header (`x-goog-api-key`) instead of query strings, and API responses return masked keys only. Local `router_config.json` secrets are protected with Windows DPAPI where available.
- **Static Asset Integrity**: local vendored Tailwind, Lucide, Marked, DOMPurify, and offline addons ship inside `src/ui/static/`. Strict Offline Mode blocks CDN loaders completely.

---

## Quick Start

### Requirements

- Python 3.12+
- Node.js 20+ (required for TypeScript / Electron / CSS rebuilds)
- Optional: local [Ollama](https://ollama.com) instance for offline inference

### 1. Install Dependencies

```bash
pip install -r requirements.txt
npm install
npm run build
```

### 2. Run

Windows one-click launcher:

```bat
run.bat
```

Linux / macOS / Git Bash:

```bash
./run.sh
```

Python CLI (desktop PyQt6-WebEngine window, falling back to browser):

```bash
python main.py
```

Headless web server mode:

```bash
python main.py --headless --port 8765
```

Electron desktop shell:

```bash
npm start
```

Browser mode directly:

```bash
python main.py --browser
```

---

## Configuration

Copy `settings.example.json` to `settings.json` or configure everything from the **Settings** modal inside the IDE:

- **Gemini API**: enter your key in Settings -> Models & Quota (default model: `gemini-flash-lite-latest`).
- **Ollama**: configure local endpoint (default: `http://127.0.0.1:11434`) and model.
- **9Router Gateway**: open the **9Router** pill in the header to add provider connections, set routing strategy, enable `RTK Saver` / `Free-Only`, configure a daily budget cap, or copy proxy snippets for external CLI tools.

Local secrets (`settings.json`, `router_config.json`, `router_usage.jsonl`, and `sessions/*.json`) are excluded by `.gitignore`.

---

## Project Structure

```text
Gemcode/
├── bin/
│   └── fast_search.exe        # Compiled C recursive file searcher
├── scripts/
│   ├── check_native_bins.py
│   ├── compile_catalog.py
│   ├── eval_router_combos.py
│   └── run_coverage.py        # Stdlib trace test runner with coverage report
├── src/
│   ├── agent/                 # ReAct engine, tools, prompts, memory, checkpoints, specs, skills, hooks, MCP
│   ├── polyglot/              # Multi-language runner, diagnostics, native_search.c, node_helper.js
│   ├── providers/             # Gemini API, OpenAI/Anthropic compat, 9Router, RTK compressor, Ollama
│   ├── server/                # HTTP/SSE backend, gateway routes, ConPTY WebSocket bridge, folder picker
│   └── ui/
│       ├── desktop.py         # PyQt6-WebEngine desktop launcher
│       └── static/            # index.html, css/style.css, js/app.js, js/router-ui.js, vendor/, assets/
├── src_ts/
│   └── electron/              # Electron main process & preload IPC bridge
├── tests/                     # Unit, integration, router, security, and UI contract tests
├── main.py                    # Application entrypoint
├── package.json
├── requirements.txt
├── run.bat
├── run.sh
├── settings.example.json
└── tsconfig.json
```

---

## Verification & Tests

```bash
npm run typecheck
npm run build
python -m compileall -q main.py src tests scripts
python -m unittest discover tests -v
```

Coverage summary using stdlib `trace`:

```bash
python scripts/run_coverage.py
```

---

## License

MIT
