"""Release checks, calculated only from the uploaded sheets."""
import pandas as pd

from . import compare, hardware
from . import config as C

NEW = ["1", "2", "R1", "R2"]
OLD = [str(i) for i in range(1, 9)]


def run(sheets: dict) -> dict:
    items = {i["id"]: i for i in hardware.analyse(sheets)}
    gates = []

    def gate(name, ok, value):
        gates.append({"name": name, "status": "pending" if ok is None else "pass" if ok else "fail", "value": value})

    def from_item(name, key):
        i = items[key]
        gate(name, None if i["status"] == "No data" else i["status"] == "Pass", i["result"] or f"needs {i['need']}")

    from_item("Coverage stuck-at >= 85 and bridge >= 80", "I3")
    from_item("Noise with 4 readings < 30 nA", "T2")
    curves = sheets.get("settle_curves")
    if curves is None:
        gate("Settle rule within 50 nA on 99.9%", None, "needs settle_curves")
    else:
        s = compare.settle_values(curves)
        gate("Settle rule within 50 nA on 99.9%", s["within_pct"] >= 99.9, f"{s['within_pct']:.1f}% of {s['curves']} curves")
    from_item("Detected vs 20 ms fixed wait within 50 nA on 99.9%", "T1")

    v, sigma_name = sheets.get("die_vectors"), "Delta limit at least 6 sigma above good-die mean"
    share_name, lost_name = "Delta limit rejects < 0.05% of good dies", "Lost fails are vectors 3-8 only"
    w = None if v is None else v.pivot_table(index="ecid", columns="vector_id", values="iddq_ua")
    defects = sheets.get("defects")
    bad = pd.Series(dtype=str) if defects is None else defects.set_index("ecid").defect_type
    if w is None or not set(NEW) <= set(w):
        for name in (sigma_name, share_name, lost_name):
            gate(name, None, "needs die_vectors with 1, 2, R1, R2")
    else:
        delta = w[NEW].max(axis=1) - w[NEW].min(axis=1)
        absf = w[NEW].max(axis=1) > C.ABS_LIMIT_UA
        mode = sheets.get("mode_register")
        off = w.index.isin([] if mode is None else mode[~mode.power_down_ok].ecid)
        # Good dies come from the defects sheet; without it, the dies passing the absolute limit
        good = delta[~w.index.isin(bad.index) & ~off & (~absf if defects is None else True)]
        if defects is None:
            gate(share_name, None, "needs a defects sheet to know which dies are good")
            good = good[good <= C.DELTA_LIMIT_UA]
        else:
            share = float((good > C.DELTA_LIMIT_UA).mean())
            gate(share_name, share < 0.0005, f"{100 * share:.3f}% of {len(good)} good dies")
        sigma = float((C.DELTA_LIMIT_UA - good.mean()) / good.std())
        gate(sigma_name, sigma >= 6, f"{sigma:.2f} sigma")
        if defects is None or not set(OLD) <= set(w):
            gate(lost_name, None, "needs a defects sheet and vectors 1-8")
        else:
            old = compare.old_program(v, w).reindex(w.index)[OLD].max(axis=1) > C.ABS_LIMIT_UA
            lost = w.index[old & ~(absf | (delta > C.DELTA_LIMIT_UA) | off)]
            gate(lost_name, bad.reindex(lost).fillna("").str.startswith("only_3to8").all(), f"{len(lost)} lost")
    gate("Golden lots: at most 5 lost per 48,000 dies", None, "needs real lots")
    from_item("A/B production split, 2 lots", "A/B")
    return {"gates": gates}
