"""
Verify and optionally build native polyglot helper binaries (`fast_search` and `diff_engine`).
Detects source-vs-binary drift when C/Rust sources are newer than prebuilt binaries.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Any, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT_DIR / "bin"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def inspect_native_binaries() -> Dict[str, Any]:
    """Return freshness status for native C search binary."""
    ext = ".exe" if os.name == "nt" else ""
    specs = [
        {
            "name": "fast_search",
            "source": ROOT_DIR / "src" / "polyglot" / "native_search.c",
            "binary": BIN_DIR / f"fast_search{ext}",
            "compiler": "gcc",
        },
    ]

    entries: Dict[str, Dict[str, Any]] = {}
    all_fresh = True
    for spec in specs:
        src_p: Path = spec["source"]
        bin_p: Path = spec["binary"]
        src_exists = src_p.is_file()
        bin_exists = bin_p.is_file()
        compiler_bin = shutil.which(spec["compiler"])
        stale = False
        if src_exists and bin_exists:
            stale = src_p.stat().st_mtime > bin_p.stat().st_mtime
        elif src_exists and not bin_exists:
            stale = True

        if stale or not bin_exists:
            all_fresh = False

        entries[spec["name"]] = {
            "source": str(src_p),
            "binary": str(bin_p),
            "source_exists": src_exists,
            "binary_exists": bin_exists,
            "stale": stale,
            "compiler": spec["compiler"],
            "compiler_available": bool(compiler_bin),
            "source_sha256": _sha256_file(src_p) if src_exists else None,
            "binary_sha256": _sha256_file(bin_p) if bin_exists else None,
        }

    return {"all_fresh": all_fresh, "binaries": entries}


def build_stale_binaries(force: bool = False) -> Dict[str, Any]:
    """Compile any missing or stale native binaries if their compiler is installed."""
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    status = inspect_native_binaries()
    built: Dict[str, Dict[str, Any]] = {}

    for name, info in status["binaries"].items():
        if not info["source_exists"]:
            built[name] = {"status": "skipped", "reason": "source_missing"}
            continue
        if not force and info["binary_exists"] and not info["stale"]:
            built[name] = {"status": "up_to_date"}
            continue
        compiler = info["compiler"]
        compiler_path: Optional[str] = shutil.which(compiler)
        if not compiler_path:
            built[name] = {"status": "skipped", "reason": f"{compiler}_not_installed"}
            continue

        cmd = (
            [compiler_path, "-O3", "-Wall", info["source"], "-o", info["binary"]]
            if compiler == "gcc"
            else [compiler_path, "-O", info["source"], "-o", info["binary"]]
        )
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
        built[name] = {
            "status": "built" if proc.returncode == 0 else "failed",
            "returncode": proc.returncode,
            "stderr": (proc.stderr or "")[:400],
        }

    return {"before": status, "actions": built, "after": inspect_native_binaries()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check or build GemCode native C binary")
    parser.add_argument("--build", action="store_true", help="Compile stale/missing binaries if compiler is installed")
    parser.add_argument("--force", action="store_true", help="Rebuild even if binary is up to date")
    parser.add_argument("--strict", action="store_true", help="Return non-zero exit code if any binary is missing or stale")
    args = parser.parse_args()

    out = build_stale_binaries(force=args.force) if args.build else inspect_native_binaries()
    print(json.dumps(out, indent=2))
    if args.build:
        actions = out.get("actions", {})
        if any(v.get("status") == "failed" for v in actions.values()):
            return 1
        if args.strict and not out.get("after", {}).get("all_fresh", False):
            return 1
    elif args.strict and not out.get("all_fresh", False):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
