"""Independent unit and regression tests for Phase 2 Time-Resolved MBIST Power Evaluator."""

from __future__ import annotations

import pytest

from app.core.errors import SchedulingError
from app.data.pmic_adapter import load_pmic_inventory
from app.techniques.scheduling.pmic_engine import (
    PMIC_SCENARIOS,
    SILICON_DISCLAIMER,
    _build_sessions_from_indices,
    PMICScheduleResult,
    run_cpsat_schedule,
    run_first_fit_decreasing_schedule,
    run_serial_schedule,
    validate_schedule,
)
from app.techniques.scheduling.time_power import (
    evaluate_schedule_time_power,
    load_pmic_power_profiles,
)


@pytest.fixture(scope="module")
def pmic_inv():
    return load_pmic_inventory()


@pytest.fixture(scope="module")
def pmic_profiles(pmic_inv):
    return load_pmic_power_profiles(inventory=pmic_inv)


def test_load_pmic_power_profiles_matches_inventory(pmic_inv, pmic_profiles):
    assert len(pmic_profiles) == pmic_inv.n == 24
    for i in range(pmic_inv.n):
        mem_id = pmic_inv.mem_id[i]
        prof = pmic_profiles[mem_id]
        assert prof.active_power_mw == pytest.approx(float(pmic_inv.power_mw[i]), abs=1e-6)
        assert prof.leakage_power_mw > 0.0
        assert prof.voltage_nominal_v in (1.1, 1.8, 3.3)
        assert prof.controller_id == pmic_inv.controller[i]
        assert prof.power_domain_id == pmic_inv.domain[i]


def test_intra_session_step_decay_hand_calculated(pmic_inv, pmic_profiles):
    """Verify exact sub-interval split when a short memory finishes before a long memory."""
    # Pick MEM_SRAM_B0 (3604.48 us, 4.5 mW, 0.05 mW leak) and MEM_TRIM_RF0 (450.56 us, 1.2 mW, 0.01 mW leak)
    idx_sram = pmic_inv.mem_id.index("MEM_SRAM_B0")
    idx_trim = pmic_inv.mem_id.index("MEM_TRIM_RF0")
    # Build a valid synthetic schedule (session 1 has both, remaining 22 memories each in their own session)
    rest = [i for i in range(pmic_inv.n) if i not in (idx_sram, idx_trim)]
    sessions = _build_sessions_from_indices([[idx_sram, idx_trim]] + [[i] for i in rest], pmic_inv)
    scenario = PMIC_SCENARIOS["nominal_unconstrained"]
    val = validate_schedule(sessions, pmic_inv, scenario)

    sched = PMICScheduleResult(
        algorithm="test_manual",
        scenario_id=scenario.scenario_id,
        scenario_label=scenario.scenario_label,
        feasibility_status="FEASIBLE",
        solver_status="NOT_APPLICABLE",
        rejection_reason=None,
        session_count=len(sessions),
        total_makespan_ms=sum(s.duration_ms for s in sessions),
        total_makespan_us=sum(s.duration_us for s in sessions),
        peak_power_mw=max(s.total_power_mw for s in sessions),
        sessions=sessions,
        validation=val,
        optimization_runtime_s=0.0,
    )

    ev = evaluate_schedule_time_power(sched, inventory=pmic_inv, power_profiles=pmic_profiles)
    assert ev.is_synthetic is True
    assert ev.silicon_disclaimer == SILICON_DISCLAIMER

    # Session 1 spans [0, 3604.48) and must split at t = 450.56 us
    s1_intervals = [iv for iv in ev.intervals if iv.session_index == 1]
    assert len(s1_intervals) == 2

    iv0, iv1 = s1_intervals
    assert iv0.start_us == pytest.approx(0.0, abs=1e-4)
    assert iv0.end_us == pytest.approx(450.56, abs=1e-4)
    assert iv0.active_power_mw == pytest.approx(4.5 + 1.2, abs=1e-4)
    assert iv0.per_memory_power_mw["MEM_SRAM_B0"] == pytest.approx(4.5, abs=1e-4)
    assert iv0.per_memory_power_mw["MEM_TRIM_RF0"] == pytest.approx(1.2, abs=1e-4)

    assert iv1.start_us == pytest.approx(450.56, abs=1e-4)
    assert iv1.end_us == pytest.approx(3604.48, abs=1e-4)
    assert iv1.active_power_mw == pytest.approx(4.5, abs=1e-4)
    assert iv1.per_memory_power_mw["MEM_SRAM_B0"] == pytest.approx(4.5, abs=1e-4)
    # MEM_TRIM_RF0 finished early -> drops to leakage_power_mw (0.01 mW)
    assert iv1.per_memory_power_mw["MEM_TRIM_RF0"] == pytest.approx(0.01, abs=1e-4)


def test_cpsat_11mw_time_resolved_invariants(pmic_inv, pmic_profiles):
    sched = run_cpsat_schedule(pmic_inv, PMIC_SCENARIOS["sensitivity_moderate"], timeout_s=10.0)
    ev = evaluate_schedule_time_power(sched, inventory=pmic_inv, power_profiles=pmic_profiles)

    assert ev.total_makespan_us == pytest.approx(sched.total_makespan_us, abs=1e-3)
    assert ev.total_makespan_ms == pytest.approx(sched.total_makespan_ms, abs=1e-5)
    assert ev.peak_active_power_mw == pytest.approx(sched.peak_power_mw, abs=1e-4)
    assert ev.interval_count > sched.session_count  # intra-session splits occur

    # Continuity & conservation of active energy
    assert sum(iv.duration_us for iv in ev.intervals) == pytest.approx(ev.total_makespan_us, abs=1e-3)
    for j in range(len(ev.intervals) - 1):
        assert ev.intervals[j].end_us == pytest.approx(ev.intervals[j + 1].start_us, abs=1e-4)

    expected_active_energy_uj = sum(
        float(pmic_inv.power_mw[i]) * float(pmic_inv.duration_us[i])
        for i in range(pmic_inv.n)
    ) / 1000.0
    assert ev.total_active_energy_uj == pytest.approx(expected_active_energy_uj, abs=1e-4)
    assert ev.total_energy_uj == pytest.approx(ev.total_active_energy_uj + ev.total_leakage_energy_uj, abs=1e-4)

    for iv in ev.intervals:
        assert sum(iv.per_memory_power_mw.values()) == pytest.approx(iv.total_power_mw, abs=1e-3)
        assert sum(iv.per_controller_power_mw.values()) == pytest.approx(iv.total_power_mw, abs=1e-3)
        assert sum(iv.per_controller_active_power_mw.values()) == pytest.approx(iv.active_power_mw, abs=1e-3)
        assert sum(iv.per_domain_power_mw.values()) == pytest.approx(iv.total_power_mw, abs=1e-3)


def test_serial_vs_parallel_energy_invariance_and_leakage_savings(pmic_inv, pmic_profiles):
    serial = run_serial_schedule(pmic_inv, PMIC_SCENARIOS["nominal_unconstrained"])
    ffd = run_first_fit_decreasing_schedule(pmic_inv, PMIC_SCENARIOS["nominal_unconstrained"])

    ev_serial = evaluate_schedule_time_power(serial, inventory=pmic_inv, power_profiles=pmic_profiles)
    ev_ffd = evaluate_schedule_time_power(ffd, inventory=pmic_inv, power_profiles=pmic_profiles)

    # Serial has 1 memory per session -> exactly 24 intervals
    assert ev_serial.interval_count == 24
    # Active energy depends only on the 24 memories, not how they are scheduled
    assert ev_serial.total_active_energy_uj == pytest.approx(ev_ffd.total_active_energy_uj, abs=1e-4)
    # Shorter makespan reduces total idle leakage energy
    assert ev_ffd.total_leakage_energy_uj < ev_serial.total_leakage_energy_uj


def test_infeasible_schedule_raises_scheduling_error(pmic_inv, pmic_profiles):
    infeasible = run_cpsat_schedule(pmic_inv, PMIC_SCENARIOS["core_throttled_4mw"], timeout_s=10.0)
    assert infeasible.feasibility_status == "INFEASIBLE"
    with pytest.raises(SchedulingError):
        evaluate_schedule_time_power(infeasible, inventory=pmic_inv, power_profiles=pmic_profiles)
