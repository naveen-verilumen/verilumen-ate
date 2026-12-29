"""M5.1 - the split engine (via app.engine.engine_api) gives exactly the legacy results.

Acceptance: "All existing tests pass unchanged" and the verified numbers do not move:
Target 8 sites = 26/32 slots, resource max 9, socket limit 8; Installed default = 4 sites (first fail 5).
"""
import pandas as pd
import pytest

from app import config
from app.engine import engine_api as api
from app.engine import lb_configurator_legacy as legacy

KEYS = ("status", "max_resource_sites", "max_sites", "recommended", "explanation", "violations")
FRAMES = ("sweep", "util", "power")


@pytest.fixture(scope="module")
def ds():
    return legacy.load_dataset(config.DATASET_XLSX)


def _run(mod, ds, target, scenario, inv=None, pins=None, **kw):
    cfg = mod.cfg_from_system(ds["system"], config.BOARD_XLSX, inventory=inv, **kw)
    return mod.analyse(ds["pins"] if pins is None else pins, ds["rails"], ds["spec"], cfg, ds["system"], target,
                       config.BOARD_XLSX, config.PAST_XLSX, None, use_advisor=False, device="X", scenario=scenario)


def _same(a, b):
    for k in KEYS:
        assert a[k] == b[k], k
    for k in FRAMES:
        pd.testing.assert_frame_equal(a[k].reset_index(drop=True), b[k].reset_index(drop=True), check_dtype=False)
    assert a["risks"] == b["risks"]
    for k in ("pinmap", "railmap", "cards", "utilmap"):
        pd.testing.assert_frame_equal(a["plan"][k].reset_index(drop=True), b["plan"][k].reset_index(drop=True), check_dtype=False)


def test_target_8_sites_identical_and_verified_numbers(ds):
    a, b = _run(legacy, ds, 8, "B"), _run(api, ds, 8, "B")
    _same(a, b)
    assert (b["max_resource_sites"], b["max_sites"], b["recommended"]) == (9, 8, 8)
    assert b["plan"]["slots_used"] == 26 and b["plan"]["slots_total"] == 32
    assert b["strategy"] == "capacity_first" and b["strategy_used"] == "capacity_first"


def test_installed_default_is_4_sites(ds):
    inv = dict(ds["installed"])
    a, b = _run(legacy, ds, 8, "I", inv), _run(api, ds, 8, "I", dict(inv))
    _same(a, b)
    assert b["max_resource_sites"] == 4
    assert next(p for p in b["plans"] if not p["feasible"])["n"] == 5


def test_edited_inventory_identical(ds):
    inv = dict(ds["installed"], DIG1G6=ds["installed"]["DIG1G6"] + 4, DPS_HC=8, DPS_LC=4)
    a = _run(legacy, ds, 8, "I", dict(inv), total_slots=1024, utility_total=512)
    b = _run(api, ds, 8, "I", dict(inv), total_slots=1024, utility_total=512)
    _same(a, b)


def test_small_device_without_ddr_identical(ds):
    pins = ds["pins"][ds["pins"].Group_Port != "DDR"]
    _same(_run(legacy, ds, 8, "B", pins=pins), _run(api, ds, 8, "B", pins=pins))


def test_invalid_pin_list_identical(ds):
    bad = pd.concat([ds["pins"], ds["pins"].iloc[[0]]])             # duplicate pin name
    a, b = _run(legacy, ds, 8, "B", pins=bad), _run(api, ds, 8, "B", pins=bad)
    assert a["status"] == b["status"] == "INVALID_INPUT"
    assert a["explanation"] == b["explanation"]
    assert a["risks"] == b["risks"]


def test_plan_and_sweep_signatures_unchanged(ds):
    pins, _ = legacy.analyse_pins(ds["pins"])
    cfg = legacy.cfg_from_system(ds["system"], config.BOARD_XLSX)
    p1, p2 = legacy.plan(pins, ds["rails"], ds["spec"], cfg, 5), api.plan(pins, ds["rails"], ds["spec"], cfg, 5)
    pd.testing.assert_frame_equal(p1["pinmap"], p2["pinmap"])
    s1, m1 = legacy.sweep(pins, ds["rails"], ds["spec"], cfg)
    s2, m2 = api.sweep(pins, ds["rails"], ds["spec"], cfg)
    assert m1 == m2 and [p["feasible"] for p in s1] == [p["feasible"] for p in s2]


def test_unknown_strategy_is_rejected(ds):
    with pytest.raises(ValueError):
        api.analyse(ds["pins"], ds["rails"], ds["spec"], api.cfg_from_system(ds["system"], config.BOARD_XLSX), ds["system"], 8,
                    config.BOARD_XLSX, config.PAST_XLSX, None, use_advisor=False, strategy="nope")


def test_unlisted_names_fall_through_to_legacy():
    assert api.DEFAULT_CFG is legacy.DEFAULT_CFG
    assert callable(api.write_dataset_workbook) and callable(api.build_report)
