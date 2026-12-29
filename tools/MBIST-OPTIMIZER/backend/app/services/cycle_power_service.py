"""Phase 5 — Isolated Service for Optional Cycle-Level Power Analysis.

Runs the existing PMIC scheduler unchanged to obtain a schedule, then applies
Phase 4 cycle-level power aggregation as a strictly post-hoc, opt-in analysis.
Does NOT feed cycle-level power back into scheduling decisions.
"""

from __future__ import annotations

from pathlib import Path

from app.core.errors import SchedulingError
from app.data.pmic_adapter import load_pmic_inventory
from app.schemas.pmic_cycle_analysis import (
    CyclePowerAnalysisRequest,
    CyclePowerAnalysisResponse,
)
from app.schemas.pmic_scheduling import PMICScheduleResponse
from app.techniques.scheduling.cycle_power_aggregator import aggregate_cycle_level_power
from app.techniques.scheduling.pmic_engine import (
    PMICConstraintValidation,
    PMICScheduleResult,
    PMICSession,
    SILICON_DISCLAIMER,
    create_custom_power_scenario,
    run_pmic_optimizer,
)

MARCH_SS_LIMITATION_DISCLOSURE: str = (
    "MARCH_SS_ONLY_LIMITATION: PMIC-7A schedule durations (memory_catalog.csv) and "
    "power profiles (power_profiles.csv, test_mode=MARCH_SS_NOMINAL) are defined only for "
    "MARCH_SS. Other March algorithms (MATS+, March C-, March LR) are not modeled for "
    "PMIC-7A schedule-level cycle power analysis."
)


def _schedule_result_from_response(sched: PMICScheduleResponse) -> PMICScheduleResult:
    """Reconstruct internal PMICScheduleResult from a completed PMICScheduleResponse without rerunning scheduling."""
    sessions = [
        PMICSession(
            session_index=s.session_index,
            memory_ids=list(s.memory_ids),
            controller_ids=list(s.controller_ids),
            power_domains=list(s.power_domains),
            duration_us=float(s.duration_us),
            duration_ms=float(s.duration_ms),
            total_power_mw=float(s.total_power_mw),
            domain_power_mw=dict(s.domain_power_mw),
        )
        for s in sched.sessions
    ]
    validation = PMICConstraintValidation(
        is_valid=bool(sched.validation.is_valid),
        complete_coverage=bool(sched.validation.complete_coverage),
        zero_omissions=bool(sched.validation.zero_omissions),
        zero_duplicates=bool(sched.validation.zero_duplicates),
        controller_exclusivity_satisfied=bool(sched.validation.controller_exclusivity_satisfied),
        global_power_satisfied=bool(sched.validation.global_power_satisfied),
        domain_power_satisfied=bool(sched.validation.domain_power_satisfied),
        violations=list(sched.validation.violations),
    )
    return PMICScheduleResult(
        algorithm=sched.algorithm,
        scenario_id=sched.scenario_id,
        scenario_label=sched.scenario_label,
        feasibility_status=sched.feasibility_status,
        solver_status=sched.solver_status,
        rejection_reason=sched.rejection_reason,
        session_count=sched.session_count,
        total_makespan_ms=float(sched.total_makespan_ms),
        total_makespan_us=float(sched.total_makespan_us),
        peak_power_mw=float(sched.peak_power_mw),
        sessions=sessions,
        validation=validation,
        optimization_runtime_s=float(sched.optimization_runtime_s),
        theoretical_asynch_lower_bound_ms=float(sched.theoretical_asynch_lower_bound_ms),
        theoretical_serial_baseline_ms=float(sched.theoretical_serial_baseline_ms),
        time_savings_vs_serial_pct=float(sched.time_savings_vs_serial_pct),
        silicon_disclaimer=sched.silicon_disclaimer,
    )


def run_opt_in_cycle_power_analysis(
    request: CyclePowerAnalysisRequest,
) -> CyclePowerAnalysisResponse:
    """Attach opt-in Phase 2-4 cycle power analysis, reusing a completed schedule when provided."""
    if request.march_algorithm != "MARCH_SS":
        raise SchedulingError(
            f"Cycle-level PMIC power analysis is currently supported only for 'MARCH_SS'; "
            f"got '{request.march_algorithm}'."
        )

    inventory = load_pmic_inventory()

    if request.schedule is not None:
        sched_result = _schedule_result_from_response(request.schedule)
    else:
        custom_scenario = None
        scenario_id = request.scenario_id or "nominal_unconstrained"
        effective_global = request.power_limit_mw if request.power_limit_mw is not None else request.global_power_cap_mw
        if effective_global is not None or request.supply_power_caps_mw or request.controller_power_caps_mw:
            if effective_global is not None and effective_global <= 0:
                raise SchedulingError("Global power limit must be greater than 0 mW.")
            custom_scenario = create_custom_power_scenario(
                power_limit_mw=effective_global,
                power_limit_mode=request.power_limit_mode,
                supply_power_caps_mw=request.supply_power_caps_mw,
                controller_power_caps_mw=request.controller_power_caps_mw,
            )
            scenario_id = custom_scenario.scenario_id

        sched_result = run_pmic_optimizer(
            inventory=inventory,
            scenario_id=scenario_id,
            algorithm=request.algorithm,
            timeout_s=request.timeout_s,
            scenario=custom_scenario,
        )

    is_feasible = sched_result.validation.is_valid and sched_result.feasibility_status in (
        "OPTIMAL",
        "FEASIBLE",
    )

    cycle_report = None
    if is_feasible and sched_result.sessions:
        cycle_report = aggregate_cycle_level_power(
            sched_result,
            march_algorithm=request.march_algorithm,
            inventory=inventory,
        )
        if not request.include_intervals:
            cycle_report = cycle_report.model_copy(update={"intervals": []})

    return CyclePowerAnalysisResponse(
        algorithm=sched_result.algorithm,
        scenario_id=sched_result.scenario_id,
        scenario_label=sched_result.scenario_label,
        march_algorithm=request.march_algorithm,
        is_feasible=is_feasible,
        feasibility_status=sched_result.feasibility_status,
        solver_status=sched_result.solver_status,
        rejection_reason=sched_result.rejection_reason,
        total_makespan_ms=round(sched_result.total_makespan_ms, 5),
        session_count=sched_result.session_count,
        peak_session_power_mw=round(sched_result.peak_power_mw, 3),
        cycle_analysis=cycle_report,
        is_synthetic=True,
        march_ss_limitation=MARCH_SS_LIMITATION_DISCLOSURE,
        silicon_disclaimer=SILICON_DISCLAIMER,
    )


def export_cycle_power_report(
    request: CyclePowerAnalysisRequest,
    output_path: Path,
) -> CyclePowerAnalysisResponse:
    """Run opt-in cycle-level power analysis and write a separate JSON report file."""
    response = run_opt_in_cycle_power_analysis(request)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(response.model_dump_json(indent=2), encoding="utf-8")
    return response
