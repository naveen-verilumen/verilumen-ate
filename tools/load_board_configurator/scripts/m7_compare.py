"""M7.1/M7.2 - run the advisor on the source allocation and on both engine strategies.

    python scripts/m7_compare.py [data_dir] [--sites 8]

Prints one table: cards, slots, worst SerDes route, laminate, DDR longest / skew, layers.
The advisor is run on temporary workbooks; nothing is written to the repo.
"""
import os, sys, shutil, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pandas as pd

try:
    from app.advisor.loadboard_advisor import advise
    from app.engine.workbooks import write_results_workbook, write_dataset_workbook, load_dataset, cfg_from_system
    from app.engine.pins import analyse_pins
    from app.engine.planner_strategy import plan
except ImportError:                                   # prototype layout
    sys.path.insert(0, str(ROOT))
    from loadboard_advisor import advise
    from lb_configurator import write_results_workbook, write_dataset_workbook, load_dataset, cfg_from_system, analyse_pins
    from app.engine.planner_strategy import plan


def run_advisor_on(pl, pins, rails, spec, system, data):
    tmp = tempfile.mkdtemp()
    try:
        d, r, out = (os.path.join(tmp, f) for f in ("d.xlsx", "r.xlsx", "out"))
        write_dataset_workbook(d, pins, rails, spec, system)
        write_results_workbook(r, pl)
        return advise(d, r, f"{data}/05_Board_Inputs.xlsx", f"{data}/06_Past_Boards.xlsx", out, scenario="B")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def row(label, brief, pl=None):
    return dict(Mapping=label, Cards=None if pl is None else len(pl["cards"]), Slots=None if pl is None else pl["slots_used"],
                Worst_SerDes_in=brief["worst_serdes_in"], Laminate=brief["hs_laminate"], DDR_max_mm=brief["ddr_max_mm"],
                DDR_skew_mm=brief["ddr_skew_mm"], Layers=brief["layers"], Current_A=brief["total_current_a"])


def main():
    data = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else str(ROOT / "app" / "data")
    n = int(sys.argv[sys.argv.index("--sites") + 1]) if "--sites" in sys.argv else 8
    ds = load_dataset(f"{data}/Tester_Dataset.xlsx")
    cfg = cfg_from_system(ds["system"], f"{data}/05_Board_Inputs.xlsx")
    pins, _ = analyse_pins(ds["pins"])
    rows = []

    # (a) source allocation exactly as supplied (Tester_Results.xlsx, Target sheets)
    tmpd = tempfile.mkdtemp()
    try:
        b = advise(f"{data}/Tester_Dataset.xlsx", f"{data}/Tester_Results.xlsx", f"{data}/05_Board_Inputs.xlsx",
                   f"{data}/06_Past_Boards.xlsx", tmpd, scenario="B")
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    rows.append(row("source allocation (Brief)", b))
    for s in ("capacity_first", "site_affinity"):
        pl = plan(pins, ds["rails"], ds["spec"], cfg, n, strategy=s)
        b = run_advisor_on(pl, pins, ds["rails"], ds["spec"], ds["system"], data)
        rows.append(row(f"engine {s} ({pl['strategy_used']})", b, pl))
    df = pd.DataFrame(rows)
    pd.set_option("display.width", 200)
    print(df.to_string(index=False))
    return df


if __name__ == "__main__":
    main()
