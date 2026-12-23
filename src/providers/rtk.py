"""
RTK Token Saver (Real Tool & Context Output Compressor).
Inspired by 9Router's RTK engine: strips ANSI escape codes, collapses duplicate
lines and verbose CLI outputs (git status/diff, directory listings, test logs),
and applies smart head+tail compaction to oversized tool outputs while recording
exact character and estimated token savings.
"""

import copy
import re
from typing import Any, Dict, List, Tuple

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
MULTI_BLANK_RE = re.compile(r"\n{3,}")
PROGRESS_CR_RE = re.compile(r"[^\r\n]*\r(?!\n)")


def _collapse_repeated_lines(text: str) -> str:
    lines = text.splitlines()
    if len(lines) < 6:
        return text

    out: List[str] = []
    prev_line: str | None = None
    repeat_count = 0

    def _flush_repeats():
        nonlocal repeat_count
        if repeat_count >= 2:
            out.append(f"... [RTK: repeated {repeat_count} more times]")
        elif repeat_count == 1 and prev_line is not None:
            out.append(prev_line)
        repeat_count = 0

    for line in lines:
        stripped = line.rstrip()
        if prev_line is not None and stripped == prev_line and stripped != "":
            repeat_count += 1
        else:
            _flush_repeats()
            out.append(stripped)
            prev_line = stripped

    _flush_repeats()
    return "\n".join(out)


def _compact_git_diff(text: str) -> str:
    """Trim redundant diff noise (index hashes, binary notices) while keeping hunks."""
    lines = text.splitlines()
    out: List[str] = []
    for line in lines:
        if line.startswith("index ") and ".." in line:
            continue
        out.append(line)
    return "\n".join(out)


def _compact_verbose_tree_or_logs(text: str) -> str:
    """Strip common noisy build/install/npm/pytest spinner lines."""
    lines = text.splitlines()
    if len(lines) < 25:
        return text
    out: List[str] = []
    skipped_noise = 0
    noise_re = re.compile(
        r"^(?:\s*(?:Downloading|Fetching|Unpacking|Extracting|Compiling|Collecting|Using cached)\s+.+|"
        r"\s*\[[=#>\-\.\s]{8,}\]\s*\d+%.*)$"
    )
    for line in lines:
        if noise_re.match(line):
            skipped_noise += 1
            continue
        if skipped_noise:
            out.append(f"... [RTK: compacted {skipped_noise} progress lines]")
            skipped_noise = 0
        out.append(line)
    if skipped_noise:
        out.append(f"... [RTK: compacted {skipped_noise} progress lines]")
    return "\n".join(out)


def _compact_test_runner_output(text: str) -> str:
    """Collapses passing test lines (`... ok`, `PASSED`) while keeping FAIL/ERROR tracebacks."""
    lines = text.splitlines()
    if len(lines) < 12:
        return text
    ok_re = re.compile(r"^(?:test_[\w.]+\s+\([^)]+\)\s+\.\.\.\s+ok|.*::[\w\[\].]+\s+PASSED(?:\s+\[.*\])?|✓\s+.+)$")
    ok_count = sum(1 for ln in lines if ok_re.match(ln.strip()))
    if ok_count < 6:
        return text
    out: List[str] = []
    skipped_ok = 0
    for ln in lines:
        if ok_re.match(ln.strip()):
            skipped_ok += 1
            continue
        if skipped_ok:
            out.append(f"... [RTK: {skipped_ok} passing test cases compacted]")
            skipped_ok = 0
        out.append(ln)
    if skipped_ok:
        out.append(f"... [RTK: {skipped_ok} passing test cases compacted]")
    return "\n".join(out)


def _compact_duplicate_tracebacks(text: str) -> str:
    """Deduplicates identical repeated Python/Node traceback blocks inside large error logs."""
    if "Traceback (most recent call last):" not in text:
        return text
    blocks = re.split(r"(?=Traceback \(most recent call last\):)", text)
    if len(blocks) < 3:
        return text
    seen = set()
    kept: List[str] = []
    skipped = 0
    for blk in blocks:
        sig = re.sub(r"\s+", " ", blk.strip())[:300]
        if blk.startswith("Traceback (most recent call last):") and sig in seen:
            skipped += 1
            continue
        if blk.startswith("Traceback (most recent call last):"):
            seen.add(sig)
        if skipped:
            kept.append(f"... [RTK: deduplicated {skipped} identical traceback(s)] ...\n")
            skipped = 0
        kept.append(blk)
    if skipped:
        kept.append(f"... [RTK: deduplicated {skipped} identical traceback(s)] ...\n")
    return "".join(kept)


def _compact_html_markup(text: str) -> str:
    """Strips redundant script/style/nav/footer blocks when raw HTML dominates output."""
    sample = text[:2000].lower()
    if sample.count("<") < 8 or ("<html" not in sample and "<div" not in sample and "<script" not in sample):
        return text
    stripped = re.sub(
        r"<(script|style|svg|noscript|nav|footer)[^>]*>[\s\S]*?</\1>",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    return re.sub(r"[ \t]{2,}", " ", stripped)


def compress_tool_output(
    text: str,
    tool_name: str = "",
    max_chars: int = 6000,
    min_compress_chars: int = 600,
) -> Tuple[str, Dict[str, int]]:
    """
    Compresses verbose tool output text without destroying essential structure.
    Returns (compressed_text, stats_dict).
    """
    if not isinstance(text, str):
        text = str(text or "")

    orig_len = len(text)
    if orig_len < min_compress_chars:
        return text, {
            "original_chars": orig_len,
            "compressed_chars": orig_len,
            "chars_saved": 0,
            "tokens_saved": 0,
            "compressed": 0,
        }

    cleaned = ANSI_ESCAPE_RE.sub("", text)
    cleaned = PROGRESS_CR_RE.sub("", cleaned)
    cleaned = "\n".join(line.rstrip() for line in cleaned.splitlines())
    cleaned = MULTI_BLANK_RE.sub("\n\n", cleaned)

    t_low = (tool_name or "").lower()
    if "diff" in cleaned[:400] or "git" in t_low:
        cleaned = _compact_git_diff(cleaned)

    if t_low not in ("read_file", "search_code", "edit_file", "write_file"):
        cleaned = _compact_html_markup(cleaned)
    cleaned = _compact_test_runner_output(cleaned)
    cleaned = _compact_duplicate_tracebacks(cleaned)
    cleaned = _compact_verbose_tree_or_logs(cleaned)
    cleaned = _collapse_repeated_lines(cleaned)
    cleaned = MULTI_BLANK_RE.sub("\n\n", cleaned).strip()

    eff_max = max(800, int(max_chars or 6000))
    if len(cleaned) > eff_max:
        # Preserve Python/TS symbol headers on oversized read_file output before truncating
        sym_banner = ""
        if t_low == "read_file":
            sym_lines = [
                ln.strip() for ln in cleaned.splitlines()
                if re.match(r"^\s*(?:\d+:\s*)?(?:class |def |async def |export (?:async )?function |interface |type )", ln)
            ][:14]
            if sym_lines:
                sym_banner = "[RTK File Skeleton]\n" + "\n".join(sym_lines) + "\n\n"
                max_banner = int(eff_max * 0.25)
                if len(sym_banner) > max_banner:
                    sym_banner = sym_banner[:max_banner].rsplit("\n", 1)[0] + "\n\n"
        budget = max(400, eff_max - len(sym_banner) - 96)
        head_len = int(budget * 0.62)
        tail_len = int(budget * 0.34)
        head_slice = cleaned[:head_len]
        if "\n" in head_slice:
            head_slice = head_slice.rsplit("\n", 1)[0]
        tail_slice = cleaned[-tail_len:] if tail_len > 0 else ""
        if "\n" in tail_slice:
            tail_slice = tail_slice.split("\n", 1)[1]
        omitted_chars = max(0, len(cleaned) - len(head_slice) - len(tail_slice))
        omitted_tokens = max(1, omitted_chars // 4)
        marker = f"\n\n... [RTK: omitted {omitted_chars} chars (~{omitted_tokens} tokens)] ...\n\n"
        cleaned = sym_banner + head_slice.rstrip() + marker + tail_slice.lstrip()

    comp_len = len(cleaned)
    if comp_len >= orig_len:
        return text, {
            "original_chars": orig_len,
            "compressed_chars": orig_len,
            "chars_saved": 0,
            "tokens_saved": 0,
            "compressed": 0,
        }

    chars_saved = orig_len - comp_len
    return cleaned, {
        "original_chars": orig_len,
        "compressed_chars": comp_len,
        "chars_saved": chars_saved,
        "tokens_saved": max(1, chars_saved // 4) if chars_saved >= 4 else 0,
        "compressed": 1,
    }


def apply_rtk_to_contents(
    contents: List[Dict[str, Any]],
    max_chars: int = 6000,
    min_compress_chars: int = 600,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """
    Applies RTK compression non-destructively to tool outputs inside Gemini-style
    `contents` messages (`functionResponse` parts and large tool log blocks).
    """
    stats = {
        "original_chars": 0,
        "compressed_chars": 0,
        "chars_saved": 0,
        "tokens_saved": 0,
        "items_compressed": 0,
    }
    if not contents:
        return contents, stats

    eff_min = max(120, int(min_compress_chars or 600))

    def _compress_dict_fields(d: Dict[str, Any], tool_name: str, depth: int = 0):
        for field in ("output", "content", "stdout", "stderr", "result", "diff", "tree_text", "tree", "matches", "files"):
            val = d.get(field)
            if isinstance(val, str) and len(val) >= eff_min:
                comp_val, item_st = compress_tool_output(
                    val, tool_name=tool_name, max_chars=max_chars, min_compress_chars=eff_min
                )
                stats["original_chars"] += item_st["original_chars"]
                stats["compressed_chars"] += item_st["compressed_chars"]
                if item_st["chars_saved"] > 0:
                    d[field] = comp_val
                    stats["chars_saved"] += item_st["chars_saved"]
                    stats["tokens_saved"] += item_st["tokens_saved"]
                    stats["items_compressed"] += 1
            elif isinstance(val, list) and len(val) > 25 and depth < 2:
                serialized = json.dumps(val, ensure_ascii=False, default=str)
                if len(serialized) >= eff_min:
                    orig_l = len(serialized)
                    kept_head = val[:15]
                    kept_tail = val[-5:]
                    d[field] = kept_head + [{"rtk_omitted_items": len(val) - 20}] + kept_tail
                    new_l = len(json.dumps(d[field], ensure_ascii=False, default=str))
                    saved = max(0, orig_l - new_l)
                    stats["original_chars"] += orig_l
                    stats["compressed_chars"] += new_l
                    if saved > 0:
                        stats["chars_saved"] += saved
                        stats["tokens_saved"] += max(1, saved // 4)
                        stats["items_compressed"] += 1
            elif isinstance(val, dict) and depth < 2:
                _compress_dict_fields(val, tool_name, depth + 1)

    has_compressible = any(
        isinstance(p, dict) and (
            "functionResponse" in p
            or (msg.get("role") == "user" and isinstance(p.get("text"), str) and len(p["text"]) >= max(eff_min, max_chars * 2))
        )
        for msg in contents
        if isinstance(msg, dict)
        for p in (msg.get("parts") or [])
    )
    if not has_compressible:
        return contents, stats

    cloned = copy.deepcopy(contents)
    for msg in cloned:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        parts = msg.get("parts")
        if not isinstance(parts, list):
            continue
        for p in parts:
            if not isinstance(p, dict):
                continue
            if role == "user" and "text" in p and isinstance(p["text"], str) and len(p["text"]) >= max(eff_min, max_chars * 2):
                comp_u, u_st = compress_tool_output(
                    p["text"], tool_name="user_log", max_chars=max(max_chars, 8000), min_compress_chars=eff_min
                )
                stats["original_chars"] += u_st["original_chars"]
                stats["compressed_chars"] += u_st["compressed_chars"]
                if u_st["chars_saved"] > 0:
                    p["text"] = comp_u
                    stats["chars_saved"] += u_st["chars_saved"]
                    stats["tokens_saved"] += u_st["tokens_saved"]
                    stats["items_compressed"] += 1
            elif "functionResponse" in p and isinstance(p["functionResponse"], dict):
                fr = p["functionResponse"]
                tool_name = str(fr.get("name") or "")
                resp = fr.get("response")
                if isinstance(resp, dict):
                    _compress_dict_fields(resp, tool_name, 0)
                elif isinstance(resp, str) and len(resp) >= eff_min:
                    comp_val, item_st = compress_tool_output(
                        resp, tool_name=tool_name, max_chars=max_chars, min_compress_chars=eff_min
                    )
                    stats["original_chars"] += item_st["original_chars"]
                    stats["compressed_chars"] += item_st["compressed_chars"]
                    if item_st["chars_saved"] > 0:
                        fr["response"] = comp_val
                        stats["chars_saved"] += item_st["chars_saved"]
                        stats["tokens_saved"] += item_st["tokens_saved"]
                        stats["items_compressed"] += 1

    return cloned, stats
