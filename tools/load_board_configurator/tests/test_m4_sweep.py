"""M4 checks: sweep.py matches the prototype, and the single-bottleneck cases (tests C-F) give hand-calculated maxima."""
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
from app.engine import sweep as sw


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
def target(ds, clean, cfg):
    plans, mx = sw.sweep(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None))
    return plans, mx


def plentiful(spec, **over):
    inv = {t: 20 for t in spec.index}
    inv.update(over)
    return inv


def installed(ds, clean, cfg, inv, **c):
    return sw.sweep(clean, ds["rails"], ds["spec"], dict(cfg, inventory=inv, total_slots=1024, utility_total=512, **c))


# ---- M4.1 sweep
def test_target_demo_max_9_socket_8(target, cfg):
    plans, mx = target
    assert len(plans) == 16
    assert mx == 9 and min(mx, cfg["handler_sites"]) == 8
    assert [p["n"] for p in plans if p["feasible"]] == list(range(1, 10))


def test_sweep_equals_prototype(ds, clean, cfg):
    a, ma = sw.sweep(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), 10)
    b, mb = legacy.sweep(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None), 10)
    assert ma == mb
    pd.testing.assert_frame_equal(sw.sweep_table(a, ds["spec"]), legacy.sweep_table(b, ds["spec"]), check_dtype=False)


# ---- M4.2 limiting resource
def test_target_first_failure_is_10_on_slots(target):
    ff = sw.first_failure(target[0])
    assert ff["n"] == 10 and ff["limiting"] == ["Tester slots"]


def test_installed_fails_at_5(ds, clean, cfg):
    plans, mx = sw.sweep(clean, ds["rails"], ds["spec"], dict(cfg, inventory=ds["installed"]))
    assert mx == 4
    ff = sw.first_failure(plans)
    assert ff["n"] == 5 and {"HSIO16", "AWG8", "DGT16"} <= set(ff["limiting"])


# ---- M4.3 recommendation rule
@pytest.mark.parametrize("req,rec,status", [(8, 8, "FEASIBLE"), (12, 8, "PARTIAL (reduce sites)"), (9, 8, "PARTIAL (reduce sites)"), (4, 4, "FEASIBLE")])
def test_recommendation_rule(target, cfg, req, rec, status):
    plans, mx = target
    r = sw.recommend(plans, mx, req, cfg["handler_sites"])
    assert (r["recommended"], r["status"]) == (rec, status)


def test_no_site_fits_is_infeasible(ds, clean, cfg):
    plans, mx = installed(ds, clean, cfg, plentiful(ds["spec"], HSIO16=0))
    assert mx == 0
    assert sw.recommend(plans, mx, 8, 8)["status"] == "INFEASIBLE"


def test_explanation_text(target, cfg):
    plans, mx = target
    t = sw.explain(plans, plans[11], 12, mx, cfg["handler_sites"])
    assert t.startswith("FAIL at 12 site(s)") and "socket array allows only 8" in t
    assert "Resource-limited maximum = 9" in t and "Site count 10 is the first to fail" in t
    assert sw.explain(plans, plans[7], 8, mx, 8).startswith("PASS: 8 site(s)")


# ---- tests C-F: one bottleneck at a time, hand-calculated maximum
def test_C_hsio16(ds, clean, cfg):          # 1 card x 32 ch / 8 SerDes pins per site = 4
    plans, mx = installed(ds, clean, cfg, plentiful(ds["spec"], HSIO16=1))
    assert mx == 4 and sw.first_failure(plans)["limiting"] == ["HSIO16"]


def test_F_awg8(ds, clean, cfg):            # 1 card x 8 ch / 2 DAC pins per site = 4
    plans, mx = installed(ds, clean, cfg, plentiful(ds["spec"], AWG8=1))
    assert mx == 4 and sw.first_failure(plans)["limiting"] == ["AWG8"]


def test_E_slots(ds, clean, cfg):           # slots 20 -> largest n whose slot need <= 20
    plans, mx = sw.sweep(clean, ds["rails"], ds["spec"], dict(cfg, inventory=None, total_slots=20))
    need = {p["n"]: p["slots_used"] for p in plans}
    assert mx == max(n for n in need if all(need[k] <= 20 for k in range(1, n + 1))) == 5
    assert sw.first_failure(plans)["limiting"] == ["Tester slots"]


def test_D_power(ds, clean, cfg):           # 2 DPS_HC (8 ch) + 1 DPS_LC (32 ch): DPS runs out first
    plans, mx = installed(ds, clean, cfg, plentiful(ds["spec"], DPS_HC=2, DPS_LC=1))
    assert mx == 2
    assert set(sw.first_failure(plans)["limiting"]) <= {"DPS_HC", "DPS_LC"}


# ---- M4.4 Target vs Installed gap
def test_purchase_gap(ds, target):
    gap = sw.purchase_gap(target[0][7], ds["installed"])
    assert gap == {"AWG8": 1, "DGT16": 1, "DIG200": 2, "DPS_HC": 2, "DPS_LC": 1, "HSIO16": 1}
    assert sw.purchase_gap(target[0][7], {t: 99 for t in ds["spec"].index}) == {}
