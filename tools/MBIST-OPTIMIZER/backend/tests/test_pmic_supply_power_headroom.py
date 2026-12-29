"""Isolated tests for Global + Per-Supply Power Limits & Headroom (Active & Total modes)."""

from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.errors import SchedulingError
from app.data.pmic_adapter import load_pmic_inventory
from app.main import app
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.pmic_engine import (
    _compute_supply_peak_active_powers,
    _compute_supply_peak_total_powers,
    create_custom_power_scenario,
    run_pmic_optimizer,
    run_pmic_recommendation,
    validate_schedule,
)

client = TestClient(app)
ALL_ALGOS = ("cpsat", "first_fit_decreasing", "longest_processing_time", "first_fit", "serial")


def _make_synthetic_inventory() -> tuple[Inventory, dict[str, float]]:
    rows = [
        ("M_A0", "SRAM_SP", "6T", 1024, 32, 32768, 1, 25.0, 2.0, 0.1, 0.1, "PD_ALPHA", "Z0", "CTRL_ALPHA_0", False, 0, 0, 1000, 40.0),
        ("M_A1", "SRAM_SP", "6T", 1024, 32, 32768, 1, 25.0, 2.0, 0.2, 0.1, "PD_ALPHA", "Z0", "CTRL_ALPHA_1", False, 0, 0, 1000, 40.0),
        ("M_B0", "SRAM_SP", "6T", 1024, 32, 32768, 1, 25.0, 3.0, 0.3, 0.1, "PD_BETA", "Z1", "CTRL_BETA_0", False, 0, 0, 1500, 60.0),
    ]
    cols = [
        "mem_id", "mem_type", "bitcell", "words", "width_bits", "total_bits",
        "ports", "test_clock_mhz", "test_power_mw", "x_mm", "y_mm",
        "power_domain", "irdrop_zone", "controller_id", "has_repair",
        "spare_rows", "spare_cols", "march_ss_cycles", "march_ss_time_us",
    ]
    df = pd.DataFrame(rows, columns=cols)
    leakage = {"M_A0": 0.2, "M_A1": 0.2, "M_B0": 0.3}
    return Inventory(df), leakage


def test_vdd_core_aggregates_both_sram_controllers_active_and_total():
    inv = load_pmic_inventory()

    # Cap VDD_CORE at 6.0 mW: prevents CTRL_SRAM_0 + CTRL_SRAM_1 (4.5 + 4.5 = 9.0 mW) from running together
    sc_tight = create_custom_power_scenario(
        power_limit_mw=80.0,
        power_limit_mode="active",
        supply_power_caps_mw={"VDD_CORE": 6.0},
    )
    for algo in ALL_ALGOS:
        res = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_tight)
        assert res.validation.is_valid, f"{algo}: {res.validation.violations}"
        assert res.validation.supply_power_satisfied is True
        assert res.supply_peak_active_power_mw["VDD_CORE"] <= 6.0 + 1e-6
        assert res.supply_peak_active_power_mw["VDD_CORE"] == 4.5
        assert res.supply_power_headroom_mw == {"VDD_CORE": 1.5}
        for sess in res.sessions:
            core_ctrls = [c for c in sess.controller_ids if c in ("CTRL_SRAM_0", "CTRL_SRAM_1")]
            assert len(core_ctrls) <= 1

    # Total mode: VDD_CORE at 9.3 mW allows both controllers (8 * 0.05 = 0.40 leak + 2 * 4.45 = 9.30 mW)
    sc_total = create_custom_power_scenario(
        power_limit_mw=15.0,
        power_limit_mode="total",
        supply_power_caps_mw={"VDD_CORE": 9.3, "VDD_AON": 2.0, "VDD_IO_ANA": 2.34},
    )
    for algo in ALL_ALGOS:
        res = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_total)
        assert res.validation.is_valid, f"{algo}: {res.validation.violations}"
        assert res.validation.supply_power_satisfied is True
        assert res.supply_peak_total_power_mw["VDD_CORE"] <= 9.3 + 1e-6
        assert res.supply_peak_total_power_mw["VDD_AON"] <= 2.0 + 1e-6
        assert res.supply_peak_total_power_mw["VDD_IO_ANA"] <= 2.34 + 1e-6
        assert set(res.supply_power_headroom_mw.keys()) == {"VDD_AON", "VDD_CORE", "VDD_IO_ANA"}
        assert all(v >= 0.0 for v in res.supply_power_headroom_mw.values())


def test_infeasible_supply_caps_diagnostics_active_vs_total():
    inv = load_pmic_inventory()

    # Single SRAM is 4.50 mW active, but 4.50 + 7 * 0.05 = 4.85 mW total on VDD_CORE
    sc_act = create_custom_power_scenario(
        power_limit_mw=80.0,
        power_limit_mode="active",
        supply_power_caps_mw={"VDD_CORE": 4.60},
    )
    res_act = run_pmic_optimizer(inv, algorithm="cpsat", scenario=sc_act)
    assert res_act.feasibility_status == "OPTIMAL"
    assert res_act.supply_power_headroom_mw == {"VDD_CORE": 0.1}

    sc_tot = create_custom_power_scenario(
        power_limit_mw=80.0,
        power_limit_mode="total",
        supply_power_caps_mw={"VDD_CORE": 4.60},
    )
    for algo in ALL_ALGOS:
        res_tot = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_tot)
        assert res_tot.feasibility_status == "INFEASIBLE"
        assert not res_tot.validation.is_valid
        assert res_tot.rejection_reason is not None
        assert "VDD_CORE" in res_tot.rejection_reason

    violated = validate_schedule(res_act.sessions, inv, sc_tot)
    assert violated.is_valid is False
    assert violated.supply_power_satisfied is False
    assert any("VDD_CORE" in v for v in violated.violations)


def test_dynamic_supply_discovery_on_synthetic_inventory():
    inv, leakage = _make_synthetic_inventory()

    # PD_ALPHA has CTRL_ALPHA_0 (2.0) and CTRL_ALPHA_1 (2.0); total leakage = 0.4; combined total = 4.0 mW
    sc_tight = create_custom_power_scenario(
        power_limit_mw=10.0,
        power_limit_mode="total",
        supply_power_caps_mw={"PD_ALPHA": 3.0},
        leakage_by_memory=leakage,
    )
    for algo in ALL_ALGOS:
        res = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_tight)
        assert res.validation.is_valid
        peaks = _compute_supply_peak_total_powers(res.sessions, inv, leakage)
        assert peaks["PD_ALPHA"] <= 3.0 + 1e-6
        assert res.session_count >= 2


def test_invalid_supply_ids_and_limits_rejected():
    inv = load_pmic_inventory()
    with pytest.raises(SchedulingError, match="Unknown supply_id"):
        run_pmic_recommendation(inv, power_limit_mw=11.0, supply_power_caps_mw={"VDD_UNKNOWN": 5.0})

    with pytest.raises(SchedulingError, match="greater than 0 mW"):
        create_custom_power_scenario(power_limit_mw=11.0, supply_power_caps_mw={"VDD_CORE": 0.0})

    resp_bad_sup = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 11.0, "supply_power_caps_mw": {"VDD_FAKE": 4.0}, "algorithm": "cpsat"},
    )
    assert resp_bad_sup.status_code == 422

    resp_neg_sup = client.post(
        "/api/scheduling/pmic/recommend",
        json={"global_power_cap_mw": 11.0, "supply_power_caps_mw": {"VDD_CORE": -1.0}},
    )
    assert resp_neg_sup.status_code == 422


def test_api_supply_caps_and_cycle_power_integration():
    # Default omitted supply caps -> identical to baseline
    r_default = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 11.0, "algorithm": "cpsat"},
    )
    assert r_default.status_code == 200
    d_default = r_default.json()
    assert d_default["total_makespan_ms"] == 24.33024
    assert d_default["supply_power_headroom_mw"] == {}
    assert set(d_default["supply_peak_active_power_mw"].keys()) == {"VDD_AON", "VDD_CORE", "VDD_IO_ANA"}
    assert set(d_default["supply_peak_total_power_mw"].keys()) == {"VDD_AON", "VDD_CORE", "VDD_IO_ANA"}

    # Simultaneous global + supply limits via /recommend in total mode
    r_rec = client.post(
        "/api/scheduling/pmic/recommend",
        json={
            "global_power_cap_mw": 11.0,
            "power_limit_mode": "total",
            "supply_power_caps_mw": {"VDD_CORE": 6.0, "VDD_AON": 2.1},
        },
    )
    assert r_rec.status_code == 200
    d_rec = r_rec.json()
    assert d_rec["is_feasible"] is True
    assert d_rec["peak_total_power_mw"] <= 11.0 + 1e-6
    assert set(d_rec["supply_power_headroom_mw"].keys()) == {"VDD_AON", "VDD_CORE"}
    assert d_rec["supply_peak_active_power_mw"]["VDD_CORE"] <= 4.5 + 1e-6
    assert d_rec["supply_power_headroom_mw"]["VDD_CORE"] >= 1.15
    assert d_rec["supply_power_headroom_mw"]["VDD_AON"] >= 0.0

    # Cycle-power analysis with supply_power_caps_mw
    r_cyc = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={
            "power_limit_mw": 11.0,
            "power_limit_mode": "active",
            "supply_power_caps_mw": {"VDD_CORE": 6.0},
            "algorithm": "cpsat",
        },
    )
    assert r_cyc.status_code == 200
    assert r_cyc.json()["is_feasible"] is True


def test_pmic_7a_default_supply_limits_active_total_and_infeasible():
    defaults = {"VDD_AON": 2.0, "VDD_CORE": 10.0, "VDD_IO_ANA": 2.5}

    for mode in ("active", "total"):
        r = client.post(
            "/api/scheduling/pmic/recommend",
            json={
                "power_limit_mw": 11.0,
                "power_limit_mode": mode,
                "supply_power_caps_mw": defaults,
            },
        )
        assert r.status_code == 200
        d = r.json()
        assert d["is_feasible"] is True
        assert set(d["supply_power_headroom_mw"].keys()) == {"VDD_AON", "VDD_CORE", "VDD_IO_ANA"}
        assert all(v >= 0.0 for v in d["supply_power_headroom_mw"].values())
        if mode == "active":
            assert d["supply_power_headroom_mw"] == {"VDD_AON": 0.2, "VDD_CORE": 1.0, "VDD_IO_ANA": 0.3}
        else:
            assert d["supply_power_headroom_mw"]["VDD_AON"] == 0.01
            assert d["supply_power_headroom_mw"]["VDD_IO_ANA"] == 0.16

    # Tightening VDD_AON to 1.9 mW in Total mode is infeasible (1.99 > 1.90)
    r_inf = client.post(
        "/api/scheduling/pmic/recommend",
        json={
            "power_limit_mw": 11.0,
            "power_limit_mode": "total",
            "supply_power_caps_mw": {"VDD_AON": 1.9, "VDD_CORE": 10.0, "VDD_IO_ANA": 2.5},
        },
    )
    assert r_inf.status_code == 200
    d_inf = r_inf.json()
    assert d_inf["is_feasible"] is False
    assert d_inf["feasibility_status"] == "INFEASIBLE"
    assert "VDD_AON" in (d_inf["rejection_reason"] or "")
