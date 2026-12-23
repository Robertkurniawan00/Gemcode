"""
Live LSP & Multi-Language Background Diagnostics Engine.
Provides syntax verification, compile validation, and Monaco marker formatting
for Python, JavaScript, TypeScript, C, C++, JSON, and Markdown.
"""

import hashlib
import os
import ast
import json
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple


_DIAG_CACHE_LOCK = threading.Lock()
_DIAG_CACHE: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
_DIAG_CACHE_MAX = 128

def check_syntax(file_path: str, content: Optional[str] = None, workspace_root: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Performs real-time syntax and language diagnostics for a file or in-memory content.
    Returns a list of diagnostic objects compatible with Monaco editor markers.
    """
    ext = Path(file_path).suffix.lower()
    
    # Load content if not provided
    if content is None:
        try:
            target = Path(workspace_root or ".") / file_path if not os.path.isabs(file_path) else Path(file_path)
            if target.exists():
                content = target.read_text(encoding="utf-8", errors="replace")
            else:
                return []
        except Exception:
            return []

    content_hash = hashlib.sha256(content.encode("utf-8", errors="replace")).hexdigest()
    cache_key = (f"{ext}:{Path(file_path).name.lower()}", content_hash)
    with _DIAG_CACHE_LOCK:
        cached = _DIAG_CACHE.get(cache_key)
        if cached is not None:
            return [dict(item) for item in cached]

    diagnostics: List[Dict[str, Any]] = []

    if ext in [".py", ".pyw"]:
        diagnostics = _check_python(content, file_path)
    elif ext in [".json"]:
        diagnostics = _check_json(content, file_path)
    elif ext in [".js", ".jsx", ".mjs", ".cjs"]:
        diagnostics = _check_javascript(content, file_path)
    elif ext in [".ts", ".tsx"]:
        diagnostics = _check_typescript(content, file_path, workspace_root=workspace_root)
    elif ext in [".c", ".cpp", ".cc", ".cxx", ".h", ".hpp"]:
        diagnostics = _check_c_cpp(content, file_path, is_cpp=(ext in [".cpp", ".cc", ".cxx", ".hpp"]))
    elif ext in [".cs"]:
        diagnostics = _check_csharp(content, file_path)
    elif ext in [".rs"]:
        diagnostics = _check_rust(content, file_path)
    elif ext in [".java"]:
        diagnostics = _check_java(content, file_path)

    with _DIAG_CACHE_LOCK:
        if len(_DIAG_CACHE) >= _DIAG_CACHE_MAX:
            _DIAG_CACHE.clear()
        _DIAG_CACHE[cache_key] = [dict(item) for item in diagnostics]

    return diagnostics

def _check_python(content: str, file_path: str) -> List[Dict[str, Any]]:
    diagnostics = []
    # 1. AST Parsing Check (SyntaxError, IndentationError, TabError)
    try:
        ast.parse(content, filename=file_path)
    except (SyntaxError, IndentationError, TabError) as e:
        line = e.lineno or 1
        col = e.offset or 1
        end_line = e.end_lineno or line
        end_col = e.end_offset or (col + 5)
        diagnostics.append({
            "line": line,
            "column": col,
            "endLine": end_line,
            "endColumn": max(col + 1, end_col),
            "severity": "error",
            "message": f"{type(e).__name__}: {e.msg or 'invalid syntax'}",
            "source": "Python AST",
            "code": "E999"
        })
        return diagnostics
    except Exception as e:
        diagnostics.append({
            "line": 1,
            "column": 1,
            "endLine": 1,
            "endColumn": 10,
            "severity": "error",
            "message": f"Parse Error: {str(e)}",
            "source": "Python AST",
            "code": "E999"
        })
        return diagnostics

    # 2. Compilation Check (catches invalid return/break/continue outside loops)
    try:
        compile(content, file_path, "exec")
    except SyntaxError as e:
        line = e.lineno or 1
        col = e.offset or 1
        diagnostics.append({
            "line": line,
            "column": col,
            "endLine": e.end_lineno or line,
            "endColumn": max(col + 1, e.end_offset or (col + 5)),
            "severity": "error",
            "message": f"Compile Error: {e.msg}",
            "source": "Python Compiler",
            "code": "E998"
        })

    return diagnostics

def _check_json(content: str, file_path: str) -> List[Dict[str, Any]]:
    diagnostics = []
    if not content.strip():
        return diagnostics
    try:
        json.loads(content)
    except json.JSONDecodeError as e:
        diagnostics.append({
            "line": e.lineno,
            "column": e.colno,
            "endLine": e.lineno,
            "endColumn": e.colno + 1,
            "severity": "error",
            "message": f"JSON Syntax: {e.msg}",
            "source": "JSON Parser",
            "code": "E001"
        })
    return diagnostics

def _check_javascript(content: str, file_path: str) -> List[Dict[str, Any]]:
    diagnostics = []
    if not content.strip():
        return diagnostics

    orig_ext = Path(file_path).suffix.lower()
    suffix = orig_ext if orig_ext in {".js", ".mjs", ".cjs"} else ".js"
    with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as f:
        f.write(content)
        tmp_name = f.name

    try:
        res = subprocess.run(
            ["node", "--check", tmp_name],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=4
        )
        if res.returncode != 0:
            err_text = res.stderr or res.stdout
            # Pattern: <tmp_name>:<line>
            # <line code>
            # <pointer>
            # SyntaxError: <message>
            match = re.search(r":(\d+)(?:\r?\n)(?:.*?)(?:\r?\n)(\s*\^)?(?:\r?\n)([\w]+Error:\s*.+)", err_text)
            if match:
                line_no = int(match.group(1))
                pointer = match.group(2) or ""
                col_no = len(pointer) if pointer else 1
                msg = match.group(3).strip()
                diagnostics.append({
                    "line": line_no,
                    "column": max(1, col_no),
                    "endLine": line_no,
                    "endColumn": max(2, col_no + 4),
                    "severity": "error",
                    "message": msg,
                    "source": "Node.js Linter",
                    "code": "JS-ERR"
                })
            else:
                # Fallback line extraction
                line_m = re.search(r":(\d+)", err_text)
                line_no = int(line_m.group(1)) if line_m else 1
                first_line = [l.strip() for l in err_text.splitlines() if "Error:" in l]
                msg = first_line[0] if first_line else err_text[:120].strip()
                diagnostics.append({
                    "line": line_no,
                    "column": 1,
                    "endLine": line_no,
                    "endColumn": 10,
                    "severity": "error",
                    "message": msg,
                    "source": "Node.js Linter",
                    "code": "JS-ERR"
                })
    except Exception:
        pass
    finally:
        try:
            os.remove(tmp_name)
        except Exception:
            pass

    return diagnostics

def _check_typescript(content: str, file_path: str, workspace_root: Optional[str] = None) -> List[Dict[str, Any]]:
    # Runs node_helper.js diagnostics using workspace_root as cwd when available so local TypeScript resolves.
    node_helper = Path(__file__).parent / "node_helper.js"
    if node_helper.exists():
        orig_ext = Path(file_path).suffix.lower()
        suffix = orig_ext if orig_ext in {".ts", ".tsx", ".jsx", ".mts", ".cts"} else ".ts"
        with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as f:
            f.write(content)
            tmp_name = f.name
        safe_cwd = workspace_root if (workspace_root and os.path.isdir(workspace_root)) else None
        try:
            res = subprocess.run(
                ["node", str(node_helper), "diagnostics", tmp_name],
                cwd=safe_cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=4
            )
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout)
                if isinstance(data, list):
                    return data
        except Exception:
            pass
        finally:
            try:
                os.remove(tmp_name)
            except Exception:
                pass
    return []

def _check_c_cpp(content: str, file_path: str, is_cpp: bool = False) -> List[Dict[str, Any]]:
    diagnostics = []
    if not content.strip():
        return diagnostics

    compiler = "g++" if is_cpp else "gcc"
    lang_flag = "c++" if is_cpp else "c"

    try:
        proc = subprocess.run(
            [compiler, "-fsyntax-only", f"-x", lang_flag, "-"],
            input=content,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5
        )
        if proc.returncode != 0 and proc.stderr:
            # Pattern: <stdin>:line:col: (error|warning): message
            matches = re.finditer(r"<stdin>:(\d+):(\d+):\s*(error|warning):\s*(.*)", proc.stderr)
            for m in matches:
                line = int(m.group(1))
                col = int(m.group(2))
                sev = "error" if m.group(3) == "error" else "warning"
                msg = m.group(4).strip()
                diagnostics.append({
                    "line": line,
                    "column": col,
                    "endLine": line,
                    "endColumn": col + 5,
                    "severity": sev,
                    "message": msg,
                    "source": f"{compiler.upper()} Linter",
                    "code": f"C_{sev.upper()}"
                })
    except Exception:
        pass

    return diagnostics


def _check_csharp(content: str, file_path: str) -> List[Dict[str, Any]]:
    diagnostics = []
    if not content.strip():
        return diagnostics

    from .runner import PolyglotRunner
    csc_bin = PolyglotRunner._find_csharp_compiler()
    if not csc_bin:
        return diagnostics

    with tempfile.NamedTemporaryFile("w", suffix=".cs", delete=False, encoding="utf-8") as f:
        f.write(content)
        tmp_name = f.name

    try:
        if "dotnet" not in Path(csc_bin).name.lower():
            proc = subprocess.run(
                [csc_bin, "/target:module", "/nologo", tmp_name],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=6
            )
            out = (proc.stdout or "") + "\n" + (proc.stderr or "")
            matches = re.finditer(r"\(([0-9]+),([0-9]+)\):\s*(error|warning)\s*([A-Za-z0-9]+):\s*(.*)", out)
            for m in matches:
                line = int(m.group(1))
                col = int(m.group(2))
                sev = "error" if m.group(3).lower() == "error" else "warning"
                code_id = m.group(4)
                msg = m.group(5).strip()
                diagnostics.append({
                    "line": line,
                    "column": col,
                    "endLine": line,
                    "endColumn": col + 5,
                    "severity": sev,
                    "message": msg,
                    "source": "Roslyn C#",
                    "code": code_id
                })
        else:
            # Modern .NET SDK check via isolated temp project with no network restore
            sdk_dir = tempfile.mkdtemp(prefix="gemcode_cs_")
            try:
                cs_file = Path(sdk_dir) / "Check.cs"
                cs_file.write_text(content, encoding="utf-8")
                tfm = PolyglotRunner._detect_dotnet_tfm(csc_bin)
                csproj = Path(sdk_dir) / "Check.csproj"
                csproj.write_text(
                    f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Library</OutputType>'
                    f'<TargetFramework>{tfm}</TargetFramework><ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>',
                    encoding="utf-8",
                )
                proc = subprocess.run(
                    [csc_bin, "build", "--nologo", "--no-restore", str(csproj)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                )
                out = (proc.stdout or "") + "\n" + (proc.stderr or "")
                for m in re.finditer(r"\(([0-9]+),([0-9]+)\):\s*(error|warning)\s*([A-Za-z0-9]+):\s*(.*)", out):
                    line = int(m.group(1))
                    col = int(m.group(2))
                    sev = "error" if m.group(3).lower() == "error" else "warning"
                    diagnostics.append({
                        "line": line,
                        "column": col,
                        "endLine": line,
                        "endColumn": col + 5,
                        "severity": sev,
                        "message": m.group(5).strip(),
                        "source": "Dotnet Roslyn",
                        "code": m.group(4),
                    })
            finally:
                shutil.rmtree(sdk_dir, ignore_errors=True)
    except Exception:
        pass
    finally:
        try:
            os.remove(tmp_name)
            netmod = tmp_name.replace(".cs", ".netmodule")
            if os.path.exists(netmod):
                os.remove(netmod)
        except Exception:
            pass

    return diagnostics


def _check_rust(content: str, file_path: str) -> List[Dict[str, Any]]:
    diagnostics = []
    if not content.strip():
        return diagnostics

    from .runner import PolyglotRunner
    rustc_bin = PolyglotRunner._find_rust_compiler() or "rustc"

    with tempfile.NamedTemporaryFile("w", suffix=".rs", delete=False, encoding="utf-8") as f:
        f.write(content)
        tmp_name = f.name

    try:
        proc = subprocess.run(
            [rustc_bin, "--error-format=short", "--emit=metadata", "-o", os.devnull, tmp_name],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=6
        )
        out = proc.stderr or ""
        matches = re.finditer(r":([0-9]+):([0-9]+):\s*(?:[0-9]+:[0-9]+\s*)?(error|warning):\s*(.*)", out)
        for m in matches:
            line = int(m.group(1))
            col = int(m.group(2))
            sev = "error" if m.group(3).lower() == "error" else "warning"
            msg = m.group(4).strip()
            diagnostics.append({
                "line": line,
                "column": col,
                "endLine": line,
                "endColumn": col + 5,
                "severity": sev,
                "message": msg,
                "source": "Rustc Linter",
                "code": "RUST_ERR"
            })
    except Exception:
        pass
    finally:
        try:
            os.remove(tmp_name)
        except Exception:
            pass

    return diagnostics


def _check_java(content: str, file_path: str) -> List[Dict[str, Any]]:
    diagnostics = []
    if not content.strip():
        return diagnostics

    from .runner import PolyglotRunner
    javac_bin = PolyglotRunner._find_java_compiler()
    if not javac_bin:
        return diagnostics

    pub_match = re.search(r"public\s+(?:class|interface|enum)\s+([A-Za-z_]\w*)", content)
    fname = f"{pub_match.group(1)}.java" if pub_match else (Path(file_path).name if file_path.endswith(".java") else "TempCheck.java")

    try:
        with tempfile.TemporaryDirectory() as src_dir:
            src_path = Path(src_dir) / fname
            src_path.write_text(content, encoding="utf-8")
            with tempfile.TemporaryDirectory() as out_dir:
                proc = subprocess.run(
                    [javac_bin, "-proc:none", "-Xlint:all", "-d", out_dir, str(src_path)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=6
                )
                out = proc.stderr or ""
                matches = re.finditer(r":([0-9]+):\s*(error|warning):\s*(.*)", out)
                for m in matches:
                    line = int(m.group(1))
                    sev = "error" if m.group(2).lower() == "error" else "warning"
                    msg = m.group(3).strip()
                    diagnostics.append({
                        "line": line,
                        "column": 1,
                        "endLine": line,
                        "endColumn": 10,
                        "severity": sev,
                        "message": msg,
                        "source": "Java Compiler",
                        "code": "JAVA_ERR"
                    })
    except Exception:
        pass

    return diagnostics
