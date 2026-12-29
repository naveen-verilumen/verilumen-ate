"""Screen an uploaded IDDQ file. Nothing is saved; results are only returned to the caller."""
import io

import pandas as pd

from . import config as C

NEW = ["1", "2", "R1", "R2"]
MAX_ROWS = 2000


def _read(raw: bytes, name: str) -> pd.DataFrame:
    if name.lower().endswith(".csv"):
        return pd.read_csv(io.BytesIO(raw), dtype=str, encoding="utf-8-sig")
    if name.lower().endswith(".xlsx"):
        book = pd.ExcelFile(io.BytesIO(raw))
        sheet = next((n for n in ("die_vectors", "WaferSort_Datalog") if n in book.sheet_names), book.sheet_names[0])
        return book.parse(sheet, dtype=str)
    raise ValueError("Upload a .csv or .xlsx file.")


def screen_file(raw: bytes, name: str, delta_limit_ua: float = C.DELTA_LIMIT_UA, max_rows: int | None = MAX_ROWS) -> dict:
    df = _read(raw, name)
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in ("ecid", "iddq_ua") if c not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}. Needed: ecid, iddq_ua, and vector_id for delta-IDDQ.")
    df = df[df.ecid.notna()].copy()
    if df.empty:
        raise ValueError("The file has no die rows.")
    df["ecid"] = df.ecid.astype(str).str.strip()
    df["value"] = pd.to_numeric(df.iddq_ua, errors="coerce")
    df.loc[~((df.value > 0) & (df.value < float("inf"))), "value"] = float("nan")

    by_vector = "vector_id" in df.columns
    notes = []
    judge = True
    if "temp_c" in df.columns:
        temp = pd.to_numeric(df.temp_c, errors="coerce").median()
        if temp > 30:
            judge = False
            notes.append(f"Data is at {temp:g} °C. The {C.ABS_LIMIT_UA:g} µA limit is for 25 °C, so pass/fail is not judged.")
    if by_vector:
        df["vector_id"] = df.vector_id.astype(str).str.strip().str.upper().str.replace(r"\.0$", "", regex=True)
        if df.duplicated(["ecid", "vector_id"]).any():
            raise ValueError("The same die and vector appears more than once.")
    else:
        if df.ecid.duplicated().any():
            raise ValueError("A die appears more than once. Add a vector_id column if these are vector readings.")
        notes.append("No vector_id column: delta-IDDQ cannot be calculated from one reading per die.")

    rows = []
    for ecid, g in df.groupby("ecid", sort=False):
        vectors = dict(zip(g.vector_id, g.value)) if by_vector else {"single": g.value.iloc[0]}
        # Use the re-selected set when the die has all of it, otherwise every uploaded vector
        used = NEW if all(v in vectors for v in NEW) else list(vectors)
        values = [vectors[v] for v in used]
        bad = any(pd.isna(x) for x in values)
        good = [x for x in values if not pd.isna(x)]
        highest = max(good) if good else None
        delta = max(good) - min(good) if by_vector and len(good) > 1 and not bad else None
        reasons = []
        if bad:
            reasons.append("missing or non-positive reading")
        if judge and highest is not None and highest > C.ABS_LIMIT_UA:
            reasons.append(f"above {C.ABS_LIMIT_UA:g} µA")
        if judge and delta is not None and delta > delta_limit_ua:
            reasons.append(f"delta above {delta_limit_ua:g} µA")
        if bad:
            result = "Check data"
        elif not judge:
            result = "Not judged"
        else:
            result = "Fail" if reasons else "Pass"
        rows.append({
            "ecid": ecid, "result": result, "reason": "; ".join(reasons),
            "max_ua": None if highest is None else round(float(highest), 4),
            "delta_ua": None if delta is None else round(float(delta), 4),
            "vectors_used": ", ".join(used),
            "readings": ", ".join(f"{k}={'?' if pd.isna(v) else round(float(v), 4)}" for k, v in vectors.items()),
        })

    order = {"Fail": 0, "Check data": 1, "Not judged": 2, "Pass": 3}
    rows.sort(key=lambda r: order[r["result"]])
    counts = {k: sum(r["result"] == k for r in rows) for k in order}
    if max_rows and len(rows) > max_rows:
        notes.append(f"Showing the first {MAX_ROWS} of {len(rows)} dies, failures first.")
    return {"source": "uploaded", "file": name, "dies": len(rows), "counts": counts,
            "median_max_ua": round(float(df.value.median()), 4) if df.value.notna().any() else None,
            "notes": notes, "rows": rows[:max_rows]}
