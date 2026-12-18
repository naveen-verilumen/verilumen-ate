"""M7 checks.  Run:  python -m pytest tests/test_m7_affinity.py -q

Needs app/data/{Tester_Dataset,Tester_Results,05_Board_Inputs,06_Past_Boards}.xlsx.
Imports follow the M0 layout (app.engine.*, app.advisor.*); if your split modules are named
differently, change ONLY the import block below.
"""
import os, shutil, sys, tempfile
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "app" / "data"

try:
    from app.engine.planner import plan as plan_cf
    from app.engine.verify import verify_plan
    from app.engine.pins import analyse_pins
    from app.engine.workbooks import (write_results_workbook, write_dataset_workbook, load_dataset, cfg_from_system)
    from app.advisor.loadboard_advisor import advise
except ImportError:                                   # prototype layout: lb_configurator.py next to the repo root
    from lb_configurator import (plan as plan_cf, verify_plan, analyse_pins, write_results_workbook,
                                 write_dataset_workbook, load_dataset, cfg_from_system)
    from loadboard_advisor import advise

from app.engine.planner_strategy import plan, compare, STRATEGIES, DEFAULT_STRATEGY
from app.engine.affinity import plan_affinity
from app.engine.geometry import cluster_order, with_geometry


@pytest.fixture(scope="module")
def ctx():
    ds = load_dataset(str(DATA / "Tester_Dataset.xlsx"))
    cfg = cfg_from_system(ds["system"], str(DATA / "05_Board_Inputs.xlsx"))
    pins, issues = analyse_pins(ds["pins"])
    assert not [i for i in issues if i["level"] == "ERROR"]
    return dict(ds=ds, cfg=cfg, pins=pins, rails=ds["rails"], spec=ds["spec"])


def _args(c, cfg=None):
    return c["pins"], c["rails"], c["spec"], cfg or c["cfg"]


def _advisor_brief(c, pl):
    tmp = tempfile.mkdtemp()
    try:
        d, r, out = (os.path.join(tmp, f) for f in ("d.xlsx", "r.xlsx", "out"))
        write_dataset_workbook(d, c["pins"], c["rails"], c["spec"], c["ds"]["system"])
        write_results_workbook(r, pl)
        return advise(d, r, str(DATA / "05_Board_Inputs.xlsx"), str(DATA / "06_Past_Boards.xlsx"), out, scenario="B")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- geometry
def test_01_cluster_order_gives_compact_blocks():
    o = [s + 1 for s in cluster_order(8, 4, 4, 2)]
    assert set(o[:4]) == {1, 2, 5, 6} and set(o[4:]) == {3, 4, 7, 8}      # 2x2 blocks, not rows
    assert sorted(cluster_order(8, 1, 4, 2)) == list(range(8))
    for n in (1, 3, 8, 13, 16):
        assert sorted(cluster_order(n, 4, 4, 2)) == list(range(n))         # every site exactly once


def test_02_with_geometry_reads_board_sheet(ctx):
    c = with_geometry(ctx["cfg"], str(DATA / "05_Board_Inputs.xlsx"))
    assert (c["socket_cols"], c["socket_rows"]) == (4, 2) and "socket_cols" not in ctx["cfg"]


# ---------------------------------------------------------------- structure of the mapping
def test_03_ddr_of_each_site_on_one_card(ctx):
    pm = plan(*_args(ctx), 8, strategy="site_affinity")["pinmap"]
    ddr = pm[pm.Group_Port == "DDR"]
    assert ddr.groupby("Site").Card.nunique().eq(1).all()
    assert pm[pm.Group_Port == "DDR"].Card.str.startswith("DIG1G6").all()


def test_04_serdes_cards_serve_compact_blocks(ctx):
    pm = plan(*_args(ctx), 8, strategy="site_affinity")["pinmap"]
    blocks = {frozenset(g.Site) for _, g in pm[pm.Group_Port == "SERDES"].groupby("Card")}
    assert blocks == {frozenset({"S1", "S2", "S5", "S6"}), frozenset({"S3", "S4", "S7", "S8"})}


def test_05_plan_is_consistent_and_complete(ctx):
    p = plan(*_args(ctx), 8, strategy="site_affinity")
    assert p["strategy_used"] == "site_affinity" and p["feasible"]
    assert verify_plan(p, ctx["pins"], ctx["rails"], ctx["spec"], ctx["cfg"]) == []
    assert len(p["pinmap"]) == 8 * 108 and p["slots_used"] <= ctx["cfg"]["total_slots"]
    assert set(p["pinmap"].Status) == {"MAPPED"}


# ---------------------------------------------------------------- feasibility does not depend on strategy
def test_06_same_verdict_for_every_site_count_and_verifier_clean(ctx):
    for n in range(1, 17):
        a, b = plan_cf(*_args(ctx), n), plan(*_args(ctx), n, strategy="site_affinity")
        assert (a["feasible"], a["reasons"], a["limiting"]) == (b["feasible"], b["reasons"], b["limiting"]), n
        if b["feasible"]:
            assert verify_plan(b, ctx["pins"], ctx["rails"], ctx["spec"], ctx["cfg"]) == [], n


def test_07_single_bottleneck_cases_unchanged(ctx):
    spec = ctx["spec"]
    big = {t: 99 for t in spec.index}
    cases = {"installed": ctx["ds"]["installed"], "hsio": {**big, "HSIO16": 1}, "dps": {**big, "DPS_HC": 2, "DPS_LC": 1},
             "awg": {**big, "AWG8": 1}}
    for name, inv in cases.items():
        cfg = dict(ctx["cfg"], inventory=inv, total_slots=ctx["cfg"]["total_slots"] if name == "installed" else 1000)
        for n in range(1, 9):
            a, b = plan_cf(*_args(ctx, cfg), n), plan(*_args(ctx, cfg), n, strategy="site_affinity")
            assert (a["feasible"], a["reasons"]) == (b["feasible"], b["reasons"]), (name, n)
            if b["feasible"]:
                assert verify_plan(b, ctx["pins"], ctx["rails"], ctx["spec"], cfg) == [], (name, n)


def test_08_falls_back_when_affinity_needs_more_slots(ctx):
    p = plan(*_args(ctx), 9, strategy="site_affinity")      # capacity-first just fits 9 sites in 32 slots; affinity would not
    assert p["feasible"] and p["strategy_used"] == "capacity_first" and "did not fit" in p["strategy_note"]
    assert len(plan_affinity(*_args(ctx), 9)["reasons"]) > 0


# ---------------------------------------------------------------- switch behaviour
def test_09_capacity_first_is_the_unchanged_planner(ctx):
    a, b = plan_cf(*_args(ctx), 8), plan(*_args(ctx), 8, strategy="capacity_first")
    for k in ("pinmap", "railmap", "cards", "utilmap"):
        pd.testing.assert_frame_equal(a[k], b[k])
    assert b["strategy_used"] == "capacity_first"


def test_10_strategy_selection_and_errors(ctx):
    assert DEFAULT_STRATEGY in STRATEGIES
    assert plan(*_args(ctx, dict(ctx["cfg"], strategy="capacity_first")), 4)["strategy_used"] == "capacity_first"
    assert plan(*_args(ctx, dict(ctx["cfg"], strategy="site_affinity")), 4)["strategy_used"] == "site_affinity"
    with pytest.raises(ValueError):
        plan(*_args(ctx), 4, strategy="nonsense")
    a, b = plan(*_args(ctx), 8, strategy="site_affinity"), plan(*_args(ctx), 8, strategy="site_affinity")
    pd.testing.assert_frame_equal(a["pinmap"], b["pinmap"])                  # deterministic


def test_11_resource_cost_is_small_and_reported(ctx):
    c = compare(*_args(ctx), 8)
    assert c["site_affinity"]["slots"] <= ctx["cfg"]["total_slots"]
    assert c["site_affinity"]["cards"] - c["capacity_first"]["cards"] <= 2    # measured: +1 card, +1 slot at 8 sites


# ---------------------------------------------------------------- M7 done-when (advisor, real run)
def test_12_advisor_on_engine_mapping_matches_source_allocation(ctx):
    src_dir = tempfile.mkdtemp()
    try:
        src = advise(str(DATA / "Tester_Dataset.xlsx"), str(DATA / "Tester_Results.xlsx"), str(DATA / "05_Board_Inputs.xlsx"),
                     str(DATA / "06_Past_Boards.xlsx"), src_dir, scenario="B")
    finally:
        shutil.rmtree(src_dir, ignore_errors=True)
    assert (src["ddr_max_mm"], src["ddr_skew_mm"]) == (221.6, 71.6)         # the Brief

    base = _advisor_brief(ctx, plan(*_args(ctx), 8, strategy="capacity_first"))   # M7.1 baseline
    assert (base["ddr_max_mm"], base["ddr_skew_mm"]) == (330.2, 180.2)

    new = _advisor_brief(ctx, plan(*_args(ctx), 8, strategy="site_affinity"))
    assert new["ddr_max_mm"] <= src["ddr_max_mm"] * 1.10 and new["ddr_skew_mm"] <= src["ddr_skew_mm"] * 1.10
    assert new["ddr_skew_mm"] < base["ddr_skew_mm"] / 2
    assert new["worst_serdes_in"] <= src["worst_serdes_in"] * 1.10            # not longer than the Brief's
    assert new["layers"] == src["layers"] == 24 and new["total_current_a"] == src["total_current_a"] == 51.4
