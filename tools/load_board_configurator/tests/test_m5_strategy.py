"""M5.3 - the site_affinity strategy is selectable; feasibility never depends on it."""
import pytest

from app import config
from app.engine import engine_api as api


@pytest.fixture(scope="module")
def ds():
    d = api.load_dataset(config.DATASET_XLSX)
    d["clean"], _ = api.analyse_pins(d["pins"])
    return d


def _analyse(ds, strategy, inv=None, target=8):
    cfg = api.cfg_from_system(ds["system"], config.BOARD_XLSX, inventory=inv)
    return api.analyse(ds["pins"], ds["rails"], ds["spec"], cfg, ds["system"], target, config.BOARD_XLSX, config.PAST_XLSX, None,
                       use_advisor=False, device="X", scenario="I" if inv else "B", strategy=strategy)


def test_default_strategy_is_capacity_first(ds):
    r = _analyse(ds, None)
    assert (r["strategy"], r["strategy_used"], r["strategy_note"]) == ("capacity_first", "capacity_first", "")


@pytest.mark.parametrize("inv", [None, "installed"])
def test_affinity_gives_same_feasibility_and_maxima(ds, inv):
    inv = dict(ds["installed"]) if inv else None
    a, b = _analyse(ds, "capacity_first", inv), _analyse(ds, "site_affinity", inv)
    assert a["max_resource_sites"] == b["max_resource_sites"]
    assert a["recommended"] == b["recommended"] and a["status"] == b["status"]
    assert [p["feasible"] for p in a["plans"]] == [p["feasible"] for p in b["plans"]]
    assert b["strategy"] == "site_affinity" and b["strategy_used"] in ("site_affinity", "capacity_first")
    assert b["violations"] == []                                   # independent verifier is clean for the affinity mapping


def test_affinity_is_used_when_it_fits_and_never_needs_more_slots(ds):
    b = _analyse(ds, "site_affinity")
    cf = api.plan(ds["clean"], ds["rails"], ds["spec"], api.cfg_from_system(ds["system"], config.BOARD_XLSX), 8, strategy="capacity_first")
    assert b["plan"]["slots_used"] <= cf["slots_used"]
    if b["strategy_used"] == "capacity_first":
        assert b["strategy_note"]                                  # a fallback is always explained


def test_ml_cannot_change_feasibility_note(ds):
    """The advisor is switched off here and the engine result carries no ML value (README rule kept)."""
    r = _analyse(ds, "capacity_first")
    assert r["advisor"] is None and r["status"] == "FEASIBLE"
