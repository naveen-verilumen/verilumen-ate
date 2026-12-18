"""M3 checks: planner.py must behave exactly like the prototype and meet the M3 'check' column.
Self-contained: fixtures are defined here so it does not touch your existing tests/conftest.py."""
import os, sys
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # tools/load_board_configurator
DATA = os.path.join(ROOT, "app", "data")
for _p in (ROOT, os.path.join(ROOT, "app", "engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lb_configurator_legacy as legacy            # safety copy of the prototype (M0.3)
from app.engine import planner as pl


@pytest.fixture(scope="module")
def ds():
    return legacy.load_dataset(os.path.join(DATA, "Tester_Dataset.xlsx"))


@pytest.fixture(scope="module")
def cfg(ds):
    return legacy.cfg_from_system(ds["system"], os.path.join(DATA, "05_Board_Inputs.xlsx"))


@pytest.fixture(scope="module")
def clean(ds):
    df, issues = legacy.analyse_pins(ds["pins"])
    assert not [i for i in issues if i["level"] == "ERROR"]
    return df


BRIEF_HEADROOM = {"VDD_CORE": 0.1429, "VDD_SERDES": 0.1111, "VDD_DDR": 0.6667, "VDD_IO33": 0.25,
                  "VDD_IO18": 0.6667, "VDDA_18": 2.125, "VPP_EFUSE": 4.0}


def run(ds, clean, cfg, n, inventory=None):
    c = dict(cfg, inventory=inventory)
    return pl.plan(clean, ds["rails"], ds["spec"], c, n)


# ---- M3 done-when: plan(n=8) FEASIBLE with 26 slots, tables equal the prototype
def test_n8_feasible_26_slots(ds, clean, cfg):
    p = run(ds, clean, cfg, 8)
    assert p["feasible"] and p["reasons"] == []
    assert p["slots_used"] == 26
    assert len(p["cards"]) == 24                      # 24 cards, 2 of them 2-slot HSIO16


@pytest.mark.parametrize("n", [1, 4, 8, 9, 10, 12])
def test_tables_equal_prototype(ds, clean, cfg, n):
    a = run(ds, clean, cfg, n)
    b = legacy.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), n)
    for k in ("pinmap", "railmap", "cards", "utilmap"):
        pd.testing.assert_frame_equal(a[k].reset_index(drop=True), b[k].reset_index(drop=True), check_dtype=False)
    for k in ("feasible", "reasons", "limiting", "slots_used", "utility_used"):
        assert a[k] == b[k]


# ---- M3.1 card choice per pin
def test_serdes_only_on_hsio16(ds, clean, cfg):
    pm = run(ds, clean, cfg, 8)["pinmap"]
    s = pm[pm.Group_Port == "SERDES"]
    assert len(s) == 64 and set(s.Card.str.rsplit("_", n=1).str[0]) == {"HSIO16"}


def test_pin_chain_slowest_card_first(ds, clean):
    row = clean[clean.Pin_Name == "DDR_DQ0"].iloc[0] if (clean.Pin_Name == "DDR_DQ0").any() else clean[clean.Group_Port == "DDR"].iloc[0]
    chain = pl._pin_chain(row, ds["spec"])
    assert chain and chain[0] == "DIG1G6"             # 1600 Mbps cannot use DIG200 (200 Mbps)


def test_unsupported_rate_gives_empty_chain(ds, clean):
    row = clean[clean.Group_Port == "SERDES"].iloc[0].copy()
    row["Data_Rate_Mbps"] = 99999
    assert pl._pin_chain(row, ds["spec"]) == []


# ---- M3.2 packing
def test_no_duplicate_card_channel_and_pairs_adjacent(ds, clean, cfg):
    pm = run(ds, clean, cfg, 8)["pinmap"]
    assert not pm.duplicated(["Card", "Channel"]).any()
    assert not pm.duplicated(["Site", "Pin_Name"]).any()
    partner = clean.set_index("Pin_Name").Diff_Partner
    for r in pm[pm.Pin_Type == "DIFF_P"].itertuples():
        q = pm[(pm.Site == r.Site) & (pm.Pin_Name == partner[r.Pin_Name])].iloc[0]
        assert q.Card == r.Card and abs(int(q.Channel) - int(r.Channel)) == 1


def test_pin_count(ds, clean, cfg):
    pm = run(ds, clean, cfg, 8)["pinmap"]
    assert len(pm) == 8 * len(clean[clean.Pin_Type != "UTILITY"]) == 864


# ---- M3.3 DPS gang
def test_headroom_matches_brief(ds, clean, cfg):
    rm = run(ds, clean, cfg, 8)["railmap"]
    got = rm.groupby("Rail").Headroom.min().round(4).to_dict()
    assert got == pytest.approx(BRIEF_HEADROOM, abs=1e-4)


def test_gang_size_is_ceil(ds, clean, cfg):
    rm = run(ds, clean, cfg, 1)["railmap"].set_index("Rail")
    assert rm.loc["VDD_CORE", "Gang_Channels"] == 2 and rm.loc["VDD_CORE", "Gang_Capacity_A"] == 4.0


# ---- M3.4 utility lines
def test_utility_16_of_32_at_8_sites(ds, clean, cfg):
    p = run(ds, clean, cfg, 8)
    assert p["utility_used"] == 16 and p["utility_total"] == 32 and len(p["utilmap"]) == 16
    assert p["utilmap"].Utility_Line.is_unique


def test_utility_limit_fails(ds, clean, cfg):
    p = pl.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None, utility_total=10), 8)
    assert not p["feasible"] and "Utility lines" in p["limiting"]


# ---- M3.5 slots
def test_slots_running_sum_and_hsio_two_slots(ds, clean, cfg):
    c = run(ds, clean, cfg, 8)["cards"]
    assert c.Slot.is_monotonic_increasing and c.Slot.iloc[0] == 1
    assert (c[c.Card_Type == "HSIO16"].Slots == 2).all()
    assert (c.Slot + c.Slots).iloc[-1] - 1 == 26


def test_slot_limit_fails(ds, clean, cfg):
    p = pl.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None, total_slots=20), 8)
    assert not p["feasible"] and "Tester slots" in p["limiting"]


def test_installed_mode_counts_whole_inventory(ds, clean, cfg):
    inv = ds["installed"]
    p = run(ds, clean, cfg, 4, inventory=inv)
    assert p["feasible"] and p["slots_used"] == 17    # 16 cards, HSIO16 uses 2 slots
    p5 = run(ds, clean, cfg, 5, inventory=inv)
    assert not p5["feasible"] and {"HSIO16", "AWG8", "DGT16"} <= set(p5["limiting"])
