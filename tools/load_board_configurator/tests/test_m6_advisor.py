"""M6 checks: advisor wrapper, background job, cache. Runs the real advisor (about 10-15 s per run, done a few times only)."""
import json
import os, sys, tempfile, time
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "app", "data")
for _p in (ROOT, os.path.join(ROOT, "app", "engine"), os.path.join(ROOT, "app", "advisor")):  # advisor folder: the legacy run_advisor does "import loadboard_advisor"
    if _p not in sys.path:
        sys.path.insert(0, _p)

import lb_configurator_legacy as legacy
from app.engine import planner
from app.advisor import loadboard_advisor as adv
from app.advisor.runner import run_advisor
from app.jobs import JobManager
from app.cache import make_key, ResultCache

BOARD, PAST = os.path.join(DATA, "05_Board_Inputs.xlsx"), os.path.join(DATA, "06_Past_Boards.xlsx")


@pytest.fixture(scope="module")
def ds():
    return legacy.load_dataset(os.path.join(DATA, "Tester_Dataset.xlsx"))


@pytest.fixture(scope="module")
def cfg(ds):
    return legacy.cfg_from_system(ds["system"], BOARD)


@pytest.fixture(scope="module")
def clean(ds):
    df, issues = legacy.analyse_pins(ds["pins"])
    assert not [i for i in issues if i["level"] == "ERROR"]
    return df


@pytest.fixture(scope="module")
def p8(ds, clean, cfg):
    return planner.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), 8)


@pytest.fixture(scope="module")
def brief(ds, clean, p8):
    """Engine plan -> temp workbooks -> advisor (one run shared by several tests)."""
    return run_advisor(clean, ds["rails"], ds["spec"], ds["system"], p8, BOARD, PAST, "B")


# ---- M6.1 identical to the prototype
def test_wrapper_equals_prototype(ds, clean, cfg, p8, brief):
    out = tempfile.mkdtemp()
    old = legacy.run_advisor(clean, ds["rails"], ds["spec"], ds["system"], p8, BOARD, PAST, out, "B")
    a, b = json.dumps(brief, sort_keys=True, default=str), json.dumps(old, sort_keys=True, default=str)
    assert a == b


def test_temp_folder_is_deleted(ds, clean, p8):
    before = {d for d in os.listdir(tempfile.gettempdir()) if d.startswith("lbc_run_")}
    # run once with a very small plan to keep this check fast
    small = planner.plan(clean, ds["rails"], ds["spec"], {"total_slots": 32, "utility_total": 32, "hc_threshold_a": 1.0,
                                                          "inventory": None}, 1)
    run_advisor(clean, ds["rails"], ds["spec"], ds["system"], small, BOARD, PAST, "B")
    after = {d for d in os.listdir(tempfile.gettempdir()) if d.startswith("lbc_run_")}
    assert after == before


def test_keep_outputs_dir(ds, clean, p8, brief):
    out = os.path.join(tempfile.mkdtemp(), "kept")
    run_advisor(clean, ds["rails"], ds["spec"], ds["system"], p8, BOARD, PAST, "B", keep_outputs_dir=out)
    assert os.path.exists(os.path.join(out, "LoadBoard_Brief.xlsx")) and os.path.exists(os.path.join(out, "brief.json"))
    assert len(os.listdir(os.path.join(out, "dash"))) == 9


# ---- M6.5 the only edit to the original advisor
def test_kpi_id_follows_scenario(ds, clean, cfg):
    p = planner.plan(clean, ds["rails"], ds["spec"], dict(cfg, inventory=ds["installed"]), 2)
    out = os.path.join(tempfile.mkdtemp(), "o")
    run_advisor(clean, ds["rails"], ds["spec"], ds["system"], p, BOARD, PAST, "I", keep_outputs_dir=out)
    import pandas as pd
    assert pd.read_csv(os.path.join(out, "dash", "lb_kpi.csv")).loc[0, "id"] == "I"


# ---- M6 done-when: Target sheets through the advisor reproduce the Brief
def test_reproduces_brief_from_target_sheets():
    out = tempfile.mkdtemp()
    b = adv.advise(os.path.join(DATA, "Tester_Dataset.xlsx"), os.path.join(DATA, "Tester_Results.xlsx"), BOARD, PAST, out, "B")
    assert b["layers"] == 24 and b["hs_laminate"] == "LOW-LOSS" and b["socket"] == "SKT-SHORT"
    assert (b["worst_serdes_in_before"], b["worst_serdes_in"]) == (15.3, 11.87)
    assert (b["ddr_max_mm"], b["ddr_skew_mm"]) == (221.6, 71.6)
    assert b["total_current_a"] == 51.4


# ---- M6.2 background job
def test_submit_returns_immediately_and_job_completes(ds, clean, cfg, p8):
    jm = JobManager()
    t0 = time.time()
    jid = jm.submit_advisor(clean, ds["rails"], ds["spec"], ds["system"], p8, BOARD, PAST, cfg, "B")
    assert time.time() - t0 < 1.0
    assert jm.get(jid)["status"] in ("queued", "running", "done")
    j = jm.wait(jid, 180)
    assert j["status"] == "done" and j["result"]["layers"] >= 8 and j["cached"] is False
    # ---- M6.3 cache: identical request is served from cache in < 100 ms
    t1 = time.time()
    jid2 = jm.submit_advisor(clean, ds["rails"], ds["spec"], ds["system"], p8, BOARD, PAST, cfg, "B")
    j2 = jm.get(jid2)
    assert time.time() - t1 < 0.1 and j2["status"] == "done" and j2["cached"] is True
    assert j2["result"] is j["result"]
    jm.shutdown()


def test_failed_job_reports_clean_error(ds, clean, cfg, p8):
    jm = JobManager()
    jid = jm.submit_advisor(clean, ds["rails"], ds["spec"], ds["system"], p8, "/nope/missing_board.xlsx", PAST, cfg, "B")
    j = jm.wait(jid, 60)
    assert j["status"] == "failed" and j["error"] and "/nope" not in j["error"] and "missing_board" not in j["error"]
    jm.shutdown()


def test_unknown_job_id_is_none():
    assert JobManager().get("nope") is None


# ---- cache key behaviour
def test_cache_key_changes_with_input(ds, clean, cfg):
    k = make_key(clean, ds["rails"], ds["spec"], cfg, "B", 8)
    assert k == make_key(clean.copy(), ds["rails"].copy(), ds["spec"].copy(), dict(cfg), "B", 8)
    assert k != make_key(clean, ds["rails"], ds["spec"], cfg, "I", 8)
    assert k != make_key(clean, ds["rails"], ds["spec"], cfg, "B", 4)
    assert k != make_key(clean, ds["rails"], ds["spec"], dict(cfg, total_slots=20), "B", 8)
    c2 = clean.copy(); c2.loc[0, "Data_Rate_Mbps"] = 123
    assert k != make_key(c2, ds["rails"], ds["spec"], cfg, "B", 8)


def test_cache_eviction():
    c = ResultCache(max_items=2)
    c.put("a", 1); c.put("b", 2); c.put("c", 3)
    assert c.get("a") is None and c.get("c") == 3 and len(c) == 2
