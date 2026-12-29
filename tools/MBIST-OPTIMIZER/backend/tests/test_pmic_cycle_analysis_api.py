"""Independent API, service, and regression tests for Phase 5 Opt-In Cycle-Level Power Analysis."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.pmic_cycle_analysis import CyclePowerAnalysisRequest
from app.services.cycle_power_service import (
    MARCH_SS_LIMITATION_DISCLOSURE,
    export_cycle_power_report,
    run_opt_in_cycle_power_analysis,
)
from app.techniques.scheduling.pmic_engine import SILICON_DISCLAIMER

client = TestClient(app)


def test_opt_in_endpoint_11mw_cpsat_and_existing_endpoint_unchanged():
    # 1. Existing scheduling endpoint must remain unchanged
    orig = client.post(
        "/api/scheduling/pmic/optimize",
        json={"scenario_id": "sensitivity_moderate", "algorithm": "cpsat"},
    )
    assert orig.status_code == 200
    orig_data = orig.json()
    assert orig_data["total_makespan_ms"] == pytest.approx(24.33024, abs=1e-4)
    assert orig_data["peak_power_mw"] == pytest.approx(10.5, abs=1e-3)
    assert "cycle_analysis" not in orig_data

    # 2. Opt-in cycle-level power analysis endpoint (compact default: intervals=[])
    res = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={"scenario_id": "sensitivity_moderate", "algorithm": "cpsat"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_feasible"] is True
    assert data["feasibility_status"] == "OPTIMAL"
    assert data["total_makespan_ms"] == pytest.approx(orig_data["total_makespan_ms"], abs=1e-5)
    assert data["peak_session_power_mw"] == pytest.approx(orig_data["peak_power_mw"], abs=1e-3)
    assert data["is_synthetic"] is True
    assert data["march_algorithm"] == "MARCH_SS"
    assert data["march_ss_limitation"] == MARCH_SS_LIMITATION_DISCLOSURE
    assert data["silicon_disclaimer"] == SILICON_DISCLAIMER

    ca = data["cycle_analysis"]
    assert ca is not None
    assert ca["is_synthetic"] is True
    assert ca["timeline_aligned"] is True
    assert ca["peak_active_power_mw"] == pytest.approx(10.5, abs=1e-3)
    assert ca["interval_count"] > orig_data["session_count"]
    assert ca["intervals"] == []


def test_opt_in_endpoint_include_intervals_and_custom_power():
    res = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={
            "power_limit_mw": 11.0,
            "algorithm": "first_fit_decreasing",
            "include_intervals": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_feasible"] is True
    ca = data["cycle_analysis"]
    assert len(ca["intervals"]) == ca["interval_count"]
    assert ca["intervals"][0]["start_us"] == 0.0


def test_opt_in_endpoint_infeasible_4mw():
    res = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={"scenario_id": "core_throttled_4mw", "algorithm": "cpsat"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_feasible"] is False
    assert data["feasibility_status"] == "INFEASIBLE"
    assert data["cycle_analysis"] is None
    assert data["rejection_reason"] is not None
    assert data["is_synthetic"] is True
    assert "MARCH_SS" in data["march_ss_limitation"]


def test_opt_in_endpoint_rejects_non_march_ss_and_invalid_power():
    r_alg = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={"scenario_id": "nominal_unconstrained", "march_algorithm": "MATS_PLUS"},
    )
    assert r_alg.status_code == 422

    r_pwr = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={"power_limit_mw": 0.0},
    )
    assert r_pwr.status_code == 422


def test_export_cycle_power_report_writes_isolated_json(tmp_path):
    out_file = tmp_path / "cycle_power_report.json"
    req = CyclePowerAnalysisRequest(
        scenario_id="sensitivity_strict",
        algorithm="cpsat",
        include_intervals=True,
    )
    resp = export_cycle_power_report(req, out_file)
    assert out_file.is_file()
    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert loaded["scenario_id"] == "sensitivity_strict"
    assert loaded["is_synthetic"] is True
    assert loaded["cycle_analysis"]["total_makespan_ms"] == pytest.approx(resp.total_makespan_ms, abs=1e-5)
    assert len(loaded["cycle_analysis"]["intervals"]) == loaded["cycle_analysis"]["interval_count"]


def test_opt_in_endpoint_reuses_completed_schedule_without_rerunning_scheduler(monkeypatch):
    # 1. Run scheduling first via existing /optimize endpoint
    sched_resp = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 11.0, "power_limit_mode": "total", "algorithm": "first_fit_decreasing"},
    )
    assert sched_resp.status_code == 200
    sched_json = sched_resp.json()

    # 2. Prove cycle-power endpoint does NOT rerun run_pmic_optimizer when schedule is supplied
    import app.services.cycle_power_service as svc

    def fail_if_called(*args, **kwargs):
        raise AssertionError("run_pmic_optimizer must not be called when reusing a completed schedule")

    monkeypatch.setattr(svc, "run_pmic_optimizer", fail_if_called)

    cyc_resp = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={
            "schedule": sched_json,
            "power_limit_mw": 11.0,
            "power_limit_mode": "total",
            "algorithm": sched_json["algorithm"],
            "march_algorithm": "MARCH_SS",
            "include_intervals": True,
        },
    )
    assert cyc_resp.status_code == 200
    cyc = cyc_resp.json()
    assert cyc["is_feasible"] is True
    assert cyc["algorithm"] == sched_json["algorithm"]
    assert cyc["total_makespan_ms"] == pytest.approx(sched_json["total_makespan_ms"], abs=1e-5)
    assert cyc["session_count"] == sched_json["session_count"]
    assert cyc["cycle_analysis"]["peak_total_power_mw"] <= 11.0 + 1e-6


def test_opt_in_endpoint_infeasible_supplied_schedule_does_not_rerun_scheduler(monkeypatch):
    sched_resp = client.post(
        "/api/scheduling/pmic/optimize",
        json={"power_limit_mw": 4.0, "algorithm": "cpsat"},
    )
    assert sched_resp.status_code == 200
    sched_json = sched_resp.json()
    assert sched_json["feasibility_status"] == "INFEASIBLE"

    import app.services.cycle_power_service as svc

    def fail_if_called(*args, **kwargs):
        raise AssertionError("run_pmic_optimizer must not be called when schedule is supplied")

    monkeypatch.setattr(svc, "run_pmic_optimizer", fail_if_called)

    cyc_resp = client.post(
        "/api/scheduling/pmic/cycle-power/analyze",
        json={
            "schedule": sched_json,
            "power_limit_mw": 4.0,
            "algorithm": "cpsat",
            "march_algorithm": "MARCH_SS",
        },
    )
    assert cyc_resp.status_code == 200
    cyc = cyc_resp.json()
    assert cyc["is_feasible"] is False
    assert cyc["cycle_analysis"] is None
