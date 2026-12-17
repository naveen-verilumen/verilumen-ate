"""Build a clean zip of the project for sharing.

Run from the project folder (the one that contains app/, frontend/, tests/):
    python scripts/make_share_zip.py
Result: LBC_share.zip next to the project folder, plus a printed summary.
It leaves out caches, backups, node_modules, build output and zips, and warns about big files or secrets.
"""
import os, re, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT.parent / "LBC_share.zip"
SKIP_DIRS = {"__pycache__", "node_modules", "dist", ".git", ".venv", "venv", ".pytest_cache", "backups",
             "_prepared_not_applied", "m15_out", ".idea", ".vscode"}
SKIP_SUFFIX = (".pyc", ".bak", ".zip", ".log", ".m5_backup")
SKIP_NAMES = {".env", ".DS_Store"}
SECRET = re.compile(r"(api[_-]?key|secret|password|token)\s*[:=]\s*['\"][^'\"]{8,}", re.I)
BIG = 5 * 1024 * 1024

files, skipped, warnings = [], 0, []
for dirpath, dirs, names in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
    for n in names:
        p = Path(dirpath) / n
        if n in SKIP_NAMES or n.endswith(SKIP_SUFFIX) or ".before_" in n or ".m7_preintegration" in n:
            skipped += 1
            continue
        if p.stat().st_size > BIG:
            warnings.append(f"BIG FILE (over 5 MB), skipped: {p.relative_to(ROOT)}")
            continue
        if p.suffix in {".py", ".ts", ".tsx", ".json", ".md", ".txt", ".toml", ".yml", ".yaml"} and n != "package-lock.json":
            try:
                if SECRET.search(p.read_text(errors="ignore")):
                    warnings.append(f"POSSIBLE SECRET in {p.relative_to(ROOT)} - check before sharing")
            except OSError:
                pass
        files.append(p)

with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
    for p in files:
        z.write(p, Path(ROOT.name) / p.relative_to(ROOT))

print(f"Wrote {OUT}  ({OUT.stat().st_size/1024:.0f} KB, {len(files)} files, {skipped} backup/cache files left out)")
must = ["README.md", "requirements.txt", "app/main.py", "frontend/package.json", "frontend/package-lock.json", "app/data/Tester_Dataset.xlsx"]
for m in must:
    if not (ROOT / m).exists():
        warnings.append(f"MISSING expected file: {m}")
for w in warnings:
    print("WARNING:", w)
if not warnings:
    print("No warnings.")
sys.exit(1 if any(w.startswith(("POSSIBLE", "MISSING")) for w in warnings) else 0)
