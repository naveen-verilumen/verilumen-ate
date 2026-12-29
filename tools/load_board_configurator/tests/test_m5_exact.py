"""M5.2 - exact integer-programming check of the greedy packer.

Needs OR-Tools (requirements-dev.txt).  Without it the whole file is skipped; the running API never needs it.
Rule from the plan: never replace the greedy result - only report "greedy = optimal" or the gap.
"""
import random

import pandas as pd
import pytest

from app import config
from app.engine import engine_api as api

pytest.importorskip("ortools")
from app.engine import optimal  # noqa: E402


@pytest.fixture(scope="module")
def ds():
    d = api.load_dataset(config.DATASET_XLSX)
    d["clean"], _ = api.analyse_pins(d["pins"])
    return d


def _cfg(ds, inv=None, **kw):
    return api.cfg_from_system(ds["system"], config.BOARD_XLSX, inventory=inv, **kw)


def test_target_demo_max_9_is_proven_optimal(ds):
    r = optimal.compare_with_greedy(ds["clean"], ds["rails"], ds["spec"], _cfg(ds))
    assert (r["greedy_max"], r["exact_max"]) == (9, 9)
    assert r["verdict"] == "greedy = optimal"
    assert r["rows"][-1]["Sites"] == 10 and r["rows"][-1]["Exact_Feasible"] is False      # 10 sites proven impossible


def test_installed_default_max_4_is_proven_optimal(ds):
    r = optimal.compare_with_greedy(ds["clean"], ds["rails"], ds["spec"], _cfg(ds, dict(ds["installed"])))
    assert (r["greedy_max"], r["exact_max"]) == (4, 4)
    assert r["verdict"] == "greedy = optimal"


def test_edited_inventory_agrees(ds):
    inv = dict(ds["installed"], DIG200=4, DIG1G6=9, HSIO16=2, DGT16=2, AWG8=2, DPS_HC=8, DPS_LC=4)
    r = optimal.compare_with_greedy(ds["clean"], ds["rails"], ds["spec"], _cfg(ds, inv, total_slots=1024, utility_total=512), n_max=12)
    assert r["verdict"] == "greedy = optimal" and r["greedy_max"] == r["exact_max"]


def test_greedy_never_beats_the_exact_model_on_random_small_boards(ds):
    """Greedy is a feasible solution, so exact >= greedy must hold; any violation means the model differs from the planner."""
    nonzero = 0
    for seed in range(12):
        R = random.Random(seed)
        rows = []
        for i in range(R.randint(40, 120)):
            rate = R.choice([50, 100, 1000, 1500, 5000, 12000])
            rows.append(dict(Pin_Name=f"P{i}", Pin_Type=R.choice(["DIG_IO", "DIG_IN"]), Group_Port="G", Data_Rate_Mbps=rate,
                             Voltage_V=R.choice([1.2, 1.8, 3.3]) if rate <= 1600 else 1.2, Diff_Partner=None))
        for j in range(R.randint(0, 3)):
            rows += [dict(Pin_Name=f"D{j}_P", Pin_Type="DIFF_P", Group_Port="S", Data_Rate_Mbps=5000, Voltage_V=1.2, Diff_Partner=f"D{j}_N"),
                     dict(Pin_Name=f"D{j}_N", Pin_Type="DIFF_N", Group_Port="S", Data_Rate_Mbps=5000, Voltage_V=1.2, Diff_Partner=f"D{j}_P")]
        rails = pd.DataFrame([dict(Rail_Name=f"R{k}", Voltage_V=R.choice([0.8, 1.2, 1.8]), Max_Current_A=R.choice([0.2, 0.9, 1.5, 3.5, 6.0]),
                                   Low_Noise="N", Ball_Count=4) for k in range(R.randint(1, 4))])
        inv = {t: R.randint(1, 3) for t in ["DIG200", "DIG1G6", "HSIO16", "DPS_HC", "DPS_LC"]}
        clean, issues = api.analyse_pins(pd.DataFrame(rows))
        assert not any(i["level"] == "ERROR" for i in issues)
        cfg = _cfg(ds, inv, total_slots=64, utility_total=64)
        r = optimal.compare_with_greedy(clean, rails, ds["spec"], cfg, n_max=6, time_limit=10)
        assert r["exact_max"] >= r["greedy_max"], f"seed {seed}: exact model rejects a plan the planner built"
        assert r["verdict"] == "greedy = optimal", f"seed {seed}: {r['verdict']}"
        nonzero += r["greedy_max"] > 0
    assert nonzero >= 4                                  # the cases are not all trivially infeasible


def test_slot_minimisation_shows_greedy_is_not_slot_minimal(ds):
    """Max sites agree, but at 2 sites the greedy plan uses more slots than a valid assignment (documented in M5 report)."""
    cfg = _cfg(ds)
    e = optimal.solve_n(ds["clean"], ds["rails"], ds["spec"], cfg, 2, minimize_slots=True)
    g = api.plan(ds["clean"], ds["rails"], ds["spec"], cfg, 2)
    assert e["feasible"] and g["feasible"]
    assert e["min_slots"] <= g["slots_used"]


def test_unsupported_unit_and_utility_limit_are_reported(ds):
    pins = ds["clean"].copy()
    pins.loc[pins.index[pins.Pin_Type == "DIG_IO"][0], ["Data_Rate_Mbps", "Voltage_V"]] = [999999, 1.2]            # no card is fast enough
    r = optimal.solve_n(pins, ds["rails"], ds["spec"], _cfg(ds), 1)
    assert r["feasible"] is False and r["status"] == "UNSUPPORTED_UNIT"
    r = optimal.solve_n(ds["clean"], ds["rails"], ds["spec"], _cfg(ds, utility_total=1), 1)
    assert r["feasible"] is False and r["status"] == "UTILITY_LINES"


def test_gap_is_reported_not_hidden(ds, monkeypatch):
    real = api.sweep
    def pessimistic(pins, rails, spec, cfg, n_max=None, strategy=None):       # pretend the greedy packer lost a site
        plans, ok = real(pins, rails, spec, cfg, n_max, strategy=strategy)
        plans[ok - 1] = dict(plans[ok - 1], feasible=False)
        return plans, ok - 1
    monkeypatch.setattr(api, "sweep", pessimistic)
    r = optimal.compare_with_greedy(ds["clean"], ds["rails"], ds["spec"], _cfg(ds, dict(ds["installed"])))
    assert r["verdict"].startswith("GAP") and r["exact_max"] == 4 and r["greedy_max"] == 3
