"""
M1.4 - Regenerate the sample workbooks and prove they match the committed ones.
Runs OUTSIDE the app (it is not part of the runtime path).

    python scripts/regenerate_data.py                         # 05 and 06 only
    python scripts/regenerate_data.py --brief PATH/LoadBoard_Brief.xlsx --tester-script PATH/make_tester_data.py

Everything is written to a temporary folder; the committed files in app/data are never overwritten.
Exit code 0 = all regenerated files reproduce the committed ones, 1 = differences found.
"""
import argparse
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.engine.workbook_compare import compare_workbooks  # noqa: E402


def find_data_dir() -> Path:
    for p in (ROOT / "app" / "data", ROOT / "data"):
        if (p / "Tester_Dataset.xlsx").exists():
            return p
    raise SystemExit("data folder not found (looked in app/data and data)")


def find_script(name: str) -> Path:
    for p in (ROOT / "scripts" / name, ROOT / name, ROOT / "app" / "engine" / name):
        if p.exists():
            return p
    raise SystemExit(f"{name} not found (looked in scripts/, the project root and app/engine/)")


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def regenerate_board_files(data: Path, tmp: Path) -> dict:
    mod = load_module(find_script("make_board_inputs.py"))
    mod.board_inputs(str(tmp / "05_Board_Inputs.xlsx"))
    mod.past_boards(str(tmp / "06_Past_Boards.xlsx"))
    return {f: compare_workbooks(tmp / f, data / f) for f in ("05_Board_Inputs.xlsx", "06_Past_Boards.xlsx")}


def regenerate_tester_files(data: Path, tmp: Path, script: Path, brief: Path) -> dict:
    out = tmp / "tester"
    out.mkdir()
    r = subprocess.run([sys.executable, str(script), str(brief.parent), str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        return {"make_tester_data.py": [f"script failed: {r.stderr.strip()[-300:]}"]}
    return {f: (compare_workbooks(out / f, data / f) if (out / f).exists() else [f"{f} was not produced"])
            for f in ("Tester_Dataset.xlsx", "Tester_Results.xlsx")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--brief", type=Path, help="LoadBoard_Brief.xlsx (needed only for the tester workbooks)")
    ap.add_argument("--tester-script", type=Path, help="make_tester_data.py")
    a = ap.parse_args(argv)
    data = find_data_dir()
    results = {}
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        results.update(regenerate_board_files(data, tmp))
        if a.brief and a.tester_script:
            results.update(regenerate_tester_files(data, tmp, a.tester_script, a.brief))
        else:
            print("(tester workbooks skipped: pass --brief and --tester-script to check them too)")
    bad = 0
    for f, d in results.items():
        print(("OK    " if not d else "DIFF  ") + f)
        for line in d[:10]:
            print("      " + line)
        bad += bool(d)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
