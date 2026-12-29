"""Independent validation and regression tests for Phase 4 Cycle-Level Power Aggregation."""

from __future__ import annotations

import hashlib

import pytest

from app.core.errors import SchedulingError
from app.data.pmic_adapter import load_pmic_inventory
from app.techniques.scheduling.cycle_generator import generate_memory_cycle_records
from app.techniques.scheduling.cycle_power_aggregator import aggregate_cycle_level_power
from app.techniques.scheduling.pmic_engine import (
    PMIC_SCENARIOS,
    SILICON_DISCLAIMER,
    run_cpsat_schedule,
    run_first_fit_decreasing_schedule,
)


@pytest.fixture(scope="module")
def pmic_inv():
    return load_pmic_inventory()


def test_cycle_aggregation_alignment_energy_and_peak_11mw(pmic_inv):
    sched = run_cpsat_schedule(pmic_inv, PMIC_SCENARIOS["sensitivity_moderate"], timeout_s=10.0)
    report = aggregate_cycle_level_power(sched, march_algorithm="MARCH_SS", inventory=pmic_inv)

    assert report.is_synthetic is True
    assert report.silicon_disclaimer == SILICON_DISCLAIMER
    assert report.timeline_aligned is True
    assert report.aligned_grid_mhz == pytest.approx(100.0, abs=1e-6)
    assert report.aligned_tick_us == pytest.approx(0.01, abs=1e-6)

    # Tick continuity across entire makespan
    assert sum(iv.aligned_tick_count for iv in report.intervals) == report.total_aligned_ticks
    for j in range(len(report.intervals) - 1):
        assert report.intervals[j].aligned_end_tick == report.intervals[j + 1].aligned_start_tick

    # Energy conservation
    expected_active_uj = sum(
        float(pmic_inv.power_mw[i]) * float(pmic_inv.duration_us[i])
        for i in range(pmic_inv.n)
    ) / 1000.0
    assert report.total_active_energy_uj == pytest.approx(expected_active_uj, abs=1e-4)
    assert sum(report.per_memory_active_energy_uj.values()) == pytest.approx(expected_active_uj, abs=1e-3)
    assert report.total_energy_uj == pytest.approx(
        report.total_active_energy_uj + report.total_leakage_energy_uj, abs=1e-4
    )

    # Peak power & peak cycle/timestamp consistency
    assert report.peak_active_power_mw == pytest.approx(sched.peak_power_mw, abs=1e-4)
    peak_iv = report.intervals[report.peak_interval_index - 1]
    assert report.peak_timestamp_us == pytest.approx(peak_iv.start_us, abs=1e-4)
    assert report.peak_aligned_tick == peak_iv.aligned_start_tick
    assert report.peak_total_power_mw == pytest.approx(peak_iv.total_power_mw, abs=1e-4)
    assert report.peak_total_current_ma == pytest.approx(peak_iv.total_current_ma, abs=1e-4)
    assert len(report.peak_active_memories) > 0

    # Cross-check peak_active_memories operations against Phase 3 cycle records
    for snap in report.peak_active_memories:
        mem_records = generate_memory_cycle_records(snap.memory_id, algorithm_id="MARCH_SS")
        rec = mem_records[snap.local_cycle_index]
        assert snap.operation == rec.operation
        assert snap.active_power_mw == pytest.approx(rec.active_power_mw, abs=1e-6)
        assert snap.current_ma == pytest.approx(rec.active_power_mw / rec.voltage_nominal_v, abs=1e-4)


def test_cycle_aggregation_reproducibility(pmic_inv):
    sched = run_first_fit_decreasing_schedule(pmic_inv, PMIC_SCENARIOS["nominal_unconstrained"])
    r1 = aggregate_cycle_level_power(sched, march_algorithm="MARCH_SS", inventory=pmic_inv)
    r2 = aggregate_cycle_level_power(sched, march_algorithm="MARCH_SS", inventory=pmic_inv)

    h1 = hashlib.sha256(r1.model_dump_json().encode("utf-8")).hexdigest()
    h2 = hashlib.sha256(r2.model_dump_json().encode("utf-8")).hexdigest()
    assert h1 == h2


def test_cycle_aggregation_rejects_non_march_ss(pmic_inv):
    sched = run_cpsat_schedule(pmic_inv, PMIC_SCENARIOS["nominal_unconstrained"], timeout_s=10.0)
    with pytest.raises(SchedulingError):
        aggregate_cycle_level_power(sched, march_algorithm="MATS_PLUS", inventory=pmic_inv)
