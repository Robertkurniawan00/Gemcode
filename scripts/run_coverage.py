"""
Stdlib-only Test Coverage Reporter for GemCode IDE.
Uses Python's built-in `trace` module so no third-party `coverage`/`pytest-cov`
dependency is required. Run: `python scripts/run_coverage.py`.
"""

import ast
import os
import sys
import tempfile
import trace
import unittest
from pathlib import Path
from typing import Dict, Set

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
SKIP_FILES = {"skill_catalog.py"}


def _executable_lines(py_path: Path) -> Set[int]:
    """Return statement line numbers in a Python source file."""
    source = py_path.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(source, filename=str(py_path))
    lines: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.stmt) and not isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)):
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                continue
            lineno = getattr(node, "lineno", None)
            if lineno:
                lines.add(lineno)
    return lines


def main() -> int:
    os.chdir(ROOT_DIR)
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))

    tmp_profile = tempfile.TemporaryDirectory(prefix="gemcode_cov_")
    orig_userprofile = os.environ.get("USERPROFILE")
    os.environ["USERPROFILE"] = tmp_profile.name

    tracer = trace.Trace(count=True, trace=False)
    try:
        suite = unittest.defaultTestLoader.discover(str(ROOT_DIR / "tests"))
        runner = unittest.TextTestRunner(verbosity=1)
        result = tracer.runfunc(runner.run, suite)
    finally:
        if orig_userprofile is None:
            os.environ.pop("USERPROFILE", None)
        else:
            os.environ["USERPROFILE"] = orig_userprofile
        tmp_profile.cleanup()

    results = tracer.results()
    hits_by_file: Dict[Path, Set[int]] = {}
    for (filename, lineno), count in results.counts.items():
        if count <= 0:
            continue
        p = Path(filename).resolve()
        if SRC_DIR.resolve() not in p.parents:
            continue
        hits_by_file.setdefault(p, set()).add(lineno)

    rows = []
    total_exec = 0
    total_hit = 0
    for py_file in sorted(SRC_DIR.rglob("*.py")):
        if py_file.name in SKIP_FILES:
            continue
        exec_lines = _executable_lines(py_file)
        if not exec_lines:
            continue
        hit_lines = exec_lines & hits_by_file.get(py_file.resolve(), set())
        pct = (len(hit_lines) / len(exec_lines)) * 100.0
        rel = str(py_file.relative_to(ROOT_DIR)).replace("\\", "/")
        rows.append((pct, len(hit_lines), len(exec_lines), rel))
        total_exec += len(exec_lines)
        total_hit += len(hit_lines)

    rows.sort(key=lambda r: r[0])
    print("\n=== Stdlib Trace Coverage Summary (src/, excl. skill_catalog.py) ===")
    for pct, hit, total, rel in rows:
        print(f"  {pct:5.1f}%  ({hit:4d}/{total:4d})  {rel}")
    overall = (total_hit / total_exec * 100.0) if total_exec else 0.0
    print(f"----------------------------------------------------------------")
    print(f"  {overall:5.1f}%  ({total_hit:4d}/{total_exec:4d})  TOTAL")
    print("  Note: stdlib trace counts the main test thread only; background HTTP handler threads are not included.")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
