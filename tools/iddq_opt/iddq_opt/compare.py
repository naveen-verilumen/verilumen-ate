"""Guide targets next to values calculated from the active data (the uploaded files)."""
import pandas as pd

from . import config as C
from . import timing


def stop_and_error(t, x):
    """Settle rule on one curve: stop time (ms) and |4-reading result - settled value| (uA)."""
    mean = lambda a: sum(a) / len(a)
    cap = next((i for i, v in enumerate(t) if v >= C.SETTLE_CAP_MS), len(t) - 1)
    k = 1
    while k < cap and abs(x[k] - x[k - 1]) > C.SETTLE_AGREE_NA / 1000:
        k += 1
    after = x[k + 2:k + 10:2] or x[-1:]
    return t[k], abs(mean(after) - mean(x[-10:]))


def settle_values(curves: pd.DataFrame) -> dict:
    res = []
    for (_, rc), g in curves.groupby(["ecid", "range_change"]):
        g = g.sort_values("t_ms")
        if len(g) >= 10:
            res.append((bool(rc), *stop_and_error(g.t_ms.tolist(), g.measured_ua.tolist())))
    r = pd.DataFrame(res, columns=["rc", "ms", "err"])
    pick = lambda flag, default: float(r[r.rc == flag].ms.mean()) if (r.rc == flag).any() else default
    return {"curves": len(r), "range_ms": pick(True, 6.0), "plain_ms": pick(False, 4.0),
            "within_pct": float((r.err < 0.05).mean() * 100) if len(r) else 0.0}


def old_program(vectors: pd.DataFrame, w: pd.DataFrame) -> pd.DataFrame:
    """Readings of the old program: iddq_baseline_ua when the file has it, otherwise iddq_ua."""
    if "iddq_baseline_ua" not in vectors:
        return w
    b = vectors.assign(x=pd.to_numeric(vectors.iddq_baseline_ua, errors="coerce")).pivot_table(
        index="ecid", columns="vector_id", values="x")
    return b if set(b) == set(w) else w


def fail_values(vectors: pd.DataFrame, phase: int) -> dict:
    w = vectors.assign(iddq_ua=pd.to_numeric(vectors.iddq_ua, errors="coerce")).pivot_table(
        index="ecid", columns="vector_id", values="iddq_ua")
    old_cols = [c for c in map(str, range(1, 9)) if c in w] or list(w)
    new_cols = [c for c in ("1", "2", "R1", "R2") if c in w]
    old = old_program(vectors, w).reindex(w.index)[old_cols].max(axis=1) > C.ABS_LIMIT_UA
    if phase == 1 or len(new_cols) < 2:
        new, delta = old, None
    else:
        delta = w[new_cols].max(axis=1) - w[new_cols].min(axis=1)
        new = (w[new_cols].max(axis=1) > C.ABS_LIMIT_UA) | (delta > C.DELTA_LIMIT_UA)
    good = delta[~new] if delta is not None else None
    return {"dies": len(w), "old": int(old.sum()), "new": int(new.sum()), "lost": int((old & ~new).sum()),
            "extra": int((new & ~old).sum()),
            "sigma": float((C.DELTA_LIMIT_UA - good.mean()) / good.std()) if good is not None and good.std() > 0 else None}


def compare(phase: int, vectors: pd.DataFrame, curves: pd.DataFrame, vec_src: str, curve_src: str) -> dict:
    from . import learned  # imported here because learned falls back to settle_values above
    s, f = learned.settle_values(curves), fail_values(vectors, phase)
    target = round(sum(C.PHASE_MS[phase].values()), 1)
    ms = timing.phase_ms(phase, s["range_ms"], s["plain_ms"])
    hours = lambda v: round((260 - v) / 1000 * 48e6 / 8 / 3600)
    kept = 100 * (1 - f["lost"] / f["old"]) if f["old"] else 100.0
    rows = []

    def row(name, tgt, value, met, source):
        rows.append({"name": name, "target": tgt, "value": value,
                     "status": "Cannot calculate" if met is None else "Met" if met else "Not met", "source": source})

    row("Time per die", f"{target} ms", f"{ms} ms", ms <= target, curve_src)
    row("Time saved", f"{round(260 - target, 1)} ms", f"{round(260 - ms, 1)} ms", ms <= target, curve_src)
    row("Tester hours freed a year", f"{hours(target)} h", f"{hours(ms)} h", ms <= target, curve_src)
    row("Settle readings within 50 nA", "99.9%", f"{s['within_pct']:.1f}% of {s['curves']} curves", s["within_pct"] >= 99.9, curve_src)
    row("Old fails still caught", "100%" if phase == 1 else "99.8%", f"{kept:.1f}% ({f['old'] - f['lost']} of {f['old']})",
        kept >= (100 if phase == 1 else 99.8), vec_src)
    if phase > 1:
        sg = f["sigma"]
        row("Delta limit distance (passing dies)", "6 σ or more", "-" if sg is None else f"{sg:.1f} σ", None if sg is None else sg >= 6, vec_src)
        row("Extra fails found by new program", "Under 0.05% plus real defects", f"{f['extra']} of {f['dies']} dies", None, vec_src)
    row("Coverage stuck-at / bridge", "88 / 83%" if phase == 1 else "86 / 81%", "Needs ATPG", None, "-")
    g = C.PHASE_MS[phase]
    vectors_n = timing.COVERAGE_VECTORS[phase]
    parts = [round(g["mode_check"] + g["entry"], 1), round(g["base_vectors"] + 2 * (s["range_ms"] - 6.0), 1),
             round(g["coverage_vectors"] + vectors_n * (s["plain_ms"] - 4.0), 1)]
    parts[2] = round(ms - parts[0] - parts[1], 1)  # so the bar adds up to the total
    return {"phase": phase, "target_ms": target, "calculated_ms": ms, "parts_ms": parts, "kept_pct": round(kept, 1),
            "hours": hours(ms), "target_hours": hours(target), "vec_source": vec_src, "curve_source": curve_src, "rows": rows, "dies": f["dies"],
            "settle_range_ms": round(s["range_ms"], 2), "settle_plain_ms": round(s["plain_ms"], 2)}
