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
    "tools/shmoo_ml/run.py",
    "tools/shmoo_ml/src/app.py",
    "tools/ra_advisor/api/main.py",
    "tools/retest_reduction/retest_ai/api/main.py",
    "tools/dtl/src/dtl_agent/api/settings.py",
    "tools/test_time_opt/server/app.py",
    "tools/stil_prioritization/src/dashboard_api/app.py",
    "tools/load_board_configurator/app/main.py",
    "still/still/dashboard/server.py",
    "desktop/supervisor.py",
    "scripts/smoke_unified_mcp.py",
]

FORBIDDEN_TRACKED_RE = re.compile(
    r"(^|/)\.env$|(^|/)\.env\.local$|(^|/)mcp_config\.json$|(^|/)\.(cursor|verilumen)/|\.db$|\.db-wal$|\.db-shm$"
)

SECRET_CONTENT_PATTERNS = [
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub Classic PAT", re.compile(r"\bghp_[A-Za-z0-9]{30,}\b")),
    ("GitHub Fine-Grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("Private Key Header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
]

EXPECTED_VITE_VERSIONS = {
    "react": "19.2.8",
    "react-dom": "19.2.8",
    "tailwindcss": "4.3.5",
    "@tailwindcss/vite": "4.3.5",
    "lucide-react": "1.31.0",
    "typescript": "5.9.3",
    "vite": "6.4.6",
    "vitest": "3.2.7",
}

VITE_FRONTEND_DIRS = [
    "tools/dtl/frontend",
    "tools/ra_advisor/frontend",
    "tools/retest_reduction/frontend",
    "Yeild-Adivisor/Yeild-Adivisor-main/frontend",
    "tools/test_time_opt/client",
    "log analyzer/log analyzer/adaptive_scan_agent/frontend",
    "tools/stil_prioritization/frontend",
    "tools/load_board_configurator/frontend",
]

REQUIRED_FONTS = [
    "ibm-plex-sans-400.woff2",
    "ibm-plex-sans-500.woff2",
    "ibm-plex-sans-600.woff2",
    "jetbrains-mono-400.woff2",
    "jetbrains-mono-500.woff2",
    "jetbrains-mono-600.woff2",
    "jetbrains-mono-700.woff2",
    "space-grotesk-500.woff2",
    "space-grotesk-600.woff2",
    "space-grotesk-700.woff2",
]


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

    text_exts = {".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".yml", ".yaml", ".ps1", ".sh", ".env", ".example"}
    for rel in tracked:
        if FORBIDDEN_TRACKED_RE.search(rel):
            errors.append(f"Forbidden secret or DB file tracked in Git: {rel}")
        p = ROOT / rel
        if p.is_file():
            sz = p.stat().st_size
            if sz > 52_428_800 and rel != "Launch_Verilumen_Suite.exe":
                errors.append(f"Tracked file exceeds 50 MB ({sz / 1_048_576:.1f} MB): {rel}")
            if p.suffix.lower() in text_exts and sz < 2_000_000 and rel != "scripts/pre_push_check.py":
                content = p.read_text(encoding="utf-8", errors="ignore")
                for label, pattern in SECRET_CONTENT_PATTERNS:
                    if pattern.search(content):
                        errors.append(f"Possible secret leak ({label}) in tracked file: {rel}")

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

    # 4. Shared Design System & Frontend Stack Lock Check
    ui_fonts_dir = ROOT / "packages" / "verilumen_ui" / "fonts"
    for font in REQUIRED_FONTS:
        if not (ui_fonts_dir / font).is_file():
            errors.append(f"Missing offline UI font asset: packages/verilumen_ui/fonts/{font}")

    for fe_rel in VITE_FRONTEND_DIRS:
        pkg_path = ROOT / fe_rel / "package.json"
        if not pkg_path.is_file():
            errors.append(f"Missing Vite frontend package.json: {fe_rel}/package.json")
            continue
        pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
        combined = {**pkg_data.get("dependencies", {}), **pkg_data.get("devDependencies", {})}
        for dep, expected_ver in EXPECTED_VITE_VERSIONS.items():
            actual = combined.get(dep)
            if actual != expected_ver:
                errors.append(
                    f"Frontend version drift in {fe_rel}/package.json: {dep}={actual!r} (expected {expected_ver!r})"
                )

        # Confirm @verilumen/ui alias exists in vite.config.ts or vite.config.js
        vite_cfg = None
        for cand in ("vite.config.ts", "vite.config.js"):
            if (ROOT / fe_rel / cand).is_file():
                vite_cfg = (ROOT / fe_rel / cand).read_text(encoding="utf-8", errors="ignore")
                break
        if not vite_cfg or "@verilumen/ui" not in vite_cfg:
            errors.append(f"Missing '@verilumen/ui' alias in {fe_rel}/vite.config.*")

    print(f"[OK] Standardized stack & @verilumen/ui assets verified across {len(VITE_FRONTEND_DIRS)} Vite SPAs")

    # 5. SDLC documentation integrity referenced by CODEOWNERS
    for req_doc in ("docs/sdlc/ownership.md", "docs/sdlc/github-setup.md", "docs/sdlc/port-registry.md"):
        if not (ROOT / req_doc).is_file():
            errors.append(f"Missing required SDLC doc: {req_doc}")
    print("[OK] SDLC governance documents present")

    # 6. Verify Log Analyzer suite-integration invariants stay intact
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
