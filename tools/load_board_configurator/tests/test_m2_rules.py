"""M2 - digital card compatibility and spill-over rules."""
import math, os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.catalog import load_catalog
from app.engine import lb_configurator_legacy as lc, rules
from app.main import app

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "app" / "data"
client = TestClient(app)
COLS = ["Pin_Name", "Pin_Type", "Group_Port", "Data_Rate_Mbps", "Voltage_V", "Diff_Partner"]


@pytest.fixture(scope="module")
def ds():
    return lc.load_dataset(str(DATA / "Tester_Dataset.xlsx"))


@pytest.fixture(scope="module")
def cfg(ds):
    return lc.cfg_from_system(ds["system"], str(DATA / "05_Board_Inputs.xlsx"))


@pytest.fixture(scope="module")
def cat_spec():
    return load_catalog().spec()


@pytest.fixture(scope="module")
def clean(ds):
    df, issues = lc.analyse_pins(ds["pins"])
    assert not [i for i in issues if i["level"] == "ERROR"]
    return df


def pinframe(n, rate, volt, ptype="DIG_IO", prefix="P"):
    return pd.DataFrame([[f"{prefix}{i}", ptype, "G", rate, volt, None] for i in range(n)], columns=COLS)


ONE_RAIL = pd.DataFrame([["VDD", 1.8, 0.1, "N", 1]], columns=["Rail_Name", "Voltage_V", "Max_Current_A", "Low_Noise", "Ball_Count"])


def inv_of(spec, **kw):
    d = {t: 0 for t in spec.index}; d.update(kw); return d


# ---- acceptance 1: cheapest_first reproduces everything cell for cell (old table AND catalog table)
@pytest.mark.parametrize("n", [1, 4, 8, 9, 12])
def test_cheapest_first_is_cell_for_cell_identical_on_both_spec_tables(ds, cfg, clean, cat_spec, n):
    base = lc.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), n)
    for spec in (ds["spec"], cat_spec):
        p = lc.plan(clean, ds["rails"], spec, dict(cfg, inventory=None, card_strategy="cheapest_first"), n)
        for k in ("pinmap", "railmap", "cards", "utilmap"):
            pd.testing.assert_frame_equal(p[k].reset_index(drop=True), base[k].reset_index(drop=True), check_dtype=False)
        assert (p["feasible"], p["reasons"], p["slots_used"]) == (base["feasible"], base["reasons"], base["slots_used"])


def test_installed_scenario_identical_with_catalog_spec(ds, cfg, clean, cat_spec):
    a = lc.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=ds["installed"]), 5)
    b = lc.plan(clean, ds["rails"], cat_spec, dict(cfg, inventory=ds["installed"]), 5)
    assert a["feasible"] == b["feasible"] and a["reasons"] == b["reasons"]
    pd.testing.assert_frame_equal(a["pinmap"], b["pinmap"], check_dtype=False)


# ---- acceptance 2: spill from a full DIG200 to a spare HSIO16, with a reason code
def test_slow_1v2_pins_spill_from_full_dig200_to_spare_hsio16(ds, cfg, cat_spec):
    for spec in (ds["spec"], cat_spec):
        pins = pinframe(130, 100, 1.2)
        inv = inv_of(spec, DIG200=1, HSIO16=1, DPS_LC=1)
        p = lc.plan(pins, ONE_RAIL, spec, dict(cfg, inventory=inv), 1)
        assert p["feasible"], p["reasons"]
        pm = lc.pinmap_explained(p)
        on_dig = pm[pm.Card.str.startswith("DIG200")]
        on_hs = pm[pm.Card.str.startswith("HSIO16")]
        assert len(on_dig) == 128 and set(on_dig.Reason) == {"PREFERRED"}
        assert len(on_hs) == 2 and set(on_hs.Reason) == {"SPILL_FROM_DIG200"}
        assert lc.verify_plan(p, pins, ONE_RAIL, spec, dict(cfg, inventory=inv)) == []


# ---- acceptance 3: voltage range is honoured
def test_1v8_pins_never_go_to_a_1v2_only_card(ds, cfg, cat_spec):
    for spec in (ds["spec"], cat_spec):
        pins = pinframe(6, 100, 1.8)
        p = lc.plan(pins, ONE_RAIL, spec, dict(cfg, inventory=inv_of(spec, HSIO16=2, DPS_LC=1)), 1)      # only HSIO16 (1.2 V max) installed
        assert not p["feasible"] and set(p["pinmap"].Status) != {"MAPPED"}
        assert not p["pinmap"].Card.str.startswith("HSIO16").any()
        assert set(lc.pinmap_explained(p).Reason) == {"UNMAPPED"}


def test_lower_voltage_bound_is_enforced(cat_spec):
    spec = cat_spec.copy(); spec.loc["DIG200", "IO_V_Min"] = 1.5
    low = {"Pin_Type": "DIG_IO", "Data_Rate_Mbps": 100, "Voltage_V": 1.2}
    assert "DIG200" not in rules.pin_chain(low, spec) and "DIG200" in rules.pin_chain(dict(low, Voltage_V=1.8), spec)
    assert "DIG200" in rules.pin_chain(low, cat_spec)


def test_reference_profile_levels_follow_the_assumed_ranges():
    s = load_catalog().spec("exa_scale_reference")
    v33 = {"Pin_Type": "DIG_IO", "Data_Rate_Mbps": 1, "Voltage_V": 3.3}
    v09 = {"Pin_Type": "DIG_IO", "Data_Rate_Mbps": 8000, "Voltage_V": 0.9}
    assert rules.pin_chain(v33, s) == ["PS400", "PS1600"]                    # PS5000 / PS_MLS are not assumed to drive 3.3 V
    assert rules.pin_chain(v09, s) == ["PS_MLS"]                             # 8 Gbit/s needs the serial card


# ---- strategies
def test_unknown_strategy_is_rejected(ds, cfg, clean):
    with pytest.raises(ValueError):
        lc.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None, card_strategy="nonsense"), 2)
    assert client.post("/api/analyze", json={"card_strategy": "nonsense"}).status_code == 422


def test_spare_first_passes_where_cheapest_first_fails_and_the_spare_is_real(ds, cfg):
    """4 SerDes pins open one HSIO16 (28 of 32 channels stay free). 74 pins at 1.2 V / 1600 Mbps can use DIG1G6 or HSIO16."""
    spec = ds["spec"]
    serdes = pd.DataFrame([["TX_P", "DIFF_P", "S", 8000, 0.9, "TX_N"], ["TX_N", "DIFF_N", "S", 8000, 0.9, "TX_P"],
                           ["RX_P", "DIFF_P", "S", 8000, 0.9, "RX_N"], ["RX_N", "DIFF_N", "S", 8000, 0.9, "RX_P"]], columns=COLS)
    pins = pd.concat([serdes, pinframe(74, 1600, 1.2)], ignore_index=True)
    # arithmetic: slots = HSIO16 (2) + DIG1G6 cards + 1 DPS slot
    hs_cap, dig_cap = int(spec.loc["HSIO16", "Channels_per_Card"]), int(spec.loc["DIG1G6", "Channels_per_Card"])
    spare = hs_cap - 4
    assert spare == 28
    slots_cheapest = 2 + math.ceil(74 / dig_cap) + 1
    slots_spare = 2 + math.ceil((74 - min(spare, 74)) / dig_cap) + 1
    assert slots_spare < slots_cheapest
    limit = slots_spare
    ch = lc.plan(pins, ONE_RAIL, spec, dict(cfg, inventory=None, total_slots=limit, card_strategy="cheapest_first"), 1)
    sp = lc.plan(pins, ONE_RAIL, spec, dict(cfg, inventory=None, total_slots=limit, card_strategy="spare_first"), 1)
    assert not ch["feasible"] and ch["slots_used"] == slots_cheapest
    assert sp["feasible"] and sp["slots_used"] == slots_spare
    pm = lc.pinmap_explained(sp)
    moved = pm[pm.Card.str.startswith("HSIO16") & (pm.Data_Rate_Mbps == 1600)]
    assert len(moved) == spare and set(moved.Reason) == {"SPILL_FROM_DIG1G6"}
    assert lc.verify_plan(sp, pins, ONE_RAIL, spec, dict(cfg, inventory=None, total_slots=limit)) == []


def test_spare_first_never_invents_capacity(ds, cfg, clean):
    """With a fixed inventory spare_first may reorder, but it can never place more pins than the inventory holds."""
    inv = ds["installed"]
    for n in range(1, 9):
        a = lc.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=inv, card_strategy="spare_first"), n)
        if a["feasible"]:
            used = a["cards"].groupby("Card_Type").size()
            assert all(used[t] <= inv.get(t, 0) for t in used.index)
            assert lc.verify_plan(a, clean, ds["rails"], ds["spec"], dict(cfg, inventory=inv)) == []


def test_fewest_slots_orders_by_slots_per_channel(cat_spec):
    pin = {"Pin_Type": "DIG_IO", "Data_Rate_Mbps": 100, "Voltage_V": 1.2}
    assert rules.pin_chain(pin, cat_spec, "fewest_slots")[0] == "DIG200"         # 1 slot / 128 ch is the most compact
    assert rules.pin_chain(pin, cat_spec, "cheapest_first") == ["DIG200", "DIG1G6", "HSIO16"]


# ---- pairs, reasons, verifier
def test_pairs_stay_adjacent_on_one_card_under_every_strategy(ds, cfg, clean):
    for st in rules.CARD_STRATEGIES:
        p = lc.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None, card_strategy=st), 6)
        assert lc.verify_plan(p, clean, ds["rails"], ds["spec"], dict(cfg, inventory=None)) == [], st


def test_every_mapped_pin_has_a_valid_reason(ds, cfg, clean):
    p = lc.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), 8)
    pm = lc.pinmap_explained(p)
    assert len(pm) == len(p["pinmap"]) and pm.Reason.notna().all()
    assert set(pm.Reason) <= {"PREFERRED", "HIGH_SPEED_REQUIRED"}
    assert set(pm[pm.Group_Port == "SERDES"].Reason) == {"HIGH_SPEED_REQUIRED"}
    assert set(pm[pm.Group_Port == "SCAN"].Reason) == {"PREFERRED"}


def test_verifier_catches_voltage_range_and_missing_reasons(ds, cfg, clean):
    p = lc.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), 2)
    bad = dict(p, pin_reasons=p["pin_reasons"].iloc[:-3])
    assert any("reason code" in v for v in lc.verify_plan(bad, clean, ds["rails"], ds["spec"], cfg))
    tight = ds["spec"].copy(); tight.loc["DIG1G6", "Max_IO_V"] = 1.0                    # DDR pins (1.2 V) now sit outside the range
    assert any("I/O voltage range" in v for v in lc.verify_plan(p, clean, ds["rails"], tight, cfg))


def test_api_pin_map_and_report_carry_the_reason_column():
    j = client.post("/api/analyze", json={"use_advisor": False, "card_strategy": "spare_first"}).json()
    assert j["card_strategy"] == "spare_first" and j["status"] == "FEASIBLE"
    rows = client.get(f"/api/pinmap/{j['run_id']}", params={"page_size": 500}).json()["rows"]
    assert rows and all(r["Reason"] for r in rows)
    r = client.get(f"/api/report/{j['run_id']}")
    assert r.status_code == 200
    import io
    x = pd.read_excel(io.BytesIO(r.content), sheet_name=None)
    assert "Reason" in x["Pin_Map"].columns and "Rejected_Candidates" in x["Power_Allocation"].columns
