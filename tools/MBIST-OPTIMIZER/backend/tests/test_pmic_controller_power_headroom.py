"""Isolated tests for Global + Per-Controller Power Headroom (Active & Total modes)."""

from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.errors import SchedulingError
from app.data.pmic_adapter import load_pmic_inventory
from app.main import app
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.pmic_engine import (
    _compute_controller_peak_powers,
    create_custom_power_scenario,
    run_pmic_optimizer,
    run_pmic_recommendation,
    validate_schedule,
)

client = TestClient(app)
ALL_ALGOS = ("cpsat", "first_fit_decreasing", "longest_processing_time", "first_fit", "serial")


def _make_synthetic_inventory() -> tuple[Inventory, dict[str, float]]:
    rows = [
        ("M_A0", "SRAM_SP", "6T", 1024, 32, 32768, 1, 25.0, 2.0, 0.1, 0.1, "PD_A", "Z0", "CTRL_ALPHA", False, 0, 0, 1000, 40.0),
        ("M_A1", "SRAM_SP", "6T", 1024, 32, 32768, 1, 25.0, 2.0, 0.2, 0.1, "PD_A", "Z0", "CTRL_ALPHA", False, 0, 0, 1000, 40.0),
        ("M_B0", "SRAM_SP", "6T", 1024, 32, 32768, 1, 25.0, 3.0, 0.3, 0.1, "PD_B", "Z1", "CTRL_BETA", False, 0, 0, 1500, 60.0),
        ("M_G0", "RF_2P", "HD", 512, 16, 8192, 1, 25.0, 1.5, 0.4, 0.1, "PD_G", "Z2", "CTRL_GAMMA", False, 0, 0, 500, 20.0),
    ]
    cols = [
        "mem_id", "mem_type", "bitcell", "words", "width_bits", "total_bits",
        "ports", "test_clock_mhz", "test_power_mw", "x_mm", "y_mm",
        "power_domain", "irdrop_zone", "controller_id", "has_repair",
        "spare_rows", "spare_cols", "march_ss_cycles", "march_ss_time_us",
    ]
    df = pd.DataFrame(rows, columns=cols)
    leakage = {"M_A0": 0.2, "M_A1": 0.2, "M_B0": 0.3, "M_G0": 0.1}
    return Inventory(df), leakage


def test_simultaneous_global_and_controller_caps_active_and_total_pmic():
    inv = load_pmic_inventory()

    # Active mode: global 11.0 mW + explicit controller caps
    sc_active = create_custom_power_scenario(
        power_limit_mw=11.0,
        power_limit_mode="active",
        controller_power_caps_mw={"CTRL_SRAM_0": 4.5, "CTRL_ANA_0": 2.2},
    )
    for algo in ALL_ALGOS:
        res = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_active)
        assert res.validation.is_valid, f"{algo}: {res.validation.violations}"
        assert res.validation.controller_power_satisfied is True
        assert res.controller_power_headroom_mw == {"CTRL_ANA_0": 0.0, "CTRL_SRAM_0": 0.0}
        assert set(res.controller_power_headroom_mw.keys()) == {"CTRL_ANA_0", "CTRL_SRAM_0"}

    # Total mode: global 11.0 mW + tight controller caps (4.65 mW for CTRL_SRAM_0, 2.34 mW for CTRL_ANA_0)
    sc_total = create_custom_power_scenario(
        power_limit_mw=11.0,
        power_limit_mode="total",
        controller_power_caps_mw={"CTRL_SRAM_0": 4.65, "CTRL_ANA_0": 2.34},
    )
    for algo in ALL_ALGOS:
        res = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_total)
        assert res.validation.is_valid, f"{algo}: {res.validation.violations}"
        assert res.validation.controller_power_satisfied is True
        peaks = _compute_controller_peak_powers(res.sessions, inv, sc_total)
        assert peaks["CTRL_SRAM_0"] <= 4.65 + 1e-6
        assert peaks["CTRL_ANA_0"] <= 2.34 + 1e-6
        assert res.controller_power_headroom_mw["CTRL_SRAM_0"] >= 0.0
        assert res.controller_power_headroom_mw["CTRL_ANA_0"] >= 0.0


def test_infeasible_controller_caps_diagnostics_active_vs_total():
    inv = load_pmic_inventory()

    # 4.60 mW on CTRL_SRAM_0 is FEASIBLE in Active mode (4.50 <= 4.60), INFEASIBLE in Total mode (4.65 > 4.60)
    sc_act = create_custom_power_scenario(
        power_limit_mw=80.0,
        power_limit_mode="active",
        controller_power_caps_mw={"CTRL_SRAM_0": 4.60},
    )
    res_act = run_pmic_optimizer(inv, algorithm="cpsat", scenario=sc_act)
    assert res_act.feasibility_status == "OPTIMAL"
    assert res_act.controller_power_headroom_mw == {"CTRL_SRAM_0": 0.1}

    sc_tot = create_custom_power_scenario(
        power_limit_mw=80.0,
        power_limit_mode="total",
        controller_power_caps_mw={"CTRL_SRAM_0": 4.60},
    )
    for algo in ALL_ALGOS:
        res_tot = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_tot)
        assert res_tot.feasibility_status == "INFEASIBLE"
        assert not res_tot.validation.is_valid
        assert res_tot.rejection_reason is not None
        assert "CTRL_SRAM_0" in res_tot.rejection_reason

    # validate_schedule catches controller cap violations directly
    violated_validation = validate_schedule(res_act.sessions, inv, sc_tot)
    assert violated_validation.is_valid is False
    assert violated_validation.controller_power_satisfied is False
    assert any("CTRL_SRAM_0" in v for v in violated_validation.violations)


def test_dynamic_multi_controller_concurrency_dataset_independent():
    inv, leakage = _make_synthetic_inventory()

    # Concurrency=2 on CTRL_ALPHA allows M_A0 + M_A1 (2.0 + 2.0 = 4.0 mW) together when cap is 4.5 mW
    sc_relaxed = create_custom_power_scenario(
        power_limit_mw=10.0,
        power_limit_mode="total",
        controller_power_caps_mw={"CTRL_ALPHA": 4.5},
        controller_concurrency_limits={"CTRL_ALPHA": 2, "CTRL_BETA": 1, "CTRL_GAMMA": 1},
        leakage_by_memory=leakage,
    )
    res_relaxed = run_pmic_optimizer(inv, algorithm="cpsat", scenario=sc_relaxed)
    assert res_relaxed.feasibility_status == "OPTIMAL"
    assert res_relaxed.session_count == 1
    assert res_relaxed.controller_power_headroom_mw == {"CTRL_ALPHA": 0.5}

    # Tightening CTRL_ALPHA cap to 3.0 mW forces M_A0 and M_A1 into 2 sessions across all heuristics & CP-SAT
    sc_tight = create_custom_power_scenario(
        power_limit_mw=10.0,
        power_limit_mode="total",
        controller_power_caps_mw={"CTRL_ALPHA": 3.0},
        controller_concurrency_limits={"CTRL_ALPHA": 2, "CTRL_BETA": 1, "CTRL_GAMMA": 1},
        leakage_by_memory=leakage,
    )
    for algo in ALL_ALGOS:
        res_tight = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_tight)
        assert res_tight.validation.is_valid
        peaks = _compute_controller_peak_powers(res_tight.sessions, inv, sc_tight)
        assert peaks["CTRL_ALPHA"] <= 3.0 + 1e-6
        assert res_tight.session_count >= 2


def test_invalid_controller_ids_and_limits_rejected():
    inv = load_pmic_inventory()
    with pytest.raises(SchedulingError, match="Unknown controller_id"):
        run_pmic_recommendation(inv, power_limit_mw=11.0, controller_power_caps_mw={"CTRL_NOPE": 5.0})

    with pytest.raises(SchedulingError, match="greater than 0 mW"):
        create_custom_power_scenario(power_limit_mw=11.0, controller_power_caps_mw={"CTRL_SRAM_0": 0.0})

    resp_bad_ctrl = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 11.0, "controller_power_caps_mw": {"CTRL_FAKE": 4.0}, "algorithm": "cpsat"},
    )
    assert resp_bad_ctrl.status_code == 422

    resp_neg_ctrl = client.post(
        "/api/scheduling/pmic/recommend",
        json={"global_power_cap_mw": 11.0, "controller_power_caps_mw": {"CTRL_SRAM_0": -1.0}},
    )
    assert resp_neg_ctrl.status_code == 422


def test_api_backward_compatibility_and_controller_caps_endpoints():
    # Default omitted limits -> identical to baseline
    r_default = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 11.0, "algorithm": "cpsat"},
    )
    assert r_default.status_code == 200
    d_default = r_default.json()
    assert d_default["total_makespan_ms"] == 24.33024
    assert d_default["session_count"] == 9
    assert d_default["peak_power_mw"] == 10.5
    assert d_default["controller_power_headroom_mw"] == {}

    # Both global_power_cap_mw and controller_power_caps_mw via /recommend
    r_rec = client.post(
        "/api/scheduling/pmic/recommend",
        json={
            "global_power_cap_mw": 11.0,
            "power_limit_mode": "total",
            "controller_power_caps_mw": {"CTRL_SRAM_0": 4.65, "CTRL_SEQ_0": 2.1},
        },
    )
    assert r_rec.status_code == 200
    d_rec = r_rec.json()
    assert d_rec["is_feasible"] is True
    assert d_rec["peak_total_power_mw"] <= 11.0 + 1e-6
    assert set(d_rec["controller_power_headroom_mw"].keys()) == {"CTRL_SEQ_0", "CTRL_SRAM_0"}
    assert d_rec["controller_power_headroom_mw"]["CTRL_SRAM_0"] >= 0.0
    assert d_rec["controller_power_headroom_mw"]["CTRL_SEQ_0"] >= 0.0
