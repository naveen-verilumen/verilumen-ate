"""M3 - DPS ganging engine: limits, ranking, explanations."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.catalog import load_catalog
from app.engine import ganging, lb_configurator_legacy as lc
from app.main import app

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "app" / "data"
client = TestClient(app)


@pytest.fixture(scope="module")
def ds():
    return lc.load_dataset(str(DATA / "Tester_Dataset.xlsx"))


@pytest.fixture(scope="module")
def cfg(ds):
    return lc.cfg_from_system(ds["system"], str(DATA / "05_Board_Inputs.xlsx"))


@pytest.fixture(scope="module")
def clean(ds):
    return lc.analyse_pins(ds["pins"])[0]


@pytest.fixture(scope="module")
def cat_spec():
    return load_catalog().spec()


def big_inv(spec, **kw):
    d = {t: 99 for t in spec.index}; d.update(kw); return d


def rail_rows(p, site="S1"):
    rm = lc.railmap_explained(p)
    return rm[rm.Site == site].set_index("Rail")


# ---- acceptance 1: today's allocation is reproduced
def test_default_ranking_reproduces_todays_power_allocation(ds, cfg, clean, cat_spec):
    for spec in (ds["spec"], cat_spec):
        p = lc.plan(clean, ds["rails"], spec, dict(cfg, inventory=None), 8)
        r = rail_rows(p)
        assert (r.loc["VDD_CORE", "Card_Type"], r.loc["VDD_CORE", "Gang_Channels"], r.loc["VDD_CORE", "Headroom"]) == ("DPS_HC", 2, 0.1429)
        assert (r.loc["VDD_SERDES", "Card_Type"], r.loc["VDD_SERDES", "Gang_Channels"], r.loc["VDD_SERDES", "Headroom"]) == ("DPS_LC", 4, 0.1111)
        assert set(r.Selection) == {"RANK1"} and (r.Rejected_Candidates == "").all()
        base = lc.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), 8)
        pd.testing.assert_frame_equal(p["railmap"], base["railmap"], check_dtype=False)


# ---- acceptance 2: HC full, LC free -> 14 LC channels
def test_vdd_core_gangs_14_lc_channels_when_hc_is_unavailable(ds, cfg, clean):
    spec = ds["spec"]
    p = lc.plan(clean, ds["rails"], spec, dict(cfg, inventory=big_inv(spec, DPS_HC=0)), 1)
    r = rail_rows(p)
    assert r.loc["VDD_CORE", "Card_Type"] == "DPS_LC" and r.loc["VDD_CORE", "Gang_Channels"] == 14
    assert r.loc["VDD_CORE", "Selection"] == "FALLBACK_FROM_DPS_HC"
    assert "DPS_HC: NO_CHANNELS" in r.loc["VDD_CORE", "Rejected_Candidates"]
    assert lc.verify_plan(p, clean, ds["rails"], spec, dict(cfg, inventory=big_inv(spec, DPS_HC=0))) == []


# ---- acceptance 3: a gang limit rejects the candidate and says why
def test_gang_limit_of_8_rejects_lc_for_vdd_core_with_reason(ds, cfg, clean, cat_spec):
    spec = cat_spec.copy(); spec.loc["DPS_LC", "Gang_Max_Channels"] = 8
    cand, rej = ganging.rail_candidates(0.8, 3.5, spec, 1.0)
    assert [c[0] for c in cand] == ["DPS_HC"]
    assert rej == [dict(type="DPS_LC", code="GANG_LIMIT", detail="needs a gang of 14 channels, limit is 8")]
    p = lc.plan(clean, ds["rails"], spec, dict(cfg, inventory=None), 1)                  # HC chosen, LC rejection is still reported
    assert "DPS_LC: GANG_LIMIT (needs a gang of 14 channels, limit is 8)" in rail_rows(p).loc["VDD_CORE", "Rejected_Candidates"]
    inv = big_inv(spec, DPS_HC=0)                                                         # with no HC the rail cannot be placed
    q = lc.plan(clean, ds["rails"], spec, dict(cfg, inventory=inv), 1)
    row = rail_rows(q).loc["VDD_CORE"]
    assert not q["feasible"] and row.Card == "" and row.Selection == "UNPLACED"
    assert "GANG_LIMIT" in row.Rejected_Candidates


def test_other_rejection_reasons():
    spec = load_catalog().spec()
    s = spec.copy(); s.loc["DPS_LC", "Gang_Allowed"] = False
    assert ganging.rail_candidates(0.8, 3.5, s, 1.0)[1][0]["code"] == "GANG_NOT_ALLOWED"
    assert ganging.rail_candidates(0.8, 0.2, s, 1.0)[0][0][0] in ("DPS_LC", "DPS_HC")           # a single channel needs no gang
    s = spec.copy(); s.loc["DPS_LC", "Ch_Max_Voltage_V"] = 3.0
    c, r = ganging.rail_candidates(3.3, 0.4, s, 1.0)
    assert [x["code"] for x in r] == ["VOLTAGE"] and r[0]["type"] == "DPS_LC" and [x[0] for x in c] == ["DPS_HC"]
    c, r = ganging.rail_candidates(0.8, 40.0, spec, 1.0)                                          # 20 HC channels > 4 on a card; 160 LC > 32
    assert not c and {x["code"] for x in r} == {"GANG_LIMIT"}      # the old demo cards limit a gang to the card size


def test_no_candidate_is_reported_not_hidden(ds, cfg, clean, cat_spec):
    spec = cat_spec.copy(); spec["Ch_Max_Voltage_V"] = spec.Ch_Max_Voltage_V.where(spec.Resource_Class != "DPS", 1.0)
    p = lc.plan(clean, ds["rails"], spec, dict(cfg, inventory=None), 1)
    r = rail_rows(p)
    assert not p["feasible"] and r.loc["VDD_IO33", "Selection"] == "NO_CANDIDATE" and "VOLTAGE" in r.loc["VDD_IO33", "Rejected_Candidates"]


def test_unlimited_ganging_has_no_width_limit_but_stays_on_one_card():
    s = load_catalog().spec("exa_scale_reference")
    c, r = ganging.rail_candidates(0.8, 200.0, s, 1.0)                                            # 200 A below 1 V: no width limit (unlimited ganging)
    assert [x[0] for x in c][0] == "XHC32" and dict(c)["XHC32"] == 10 and dict(c)["XPS256"] == 200 and not r
    c, r = ganging.rail_candidates(0.8, 400.0, s, 1.0)                                            # 20 XHC32 channels fit on one card, 400 XPS256 do not
    assert dict(c) == {"XHC32": 20} and [(x["type"], x["code"]) for x in r] == [("XPS256", "GANG_EXCEEDS_CARD")]
    c, r = ganging.rail_candidates(0.8, 700.0, s, 1.0)                                            # more than one card can carry: rejected, never silently split
    assert not c and {x["code"] for x in r} == {"GANG_EXCEEDS_CARD"}


# ---- ranking
def test_cost_ranking_prefers_lowest_cost_and_default_does_not_change(cat_spec):
    legacy, _ = ganging.rail_candidates(0.8, 3.5, cat_spec, 1.0)
    cost, _ = ganging.rail_candidates(0.8, 3.5, cat_spec, 1.0, "cost")
    assert legacy[0][0] == "DPS_HC" and sorted(legacy) == sorted(cost)
    assert cost[0][0] == "DPS_LC"                       # 2 x 14/32 = 0.875 < 3 x 2/4 = 1.5
    with pytest.raises(ValueError):
        ganging.check_rank("random")


def test_cost_ranking_through_plan_still_verifies(ds, cfg, clean, cat_spec):
    p = lc.plan(clean, ds["rails"], cat_spec, dict(cfg, inventory=None, gang_rank="cost"), 4)
    assert p["feasible"] and p["gang_rank"] == "cost" and lc.verify_plan(p, clean, ds["rails"], cat_spec, cfg) == []
    assert client.post("/api/analyze", json={"gang_rank": "weird"}).status_code == 422


# ---- risks
def test_card_supply_limit_risk(ds, cfg, clean, cat_spec):
    spec = cat_spec.copy(); spec.loc["DPS_HC", "Card_Max_Current_A"] = 4.0           # one HC card carries VDD_CORE (3.5) + VDD_DDR (1.2) = 4.7 A
    p = lc.plan(clean, ds["rails"], spec, dict(cfg, inventory=None), 1)
    res = dict(cfg=dict(cfg), spec=spec, plan=p, power=lc.power_table(p, spec, cfg), socket=None, target_sites=1, handler_limit=8)
    risks = lc.risk_list(res)
    hit = [r for r in risks if "supply limit" in r["Risk"]]
    carried = lc.railmap_explained(p).groupby("Card").Current_A.sum()
    assert (carried.filter(like="DPS_HC") > 4.0).any() and hit and hit[0]["Severity"] == "High"
    ok = lc.risk_list(dict(res, spec=cat_spec))
    assert not [r for r in ok if "supply limit" in r["Risk"]]


# ---- reference profile and API
def test_reference_profile_uses_xhc32_for_high_current_rails_and_reports_it():
    j = client.post("/api/analyze", json={"use_advisor": False, "catalog_profile": "exa_scale_reference"}).json()
    rm = pd.DataFrame(j["railmap"]); s1 = rm[rm.Site == "S1"].set_index("Rail")
    assert s1.loc["VDD_CORE", "Card_Type"] == "XHC32" and s1.loc["VDD_SERDES", "Card_Type"] == "XPS256"
    assert {"Selection", "Rejected_Candidates"} <= set(rm.columns) and j["gang_rank"] == "legacy"


def test_api_default_payload_has_selection_columns():
    j = client.post("/api/analyze", json={"use_advisor": False}).json()
    rm = pd.DataFrame(j["railmap"])
    assert set(rm.Selection) == {"RANK1"} and j["catalog_version"] == "1.0"
