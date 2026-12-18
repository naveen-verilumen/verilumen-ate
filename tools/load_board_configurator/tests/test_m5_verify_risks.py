"""M5 checks: verifier finds zero violations on good plans and catches broken ones; risk list matches the prototype."""
import os, sys
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "app", "data")
for _p in (ROOT, os.path.join(ROOT, "app", "engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lb_configurator_legacy as legacy
from app.engine import planner, sweep as sw, verify, risks, power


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


@pytest.fixture(scope="module")
def p8(ds, clean, cfg):
    return planner.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), 8)


def make_res(ds, clean, cfg, pl, target=8):
    c = dict(cfg)
    return dict(plan=pl, spec=ds["spec"], cfg=c, power=power.power_table(pl, ds["spec"], c), target_sites=target,
                handler_limit=c["handler_sites"], socket=power.socket_check(os.path.join(DATA, "05_Board_Inputs.xlsx"), ds["rails"], clean),
                advisor=None)


# ---- M5.1 verifier
def test_verifier_clean_on_every_feasible_plan(ds, clean, cfg):
    c = dict(cfg, inventory=None)
    plans, _ = sw.sweep(clean, ds["rails"], ds["spec"], c)
    feas = [p for p in plans if p["feasible"]]
    assert len(feas) == 9
    for p in feas:
        assert verify.verify_plan(p, clean, ds["rails"], ds["spec"], c) == [], p["n"]


def test_verifier_clean_installed(ds, clean, cfg):
    c = dict(cfg, inventory=ds["installed"])
    plans, mx = sw.sweep(clean, ds["rails"], ds["spec"], c)
    assert mx == 4
    for p in plans[:4]:
        assert verify.verify_plan(p, clean, ds["rails"], ds["spec"], c) == []


def broken(p, **kw):
    q = dict(p)
    for k in ("pinmap", "railmap", "cards"):
        q[k] = p[k].copy()
    q.update(kw)
    return q


def test_catches_duplicate_channel(ds, clean, cfg, p8):
    q = broken(p8)
    q["pinmap"].loc[1, ["Card", "Channel"]] = q["pinmap"].loc[0, ["Card", "Channel"]].values
    v = verify.verify_plan(q, clean, ds["rails"], ds["spec"], cfg)
    assert any("duplicate (Card,Channel)" in x for x in v)


def test_catches_duplicate_site_pin(ds, clean, cfg, p8):
    q = broken(p8)
    q["pinmap"].loc[1, ["Site", "Pin_Name"]] = q["pinmap"].loc[0, ["Site", "Pin_Name"]].values
    assert any("duplicate (Site,Pin)" in x for x in verify.verify_plan(q, clean, ds["rails"], ds["spec"], cfg))


def test_catches_channel_beyond_card(ds, clean, cfg, p8):
    q = broken(p8)
    q["pinmap"].loc[0, "Channel"] = 9999
    assert any("exceeds card capacity" in x for x in verify.verify_plan(q, clean, ds["rails"], ds["spec"], cfg))


def test_catches_pin_faster_than_card(ds, clean, cfg, p8):
    q = broken(p8)
    i = q["pinmap"][q["pinmap"].Card.str.startswith("DIG200")].index[0]
    q["pinmap"].loc[i, "Data_Rate_Mbps"] = 1600
    assert any("faster than card max rate" in x for x in verify.verify_plan(q, clean, ds["rails"], ds["spec"], cfg))


def test_catches_broken_pair(ds, clean, cfg, p8):
    q = broken(p8)
    i = q["pinmap"][q["pinmap"].Pin_Type == "DIFF_P"].index[0]
    q["pinmap"].loc[i, "Channel"] = int(q["pinmap"].loc[i, "Channel"]) + 5
    assert any("differential pair" in x for x in verify.verify_plan(q, clean, ds["rails"], ds["spec"], cfg))


def test_catches_missing_pin(ds, clean, cfg, p8):
    q = broken(p8, pinmap=p8["pinmap"].iloc[:-1].copy())
    assert any("expected" in x for x in verify.verify_plan(q, clean, ds["rails"], ds["spec"], cfg))


def test_catches_dps_oversubscribed(ds, clean, cfg, p8):
    q = broken(p8)
    i = q["railmap"].index[0]
    q["railmap"].loc[i, "Gang_Channels"] = 999
    assert any("oversubscribed" in x for x in verify.verify_plan(q, clean, ds["rails"], ds["spec"], cfg))


def test_catches_slot_and_utility_overflow(ds, clean, cfg, p8):
    v = verify.verify_plan(broken(p8, slots_used=40, utility_used=99), clean, ds["rails"], ds["spec"], cfg)
    assert any("slot capacity" in x for x in v) and any("utility lines" in x for x in v)


def test_catches_inventory_exceeded(ds, clean, cfg, p8):
    v = verify.verify_plan(p8, clean, ds["rails"], ds["spec"], dict(cfg, inventory={"DIG200": 1}))
    assert any("exceed inventory" in x for x in v)


# ---- M5.2 risk rules
def test_risks_equal_prototype(ds, clean, cfg, p8):
    res = make_res(ds, clean, cfg, p8)
    a = pd.DataFrame(risks.risk_list(res))
    b = pd.DataFrame(legacy.risk_list(dict(res)))
    pd.testing.assert_frame_equal(a, b)


def test_demo_risks_content_and_order(ds, clean, cfg, p8):
    r = risks.risk_list(make_res(ds, clean, cfg, p8))
    names = [x["Risk"] for x in r]
    assert "VDD_CORE DPS gang headroom" in names and "VDD_SERDES DPS gang headroom" in names
    rank = {"High": 0, "Medium": 1, "Low": 2}
    assert [rank[x["Severity"]] for x in r] == sorted(rank[x["Severity"]] for x in r)


def test_every_risk_has_all_fields(ds, clean, cfg, p8):
    for x in risks.risk_list(make_res(ds, clean, cfg, p8)):
        assert tuple(x) == risks.RISK_FIELDS
        assert all(str(x[f]).strip() for f in risks.RISK_FIELDS)


def test_target_above_socket_array_flagged(ds, clean, cfg, p8):
    r = risks.risk_list(make_res(ds, clean, cfg, p8, target=12))
    assert any(x["Risk"] == "Target sites exceed socket array" for x in r)


def test_full_resource_flagged_installed(ds, clean, cfg):
    c = dict(cfg, inventory=ds["installed"])
    p = planner.plan(clean, ds["rails"], ds["spec"], c, 4)
    r = risks.risk_list(make_res(ds, clean, c, p, target=4))
    full = {x["Risk"] for x in r if x["Risk"].startswith("No spare capacity")}
    assert {"No spare capacity: HSIO16 channels", "No spare capacity: AWG8 channels", "No spare capacity: DGT16 channels"} <= full


def test_over_capacity_rail_is_high(ds, clean, cfg, p8):
    res = make_res(ds, clean, cfg, p8)
    res["power"] = res["power"].copy()
    res["power"].loc[0, "Min_Headroom"] = -0.1
    r = risks.risk_list(res)
    assert any(x["Severity"] == "High" and "exceeds DPS capacity" in x["Risk"] for x in r)


# ---- M5.3 thresholds come from config
def test_thresholds_read_from_config(ds, clean, cfg, p8):
    base = {x["Risk"] for x in risks.risk_list(make_res(ds, clean, cfg, p8))}
    strict = {x["Risk"] for x in risks.risk_list(make_res(ds, clean, dict(cfg, gang_headroom_min=0.7), p8))}
    assert any("DPS gang headroom" in n for n in strict - base)
    assert risks.risk_thresholds({}) == risks.DEFAULT_THRESHOLDS
    assert risks.risk_thresholds({"util_warn": 0.5})["util_warn"] == 0.5
    loose = {x["Risk"] for x in risks.risk_list(make_res(ds, clean, dict(cfg, rate_margin=2.0), p8))}
    assert not any(n.startswith("Pin speed") for n in loose)
