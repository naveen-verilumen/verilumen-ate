"""Checks that the modules work together: M1/M2/M3 rules run inside the M5 split engine, also on M7/M8 samples."""
import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import config, service
from app.engine import engine_api as api
from app.engine import lb_configurator_legacy as legacy
from app.main import app

client = TestClient(app)
SAMPLES = [s["id"] for s in client.get("/api/samples").json()]
PROFILES = ("default", "exa_scale_reference")
CARD = ("cheapest_first", "spare_first", "fewest_slots")
RANK = ("legacy", "cost")


@pytest.mark.parametrize("profile", PROFILES)
@pytest.mark.parametrize("card", CARD)
@pytest.mark.parametrize("rank", RANK)
def test_split_engine_matches_single_file_engine(profile, card, rank):
    d = service.base(profile)
    pins, _ = legacy.analyse_pins(d["pins"])
    cfg = legacy.cfg_from_system(d["system"], config.BOARD_XLSX, card_strategy=card, gang_rank=rank)
    for n in (1, 4, 9, 10):
        a = legacy.plan(pins, d["rails"], d["spec"], cfg, n)
        b = api.plan(pins, d["rails"], d["spec"], cfg, n)
        assert a["feasible"] == b["feasible"] and a["reasons"] == b["reasons"]
        for k in ("pinmap", "railmap", "cards", "pin_reasons", "rail_notes"):
            pd.testing.assert_frame_equal(a[k], b[k])


def _run(**kw):
    r = client.post("/api/analyze", json=dict(use_advisor=False, **kw))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("sample", SAMPLES)
@pytest.mark.parametrize("profile", PROFILES)
@pytest.mark.parametrize("strategy", ("capacity_first", "site_affinity"))
def test_every_sample_runs_with_every_option(sample, profile, strategy):
    up = client.post(f"/api/samples/{sample}/load").json()
    kw = dict(pinlist_id=up["pinlist_id"], device=up["device"], catalog_profile=profile, strategy=strategy)
    res = _run(**kw)
    assert res["violations"] == []
    if res["status"] != "INVALID_INPUT":
        rows = client.get(f"/api/pinmap/{res['run_id']}").json()
        assert "Reason" in str(rows)
        assert client.get(f"/api/report/{res['run_id']}").status_code == 200


def test_site_affinity_keeps_reason_codes_and_rail_explanations():
    d = service.base()
    pins, _ = legacy.analyse_pins(d["pins"])
    cfg = legacy.cfg_from_system(d["system"], config.BOARD_XLSX, total_slots=64)
    p = api.plan(pins, d["rails"], d["spec"], cfg, 8, strategy="site_affinity")
    assert p["feasible"] and len(p["pin_reasons"]) == len(p["pinmap"]) and len(p["rail_notes"]) == len(p["railmap"])
    assert api.verify_plan(p, pins, d["rails"], d["spec"], cfg) == []


def test_site_affinity_falls_back_for_other_card_preferences():
    res = _run(card_strategy="spare_first", strategy="site_affinity")
    assert res["strategy_used"] == "capacity_first"


def test_demo_numbers_unchanged():
    t = _run()
    assert (t["max_resource_sites"], t["max_sites"], t["recommended"]) == (9, 8, 8)
    assert _run(scenario="installed")["max_resource_sites"] == 4


def test_a_list_without_rails_stays_marked_power_not_checked_with_all_options():
    up = client.post("/api/pinlist/validate", files={"file": ("x.csv", b"signal,direction,speed\nGPIO0,inout,100\nGPIO1,in,100\n")}).json()
    res = _run(pinlist_id=up["pinlist_id"], device="X", catalog_profile="exa_scale_reference", strategy="site_affinity", gang_rank="cost")
    assert "POWER NOT CHECKED" in res["explanation"]
    assert client.get(f"/api/report/{res['run_id']}").status_code == 200


def test_site_affinity_never_overfills_a_card():
    d = service.base()
    pins = pd.DataFrame([dict(Pin_Name=f"GPIO{i}", Pin_Type="DIG_IO", Group_Port="GPIO", Data_Rate_Mbps=100, Voltage_V=1.8) for i in range(200)])
    pins, _ = legacy.analyse_pins(pins)
    cfg = legacy.cfg_from_system(d["system"], config.BOARD_XLSX)
    rails = d["rails"].iloc[:1]
    p = api.plan(pins, rails, d["spec"], cfg, 1, strategy="site_affinity")
    assert (p["cards"].Channels_Used <= p["cards"].Channels_Total).all()
    assert api.verify_plan(p, pins, rails, d["spec"], cfg) == []
