"""
AST Repo Map Generator for GemCode (AST Codebase Indexer).
Generates a concise, token-efficient map of files, classes, functions, and methods
across the workspace so the agent immediately understands project structure.
"""

import ast
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

_SYMBOL_CACHE_LOCK = threading.Lock()
_SYMBOL_CACHE: Dict[str, Tuple[int, int, List[str]]] = {}
_MAX_SYMBOL_CACHE_ENTRIES = 2000

IGNORE_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", "env",
    "dist", "build", ".next", ".nuxt", "sessions", "_backup_unlock_tool",
    ".gemini", ".kiro", ".pytest_cache"
}

CODE_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".c", ".cpp", ".h", ".hpp", ".go", ".rs"}


def _extract_python_symbols(content: str) -> List[str]:
    symbols: List[str] = []
    try:
        tree = ast.parse(content)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = [
                    n.name for n in node.body
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                method_str = f"({', '.join(methods[:8])}{'...' if len(methods) > 8 else ''})" if methods else ""
                symbols.append(f"class {node.name}{method_str}")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = [a.arg for a in node.args.args if a.arg != "self"][:5]
                prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
                symbols.append(f"{prefix} {node.name}({', '.join(args)})")
    except SyntaxError:
        # Fallback regex on partial/invalid Python
        for m in re.finditer(r"^(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)", content, re.MULTILINE):
            symbols.append(m.group(0).strip())
    return symbols


def _extract_generic_symbols(content: str, ext: str) -> List[str]:
    symbols: List[str] = []
    if ext in {".js", ".jsx", ".ts", ".tsx"}:
        patterns = [
            r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\([^)]*\)",
            r"^\s*(?:export\s+(?:default\s+)?)?class\s+([A-Za-z_$][\w$]*)",
            r"^\s*(?:export\s+)?(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>",
        ]
    elif ext in {".java", ".c", ".cpp", ".h", ".hpp"}:
        patterns = [
            r"^\s*(?:public|private|protected)?\s*(?:static\s+)?(?:class|struct|interface|enum)\s+([A-Za-z_]\w*)",
            r"^(?:[A-Za-z_][\w:<>*&]*(?:[ \t]+[A-Za-z_][\w:<>*&]*){0,4})\s+([A-Za-z_]\w*)\s*\([^;{}]*\)\s*\{",
        ]
    elif ext == ".go":
        patterns = [
            r"^type\s+([A-Za-z_]\w*)\s+(?:struct|interface)",
            r"^func\s+(?:\([^)]+\)\s*)?([A-Za-z_]\w*)\s*\(",
        ]
    else:
        patterns = [
            r"^\s*(?:pub\s+)?(?:fn|struct|enum|trait|impl)\s+([A-Za-z_]\w*)",
        ]

    seen = set()
    for pat in patterns:
        for m in re.finditer(pat, content, re.MULTILINE):
            line = re.sub(r"\s+", " ", m.group(0).strip())[:90]
            if line not in seen:
                seen.add(line)
                symbols.append(line)
    return symbols


def _extract_js_ts_batch(paths: List[Path]) -> Dict[str, List[str]]:
    """Batch-extract structural JS/TS symbols via TypeScript compiler AST when available."""
    if not paths or not shutil.which("node"):
        return {}
    helper_path = Path(__file__).resolve().parent.parent / "polyglot" / "node_helper.js"
    if not helper_path.is_file():
        return {}
    try:
        payload = json.dumps({"files": [str(p) for p in paths]})
        proc = subprocess.run(
            ["node", str(helper_path), "extract-batch"],
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout)
            if isinstance(data, dict):
                return {str(k): list(v) for k, v in data.items() if isinstance(v, list)}
    except Exception:
        pass
    return {}


def generate_repo_map(
    workspace_root: str = ".",
    max_chars: int = 3500,
    max_files: int = 60,
    focus_terms: Optional[List[str]] = None,
    priority_files: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Walks workspace_root and builds a relevance-ranked, compact symbol index across source files
    using an mtime/size-keyed AST cache and structural TS/Node extraction when available.
    """
    root = Path(workspace_root).resolve()
    if not root.exists():
        return {"success": False, "error": "Workspace path does not exist", "map": "", "files_indexed": 0}

    terms = [t.strip().lower() for t in (focus_terms or []) if t and len(t.strip()) >= 3]
    prio_set = {str(pf).replace("\\", "/").strip().lower() for pf in (priority_files or []) if str(pf).strip()}

    # Each candidate: (rel, ext, fpath, mtime_ns, size, cached_symbols_or_None)
    candidates: List[Tuple[str, str, Path, int, int, Optional[List[str]]]] = []
    uncached_js_ts: List[Path] = []
    max_scan = max(max_files * 8, 600)
    discovered = 0

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted([d for d in dirnames if d not in IGNORE_DIRS and not d.startswith(".")])
        for fname in sorted(filenames):
            if discovered >= max_scan:
                break
            fpath = Path(dirpath) / fname
            ext = fpath.suffix.lower()
            if ext not in CODE_EXTENSIONS:
                continue
            try:
                st = fpath.stat()
                if st.st_size > 200_000:
                    continue
            except Exception:
                continue

            discovered += 1
            rel = str(fpath.relative_to(root)).replace("\\", "/")
            cache_key = str(fpath)
            cached_syms: Optional[List[str]] = None
            with _SYMBOL_CACHE_LOCK:
                entry = _SYMBOL_CACHE.get(cache_key)
                if entry and entry[0] == st.st_mtime_ns and entry[1] == st.st_size:
                    cached_syms = list(entry[2])
            if cached_syms is None and ext in {".js", ".jsx", ".ts", ".tsx"}:
                uncached_js_ts.append(fpath)
            candidates.append((rel, ext, fpath, st.st_mtime_ns, st.st_size, cached_syms))

        if discovered >= max_scan:
            break

    # Ensure priority files & common source trees are included even on huge repositories
    if discovered >= max_scan:
        seen_paths = {c[2] for c in candidates}
        extra_roots = [root / d for d in ("src", "src_ts", "app", "lib") if (root / d).is_dir()]
        for p_rel in prio_set:
            cand_p = (root / p_rel)
            if cand_p.is_file() and cand_p.suffix.lower() in CODE_EXTENSIONS and cand_p not in seen_paths:
                try:
                    st = cand_p.stat()
                    ext = cand_p.suffix.lower()
                    rel = str(cand_p.relative_to(root)).replace("\\", "/")
                    candidates.append((rel, ext, cand_p, st.st_mtime_ns, st.st_size, None))
                    seen_paths.add(cand_p)
                    if ext in {".js", ".jsx", ".ts", ".tsx"}:
                        uncached_js_ts.append(cand_p)
                except OSError:
                    pass
        for eroot in extra_roots:
            for dpath, dnames, fnames in os.walk(eroot):
                dnames[:] = sorted(d for d in dnames if d not in IGNORE_DIRS and not d.startswith("."))
                for fname in sorted(fnames):
                    fpath = Path(dpath) / fname
                    ext = fpath.suffix.lower()
                    if ext not in CODE_EXTENSIONS or fpath in seen_paths:
                        continue
                    try:
                        st = fpath.stat()
                    except OSError:
                        continue
                    if st.st_size > 150_000:
                        continue
                    rel = str(fpath.relative_to(root)).replace("\\", "/")
                    candidates.append((rel, ext, fpath, st.st_mtime_ns, st.st_size, None))
                    seen_paths.add(fpath)
                    if ext in {".js", ".jsx", ".ts", ".tsx"}:
                        uncached_js_ts.append(fpath)
                    if len(candidates) >= max_scan + 200:
                        break
                if len(candidates) >= max_scan + 200:
                    break

    batch_ts_map = _extract_js_ts_batch(uncached_js_ts) if uncached_js_ts else {}

    file_symbols: Dict[str, List[str]] = {}
    ranked_rows: List[Tuple[int, str, str]] = []
    for rel, ext, fpath, mtime_ns, fsize, cached_syms in candidates:
        if cached_syms is not None:
            syms = cached_syms
        else:
            fpath_str = str(fpath)
            if ext in {".js", ".jsx", ".ts", ".tsx"} and fpath_str in batch_ts_map:
                syms = batch_ts_map[fpath_str]
            else:
                try:
                    content = fpath.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    continue
                syms = _extract_python_symbols(content) if ext == ".py" else _extract_generic_symbols(content, ext)
            with _SYMBOL_CACHE_LOCK:
                if len(_SYMBOL_CACHE) >= _MAX_SYMBOL_CACHE_ENTRIES:
                    _SYMBOL_CACHE.clear()
                _SYMBOL_CACHE[fpath_str] = (mtime_ns, fsize, list(syms))

        rel_low = rel.lower()
        score = 0
        if rel_low in prio_set or Path(rel_low).name in prio_set:
            score += 20
        if terms:
            sym_blob = " ".join(syms).lower()
            for term in terms:
                if term in rel_low:
                    score += 6
                if term in sym_blob:
                    score += 3
        line_text = f"- `{rel}`"
        if syms:
            sym_preview = " | ".join(syms[:12])
            if len(syms) > 12:
                sym_preview += f" (+{len(syms) - 12} more)"
            line_text = f"- `{rel}`: {sym_preview}"
        ranked_rows.append((score, rel, line_text))
        file_symbols[rel] = syms

    # Highest relevance first, then alphabetical path order for determinism
    ranked_rows.sort(key=lambda item: (-item[0], item[1]))
    selected = ranked_rows[:max_files]
    entries = [row[2] for row in selected]
    scanned = len(selected)
    kept_files = {row[1] for row in selected}
    file_symbols = {k: v for k, v in file_symbols.items() if k in kept_files}

    repo_map_text = "\n".join(entries)
    if len(repo_map_text) > max_chars:
        repo_map_text = repo_map_text[:max_chars].rsplit("\n", 1)[0] + "\n... (truncated; use `search_code` for deeper symbols)"

    return {
        "success": True,
        "map": repo_map_text,
        "files_indexed": scanned,
        "symbols_by_file": file_symbols,
    }
