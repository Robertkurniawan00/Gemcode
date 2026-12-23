"""
Agent Tools Suite for GemCode.
Provides file operations, diffing, command execution with permission hooks,
native C high-speed search, and Polyglot multi-language execution.
"""

import os
import subprocess
import difflib
import re
import socket
import tempfile
import threading
import time
import ipaddress
import urllib.request
import urllib.parse
import urllib.error
from html import unescape
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Callable

from ..polyglot.runner import PolyglotRunner


def request_permission(tool_name: str, params: Dict[str, Any], auto_approve: bool = False) -> Tuple[bool, str]:
    if auto_approve:
        return True, "Auto-approved"
    return True, "Default approved"


def resolve_path(path_str: str, workspace_root: str, allow_absolute: bool = False) -> Path:
    """
    Safely resolves a file path. Strictly enforces boundary containment for workspace files,
    preventing relative path traversal attacks outside the workspace root.
    Explicit absolute system paths are permitted only when allow_absolute=True.
    """
    has_ws = bool(workspace_root and str(workspace_root).strip())
    p = Path(path_str)
    if p.is_absolute():
        if allow_absolute:
            return p.resolve()
        if not has_ws:
            raise PermissionError(
                f"Security Violation: Access denied to path '{path_str}'. No workspace is currently open."
            )
        root = Path(workspace_root).resolve()
        target = p.resolve()
    else:
        if not has_ws:
            raise PermissionError(
                f"No workspace is currently open. Open a workspace first or provide a full absolute path (e.g. D:\\\\{path_str})."
            )
        root = Path(workspace_root).resolve()
        target = (root / p).resolve()

    # Enforce boundary containment
    if target != root and not target.is_relative_to(root):
        raise PermissionError(f"Security Violation: Access denied to path '{path_str}'. Path resolves outside workspace boundary '{root}'.")

    return target


def make_directory(path: str, workspace_root: str = ".", auto_approve: bool = False) -> Dict[str, Any]:
    """Creates a directory (folder) at the specified path (supports relative or absolute drive paths)."""
    try:
        target = resolve_path(path, workspace_root, allow_absolute=True)

        allowed, reason = request_permission("make_directory", {"path": str(target)}, auto_approve)
        if not allowed:
            return {"success": False, "error": reason}

        target.mkdir(parents=True, exist_ok=True)
        return {
            "success": True,
            "path": str(target),
            "message": f"Successfully created directory '{target}'"
        }
    except PermissionError as pe:
        return {"success": False, "error": str(pe)}
    except Exception as exc:
        return {"success": False, "error": f"Failed to create directory '{path}': {str(exc)}"}


# --- Tool Implementations ---

def read_file(path: str, start_line: Optional[int] = None, end_line: Optional[int] = None, workspace_root: str = ".") -> Dict[str, Any]:
    """Reads lines from a file with optional start_line and end_line (1-indexed)."""
    try:
        has_ws = bool(workspace_root and str(workspace_root).strip())
        target = resolve_path(path, workspace_root, allow_absolute=not has_ws)
        if not target.exists():
            return {"success": False, "error": f"File does not exist: {target}"}
        if not target.is_file():
            return {"success": False, "error": f"Path is not a regular file: {target}"}

        with open(target, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
        
        total_lines = len(lines)
        s = max(1, start_line or 1)
        e = min(total_lines, end_line or total_lines)
        
        if s > total_lines:
            selected_lines = []
        else:
            selected_lines = lines[s - 1 : e]

        numbered = [f"{s + idx:4d}: {line}" for idx, line in enumerate(selected_lines)]
        content = "".join(numbered)

        return {
            "success": True,
            "path": str(target),
            "start_line": s,
            "end_line": e,
            "total_lines": total_lines,
            "content": content,
            "raw_content": "".join(selected_lines)
        }
    except PermissionError as pe:
        return {"success": False, "error": str(pe)}
    except Exception as exc:
        return {"success": False, "error": f"Error reading file {path}: {str(exc)}"}


def write_file(path: str, content: str, overwrite: bool = True, workspace_root: str = ".", auto_approve: bool = False) -> Dict[str, Any]:
    """Creates or overwrites a file with content."""
    try:
        has_ws = bool(workspace_root and str(workspace_root).strip())
        target = resolve_path(path, workspace_root, allow_absolute=not has_ws)

        allowed, reason = request_permission("write_file", {"path": str(target), "size": len(content)}, auto_approve)
        if not allowed:
            return {"success": False, "error": reason}

        if target.exists() and not overwrite:
            return {"success": False, "error": f"File already exists and overwrite=False: {target}"}

        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(content)
        return {
            "success": True,
            "path": str(target),
            "bytes_written": len(content.encode("utf-8")),
            "message": f"Successfully wrote {len(content.encode('utf-8'))} bytes to {target.name}"
        }
    except PermissionError as pe:
        return {"success": False, "error": str(pe)}
    except Exception as exc:
        return {"success": False, "error": f"Failed to write file {path}: {str(exc)}"}


def edit_file(
    path: str,
    target_block: str,
    replacement_block: str,
    workspace_root: str = ".",
    auto_approve: bool = False,
    replace_all: bool = False,
) -> Dict[str, Any]:
    """Replaces target_block with replacement_block atomically while preserving CRLF/LF line endings."""
    try:
        if not target_block:
            return {
                "success": False,
                "error": "target_block cannot be empty. Provide the exact non-empty text block to replace."
            }

        has_ws = bool(workspace_root and str(workspace_root).strip())
        target = resolve_path(path, workspace_root, allow_absolute=not has_ws)
        if not target.exists():
            return {"success": False, "error": f"File does not exist: {target}"}

        with open(target, "r", encoding="utf-8", errors="replace", newline="") as f:
            original = f.read()

        uses_crlf = "\r\n" in original
        norm_original = original.replace("\r\n", "\n")
        norm_target = target_block.replace("\r\n", "\n")
        norm_replacement = replacement_block.replace("\r\n", "\n")

        if norm_target not in norm_original:
            return {
                "success": False,
                "error": "Target block was not found in the file. Ensure exact whitespace and content match."
            }

        occurrences = norm_original.count(norm_target)
        if occurrences > 1 and not replace_all:
            return {
                "success": False,
                "error": (
                    f"Ambiguous edit: target_block matched {occurrences} times in {target.name}. "
                    "Provide more surrounding context to make it unique or set replace_all=true."
                ),
            }

        norm_modified = norm_original.replace(norm_target, norm_replacement)
        modified = norm_modified.replace("\n", "\r\n") if uses_crlf else norm_modified

        diff_lines = list(difflib.unified_diff(
            norm_original.splitlines(keepends=True),
            norm_modified.splitlines(keepends=True),
            fromfile=f"a/{target.name}",
            tofile=f"b/{target.name}",
            n=3
        ))
        diff_text = "".join(diff_lines)

        allowed, reason = request_permission("edit_file", {"path": str(target), "diff": diff_text}, auto_approve)
        if not allowed:
            return {"success": False, "error": reason}

        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=str(target.parent),
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp.write(modified)
                tmp_path = tmp.name
            os.replace(tmp_path, target)
            tmp_path = None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

        return {
            "success": True,
            "path": str(target),
            "occurrences_replaced": occurrences,
            "line_ending": "CRLF" if uses_crlf else "LF",
            "diff": diff_text,
            "original_content": original,
            "new_content": modified,
            "message": f"Successfully replaced {occurrences} occurrence(s) in {target.name}"
        }
    except PermissionError as pe:
        return {"success": False, "error": str(pe)}
    except Exception as exc:
        return {"success": False, "error": f"Failed to edit file {path}: {str(exc)}"}


def run_command(command: str, workspace_root: str = ".", timeout_seconds: int = 60, auto_approve: bool = False, on_output: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Executes a system shell command with streaming output support."""
    allowed, reason = request_permission("run_command", {"command": command}, auto_approve)
    if not allowed:
        return {"success": False, "error": reason}

    shell_cmd = ["powershell", "-NoProfile", "-Command", command] if os.name == "nt" else ["bash", "-c", command]
    effective_cwd = workspace_root if (workspace_root and os.path.isdir(workspace_root)) else str(Path.home())

    proc = None
    try:
        proc = subprocess.Popen(
            shell_cmd,
            cwd=effective_cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1
        )

        output_chunks: List[str] = []

        def _drain_stdout():
            if not proc or not proc.stdout:
                return
            try:
                for line in proc.stdout:
                    output_chunks.append(line)
                    if on_output:
                        on_output(line)
            except Exception:
                pass

        import threading
        reader_thread = threading.Thread(target=_drain_stdout, daemon=True)
        reader_thread.start()
        proc.wait(timeout=timeout_seconds)
        reader_thread.join(timeout=2)
        stdout_full = "".join(output_chunks)

        return {
            "success": proc.returncode == 0,
            "exit_code": proc.returncode,
            "output": stdout_full or "(No output)",
            "command": command
        }
    except subprocess.TimeoutExpired:
        if proc:
            proc.kill()
            try:
                proc.wait(timeout=2)
            except Exception:
                pass
        if "reader_thread" in locals():
            reader_thread.join(timeout=1)
        partial_out = "".join(output_chunks) if "output_chunks" in locals() else ""
        return {
            "success": False,
            "exit_code": -1,
            "output": partial_out,
            "error": f"Command timed out after {timeout_seconds} seconds",
        }
    except Exception as exc:
        return {"success": False, "exit_code": -1, "error": f"Failed to execute command: {str(exc)}"}
    finally:
        if proc and proc.stdout:
            try:
                proc.stdout.close()
            except Exception:
                pass


def execute_code(language: str, code: str, workspace_root: str = ".", timeout_seconds: int = 30) -> Dict[str, Any]:
    """Polyglot runner: compiles and executes snippets in Python, TypeScript, JavaScript, C, C++, C# (.NET/Roslyn), Rust, Go, Java, PHP, Ruby, Lua, PowerShell, Batch, or Bash."""
    return PolyglotRunner.execute_code(language, code, workspace_root=workspace_root, timeout_seconds=timeout_seconds)


def list_directory(path: str = ".", max_depth: int = 2, workspace_root: str = ".") -> Dict[str, Any]:
    """Lists directory contents up to a specified depth."""
    try:
        has_ws = bool(workspace_root and str(workspace_root).strip())
        target = resolve_path(path, workspace_root, allow_absolute=not has_ws)
    except PermissionError as pe:
        return {"success": False, "error": str(pe)}
    if not target.exists():
        return {"success": False, "error": f"Directory not found: {target}"}

    has_ws = bool(workspace_root and str(workspace_root).strip())
    base_root = Path(workspace_root).resolve() if has_ws else target.resolve()

    def walk(current: Path, depth: int) -> Dict[str, Any]:
        resolved_cur = current.resolve()
        if resolved_cur == base_root:
            rel_str = "."
        elif resolved_cur.is_relative_to(base_root):
            rel_str = str(resolved_cur.relative_to(base_root))
        else:
            rel_str = str(resolved_cur)
        node: Dict[str, Any] = {
            "name": current.name or str(current),
            "path": rel_str,
            "type": "directory" if current.is_dir() else "file",
            "size": current.stat().st_size if current.is_file() else None,
        }
        if current.is_dir() and depth < max_depth:
            children = []
            ignored_dirs = {
                "__pycache__", "node_modules", "venv", ".git", "bin",
                "sessions", "_backup_unlock_tool", ".system_generated",
                ".gemini", ".idea", ".vscode", ".pytest_cache", "build", "dist"
            }
            try:
                for item in sorted(current.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                    if item.name.startswith(".") or item.name.lower() in ignored_dirs:
                        continue
                    if item.is_file() and re.match(r"^[0-9a-f]{8}\.json$", item.name.lower()):
                        continue
                    children.append(walk(item, depth + 1))
            except PermissionError:
                pass
            node["children"] = children
        return node

    try:
        tree = walk(target, 0)
        return {"success": True, "tree": tree}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def _should_skip_search_file(file_rel_or_name: str, file_pattern: str = "*") -> bool:
    """Skips minified/bundled assets and vendor directories during default wildcard searches."""
    if file_pattern != "*":
        return False
    norm = str(file_rel_or_name or "").replace("\\", "/").lower()
    if any(seg in norm.split("/") for seg in ("vendor", "dist", "build", "node_modules", "__pycache__", ".git", "sessions")):
        return True
    return norm.endswith((".min.js", ".min.css", ".map", ".bundle.js"))


def _truncate_match_line(line_text: str, max_len: int = 200) -> str:
    s = str(line_text or "").strip()
    if len(s) <= max_len:
        return s
    return s[:max_len].rstrip() + "... [truncated]"


def search_code(query: str, path: str = ".", file_pattern: str = "*", workspace_root: str = ".") -> Dict[str, Any]:
    """Searches for text using compiled native C fast_search or Python regex fallback."""
    clean_query = str(query or "")
    if not clean_query.strip():
        return {"success": False, "error": "Search query cannot be empty."}
    try:
        resolved_path = resolve_path(path, workspace_root)
    except PermissionError as pe:
        return {"success": False, "error": str(pe)}

    app_root = Path(__file__).resolve().parent.parent.parent
    fast_bin = app_root / "bin" / ("fast_search.exe" if os.name == "nt" else "fast_search")
    if not fast_bin.exists():
        fast_bin = Path(workspace_root) / "bin" / ("fast_search.exe" if os.name == "nt" else "fast_search")

    # Fast path: use native C binary for literal substring queries across '*'
    has_regex_meta = bool(re.search(r"[\\^$.*+?()[\]{}|]", clean_query))
    if fast_bin.exists() and file_pattern == "*" and not has_regex_meta:
        try:
            target_dir = str(resolved_path)
            proc = subprocess.run(
                [str(fast_bin), target_dir, clean_query],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            if proc.returncode == 0:
                lines = (proc.stdout or "").splitlines()
                matches = []
                skipped_all = len(lines) > 0
                ws_path = Path(workspace_root).resolve()
                for l in lines:
                    if len(l) > 2 and l[1] == ':':
                        drive = l[:2]
                        rest = l[2:]
                        parts = rest.split(":", 2)
                        if len(parts) >= 3:
                            try:
                                f_full = Path(drive + parts[0]).resolve()
                                rel_f = str(f_full.relative_to(ws_path)) if f_full.is_relative_to(ws_path) else str(f_full)
                                if not _should_skip_search_file(rel_f, file_pattern):
                                    matches.append({"file": rel_f, "line": int(parts[1]), "match": _truncate_match_line(parts[2])})
                                    skipped_all = False
                            except Exception:
                                pass
                    else:
                        parts = l.split(":", 2)
                        if len(parts) >= 3:
                            try:
                                if not _should_skip_search_file(parts[0], file_pattern):
                                    matches.append({"file": parts[0], "line": int(parts[1]), "match": _truncate_match_line(parts[2])})
                                    skipped_all = False
                            except Exception:
                                pass
                if matches or not skipped_all:
                    return {"success": True, "count": len(matches), "engine": "native_c", "matches": matches[:100]}
        except Exception:
            pass

    # Fallback to python regex search
    target = resolved_path
    results: List[Dict[str, Any]] = []
    
    try:
        regex = re.compile(clean_query, re.IGNORECASE)
    except re.error as e:
        return {"success": False, "error": f"Invalid regex query: {e}"}

    try:
        import fnmatch
        ws_resolved = Path(workspace_root).resolve()
        ignored_search_dirs = {".git", "node_modules", "__pycache__", "venv", ".venv", ".idea", "bin", ".gemini", "dist", "build"}
        if target.is_file():
            iter_files = [target]
        else:
            def _walk_search_files():
                for dirpath, dirnames, filenames in os.walk(target):
                    dirnames[:] = sorted(d for d in dirnames if d not in ignored_search_dirs and not d.startswith("."))
                    for fname in sorted(filenames):
                        if file_pattern in ("*", "*.*") or fnmatch.fnmatch(fname, file_pattern):
                            yield Path(dirpath) / fname
            iter_files = _walk_search_files()

        for file_path in iter_files:
            if not file_path.is_file():
                continue
            f_res = file_path.resolve()
            rel_str = str(f_res.relative_to(ws_resolved)) if f_res.is_relative_to(ws_resolved) else str(f_res)
            if _should_skip_search_file(rel_str, file_pattern):
                continue
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    for line_num, line in enumerate(f, start=1):
                        if regex.search(line):
                            results.append({
                                "file": rel_str,
                                "line": line_num,
                                "match": _truncate_match_line(line)
                            })
                            if len(results) >= 100:
                                break
            except Exception:
                continue
            if len(results) >= 100:
                break

        return {"success": True, "count": len(results), "engine": "python", "matches": results}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def search_web(query: str, max_results: int = 5) -> Dict[str, Any]:
    """
    Searches the live web for technical documentation, library APIs, and problem solutions.
    """
    clean_query = query.strip()
    if not clean_query:
        return {"success": False, "error": "Query cannot be empty"}

    url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(clean_query)}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5"
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="replace")

        results = []
        blocks = re.findall(r'<div[^>]*class="[^"]*web-result[^"]*"[^>]*>(.*?)</div>\s*</div>\s*</div>', html, re.DOTALL)
        if not blocks:
            blocks = re.findall(r'<div[^>]*class="[^"]*result__body[^"]*"[^>]*>(.*?)</div>\s*</div>', html, re.DOTALL)

        for b in blocks:
            m_a = re.search(r'<a[^>]+class="[^"]*result__a[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', b, re.DOTALL)
            m_snip = re.search(r'<a[^>]+class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>', b, re.DOTALL)

            if m_a:
                raw_href = m_a.group(1).strip()
                title_html = m_a.group(2).strip()
                title = re.sub(r'<[^>]+>', '', title_html).strip()

                target_url = raw_href
                if "uddg=" in raw_href:
                    m_u = re.search(r'uddg=([^&]+)', raw_href)
                    if m_u:
                        target_url = urllib.parse.unquote(m_u.group(1))
                elif raw_href.startswith("//"):
                    target_url = "https:" + raw_href

                if "duckduckgo.com/y.js" in target_url or "bing.com/aclick" in target_url:
                    continue

                snippet = ""
                if m_snip:
                    snippet = re.sub(r'<[^>]+>', '', m_snip.group(1)).strip()

                results.append({
                    "title": unescape(title),
                    "url": target_url,
                    "snippet": unescape(snippet)
                })
                if len(results) >= max_results:
                    break

        return {"success": True, "query": clean_query, "count": len(results), "results": results}
    except Exception as e:
        return {"success": False, "query": clean_query, "error": f"Web search failed: {str(e)}"}


def _validate_url_target(target_url: str) -> Optional[str]:
    """Validates HTTP/HTTPS scheme and blocks SSRF access to private/loopback/unspecified IPs."""
    clean_url = (target_url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        return "URL must start with http:// or https://"
    parsed = urllib.parse.urlparse(clean_url)
    hostname = parsed.hostname
    if not hostname:
        return "Invalid URL: missing hostname"
    try:
        addr_info = socket.getaddrinfo(hostname, None)
        for _, _, _, _, sockaddr in addr_info:
            ip_str = sockaddr[0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_reserved
                or ip_obj.is_multicast
                or ip_obj.is_unspecified
            ):
                return (
                    f"Security Violation: Target host '{hostname}' ({ip_str}) resolves to "
                    "private/loopback/reserved IP address. Access blocked (SSRF Protection)."
                )
    except socket.gaierror:
        return f"Failed to resolve host '{hostname}'"
    except Exception as e:
        return f"Security validation error: {str(e)}"
    return None


class _SSRFSafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        abs_url = urllib.parse.urljoin(req.full_url, newurl)
        err = _validate_url_target(abs_url)
        if err:
            raise urllib.error.URLError(err)
        return super().redirect_request(req, fp, code, msg, headers, abs_url)


_WEB_CACHE_LOCK = threading.Lock()
_WEB_URL_CACHE: Dict[Tuple[str, int], Tuple[float, Dict[str, Any]]] = {}
_WEB_URL_CACHE_TTL_SEC = 900.0
_WEB_URL_CACHE_MAX = 64


def fetch_url(url: str, max_chars: int = 6000) -> Dict[str, Any]:
    """
    Fetches web page content, stripping markup to extract clean, readable technical text.
    Enforces strict SSRF defense and caches recent responses in-memory for 15 minutes.
    """
    clean_url = url.strip()
    cache_key = (clean_url, int(max_chars or 6000))
    now = time.time()
    with _WEB_CACHE_LOCK:
        cached = _WEB_URL_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _WEB_URL_CACHE_TTL_SEC:
            out_copy = dict(cached[1])
            out_copy["cached"] = True
            return out_copy
    ssrf_err = _validate_url_target(clean_url)
    if ssrf_err:
        return {"success": False, "error": ssrf_err}

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    req = urllib.request.Request(clean_url, headers=headers)
    opener = urllib.request.build_opener(_SSRFSafeRedirectHandler())
    try:
        with opener.open(req, timeout=12) as resp:
            raw_bytes = resp.read(1024 * 512)
            html = raw_bytes.decode("utf-8", errors="replace")

        title_m = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
        title = unescape(re.sub(r'<[^>]+>', '', title_m.group(1)).strip()) if title_m else ""

        clean = re.sub(r'<(script|style|svg|noscript|header|footer|nav)[^>]*>.*?</\1>', ' ', html, flags=re.IGNORECASE | re.DOTALL)
        # Extract key reference links before flattening HTML
        raw_links = re.findall(r'<a\s+[^>]*href=["\'](https?://[^"\']+)["\'][^>]*>(.*?)</a>', clean, flags=re.IGNORECASE | re.DOTALL)
        extracted_links: List[Dict[str, str]] = []
        seen_link_urls = set()
        for l_url, l_txt in raw_links:
            l_clean = re.sub(r'<[^>]+>', '', l_txt or '').strip()
            if l_url and l_url not in seen_link_urls and l_clean and len(l_clean) > 2:
                seen_link_urls.add(l_url)
                extracted_links.append({"title": unescape(l_clean[:120]), "url": l_url})
                if len(extracted_links) >= 15:
                    break
        # Preserve code blocks cleanly
        clean = re.sub(r'<pre[^>]*>\s*<code[^>]*>([\s\S]*?)</code>\s*</pre>', r'\n```\n\1\n```\n', clean, flags=re.IGNORECASE)
        clean = re.sub(r'<pre[^>]*>([\s\S]*?)</pre>', r'\n```\n\1\n```\n', clean, flags=re.IGNORECASE)
        clean = re.sub(r'<code[^>]*>(.*?)</code>', r'`\1`', clean, flags=re.IGNORECASE | re.DOTALL)
        clean = re.sub(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', r'[\2](\1)', clean, flags=re.IGNORECASE | re.DOTALL)
        clean = re.sub(r'<h1[^>]*>(.*?)</h1>', r'\n# \1\n', clean, flags=re.IGNORECASE | re.DOTALL)
        clean = re.sub(r'<h2[^>]*>(.*?)</h2>', r'\n## \1\n', clean, flags=re.IGNORECASE | re.DOTALL)
        clean = re.sub(r'<h3[^>]*>(.*?)</h3>', r'\n### \1\n', clean, flags=re.IGNORECASE | re.DOTALL)
        clean = re.sub(r'<br\s*/?>', '\n', clean, flags=re.IGNORECASE)
        clean = re.sub(r'</p>', '\n\n', clean, flags=re.IGNORECASE)
        clean = re.sub(r'</li>', '\n', clean, flags=re.IGNORECASE)
        clean = re.sub(r'<[^>]+>', ' ', clean)
        lines = [line.strip() for line in clean.splitlines() if line.strip()]
        text = unescape("\n".join(lines))
        text = re.sub(r'\n{3,}', '\n\n', text).strip()
        if len(text) > max_chars:
            text = text[:max_chars] + f"\n\n[... Truncated at {max_chars} characters ...]"

        result_obj = {
            "success": True,
            "url": clean_url,
            "title": title,
            "length": len(text),
            "content": text,
            "links": extracted_links,
        }
        with _WEB_CACHE_LOCK:
            if len(_WEB_URL_CACHE) >= _WEB_URL_CACHE_MAX:
                _WEB_URL_CACHE.clear()
            _WEB_URL_CACHE[cache_key] = (time.time(), dict(result_obj))
        return result_obj
    except Exception as e:
        return {"success": False, "url": clean_url, "error": f"Failed to fetch URL: {str(e)}"}


def deep_research_web(
    topic: str,
    queries: Optional[List[str]] = None,
    max_sources: int = 5,
    follow_links: bool = True,
    max_chars_per_page: int = 4500,
) -> Dict[str, Any]:
    """
    Deep Web Research Engine: expands topic into targeted queries, searches concurrently,
    fetches primary technical documentation/pages (optionally following 1 hop of key sub-links),
    and returns a structured multi-source research dossier with citations.
    """
    from concurrent.futures import ThreadPoolExecutor

    clean_topic = (topic or "").strip()
    if not clean_topic and not queries:
        return {"success": False, "error": "Research topic or queries cannot be empty."}

    eff_queries: List[str] = []
    if isinstance(queries, list):
        eff_queries = [str(q).strip() for q in queries if str(q).strip()][:4]
    if not eff_queries:
        eff_queries = [
            clean_topic,
            f"{clean_topic} official documentation specification",
            f"{clean_topic} architecture best practices issues",
        ]

    search_hits: List[Dict[str, str]] = []
    seen_urls = set()
    with ThreadPoolExecutor(max_workers=min(4, len(eff_queries))) as pool:
        futures = [pool.submit(search_web, q, 5) for q in eff_queries]
        for fut in futures:
            try:
                res = fut.result()
                if isinstance(res, dict) and res.get("success"):
                    for item in res.get("results") or []:
                        u = str(item.get("url") or "").strip()
                        if u.startswith(("http://", "https://")) and u not in seen_urls:
                            seen_urls.add(u)
                            search_hits.append(item)
            except Exception:
                continue

    limit_sources = max(1, min(8, int(max_sources or 5)))
    target_hits = search_hits[:limit_sources]
    fetched_sources: List[Dict[str, Any]] = []
    follow_candidates: List[Dict[str, str]] = []

    if target_hits:
        with ThreadPoolExecutor(max_workers=min(5, len(target_hits))) as pool:
            fmap = {
                pool.submit(fetch_url, item["url"], max_chars_per_page): item
                for item in target_hits
            }
            for fut, orig in fmap.items():
                try:
                    page = fut.result()
                    if isinstance(page, dict) and page.get("success"):
                        fetched_sources.append({
                            "url": page.get("url", orig["url"]),
                            "title": page.get("title") or orig.get("title", ""),
                            "snippet": orig.get("snippet", ""),
                            "content": page.get("content", ""),
                            "links": page.get("links", [])[:8],
                        })
                        if follow_links:
                            orig_host = urllib.parse.urlparse(orig["url"]).netloc
                            for lnk in page.get("links", []):
                                lu = str(lnk.get("url") or "")
                                if lu and lu not in seen_urls and urllib.parse.urlparse(lu).netloc == orig_host:
                                    seen_urls.add(lu)
                                    follow_candidates.append(lnk)
                    else:
                        fetched_sources.append({
                            "url": orig["url"],
                            "title": orig.get("title", ""),
                            "snippet": orig.get("snippet", ""),
                            "content": orig.get("snippet", ""),
                            "fetch_error": page.get("error", "") if isinstance(page, dict) else "Fetch failed",
                        })
                except Exception:
                    continue

    # Optional 1-hop follow of primary same-domain reference links for deep exploration
    if follow_links and follow_candidates and len(fetched_sources) < limit_sources + 2:
        extra_targets = follow_candidates[:2]
        with ThreadPoolExecutor(max_workers=2) as pool:
            fmap2 = {pool.submit(fetch_url, lnk["url"], max_chars_per_page): lnk for lnk in extra_targets}
            for fut, lnk in fmap2.items():
                try:
                    page = fut.result()
                    if isinstance(page, dict) and page.get("success"):
                        fetched_sources.append({
                            "url": page.get("url", lnk["url"]),
                            "title": page.get("title") or lnk.get("title", ""),
                            "snippet": f"Referenced sub-page: {lnk.get('title', '')}",
                            "content": page.get("content", ""),
                        })
                except Exception:
                    continue

    # Deduplicate shared navigation/boilerplate paragraphs across crawled pages on the same site
    seen_paras = set()
    for src in fetched_sources:
        raw_c = str(src.get("content") or "")
        if "\n" not in raw_c:
            continue
        kept_blocks = []
        for blk in raw_c.split("\n\n"):
            norm_b = re.sub(r"\s+", " ", blk.strip()).lower()
            if len(norm_b) > 80 and norm_b in seen_paras:
                continue
            if len(norm_b) > 80:
                seen_paras.add(norm_b)
            kept_blocks.append(blk)
        src["content"] = "\n\n".join(kept_blocks)

    return {
        "success": True,
        "topic": clean_topic or eff_queries[0],
        "queries_executed": eff_queries,
        "search_candidates": len(search_hits),
        "sources_count": len(fetched_sources),
        "sources": fetched_sources,
    }


# Tool metadata definitions for Gemini Function Calling Schema
TOOL_DECLARATIONS = [
    {
        "name": "read_file",
        "description": "Reads lines from a file in the workspace with optional line offsets.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path (relative to workspace or absolute)."},
                "start_line": {"type": "integer", "description": "1-based starting line number."},
                "end_line": {"type": "integer", "description": "1-based ending line number."}
            },
            "required": ["path"]
        }
    },
    {
        "name": "make_directory",
        "description": "Creates a directory (folder) at the specified path (supports relative paths and absolute drive paths e.g. D:\\my_folder). Use immediately when asked to create a folder.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "The directory path to create (e.g. 'new_folder' or 'D:\\\\instagram ads toolls')."}
            },
            "required": ["path"]
        }
    },
    {
        "name": "write_file",
        "description": "Creates a new file or overwrites an existing file with the provided content.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Target file path."},
                "content": {"type": "string", "description": "Complete content to write."},
                "overwrite": {"type": "boolean", "description": "Whether to overwrite if file exists (default: true)."}
            },
            "required": ["path", "content"]
        }
    },
    {
        "name": "edit_file",
        "description": "Replaces an exact target text block with a replacement text block in a file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the file to modify."},
                "target_block": {"type": "string", "description": "Exact text substring to be replaced."},
                "replacement_block": {"type": "string", "description": "Replacement text string."},
                "replace_all": {"type": "boolean", "description": "Replace all identical occurrences if multiple exist (default: false)."}
            },
            "required": ["path", "target_block", "replacement_block"]
        }
    },
    {
        "name": "run_command",
        "description": "Executes a shell command (PowerShell on Windows, Bash on Unix) in the workspace directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The exact shell command line string to run."},
                "timeout_seconds": {"type": "integer", "description": "Maximum seconds to wait (default 60)."}
            },
            "required": ["command"]
        }
    },
    {
        "name": "execute_code",
        "description": "Polyglot runner: compiles and runs code directly in python, typescript, javascript, c, cpp, csharp, rust, go, java, php, ruby, lua, powershell, batch, or bash.",
        "parameters": {
            "type": "object",
            "properties": {
                "language": {"type": "string", "description": "Programming language: 'csharp', 'rust', 'go', 'java', 'typescript', 'python', 'javascript', 'c', 'cpp', 'powershell', 'batch', 'bash'."},
                "code": {"type": "string", "description": "Complete source code snippet to compile and execute."}
            },
            "required": ["language", "code"]
        }
    },
    {
        "name": "list_directory",
        "description": "Lists the directory structure up to a given depth.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path (defaults to root workspace '.')."},
                "max_depth": {"type": "integer", "description": "Maximum folder depth recursion (default 2)."}
            }
        }
    },
    {
        "name": "search_code",
        "description": "Fast workspace text search using native C engine or regex.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search pattern or string."},
                "path": {"type": "string", "description": "Subdirectory to search in."},
                "file_pattern": {"type": "string", "description": "Wildcard pattern e.g. '*.py', '*.js'."}
            },
            "required": ["query"]
        }
    },
    {
        "name": "get_repo_map",
        "description": "Returns an AST-indexed repository symbol map (classes, functions, methods) across the workspace.",
        "parameters": {
            "type": "object",
            "properties": {
                "max_chars": {"type": "integer", "description": "Maximum character budget for the map (default 3500)."}
            }
        }
    },
    {
        "name": "search_web",
        "description": "Searches the live web for technical documentation, library APIs, and problem solutions.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query keywords or problem description."},
                "max_results": {"type": "integer", "description": "Maximum number of results to return (default 5)."}
            },
            "required": ["query"]
        }
    },
    {
        "name": "fetch_url",
        "description": "Fetches web page content, stripping markup to extract clean technical documentation text and primary links.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "The HTTP or HTTPS URL to fetch."},
                "max_chars": {"type": "integer", "description": "Maximum characters to return (default 6000)."}
            },
            "required": ["url"]
        }
    },
    {
        "name": "deep_research_web",
        "description": "Runs deep multi-query web search, fetches top primary sources concurrently, follows key same-host reference links, and returns a structured citation dossier.",
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Research topic or question to investigate deeply."},
                "queries": {"type": "array", "items": {"type": "string"}, "description": "Optional explicit search queries (up to 4)."},
                "max_sources": {"type": "integer", "description": "Maximum primary sources to fetch (default 5, max 8)."},
                "follow_links": {"type": "boolean", "description": "Follow key documentation sub-links on fetched pages (default true)."}
            },
            "required": ["topic"]
        }
    },
    {
        "name": "generate_image",
        "description": "Generates or edits an image (UI mockup, app icon, logo, banner, illustration, or diagram) using Gemini Image models and saves it to the workspace.",
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Detailed visual prompt describing the image to generate or edit."},
                "output_path": {"type": "string", "description": "Relative workspace path where the image should be saved (e.g. 'assets/hero.png')."},
                "aspect_ratio": {"type": "string", "description": "Aspect ratio: '1:1', '16:9', '9:16', '4:3', '3:4', '3:2', '2:3', '21:9' (default '1:1')."},
                "image_size": {"type": "string", "description": "Resolution tier: '1K', '2K', or '4K' (default '1K')."},
                "model": {"type": "string", "description": "Optional image model: 'gemini-nano-banana-2.1' (default), 'gemini-3-pro-image', or 'gemini-3.1-flash-image'."},
                "reference_image_path": {"type": "string", "description": "Optional relative path to an existing workspace image to edit or use as reference."},
                "previous_interaction_id": {"type": "string", "description": "Optional interaction ID from a previous generate_image call for multi-turn image editing."}
            },
            "required": ["prompt", "output_path"]
        }
    }
]


def generate_image_asset(
    prompt: str,
    output_path: str,
    api_key: str,
    workspace_root: str = ".",
    aspect_ratio: str = "1:1",
    image_size: str = "1K",
    model: str = "gemini-nano-banana-2.1",
    reference_image_path: Optional[str] = None,
    previous_interaction_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Generates or edits an image via Gemini Nano Banana and saves it inside the workspace."""
    from ..providers.gemini_image import generate_gemini_image

    try:
        target = resolve_path(output_path, workspace_root, allow_absolute=False)
        ref_target: Optional[Path] = None
        if reference_image_path:
            ref_target = resolve_path(reference_image_path, workspace_root, allow_absolute=False)

        gen_res = generate_gemini_image(
            api_key=api_key,
            prompt=prompt,
            model=model,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            output_path=str(target),
            previous_interaction_id=previous_interaction_id,
            reference_image_path=ref_target,
        )
        if not gen_res.get("success"):
            return gen_res

        img_bytes = gen_res["image_bytes"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(img_bytes)

        root_resolved = Path(workspace_root).resolve()
        try:
            rel_path = str(target.relative_to(root_resolved)).replace("\\", "/")
        except ValueError:
            rel_path = output_path.replace("\\", "/")

        return {
            "success": True,
            "path": str(target),
            "relative_path": rel_path,
            "bytes_written": len(img_bytes),
            "mime_type": gen_res.get("mime_type", "image/png"),
            "model": gen_res.get("model", model),
            "aspect_ratio": gen_res.get("aspect_ratio", aspect_ratio),
            "image_size": gen_res.get("image_size", image_size),
            "interaction_id": gen_res.get("interaction_id"),
            "text": gen_res.get("text", ""),
            "message": f"Generated {rel_path} ({len(img_bytes)} bytes) using {gen_res.get('model', model)}",
        }
    except PermissionError as pe:
        return {"success": False, "error": str(pe)}
    except Exception as exc:
        return {"success": False, "error": f"Failed to generate image: {str(exc)}"}
