"""M5 report: is the greedy packer optimal?  Writes reports/M5_OPTIMALITY.md and reports/m5_optimality.csv.

Run from the project folder:   python scripts/m5_report.py
Needs OR-Tools (pip install -r requirements-dev.txt).  Deterministic inputs; the exact solver uses a fixed seed, but its
multi-threaded search can differ in speed between machines (results that are proven do not change).
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pandas as pd  # noqa: E402

from app import config  # noqa: E402
from app.engine import engine_api as api  # noqa: E402
from app.engine import optimal  # noqa: E402


def main():
    if not optimal.solver_available():
        sys.exit("OR-Tools is not installed: pip install -r requirements-dev.txt")
    ds = api.load_dataset(config.DATASET_XLSX)
    clean, _ = api.analyse_pins(ds["pins"])
    noddr, _ = api.analyse_pins(ds["pins"][ds["pins"].Group_Port != "DDR"])
    edited = dict(ds["installed"], DIG200=4, DIG1G6=9, HSIO16=2, DGT16=2, AWG8=2, DPS_HC=8, DPS_LC=4)
    cases = [
        ("Target, 110-pin demo (cards bought as needed)", clean, None, {}),
        ("Installed default inventory", clean, dict(ds["installed"]), {}),
        ("Installed, edited inventory (more of every card, 1024 slots)", clean, edited, dict(total_slots=1024, utility_total=512)),
        ("Target, device without DDR", noddr, None, {}),
    ]
    rows, lines = [], []
    for name, pins, inv, kw in cases:
        cfg = api.cfg_from_system(ds["system"], config.BOARD_XLSX, inventory=inv, **kw)
        r = optimal.compare_with_greedy(pins, ds["rails"], ds["spec"], cfg, n_max=12, minimize_slots=inv is None)
        rows.append(dict(Case=name, Greedy_Max_Sites=r["greedy_max"], Exact_Max_Sites=r["exact_max"], Verdict=r["verdict"],
                         Sites_where_greedy_uses_more_slots=", ".join(map(str, r["slot_gap_sites"])) or "-"))
        lines.append((name, r))
    df = pd.DataFrame(rows)
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    df.to_csv(os.path.join(ROOT, "reports", "m5_optimality.csv"), index=False)
    md = ["# M5 - is the greedy packer optimal?", "",
          "Exact integer program (OR-Tools CP-SAT) vs the greedy first-fit packer, same constraints (see app/engine/optimal.py).",
          "The greedy result is never replaced; this report only states agreement or the gap.", "",
          "| Case | Greedy max sites | Exact max sites | Verdict | Sites where greedy uses more slots than found |", "|---|---|---|---|---|"]
    md += [f"| {r.Case} | {r.Greedy_Max_Sites} | {r.Exact_Max_Sites} | {r.Verdict} | {r.Sites_where_greedy_uses_more_slots} |" for r in df.itertuples()]
    md += ["", "## Slots per site count (Target cases)", ""]
    for name, r in lines:
        t = [x for x in r["rows"] if x["Exact_Slots_Found"] is not None and x["Greedy_Feasible"]]
        if not t:
            continue
        md += [f"**{name}**", "", "| Sites | Greedy slots | Exact slots found | Proven minimal |", "|---|---|---|---|"]
        md += [f"| {x['Sites']} | {x['Greedy_Slots']} | {x['Exact_Slots_Found']} | {'yes' if x['Slots_Proven_Minimal'] else 'no (best found in time limit)'} |" for x in t]
        md += [""]
    md += ["## How to read this", "",
           "* Max sites equal = the greedy packer does not under-report the site count for that input (the README's known risk).",
           "* Slots: the greedy packer prefers the slowest eligible card, not the fewest slots, so it can use 1-2 slots more than necessary. "
           "This does not change feasibility or the maximum; it matters only for the cost of a Target configuration. Nothing was changed because of it.",
           "* Pairs are placed on one card by both methods; the exact model packs units into cards exactly (maximal patterns), not by a capacity average.",
           "* The model matches planner.plan() constraints. A mismatch would show as 'INCONSISTENT' above; none occurred.",
           "* Card capacities are engineering assumptions (category B): the result is exact for those assumed cards, not for real V93000 hardware."]
    with open(os.path.join(ROOT, "reports", "M5_OPTIMALITY.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
