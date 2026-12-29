"""Required sub-tests (I1-I7), proposed techniques (T1-T4, T6, T7) and the A/B check, calculated from the sheets supplied."""
import io

import numpy as np
import pandas as pd

from . import compare, upload
from . import config as C

SHEETS = {
    "die_vectors": ["ecid", "vector_id", "iddq_ua"], "settle_curves": ["ecid", "t_ms", "measured_ua", "range_change"],
    "repeats": ["ecid", "n_readings", "iddq_ua"],
    "mode_register": ["ecid", "power_down_ok"], "open_socket": ["timestamp", "offset_na"], "coverage": ["vector_set", "stuck_at", "bridge"],
    "timing": ["phase", "entry_ms", "base_ms", "coverage_ms"], "ab_split": ["arm", "dies", "bin7", "test_ms"], "defects": ["ecid", "defect_type"],
}
TRUE = ["true", "1", "1.0", "yes"]


def clean(f: pd.DataFrame, key: str) -> pd.DataFrame | None:
    f.columns = [str(c).strip().lower() for c in f.columns]
    if not set(SHEETS[key]) <= set(f.columns):
        return None
    f = f.dropna(subset=SHEETS[key]).copy()
    for c in SHEETS[key]:
        if c in ("ecid", "vector_id", "vector_set", "arm", "defect_type"):
            f[c] = f[c].astype(str).str.strip()
        elif c in ("range_change", "power_down_ok"):
            f[c] = f[c].astype(str).str.strip().str.lower().isin(TRUE)
        elif c != "timestamp":
            f[c] = pd.to_numeric(f[c], errors="coerce")
    if "vector_id" in f:
        f["vector_id"] = f.vector_id.str.upper().str.replace(r"\.0$", "", regex=True)
    f = f.dropna(subset=SHEETS[key])
    return f if len(f) else None


def read_sheets(raw: bytes, name: str) -> dict:
    out = {}
    if name.lower().endswith(".xlsx"):
        book = pd.ExcelFile(io.BytesIO(raw))
        for key in SHEETS:
            if key in book.sheet_names:
                out[key] = clean(book.parse(key), key)
    else:
        f = upload._read(raw, name)
        cols = {str(c).strip().lower() for c in f.columns}
        # most specific column sets first, so a repeats file is not read as vector readings
        for key in sorted(SHEETS, key=lambda k: (k != "repeats", -len(SHEETS[k]))):
            if set(SHEETS[key]) <= cols:
                out[key] = clean(f, key)
                break
    return {k: v for k, v in out.items() if v is not None}


def analyse(s: dict) -> list:
    out = []

    def add(i, name, status=None, result="", need=""):
        out.append({"id": i, "name": name, "status": status or "No data", "result": result, "need": "" if status else need})

    verdict = lambda ok: "Pass" if ok else "Fail"
    v = s.get("die_vectors")
    w = v.pivot_table(index="ecid", columns="vector_id", values="iddq_ua") if v is not None else None
    base = [c for c in ("1", "2") if w is not None and c in w]
    old_cols = [c for c in map(str, range(1, 9)) if w is not None and c in w]
    new_cols = [c for c in ("1", "2", "R1", "R2") if w is not None and c in w]
    have_new = len(new_cols) == 4
    mode = s.get("mode_register")
    cov = s.get("coverage")
    cov_row = None if cov is None else cov[cov.vector_set.str.replace(" ", "").str.upper() == "1,2,R1,R2"]

    add("I1", "Enter IDDQ mode", None if mode is None else verdict(mode.power_down_ok.all()),
        "" if mode is None else f"{int(mode.power_down_ok.sum())} of {len(mode)} dies powered down", "mode_register")
    add("I2", "Base vectors 1 and 2", None if w is None else verdict(len(base) == 2), "" if w is None else f"{len(base)} of 2 present, {len(w)} dies", "die_vectors")
    if cov_row is not None and len(cov_row):
        a, b = float(cov_row.stuck_at.iloc[0]), float(cov_row.bridge.iloc[0])
        add("I3", "Coverage vectors", verdict(a >= 85 and b >= 80), f"stuck-at {a:g}%, bridge {b:g}% (as supplied)")
    else:
        add("I3", "Coverage vectors", need="coverage (ATPG report, row 1,2,R1,R2)")
    absf = None if w is None else w.max(axis=1) > C.ABS_LIMIT_UA
    add("I4", "Absolute limit 15 uA", None if w is None else "Calculated", "" if w is None else f"{int(absf.sum())} dies above limit", "die_vectors")
    delta = w[new_cols].max(axis=1) - w[new_cols].min(axis=1) if have_new else None
    dfail = None if delta is None else delta > C.DELTA_LIMIT_UA
    add("I5", "Delta-IDDQ limit 1.0 uA", None if delta is None else "Calculated", "" if delta is None else f"{int(dfail.sum())} dies above limit", "die_vectors with 1, 2, R1, R2")
    add("I6", "IDDQ-mode check", None if mode is None else "Calculated", "" if mode is None else f"{int((~mode.power_down_ok).sum())} dies with a block left on", "mode_register")
    o = s.get("open_socket")
    if o is not None:
        gap = pd.to_datetime(o.timestamp).sort_values().diff().dt.total_seconds().max() / 3600
        bad = int((o.offset_na.abs() > 50).sum())
        add("I7", "Open-socket offset check", verdict(bad == 0 and not gap > 4), f"{bad} of {len(o)} above 50 nA, longest gap {0 if pd.isna(gap) else gap:.1f} h")
    else:
        add("I7", "Open-socket offset check", need="open_socket")
    curves = s.get("settle_curves")
    sv = None
    if curves is not None:
        sv = compare.settle_values(curves)
        hits = []
        for _, g in curves.groupby(["ecid", "range_change"]):
            g = g.sort_values("t_ms")
            t, x = g.t_ms.tolist(), g.measured_ua.tolist()
            stop, _ = compare.stop_and_error(t, x)
            k = t.index(stop)
            cap = next((i for i, val in enumerate(t) if val >= C.SETTLE_CAP_MS), len(t) - 1)
            a, b = x[k + 2:k + 10:2], x[cap + 2:cap + 10:2]
            if a and b:
                hits.append(abs(np.mean(a) - np.mean(b)) < 0.05)
        share = 100 * float(np.mean(hits)) if hits else 0.0
        add("T1", "Settle detection", verdict(share >= 99.9), f"settle {sv['range_ms']:.2f} / {sv['plain_ms']:.2f} ms; {share:.1f}% match the 20 ms wait (need 99.9%)")
    else:
        add("T1", "Settle detection", need="settle_curves")
    r = s.get("repeats")
    r4 = None if r is None else r[(r.n_readings == 4)]
    if r4 is not None and len(r4):
        noise = float(r4.groupby("ecid").iddq_ua.std().mean() * 1000)
        add("T2", "4 readings per vector", verdict(noise < 30), f"noise {noise:.1f} nA (limit 30)")
    else:
        add("T2", "4 readings per vector", need="repeats with n_readings = 4")
    tm = s.get("timing")
    for i, name, phase, limit in (("T3", "Broadcast IJTAG entry", 1, 12.0), ("T6", "ISB-to-IDDQ handoff", 3, 3.0)):
        row = None if tm is None else tm[tm.phase == phase]
        ok = row is not None and len(row) > 0
        add(i, name, verdict(row.entry_ms.mean() <= limit + 0.1) if ok else None,
            f"measured entry {row.entry_ms.mean():.1f} ms (target {limit:g})" if ok else "", f"timing, phase {phase}")
    if have_new and len(old_cols) == 8:
        old = compare.old_program(v, w).reindex(w.index)[old_cols].max(axis=1) > C.ABS_LIMIT_UA
        new = (w[new_cols].max(axis=1) > C.ABS_LIMIT_UA) | dfail
        lost = int((old & ~new).sum())
        add("T4", "Re-selected vectors R1, R2", verdict(lost * 48000 <= 5 * len(w)), f"{lost} old fails lost in {len(w)} dies")
    else:
        add("T4", "Re-selected vectors R1, R2", need="die_vectors with 1-8, R1, R2")
    if delta is not None:
        good = delta[~dfail & ~absf]
        sigma = float((C.DELTA_LIMIT_UA - good.mean()) / good.std())
        add("T7", "Delta limit setting", verdict(sigma >= 6), f"limit is {sigma:.1f} sigma above passing-die mean (need 6)")
    else:
        add("T7", "Delta limit setting", need="die_vectors with 1, 2, R1, R2")
    ab = s.get("ab_split")
    if ab is not None and {"old", "new"} <= set(ab.arm.str.lower()):
        g = ab.assign(arm=ab.arm.str.lower(), tt=ab.test_ms * ab.dies).groupby("arm")[["dies", "bin7", "tt"]].sum()
        diff = 100 * (g.bin7 / g.dies)["new"] - 100 * (g.bin7 / g.dies)["old"]
        ms = (g.tt / g.dies)["new"]
        model = min((sum(p.values()) for p in C.PHASE_MS.values()), key=lambda m: abs(m - ms))
        add("A/B", "A/B production split", verdict(abs(diff) <= 0.03 and abs(ms - model) <= 0.05 * model), f"bin 7 change {diff:+.3f} points, {ms:.1f} ms vs model {model:.1f}")
    else:
        add("A/B", "A/B production split", need="ab_split with arms old and new")
    order = {"I": 0, "T": 1, "A": 2}
    return sorted(out, key=lambda r: (order[r["id"][0]], int(r["id"][1:]) if r["id"][1:].isdigit() else 0))


def template() -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as x:
        for name, cols in SHEETS.items():
            pd.DataFrame(columns=cols).to_excel(x, sheet_name=name, index=False)
    return buf.getvalue()
