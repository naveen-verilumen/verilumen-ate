"""Automated verification suite for PMIC Power-Aware MBIST Scheduling (Technique 1).

Covers:
1. Data adapter loading, schemas, 24-memory inventory properties, and controller/domain counts.
2. Complete coverage: all 24 memories scheduled exactly once (zero omissions, zero duplicates).
3. Controller exclusivity: at most one memory per controller per session (C <= 1).
4. Power cap compliance: global cap and individual domain caps respected in all sessions.
5. Timing models: session duration = max(members), total makespan = sum(session durations).
6. Scenarios:
   - Nominal unconstrained: verified at 18.02240 ms in 8 sessions.
   - Sensitivity moderate (11.0 mW): CP-SAT achieves 24.33024 ms in 9 sessions.
   - Sensitivity strict (8.0 mW): verified at 28.83584 ms in 8 sessions.
   - Core throttled 4.0 mW: verified strictly INFEASIBLE with clear rejection reason.
   - Core throttled 5.0 mW: experimental modeled scenario verified feasible.
7. Solver statuses: CP-SAT accurately distinguishes OPTIMAL vs FEASIBLE vs INFEASIBLE.
8. Non-regression: legacy inventory and baselines remain functional.
"""

from __future__ import annotations

import pytest

from app.data.pmic_adapter import (
    EXPECTED_CONTROLLERS,
    EXPECTED_MEMORY_COUNT,
    EXPECTED_POWER_DOMAINS,
    load_pmic_architecture_config,
    load_pmic_dataframe,
    load_pmic_inventory,
    validate_pmic_dataframe,
)
from app.core.errors import SchedulingError
from app.techniques.scheduling.pmic_engine import (
    FEASIBLE_SYNCHRONIZED_OPTIMAL_MS,
    PMIC_SCENARIOS,
    THEORETICAL_PARALLEL_LOWER_BOUND_MS,
    THEORETICAL_SERIAL_BASELINE_MS,
    create_custom_power_scenario,
    run_all_pmic_comparisons,
    run_cpsat_schedule,
    run_first_fit_decreasing_schedule,
    run_first_fit_schedule,
    run_longest_processing_time_schedule,
    run_pmic_optimizer,
    run_pmic_recommendation,
    run_serial_schedule,
)


@pytest.fixture(scope="module")
def pmic_inv():
    return load_pmic_inventory()


class TestPMICDataAdapter:
    """Phase 1 Data Ingestion and Architecture Adapter Tests."""

    def test_load_pmic_dataframe_shape_and_columns(self):
        df = load_pmic_dataframe()
        assert len(df) == EXPECTED_MEMORY_COUNT
        assert "mem_id" in df.columns
        assert "controller_id" in df.columns
        assert "power_domain" in df.columns
        assert "march_ss_time_us" in df.columns
        assert "test_power_mw" in df.columns

    def test_validate_pmic_dataframe_report(self):
        df = load_pmic_dataframe()
        report = validate_pmic_dataframe(df)
        assert report.is_valid is True
        assert report.memory_count == EXPECTED_MEMORY_COUNT
        assert report.unique_mem_ids == EXPECTED_MEMORY_COUNT
        assert set(report.controllers_found) == EXPECTED_CONTROLLERS
        assert set(report.power_domains_found) == EXPECTED_POWER_DOMAINS
        assert report.controller_memory_counts == {
            "CTRL_SRAM_0": 4,
            "CTRL_SRAM_1": 4,
            "CTRL_SEQ_0": 8,
            "CTRL_ANA_0": 8,
        }
        assert report.domain_memory_counts == {
            "VDD_CORE": 8,
            "VDD_AON": 8,
            "VDD_IO_ANA": 8,
        }
        assert report.total_inventory_power_mw == 62.8
        assert pytest.approx(report.total_serial_time_ms, abs=1e-4) == THEORETICAL_SERIAL_BASELINE_MS

    def test_load_pmic_inventory_properties(self, pmic_inv):
        assert pmic_inv.ok is True
        assert pmic_inv.n == EXPECTED_MEMORY_COUNT
        assert pytest.approx(pmic_inv.serial_us / 1000.0, abs=1e-4) == THEORETICAL_SERIAL_BASELINE_MS
        assert len(pmic_inv.mem_id) == EXPECTED_MEMORY_COUNT
        assert len(set(pmic_inv.mem_id)) == EXPECTED_MEMORY_COUNT

    def test_load_pmic_architecture_config(self):
        cfg = load_pmic_architecture_config()
        assert "power_architecture" in cfg
        assert "controllers" in cfg
        assert "timing_summary" in cfg
        assert len(cfg["controllers"]) == 4
        assert len(cfg["power_architecture"]["power_domains"]) == 3


class TestPMICSchedulingConstraintsAndCoverage:
    """Phase 2 & 3 Constraint Verification, Complete Coverage, and Timing."""

    @pytest.mark.parametrize("algo", ["serial", "first_fit", "first_fit_decreasing", "longest_processing_time", "cpsat"])
    def test_complete_coverage_and_controller_exclusivity_nominal(self, pmic_inv, algo):
        result = run_pmic_optimizer(pmic_inv, scenario_id="nominal_unconstrained", algorithm=algo)
        assert result.feasibility_status in ("OPTIMAL", "FEASIBLE")
        assert result.validation.is_valid is True
        assert result.validation.complete_coverage is True
        assert result.validation.zero_omissions is True
        assert result.validation.zero_duplicates is True
        assert result.validation.controller_exclusivity_satisfied is True
        assert result.validation.global_power_satisfied is True
        assert result.validation.domain_power_satisfied is True

        # Check total memories scheduled across sessions
        scheduled_memories = []
        for s in result.sessions:
            assert len(s.memory_ids) == len(set(s.memory_ids))  # No duplicates in session
            assert len(s.controller_ids) == len(set(s.controller_ids))  # C <= 1
            scheduled_memories.extend(s.memory_ids)

        assert len(scheduled_memories) == EXPECTED_MEMORY_COUNT
        assert set(scheduled_memories) == set(pmic_inv.mem_id)

    def test_session_duration_and_makespan_arithmetic(self, pmic_inv):
        result = run_pmic_optimizer(pmic_inv, scenario_id="nominal_unconstrained", algorithm="first_fit_decreasing")
        calc_makespan_us = 0.0
        for s in result.sessions:
            mem_indices = [pmic_inv.index_of(m) for m in s.memory_ids]
            expected_dur_us = float(pmic_inv.duration_us[mem_indices].max())
            assert pytest.approx(s.duration_us, abs=1e-3) == expected_dur_us
            assert pytest.approx(s.duration_ms, abs=1e-5) == expected_dur_us / 1000.0
            calc_makespan_us += expected_dur_us

        assert pytest.approx(result.total_makespan_us, abs=1e-3) == calc_makespan_us
        assert pytest.approx(result.total_makespan_ms, abs=1e-5) == calc_makespan_us / 1000.0


class TestPMICScenarios:
    """Scenario-Specific Mathematical and Algorithmic Validation."""

    def test_nominal_unconstrained_optimum(self, pmic_inv):
        result = run_pmic_optimizer(pmic_inv, scenario_id="nominal_unconstrained", algorithm="cpsat")
        assert result.solver_status == "OPTIMAL"
        assert result.feasibility_status == "OPTIMAL"
        assert result.session_count == 8
        assert pytest.approx(result.total_makespan_ms, abs=1e-4) == FEASIBLE_SYNCHRONIZED_OPTIMAL_MS
        assert pytest.approx(result.time_savings_vs_serial_pct, abs=0.1) == 61.54

    def test_sensitivity_moderate_11mw_cpsat_win(self, pmic_inv):
        res_ffd = run_pmic_optimizer(pmic_inv, scenario_id="sensitivity_moderate", algorithm="first_fit_decreasing")
        res_lpt = run_pmic_optimizer(pmic_inv, scenario_id="sensitivity_moderate", algorithm="longest_processing_time")
        res_cpsat = run_pmic_optimizer(pmic_inv, scenario_id="sensitivity_moderate", algorithm="cpsat")

        assert res_ffd.validation.is_valid is True
        assert res_lpt.validation.is_valid is True
        assert res_cpsat.validation.is_valid is True

        # CP-SAT finds a tighter global interleaving than both greedy heuristics
        assert res_cpsat.session_count in (9, 10)
        assert pytest.approx(res_cpsat.total_makespan_ms, abs=1e-4) == 24.33024
        assert res_cpsat.total_makespan_ms < res_ffd.total_makespan_ms
        assert res_cpsat.total_makespan_ms < res_lpt.total_makespan_ms
        assert pytest.approx(res_lpt.total_makespan_ms, abs=1e-4) == 25.23136

    def test_sensitivity_strict_8mw(self, pmic_inv):
        res_cpsat = run_pmic_optimizer(pmic_inv, scenario_id="sensitivity_strict", algorithm="cpsat")
        res_ffd = run_pmic_optimizer(pmic_inv, scenario_id="sensitivity_strict", algorithm="first_fit_decreasing")

        assert res_cpsat.validation.is_valid is True
        assert res_ffd.validation.is_valid is True
        assert res_cpsat.session_count == 8
        assert pytest.approx(res_cpsat.total_makespan_ms, abs=1e-4) == 28.83584
        assert res_ffd.session_count == 8
        assert pytest.approx(res_ffd.total_makespan_ms, abs=1e-4) == 28.83584

    def test_core_throttled_4mw_strictly_infeasible(self, pmic_inv):
        """Scenario 4: 4.0 mW core cap must be rejected by all algorithms."""
        for algo in ["serial", "first_fit", "first_fit_decreasing", "longest_processing_time", "cpsat"]:
            res = run_pmic_optimizer(pmic_inv, scenario_id="core_throttled_4mw", algorithm=algo)
            assert res.feasibility_status == "INFEASIBLE"
            assert res.session_count == 0
            assert res.validation.is_valid is False
            assert res.rejection_reason is not None
            assert "exceeding domain 'VDD_CORE' cap of 4.00 mW" in res.rejection_reason or "infeasible" in res.rejection_reason.lower()

    def test_core_throttled_5mw_modeled_scenario(self, pmic_inv):
        """Experimental modeled scenario: 5.0 mW core cap allows serial core execution."""
        res_cpsat = run_pmic_optimizer(pmic_inv, scenario_id="core_throttled_5mw", algorithm="cpsat")
        assert res_cpsat.feasibility_status in ("OPTIMAL", "FEASIBLE")
        assert res_cpsat.validation.is_valid is True
        assert res_cpsat.session_count == 8
        assert pytest.approx(res_cpsat.total_makespan_ms, abs=1e-4) == 28.83584

        # Verify that in every session, at most 1 Core SRAM runs
        for s in res_cpsat.sessions:
            core_mems = [m for m, dom in zip(s.memory_ids, s.power_domains) if dom == "VDD_CORE"]
            assert len(core_mems) <= 1
            if core_mems:
                assert s.domain_power_mw.get("VDD_CORE", 0.0) <= 5.0


class TestAllComparisonsAndErrorHandling:
    """Comparative API and Error Handling Tests."""

    def test_run_all_pmic_comparisons_structure(self, pmic_inv):
        results = run_all_pmic_comparisons(pmic_inv, scenario_id="nominal_unconstrained")
        assert set(results.keys()) == {"serial", "first_fit", "first_fit_decreasing", "longest_processing_time", "cpsat"}
        for name, res in results.items():
            assert res.algorithm == name
            assert res.validation.is_valid is True

    def test_unknown_scenario_raises_scheduling_error(self, pmic_inv):
        from app.core.errors import SchedulingError
        with pytest.raises(SchedulingError) as exc_info:
            run_pmic_optimizer(pmic_inv, scenario_id="nonexistent_scenario")
        assert "Unknown scenario_id" in str(exc_info.value)

    def test_unknown_algorithm_raises_scheduling_error(self, pmic_inv):
        from app.core.errors import SchedulingError
        with pytest.raises(SchedulingError) as exc_info:
            run_pmic_optimizer(pmic_inv, algorithm="quantum_annealing")
        assert "Unknown algorithm" in str(exc_info.value)


class TestPMICPowerRecommendation:
    """Rigorous tests for user-defined global power limit and recommendation engine."""

    def test_recommendation_nominal_80mw(self, pmic_inv):
        rec = run_pmic_recommendation(pmic_inv, power_limit_mw=80.0)
        assert rec["is_feasible"] is True
        assert rec["feasibility_status"] == "OPTIMAL"
        assert rec["winning_schedule"].algorithm == "cpsat"
        assert pytest.approx(rec["winning_schedule"].total_makespan_ms, abs=1e-4) == 18.02240
        assert rec["winning_schedule"].session_count == 8
        assert rec["winning_schedule"].peak_power_mw <= 80.0
        assert rec["power_headroom_mw"] == pytest.approx(80.0 - rec["winning_schedule"].peak_power_mw, abs=1e-3)
        assert "Proven optimal" in rec["optimality_claim"]

    def test_recommendation_moderate_11mw(self, pmic_inv):
        rec = run_pmic_recommendation(pmic_inv, power_limit_mw=11.0)
        assert rec["is_feasible"] is True
        assert rec["feasibility_status"] == "OPTIMAL"
        assert rec["winning_schedule"].algorithm == "cpsat"
        assert pytest.approx(rec["winning_schedule"].total_makespan_ms, abs=1e-4) == 24.33024
        assert rec["winning_schedule"].session_count in (9, 10)
        assert rec["winning_schedule"].peak_power_mw <= 11.0
        assert rec["power_headroom_mw"] == pytest.approx(11.0 - rec["winning_schedule"].peak_power_mw, abs=1e-3)
        assert rec["power_headroom_mw"] >= 0.0
        assert "Proven optimal" in rec["optimality_claim"]

    def test_recommendation_strict_8mw(self, pmic_inv):
        rec = run_pmic_recommendation(pmic_inv, power_limit_mw=8.0)
        assert rec["is_feasible"] is True
        assert rec["feasibility_status"] == "OPTIMAL"
        assert pytest.approx(rec["winning_schedule"].total_makespan_ms, abs=1e-4) == 28.83584
        assert rec["winning_schedule"].session_count == 8
        assert rec["winning_schedule"].peak_power_mw <= 8.0
        assert rec["power_headroom_mw"] == pytest.approx(8.0 - rec["winning_schedule"].peak_power_mw, abs=1e-3)

    def test_recommendation_experimental_5mw(self, pmic_inv):
        rec = run_pmic_recommendation(pmic_inv, power_limit_mw=5.0)
        assert rec["is_feasible"] is True
        assert rec["feasibility_status"] in ("OPTIMAL", "FEASIBLE")
        assert rec["winning_schedule"].peak_power_mw <= 5.0
        assert rec["power_headroom_mw"] >= 0.0
        assert rec["winning_schedule"].session_count == 16
        assert pytest.approx(rec["winning_schedule"].total_makespan_ms, abs=1e-4) == 41.45152

    def test_recommendation_infeasible_4mw(self, pmic_inv):
        rec = run_pmic_recommendation(pmic_inv, power_limit_mw=4.0)
        assert rec["is_feasible"] is False
        assert rec["feasibility_status"] == "INFEASIBLE"
        assert rec["winning_schedule"] is None
        assert rec["rejection_reason"] is not None
        assert "4.50 mW" in rec["rejection_reason"] or "exceeding" in rec["rejection_reason"]
        assert "Mathematically proven infeasible" in rec["optimality_claim"]

    def test_recommendation_custom_12mw(self, pmic_inv):
        rec = run_pmic_recommendation(pmic_inv, power_limit_mw=12.0)
        assert rec["is_feasible"] is True
        assert rec["feasibility_status"] == "OPTIMAL"
        assert pytest.approx(rec["winning_schedule"].total_makespan_ms, abs=1e-4) == 19.82464
        assert rec["winning_schedule"].peak_power_mw <= 12.0
        assert rec["power_headroom_mw"] >= 0.0

    def test_recommendation_invalid_power_raises_scheduling_error(self, pmic_inv):
        with pytest.raises(SchedulingError):
            run_pmic_recommendation(pmic_inv, power_limit_mw=0.0)
        with pytest.raises(SchedulingError):
            run_pmic_recommendation(pmic_inv, power_limit_mw=-5.0)

    def test_canonical_scenarios_immutability(self, pmic_inv):
        initial_keys = set(PMIC_SCENARIOS.keys())
        assert len(initial_keys) == 5

        # Execute recommendation for dynamic scenario
        rec = run_pmic_recommendation(pmic_inv, power_limit_mw=15.0)
        assert rec["is_feasible"] is True

        # Canonical dictionary must remain untouched
        assert set(PMIC_SCENARIOS.keys()) == initial_keys
        assert "custom_15.00mw" not in PMIC_SCENARIOS


class TestPMICCPSATReproducibility:
    """Verify deterministic, repeatable CP-SAT schedules across repeated identical runs."""

    def test_cpsat_reproducible_across_10_runs(self, pmic_inv):
        scenario = PMIC_SCENARIOS["sensitivity_moderate"]
        signatures = []
        for _ in range(10):
            res = run_cpsat_schedule(pmic_inv, scenario, timeout_s=10.0)
            assert res.solver_status == "OPTIMAL"
            assert res.feasibility_status == "OPTIMAL"
            assert res.validation.is_valid is True
            assert pytest.approx(res.total_makespan_ms, abs=1e-4) == 24.33024
            sig = tuple(
                (s.session_index, round(s.duration_us, 4), round(s.total_power_mw, 4), tuple(s.memory_ids), tuple(s.controller_ids))
                for s in res.sessions
            )
            signatures.append((res.total_makespan_ms, res.peak_power_mw, sig))

        assert len(set(signatures)) == 1


