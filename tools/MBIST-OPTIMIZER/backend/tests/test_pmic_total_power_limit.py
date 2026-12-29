"""Isolated tests for Active vs Total (Active + Leakage) Power Limit scheduling modes."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.data.pmic_adapter import load_pmic_inventory
from app.main import app
from app.techniques.scheduling.pmic_engine import (
    _compute_schedule_peak_total_power,
    create_custom_power_scenario,
    run_pmic_optimizer,
    run_pmic_recommendation,
)
from app.techniques.scheduling.time_power import evaluate_schedule_time_power

client = TestClient(app)


def test_default_active_mode_11mw_preserved_and_exceeds_11mw_when_leakage_added():
    inv = load_pmic_inventory()
    sc_default = create_custom_power_scenario(11.0)
    sc_active = create_custom_power_scenario(11.0, power_limit_mode="active")

    assert sc_default.power_limit_mode == "active"
    assert sc_default.scenario_id == sc_active.scenario_id == "custom_11.00mw"

    res = run_pmic_optimizer(inv, algorithm="cpsat", scenario=sc_default)
    assert res.feasibility_status == "OPTIMAL"
    assert round(res.total_makespan_ms, 5) == 24.33024
    assert res.session_count == 9
    assert round(res.peak_power_mw, 3) == 10.5

    # Active-only mode ignores idle leakage (0.80 mW total chip leakage), so time-resolved peak total > 11.0 mW
    time_eval = evaluate_schedule_time_power(res, inventory=inv)
    assert time_eval.peak_total_power_mw > 11.0


def test_total_power_limit_mode_11mw_all_algorithms_never_exceed_limit():
    inv = load_pmic_inventory()
    sc_total = create_custom_power_scenario(11.0, power_limit_mode="total")
    assert sc_total.power_limit_mode == "total"

    for algo in ("cpsat", "first_fit_decreasing", "longest_processing_time", "first_fit", "serial"):
        res = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_total)
        assert res.validation.is_valid, f"{algo} produced invalid schedule: {res.validation.violations}"
        assert res.feasibility_status in ("OPTIMAL", "FEASIBLE")

        peak_total = _compute_schedule_peak_total_power(res.sessions, inv)
        assert peak_total <= 11.0 + 1e-6, f"{algo} peak_total={peak_total} > 11.0"

        time_eval = evaluate_schedule_time_power(res, inventory=inv)
        assert time_eval.peak_total_power_mw <= 11.0 + 1e-6, (
            f"{algo} time-resolved peak_total={time_eval.peak_total_power_mw} > 11.0"
        )
        for interval in time_eval.intervals:
            assert interval.total_power_mw <= 11.0 + 1e-6


def test_total_power_limit_mode_5mw_infeasible_due_to_leakage_overhead():
    # Single SRAM active=4.5 mW, leak=0.05 mW; total chip leakage=0.80 mW -> 0.80 + (4.5 - 0.05) = 5.25 mW > 5.0 mW
    inv = load_pmic_inventory()
    sc_total_5 = create_custom_power_scenario(5.0, power_limit_mode="total")

    for algo in ("cpsat", "first_fit_decreasing", "longest_processing_time", "first_fit", "serial"):
        res = run_pmic_optimizer(inv, algorithm=algo, scenario=sc_total_5)
        assert res.feasibility_status == "INFEASIBLE"
        assert not res.validation.is_valid


def test_recommendation_total_mode_11mw():
    inv = load_pmic_inventory()
    rec = run_pmic_recommendation(inv, power_limit_mw=11.0, power_limit_mode="total")
    assert rec["is_feasible"] is True
    assert rec["power_limit_mode"] == "total"
    assert rec["peak_total_power_mw"] is not None
    assert rec["peak_total_power_mw"] <= 11.0 + 1e-6
    assert rec["winning_schedule"] is not None
    time_eval = evaluate_schedule_time_power(rec["winning_schedule"], inventory=inv)
    assert time_eval.peak_total_power_mw <= 11.0 + 1e-6


def test_api_endpoints_both_modes_11mw_and_validation():
    # Default active mode API response unchanged
    resp_default = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 11.0, "algorithm": "cpsat"},
    )
    assert resp_default.status_code == 200
    d_default = resp_default.json()
    assert d_default["power_limit_mode"] == "active"
    assert d_default["total_makespan_ms"] == 24.33024
    assert d_default["peak_power_mw"] == 10.5

    # Total Power Limit mode via /optimize
    resp_total = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 11.0, "power_limit_mode": "total", "algorithm": "cpsat"},
    )
    assert resp_total.status_code == 200
    d_total = resp_total.json()
    assert d_total["power_limit_mode"] == "total"
    assert d_total["peak_total_power_mw"] is not None
    assert d_total["peak_total_power_mw"] <= 11.0 + 1e-6

    # Total Power Limit mode via /recommend
    rec_total = client.post(
        "/api/scheduling/pmic/recommend",
        json={"power_limit_mw": 11.0, "power_limit_mode": "total"},
    )
    assert rec_total.status_code == 200
    r_total = rec_total.json()
    assert r_total["power_limit_mode"] == "total"
    assert r_total["peak_total_power_mw"] <= 11.0 + 1e-6

    # Total Power Limit mode via Phase 5 /cycle-power/analyze
    cyc_total = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={"power_limit_mw": 11.0, "power_limit_mode": "total", "algorithm": "cpsat", "march_algorithm": "MARCH_SS"},
    )
    assert cyc_total.status_code == 200
    c_total = cyc_total.json()
    assert c_total["is_feasible"] is True
    assert c_total["cycle_analysis"]["peak_total_power_mw"] <= 11.0 + 1e-6

    # Invalid power_limit_mode -> 422
    bad = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 11.0, "power_limit_mode": "invalid_mode", "algorithm": "cpsat"},
    )
    assert bad.status_code == 422
