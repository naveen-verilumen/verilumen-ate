"""
Pre-push & SDLC verification check for Verilumen ATE.

Run before opening a PR or pushing:
  python scripts/pre_push_check.py
"""

from __future__ import annotations

import json
import py_compile
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CORE_PYTHON_FILES = [
    "run_suite.py",
    "unified_backend.py",
    "verilumen_secrets.py",
    "mcp_server.py",
    "mcp_router.py",
    "mcp_schemas.py",
    "mcp_prompts.py",
    "mcp_jobs.py",
    "tools/ate_frontend/ate_backend.py",
    "desktop/supervisor.py",
    "scripts/smoke_unified_mcp.py",
]

FORBIDDEN_TRACKED_RE = re.compile(
    r"(^|/)\.env$|(^|/)\.env\.local$|(^|/)mcp_config\.json$|(^|/)\.(cursor|verilumen)/|\.db$|\.db-wal$|\.db-shm$"
)


def main() -> int:
    errors: list[str] = []

    # 1. Version consistency across desktop/package.json, version.json, frontend src/version.json
    try:
        dp = json.loads((ROOT / "desktop" / "package.json").read_text(encoding="utf-8-sig"))["version"]
        rv = json.loads((ROOT / "version.json").read_text(encoding="utf-8-sig"))["version"]
        fv = json.loads(
            (ROOT / "tools" / "ate_frontend" / "src" / "version.json").read_text(encoding="utf-8-sig")
        )["version"]
        if not (dp == rv == fv):
            errors.append(f"Version mismatch: desktop={dp}, root={rv}, frontend={fv}")
        else:
            print(f"[OK] Version synced across all manifests: v{dp}")
    except Exception as exc:
        errors.append(f"Failed reading version files: {exc}")

    # 2. Git hygiene checks (no 160000 gitlinks, no tracked secrets/DBs, no >50MB blobs)
    stage = subprocess.run(
        ["git", "ls-files", "--stage"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()

    gitlinks = [line for line in stage if line.startswith("160000 ")]
    if gitlinks and not (ROOT / ".gitmodules").is_file():
        errors.append(f"Broken 160000 gitlinks without .gitmodules: {gitlinks}")
    else:
        print("[OK] No broken submodule gitlinks")

    tracked = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()

    for rel in tracked:
        if FORBIDDEN_TRACKED_RE.search(rel):
            errors.append(f"Forbidden secret or DB file tracked in Git: {rel}")
        p = ROOT / rel
        if p.is_file():
            sz = p.stat().st_size
            if sz > 52_428_800 and rel != "Launch_Verilumen_Suite.exe":
                errors.append(f"Tracked file exceeds 50 MB ({sz / 1_048_576:.1f} MB): {rel}")

    print("[OK] Git secret, DB, and file-size check passed")

    # 3. Core Python syntax compile check
    py_targets = [ROOT / p for p in CORE_PYTHON_FILES]
    for pkg in ("verilumen_db", "verilumen_spa"):
        py_targets.extend(sorted((ROOT / "packages" / pkg).glob("*.py")))

    for path in py_targets:
        if not path.is_file():
            errors.append(f"Missing expected Python file: {path}")
            continue
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as exc:
            errors.append(f"Syntax error in {path}: {exc}")

    print(f"[OK] Compiled {len(py_targets)} core Python modules")

    # 4. Verify Log Analyzer suite-integration invariants stay intact
    la_app = ROOT / "log analyzer" / "log analyzer" / "adaptive_scan_agent" / "src" / "api" / "app.py"
    if la_app.is_file():
        src = la_app.read_text(encoding="utf-8", errors="replace")
        for marker in ("mount_spa", "allow_dashboard_iframe", "frame-ancestors"):
            if marker not in src:
                errors.append(f"Log Analyzer {la_app.name} missing required suite marker: {marker}")
        print("[OK] Log Analyzer iframe/SPA integration intact")

    if errors:
        print("\nFAILED pre-push checks:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("\nAll pre-push checks passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
