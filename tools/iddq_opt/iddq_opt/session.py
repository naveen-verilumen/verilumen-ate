"""Uploaded data held in memory only; cleared on restart or reset."""
import io
from pathlib import Path

import pandas as pd

from . import config as C
from . import hardware, upload

CURVE = ["ecid", "t_ms", "measured_ua", "range_change"]
active: dict = {}
DEMO_FILE = Path(__file__).resolve().parents[1] / "demo" / "demo_data.xlsx"
DEMO_NAME = "demo data (synthetic)"


def load_demo() -> None:
    """Show synthetic demo data until the person uploads a file."""
    if DEMO_FILE.exists():
        active.clear()
        load(DEMO_FILE.read_bytes(), DEMO_FILE.name, C.DELTA_LIMIT_UA)
        active.update(demo=True, name=DEMO_NAME, sources={k: DEMO_NAME for k in active["sources"]})


def _frames(raw: bytes, name: str) -> list:
    if name.lower().endswith(".xlsx"):
        book = pd.ExcelFile(io.BytesIO(raw))
        names = [n for n in book.sheet_names if n in ("die_vectors", "settle_curves", "mode_register", "WaferSort_Datalog")]
        frames = [book.parse(n) for n in names or book.sheet_names[:1]]
    else:
        frames = [upload._read(raw, name)]
    for f in frames:
        f.columns = [str(c).strip().lower() for c in f.columns]
    return frames


def load(raw: bytes, name: str, delta_limit_ua: float, add: bool = False) -> dict:
    add = add and not active.get("demo")  # an upload never mixes with demo data
    sheets = hardware.read_sheets(raw, name)
    frames = _frames(raw, name)
    if set(sheets) - {"die_vectors", "settle_curves"}:
        frames = [f for f in frames if set(CURVE) <= set(f.columns) or {"ecid", "power_down_ok"} <= set(f.columns) or ("iddq_ua" in f.columns and ("vector_id" in f.columns or "n_readings" not in f.columns) and "iddq_25_ua" not in f.columns)]
    curves = next((f for f in frames if set(CURVE) <= set(f.columns)), None)
    frames = [f for f in frames if len(f)]  # empty template sheets
    curves = next((f for f in frames if set(CURVE) <= set(f.columns)), None)
    readings = next((f for f in frames if "iddq_ua" in f.columns), None)
    if curves is not None:
        curves = curves[CURVE].copy()
        for c in ("t_ms", "measured_ua"):
            curves[c] = pd.to_numeric(curves[c], errors="coerce")
        curves["range_change"] = curves.range_change.astype(str).str.strip().str.lower().isin(["true", "1", "1.0", "yes"])
        curves["ecid"] = curves.ecid.astype(str).str.strip()
        curves = curves.dropna()
        if curves.empty:
            raise ValueError("The settle curve data has no usable rows.")
    if readings is None and curves is None and not sheets:
        raise ValueError("Needed: ecid, vector_id, iddq_ua for readings, or ecid, t_ms, measured_ua, range_change for curves.")
    result = {"source": "uploaded", "file": name, "dies": 0, "median_max_ua": None, "notes": [], "rows": [],
              "counts": {"Fail": 0, "Check data": 0, "Not judged": 0, "Pass": 0}}
    vectors = None
    if readings is not None:
        result = upload.screen_file(raw, name, delta_limit_ua, max_rows=None)
        if "vector_id" in readings.columns:
            vectors = readings.copy()
            vectors["ecid"] = vectors.ecid.astype(str).str.strip()
            vectors["vector_id"] = vectors.vector_id.astype(str).str.strip().str.upper().str.replace(r"\\.0$", "", regex=True)
    old = dict(active) if add else {}
    active.clear()
    active.update(sheets=sheets, name=name, vectors=vectors, curves=curves, rows=result["rows"] if vectors is not None else None)
    active["sources"] = {**old.get("sources", {}), **{k: name for k in sheets}}
    if add and old:  # keep what was loaded before, replace only what this file contains
        active["sheets"] = {**old["sheets"], **sheets}
        for key in ("vectors", "curves", "rows"):
            if active[key] is None:
                active[key] = old[key]
        active["name"] = name if old["name"] == name else f"{old['name']} + {name}"
    apply_mode_check(result)
    result["sheets"] = sorted(sheets)
    used = [t for t, ok in (("Vectors and dies, Delta-IDDQ", vectors is not None), ("Settle detection", curves is not None)) if ok]
    notes = result["notes"] + [f"Now used by: {', '.join(used)}." if used else "No readings or settle curves found in this file."]
    return {**result, "notes": notes, "rows": result["rows"][:upload.MAX_ROWS]}


def apply_mode_check(result: dict) -> None:
    """Fail every die whose block stayed powered (I6), using the mode_register loaded so far."""
    mode, rows = active["sheets"].get("mode_register"), active["rows"]
    if mode is None or not rows:
        return
    off = set(mode[~mode.power_down_ok].ecid)
    for r in rows:
        if r["ecid"] in off:
            r["result"], r["reason"] = "Fail", "IDDQ-mode check failed (I6)"
    order = {"Fail": 0, "Check data": 1, "Not judged": 2, "Pass": 3}
    rows.sort(key=lambda r: order[r["result"]])
    if result["rows"]:
        result["rows"], result["counts"] = rows, {k: sum(r["result"] == k for r in rows) for k in order}


def source() -> dict:
    return {"file": active.get("name"), "demo": bool(active.get("demo")), "vectors": active.get("vectors") is not None, "curves": active.get("curves") is not None}
