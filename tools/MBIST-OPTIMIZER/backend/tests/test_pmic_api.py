"""Automated API integration tests for the PMIC-7A power-aware scheduler endpoints."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_get_pmic_scenarios():
    response = client.get("/api/scheduling/pmic/scenarios")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 5

    scenario_ids = [s["scenario_id"] for s in data]
    assert "nominal_unconstrained" in scenario_ids
    assert "sensitivity_moderate" in scenario_ids
    assert "sensitivity_strict" in scenario_ids
    assert "core_throttled_4mw" in scenario_ids
    assert "core_throttled_5mw" in scenario_ids

    # Check nominal scenario details
    nominal = next(s for s in data if s["scenario_id"] == "nominal_unconstrained")
    assert nominal["global_power_cap_mw"] == 80.0
    assert nominal["domain_power_caps_mw"]["VDD_CORE"] == 50.0
    assert nominal["controller_exclusivity"] is True


def test_get_pmic_algorithms():
    response = client.get("/api/scheduling/pmic/algorithms")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 5

    algo_map = {a["id"]: a for a in data}
    assert algo_map["cpsat"]["algorithm_type"] == "exact_optimizer"
    assert algo_map["first_fit_decreasing"]["algorithm_type"] == "heuristic"
    assert algo_map["longest_processing_time"]["algorithm_type"] == "heuristic"
    assert algo_map["first_fit"]["algorithm_type"] == "heuristic"
    assert algo_map["serial"]["algorithm_type"] == "baseline"


def test_optimize_nominal_cpsat():
    payload = {
        "scenario_id": "nominal_unconstrained",
        "algorithm": "cpsat",
        "timeout_s": 10.0,
    }
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["algorithm"] == "cpsat"
    assert data["scenario_id"] == "nominal_unconstrained"
    assert data["feasibility_status"] == "OPTIMAL"
    assert data["solver_status"] == "OPTIMAL"
    assert "Proven optimal under the specified mathematical scheduling model and modeled constraints" in data["optimality_claim"]

    # Benchmark expectations
    assert data["total_makespan_ms"] == pytest.approx(18.02240, abs=1e-4)
    assert data["session_count"] == 8
    assert data["time_savings_vs_serial_pct"] == pytest.approx(61.54, abs=0.1)

    # Validation checks
    assert data["validation"]["is_valid"] is True
    assert data["validation"]["complete_coverage"] is True
    assert data["validation"]["zero_duplicates"] is True
    assert data["validation"]["zero_omissions"] is True
    assert data["validation"]["controller_exclusivity_satisfied"] is True
    assert data["validation"]["global_power_satisfied"] is True
    assert data["validation"]["domain_power_satisfied"] is True
    assert len(data["validation"]["violations"]) == 0

    # Sessions details and peak power verification
    assert len(data["sessions"]) == 8
    total_assigned_memories = sum(len(s["memory_ids"]) for s in data["sessions"])
    assert total_assigned_memories == 24

    # Peak power definition: max across sessions, NOT a sum
    calculated_peak = max(s["total_power_mw"] for s in data["sessions"])
    assert data["peak_power_mw"] == pytest.approx(calculated_peak, abs=1e-3)
    assert data["peak_power_mw"] <= 80.0

    # Headroom present in every session
    for s in data["sessions"]:
        assert s["global_headroom_mw"] is not None
        assert s["global_headroom_mw"] >= 0.0
        assert "VDD_CORE" in s["domain_headroom_mw"]
        assert s["domain_headroom_mw"]["VDD_CORE"] >= 0.0


def test_optimize_sensitivity_moderate_cpsat():
    payload = {"scenario_id": "sensitivity_moderate", "algorithm": "cpsat"}
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["feasibility_status"] == "OPTIMAL"
    assert data["total_makespan_ms"] == pytest.approx(24.33024, abs=1e-4)
    assert data["session_count"] in (9, 10)
    assert data["peak_power_mw"] <= 11.0
    assert data["validation"]["is_valid"] is True


def test_optimize_sensitivity_strict_cpsat():
    payload = {"scenario_id": "sensitivity_strict", "algorithm": "cpsat"}
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["feasibility_status"] == "OPTIMAL"
    assert data["total_makespan_ms"] == pytest.approx(28.83584, abs=1e-4)
    assert data["session_count"] == 8
    assert data["peak_power_mw"] <= 8.0
    assert data["validation"]["is_valid"] is True


def test_optimize_core_throttled_5mw_cpsat():
    payload = {"scenario_id": "core_throttled_5mw", "algorithm": "cpsat"}
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["feasibility_status"] == "OPTIMAL"
    assert data["total_makespan_ms"] == pytest.approx(28.83584, abs=1e-4)
    assert data["session_count"] == 8
    for s in data["sessions"]:
        assert s["domain_power_mw"].get("VDD_CORE", 0.0) <= 5.0 + 1e-4
    assert data["validation"]["is_valid"] is True


def test_optimize_core_throttled_4mw_infeasible():
    # Valid request with mathematically infeasible constraint must return HTTP 200 with INFEASIBLE status
    payload = {"scenario_id": "core_throttled_4mw", "algorithm": "cpsat"}
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["feasibility_status"] == "INFEASIBLE"
    assert data["solver_status"] == "INFEASIBLE"
    assert data["session_count"] == 0
    assert data["total_makespan_ms"] == 0.0
    assert data["validation"]["is_valid"] is False
    assert data["rejection_reason"] is not None
    assert "4.50 mW" in data["rejection_reason"]
    assert "4.00 mW" in data["rejection_reason"]
    assert "VDD_CORE" in data["rejection_reason"]


def test_heuristics_classification_no_unproven_optimality():
    for algo in ["first_fit_decreasing", "longest_processing_time", "first_fit"]:
        payload = {"scenario_id": "nominal_unconstrained", "algorithm": algo}
        response = client.post("/api/scheduling/pmic/optimize", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["algorithm_type"] == "heuristic"
        assert "Not proven optimal" in data["optimality_claim"]
        assert "Deterministic heuristic schedule" in data["optimality_claim"]
        assert data["validation"]["is_valid"] is True


def test_serial_baseline_behavior():
    payload = {"scenario_id": "nominal_unconstrained", "algorithm": "serial"}
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["algorithm_type"] == "baseline"
    assert data["optimality_claim"] == "Sequential execution baseline."
    assert data["total_makespan_ms"] == pytest.approx(46.85824, abs=1e-4)
    assert data["session_count"] == 24
    assert data["time_savings_vs_serial_pct"] == 0.0
    assert data["validation"]["is_valid"] is True


def test_peak_power_definition():
    payload = {"scenario_id": "nominal_unconstrained", "algorithm": "first_fit_decreasing"}
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()

    session_powers = [s["total_power_mw"] for s in data["sessions"]]
    assert len(session_powers) > 0
    # peak_power_mw must be exactly max(session_powers)
    assert data["peak_power_mw"] == pytest.approx(max(session_powers), abs=1e-3)
    # Ensure it is NOT the sum
    if len(session_powers) > 1:
        assert data["peak_power_mw"] < sum(session_powers)


def test_power_accounting_and_domain_headroom_reconciliation():
    payload = {"scenario_id": "nominal_unconstrained", "algorithm": "cpsat"}
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()

    # Peak power is either 12.40 mW or 13.00 mW depending on optimal session packing
    assert data["peak_power_mw"] in (pytest.approx(12.40, abs=1e-2), pytest.approx(13.00, abs=1e-2))
    assert data["peak_power_mw"] == pytest.approx(max(s["total_power_mw"] for s in data["sessions"]), abs=1e-3)

    # Across all sessions: sum of memory powers == total_power_mw == sum of domain powers
    for s in data["sessions"]:
        # 1. Sum of individual memory powers equals session total power
        assert sum(s["memory_powers_mw"]) == pytest.approx(s["total_power_mw"], abs=1e-3)

        # 2. Sum of domain powers equals session total power
        assert sum(s["domain_power_mw"].values()) == pytest.approx(s["total_power_mw"], abs=1e-3)

        # 3. Global headroom equals cap - total_power
        assert s["global_headroom_mw"] == pytest.approx(80.0 - s["total_power_mw"], abs=1e-3)

        # 4. Domain headroom equals domain cap - domain power
        assert s["domain_headroom_mw"]["VDD_CORE"] == pytest.approx(50.0 - s["domain_power_mw"].get("VDD_CORE", 0.0), abs=1e-3)
        assert s["domain_headroom_mw"]["VDD_AON"] == pytest.approx(25.0 - s["domain_power_mw"].get("VDD_AON", 0.0), abs=1e-3)
        assert s["domain_headroom_mw"]["VDD_IO_ANA"] == pytest.approx(35.0 - s["domain_power_mw"].get("VDD_IO_ANA", 0.0), abs=1e-3)

    # For deterministic FFD baseline, verify exact 13.00 mW peak power
    resp_ffd = client.post("/api/scheduling/pmic/optimize", json={"scenario_id": "nominal_unconstrained", "algorithm": "first_fit_decreasing"})
    assert resp_ffd.status_code == 200
    data_ffd = resp_ffd.json()
    assert data_ffd["peak_power_mw"] == pytest.approx(13.00, abs=1e-3)
    s1_ffd = data_ffd["sessions"][0]
    assert s1_ffd["domain_power_mw"]["VDD_CORE"] == pytest.approx(9.0, abs=1e-3)
    assert s1_ffd["domain_power_mw"]["VDD_AON"] == pytest.approx(1.8, abs=1e-3)
    assert s1_ffd["domain_power_mw"]["VDD_IO_ANA"] == pytest.approx(2.2, abs=1e-3)
    assert s1_ffd["total_power_mw"] == pytest.approx(13.0, abs=1e-3)


def test_get_pmic_schedule_convenience_endpoint():
    response = client.get("/api/scheduling/pmic/schedules/cpsat?scenario_id=nominal_unconstrained")
    assert response.status_code == 200
    data = response.json()
    assert data["algorithm"] == "cpsat"
    assert data["total_makespan_ms"] == pytest.approx(18.02240, abs=1e-4)


def test_get_pmic_comparison_nominal():
    response = client.get("/api/scheduling/pmic/comparison?scenario_id=nominal_unconstrained")
    assert response.status_code == 200
    data = response.json()

    assert data["scenario"]["scenario_id"] == "nominal_unconstrained"
    assert data["serial_baseline_ms"] == pytest.approx(46.85824, abs=1e-4)
    assert data["best_feasible_algorithm"] == "cpsat"

    algorithms = {item["algorithm"]: item for item in data["algorithms"]}
    assert len(algorithms) == 5

    # Check CP-SAT
    cpsat = algorithms["cpsat"]
    assert cpsat["makespan_ms"] == pytest.approx(18.02240, abs=1e-4)
    assert cpsat["session_count"] == 8
    assert cpsat["is_valid"] is True
    assert cpsat["feasibility_status"] == "OPTIMAL"

    # Check Serial
    serial = algorithms["serial"]
    assert serial["makespan_ms"] == pytest.approx(46.85824, abs=1e-4)
    assert serial["session_count"] == 24

    # Ranking: CP-SAT must be strictly better or equal to all heuristics
    assert cpsat["makespan_ms"] <= algorithms["first_fit_decreasing"]["makespan_ms"]
    assert cpsat["makespan_ms"] <= algorithms["longest_processing_time"]["makespan_ms"]
    assert cpsat["makespan_ms"] <= algorithms["first_fit"]["makespan_ms"]
    assert cpsat["makespan_ms"] < serial["makespan_ms"]


def test_get_pmic_comparison_infeasible_4mw():
    response = client.get("/api/scheduling/pmic/comparison?scenario_id=core_throttled_4mw")
    assert response.status_code == 200
    data = response.json()

    assert data["best_feasible_algorithm"] is None
    for item in data["algorithms"]:
        assert item["feasibility_status"] == "INFEASIBLE"
        assert item["is_valid"] is False
        assert "4.50 mW" in item["rejection_reason"]


def test_invalid_scenario_returns_422():
    response = client.post(
        "/api/scheduling/pmic/optimize",
        json={"scenario_id": "nonexistent_scenario", "algorithm": "cpsat"},
    )
    assert response.status_code == 422
    assert "Unknown scenario_id" in response.json()["detail"]


def test_invalid_algorithm_returns_422():
    response = client.post(
        "/api/scheduling/pmic/optimize",
        json={"scenario_id": "nominal_unconstrained", "algorithm": "magic_quantum_solver"},
    )
    assert response.status_code == 422
    assert "Unknown algorithm" in response.json()["detail"]


def test_legacy_endpoints_regression():
    # 1. Check workspace
    resp_ws = client.get("/api/scheduling/workspace?scenario_id=configured")
    assert resp_ws.status_code == 200
    data_ws = resp_ws.json()
    assert data_ws["graph"]["node_count"] == 1200

    # 2. Check baseline schedule
    resp_sched = client.get("/api/scheduling/schedules/first_fit_decreasing?scenario_id=configured")
    assert resp_sched.status_code == 200
    data_sched = resp_sched.json()
    assert data_sched["metrics"]["algorithm"] == "first_fit_decreasing"
    assert len(data_sched["assignments"]) == 1200


def test_recommend_endpoint_11mw():
    response = client.post("/api/scheduling/pmic/recommend", json={"power_limit_mw": 11.0})
    assert response.status_code == 200
    data = response.json()

    assert data["power_limit_mw"] == 11.0
    assert data["is_feasible"] is True
    assert data["feasibility_status"] == "OPTIMAL"
    assert "Proven optimal" in data["optimality_claim"]
    assert data["winning_algorithm"] == "cpsat"
    assert data["winning_algorithm_code"] == "CP-SAT"
    assert data["total_makespan_ms"] == pytest.approx(24.33024, abs=1e-4)
    assert data["peak_power_mw"] <= 11.0
    assert data["power_headroom_mw"] == pytest.approx(11.0 - data["peak_power_mw"], abs=1e-3)
    assert data["recommended_schedule"] is not None
    assert data["comparison"] is not None
    assert len(data["comparison"]["algorithms"]) == 5
    assert "CTRL_SRAM_0" in data["controller_allocation_summary"]


def test_recommend_endpoint_infeasible_4mw():
    response = client.post("/api/scheduling/pmic/recommend", json={"power_limit_mw": 4.0})
    assert response.status_code == 200
    data = response.json()

    assert data["power_limit_mw"] == 4.0
    assert data["is_feasible"] is False
    assert data["feasibility_status"] == "INFEASIBLE"
    assert data["recommended_schedule"] is None
    assert "4.50 mW" in data["rejection_reason"]


def test_recommend_endpoint_validation():
    # 0 mW is invalid (gt=0)
    resp_zero = client.post("/api/scheduling/pmic/recommend", json={"power_limit_mw": 0.0})
    assert resp_zero.status_code == 422

    # Negative is invalid
    resp_neg = client.post("/api/scheduling/pmic/recommend", json={"power_limit_mw": -5.0})
    assert resp_neg.status_code == 422


def test_optimize_custom_power_limit():
    payload = {
        "power_limit_mw": 11.0,
        "algorithm": "cpsat",
        "timeout_s": 10.0,
    }
    response = client.post("/api/scheduling/pmic/optimize", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["scenario_id"] == "custom_11.00mw"
    assert data["algorithm"] == "cpsat"
    assert data["total_makespan_ms"] == pytest.approx(24.33024, abs=1e-4)

