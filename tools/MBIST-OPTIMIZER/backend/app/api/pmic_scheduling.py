"""PMIC-7A Power-Aware MBIST Scheduling FastAPI Router.

Provides dedicated endpoints for PMIC scheduling scenarios, algorithms,
optimization runs, and multi-algorithm comparisons.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.core.errors import SchedulingError
from app.data.pmic_adapter import load_pmic_inventory
from app.schemas.pmic_scheduling import (
    PMICAlgorithmInfo,
    PMICComparisonItem,
    PMICComparisonResponse,
    PMICConstraintValidationResponse,
    PMICOptimizeRequest,
    PMICRecommendRequest,
    PMICRecommendResponse,
    PMICScenarioConfigResponse,
    PMICScheduleResponse,
    PMICSessionResponse,
)
from app.techniques.scheduling.pmic_engine import (
    PMIC_SCENARIOS,
    PMICScheduleResult,
    PMICSession,
    SILICON_DISCLAIMER,
    THEORETICAL_SERIAL_BASELINE_MS,
    _compute_schedule_peak_total_power,
    create_custom_power_scenario,
    run_all_pmic_comparisons,
    run_pmic_optimizer,
    run_pmic_recommendation,
    select_recommended_schedule,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scheduling/pmic", tags=["pmic-scheduling"])

# Supported algorithms catalog
ALGORITHMS_INFO: list[PMICAlgorithmInfo] = [
    PMICAlgorithmInfo(
        id="cpsat",
        code="CP-SAT",
        name="Constraint Programming Solver (OR-Tools)",
        algorithm_type="exact_optimizer",
        description="Exact combinatorial optimizer using CP-SAT with descending-duration symmetry breaking. Proves global optimality under modeled constraints.",
    ),
    PMICAlgorithmInfo(
        id="first_fit_decreasing",
        code="FFD",
        name="First-Fit Decreasing",
        algorithm_type="heuristic",
        description="Deterministic heuristic baseline. Sorts memories by duration descending and greedily places each into the first feasible session.",
    ),
    PMICAlgorithmInfo(
        id="longest_processing_time",
        code="LPT",
        name="Longest Processing Time",
        algorithm_type="heuristic",
        description="Deterministic heuristic baseline. Sorts memories descending and places each into the feasible session with minimum current duration.",
    ),
    PMICAlgorithmInfo(
        id="first_fit",
        code="FF",
        name="First-Fit (Natural Order)",
        algorithm_type="heuristic",
        description="Deterministic baseline heuristic. Greedily places memories into the first feasible session in their catalog order without sorting.",
    ),
    PMICAlgorithmInfo(
        id="serial",
        code="Serial",
        name="Sequential Execution Baseline",
        algorithm_type="baseline",
        description="Single-controller sequential execution baseline. Each memory runs in its own isolated session (24 sessions).",
    ),
]

ALGORITHM_TYPE_MAP: dict[str, str] = {
    "cpsat": "exact_optimizer",
    "first_fit_decreasing": "heuristic",
    "longest_processing_time": "heuristic",
    "first_fit": "heuristic",
    "serial": "baseline",
}

ALGORITHM_CODE_MAP: dict[str, str] = {
    "cpsat": "CP-SAT",
    "first_fit_decreasing": "FFD",
    "longest_processing_time": "LPT",
    "first_fit": "FF",
    "serial": "Serial",
}

VALID_ALGORITHM_IDS = set(ALGORITHM_TYPE_MAP.keys()) | {"cp_sat", "ffd", "lpt", "ff"}


def _recommendation_reason(chosen: PMICScheduleResult, tie_break: str, tied_ids: list[str]) -> str:
    code = ALGORITHM_CODE_MAP.get(_canonical_algo_id(chosen.algorithm), chosen.algorithm)
    if tie_break == "unique" or len(tied_ids) <= 1:
        return f"Selected {code} because it has the lowest makespan among valid schedules."
    if tie_break == "proven_optimal":
        return (
            "Multiple algorithms achieved the same minimum makespan. "
            "Their memory-to-session assignments differ, but the overall completion time is identical. "
            f"{code} is recommended because its solver status is OPTIMAL and it proved this shared makespan. "
            "The selection is not based on dictionary order."
        )
    return (
        "Multiple algorithms achieved the same minimum makespan. "
        "Their memory-to-session assignments differ, but the overall completion time is identical. "
        f"{code} is recommended by the documented tie-break order FFD, LPT, FF, CP-SAT, Serial, "
        "because no tied schedule has solver status OPTIMAL."
    )


def _comparison_choice(
    results: dict[str, PMICScheduleResult],
) -> tuple[str | None, list[str], str | None]:
    valid = [
        result
        for result in results.values()
        if result.validation.is_valid and result.feasibility_status in ("OPTIMAL", "FEASIBLE") and result.total_makespan_ms > 0
    ]
    if not valid:
        return None, [], None
    chosen, tie_break, tied_ids = select_recommended_schedule(valid)
    canonical_tied = [_canonical_algo_id(algorithm_id) for algorithm_id in tied_ids]
    return _canonical_algo_id(chosen.algorithm), canonical_tied, _recommendation_reason(chosen, tie_break, tied_ids)


def _comparison_item(
    result: PMICScheduleResult,
    scenario: Any,
) -> PMICComparisonItem:
    canonical = _canonical_algo_id(result.algorithm)
    peak_pwr = max((session.total_power_mw for session in result.sessions), default=0.0)
    return PMICComparisonItem(
        algorithm=canonical,
        algorithm_code=ALGORITHM_CODE_MAP.get(canonical, canonical.upper()),
        algorithm_type=ALGORITHM_TYPE_MAP.get(canonical, "heuristic"),
        makespan_ms=round(result.total_makespan_ms, 5),
        makespan_us=round(result.total_makespan_us, 2),
        session_count=result.session_count,
        peak_power_mw=round(peak_pwr, 3),
        time_savings_vs_serial_pct=round(result.time_savings_vs_serial_pct, 2),
        feasibility_status=result.feasibility_status,
        solver_status=result.solver_status,
        rejection_reason=result.rejection_reason,
        is_valid=result.validation.is_valid,
        complete_coverage=result.validation.complete_coverage,
        controller_exclusivity_satisfied=result.validation.controller_exclusivity_satisfied,
        global_power_satisfied=result.validation.global_power_satisfied,
        domain_power_satisfied=result.validation.domain_power_satisfied,
        controller_power_satisfied=result.validation.controller_power_satisfied,
        violations=list(result.validation.violations),
        optimization_runtime_s=round(result.optimization_runtime_s, 6),
        sessions=_build_session_responses(result.sessions, result.scenario_id, scenario=scenario),
    )


def _canonical_algo_id(algo: str) -> str:
    norm = algo.lower().strip()
    if norm in ("cp_sat", "optimal"):
        return "cpsat"
    if norm == "ffd":
        return "first_fit_decreasing"
    if norm == "lpt":
        return "longest_processing_time"
    if norm == "ff":
        return "first_fit"
    return norm


def _get_optimality_claim(algo_id: str, solver_status: str, feasibility_status: str) -> str:
    canonical = _canonical_algo_id(algo_id)
    if canonical == "cpsat":
        if solver_status == "OPTIMAL" and feasibility_status == "OPTIMAL":
            return "Proven optimal under the specified mathematical scheduling model and modeled constraints."
        elif feasibility_status == "INFEASIBLE":
            return "Mathematically proven infeasible under modeled constraints."
        else:
            return f"CP-SAT solver terminated with status {solver_status}."
    elif canonical in ("first_fit_decreasing", "longest_processing_time", "first_fit"):
        if feasibility_status == "INFEASIBLE":
            return "Heuristic search failed to find a feasible schedule."
        return "Deterministic heuristic schedule. Not proven optimal."
    elif canonical == "serial":
        return "Sequential execution baseline."
    return "Heuristic schedule."


def _build_session_responses(
    sessions: list[PMICSession],
    scenario_id: str,
    scenario: PMICScenarioConfig | None = None,
) -> list[PMICSessionResponse]:
    sc = scenario or PMIC_SCENARIOS.get(scenario_id)
    if sc is None and scenario_id.startswith("custom_"):
        try:
            pwr = float(scenario_id.replace("custom_", "").replace("mw", ""))
            sc = create_custom_power_scenario(pwr)
        except Exception:
            sc = PMIC_SCENARIOS["nominal_unconstrained"]
    elif sc is None:
        sc = PMIC_SCENARIOS["nominal_unconstrained"]

    inv = load_pmic_inventory()
    mem_pwr_map = {inv.mem_id[i]: round(float(inv.power_mw[i]), 3) for i in range(inv.n)}
    mem_dur_map = {inv.mem_id[i]: round(float(inv.duration_us[i]), 2) for i in range(inv.n)}

    responses: list[PMICSessionResponse] = []
    for s in sessions:
        g_headroom = (
            round(sc.global_power_cap_mw - s.total_power_mw, 3)
            if sc.global_power_cap_mw is not None
            else None
        )
        d_headroom = {
            d: round(cap - s.domain_power_mw.get(d, 0.0), 3)
            for d, cap in sc.domain_power_caps_mw.items()
        }
        mem_pwrs = [mem_pwr_map.get(m, 0.0) for m in s.memory_ids]
        mem_durs = [mem_dur_map.get(m, 0.0) for m in s.memory_ids]
        responses.append(
            PMICSessionResponse(
                session_index=s.session_index,
                memory_ids=s.memory_ids,
                controller_ids=s.controller_ids,
                power_domains=s.power_domains,
                memory_powers_mw=mem_pwrs,
                memory_durations_us=mem_durs,
                duration_ms=round(s.duration_ms, 5),
                duration_us=round(s.duration_us, 2),
                total_power_mw=round(s.total_power_mw, 3),
                global_headroom_mw=g_headroom,
                domain_power_mw={k: round(v, 3) for k, v in s.domain_power_mw.items()},
                domain_headroom_mw=d_headroom,
            )
        )
    return responses


def _build_schedule_response(
    result: PMICScheduleResult,
    scenario: PMICScenarioConfig | None = None,
) -> PMICScheduleResponse:
    canonical = _canonical_algo_id(result.algorithm)
    algo_type = ALGORITHM_TYPE_MAP.get(canonical, "heuristic")
    optimality_claim = _get_optimality_claim(canonical, result.solver_status, result.feasibility_status)

    session_responses = _build_session_responses(result.sessions, result.scenario_id, scenario=scenario)

    # Precise peak power calculation: max across session total powers
    peak_pwr = max((s.total_power_mw for s in result.sessions), default=0.0)

    # Compute global headroom relative to scenario global power cap
    sc = scenario or PMIC_SCENARIOS.get(result.scenario_id)
    if sc is None and result.scenario_id.startswith("custom_"):
        try:
            val_str = result.scenario_id.replace("custom_", "").replace("mw", "")
            sc = create_custom_power_scenario(float(val_str))
        except Exception:
            sc = None

    power_limit_mode = sc.power_limit_mode if sc else "active"
    peak_total_power_mw: float | None = None
    if power_limit_mode == "total" and result.sessions and result.feasibility_status in ("OPTIMAL", "FEASIBLE"):
        peak_total_power_mw = _compute_schedule_peak_total_power(result.sessions, load_pmic_inventory())

    if sc and sc.global_power_cap_mw is not None and result.feasibility_status in ("OPTIMAL", "FEASIBLE"):
        used_pwr = peak_total_power_mw if peak_total_power_mw is not None else peak_pwr
        power_headroom_mw = round(float(sc.global_power_cap_mw) - used_pwr, 3)
    else:
        power_headroom_mw = None

    # Compute controller allocations across sessions
    ctrl_summary: dict[str, int] = {}
    for s in result.sessions:
        for c in s.controller_ids:
            ctrl_summary[c] = ctrl_summary.get(c, 0) + 1

    val_resp = PMICConstraintValidationResponse(
        is_valid=result.validation.is_valid,
        complete_coverage=result.validation.complete_coverage,
        zero_omissions=result.validation.zero_omissions,
        zero_duplicates=result.validation.zero_duplicates,
        controller_exclusivity_satisfied=result.validation.controller_exclusivity_satisfied,
        global_power_satisfied=result.validation.global_power_satisfied,
        domain_power_satisfied=result.validation.domain_power_satisfied,
        supply_power_satisfied=result.validation.supply_power_satisfied,
        controller_power_satisfied=result.validation.controller_power_satisfied,
        violations=list(result.validation.violations),
    )

    return PMICScheduleResponse(
        algorithm=canonical,
        algorithm_type=algo_type,
        scenario_id=result.scenario_id,
        scenario_label=result.scenario_label,
        feasibility_status=result.feasibility_status,
        solver_status=result.solver_status,
        optimality_claim=optimality_claim,
        rejection_reason=result.rejection_reason,
        session_count=result.session_count,
        total_makespan_ms=round(result.total_makespan_ms, 5),
        total_makespan_us=round(result.total_makespan_us, 2),
        peak_power_mw=round(peak_pwr, 3),
        peak_total_power_mw=peak_total_power_mw,
        power_limit_mode=power_limit_mode,
        power_headroom_mw=power_headroom_mw,
        supply_power_headroom_mw=dict(result.supply_power_headroom_mw),
        supply_peak_active_power_mw=dict(result.supply_peak_active_power_mw),
        supply_peak_total_power_mw=dict(result.supply_peak_total_power_mw),
        controller_power_headroom_mw=dict(result.controller_power_headroom_mw),
        controller_allocation_summary=ctrl_summary,
        sessions=session_responses,
        validation=val_resp,
        optimization_runtime_s=round(result.optimization_runtime_s, 6),
        theoretical_asynch_lower_bound_ms=result.theoretical_asynch_lower_bound_ms,
        theoretical_serial_baseline_ms=result.theoretical_serial_baseline_ms,
        time_savings_vs_serial_pct=round(result.time_savings_vs_serial_pct, 2),
        silicon_disclaimer=result.silicon_disclaimer,
    )


@router.get("/scenarios", response_model=list[PMICScenarioConfigResponse])
def get_pmic_scenarios() -> list[PMICScenarioConfigResponse]:
    """List all supported PMIC-7A power and constraint scenarios."""
    return [
        PMICScenarioConfigResponse(
            scenario_id=s.scenario_id,
            scenario_label=s.scenario_label,
            description=s.description,
            global_power_cap_mw=s.global_power_cap_mw,
            domain_power_caps_mw=s.domain_power_caps_mw,
            controller_exclusivity=s.controller_exclusivity,
            max_sessions=s.max_sessions,
            is_modeled_scenario=s.is_modeled_scenario,
        )
        for s in PMIC_SCENARIOS.values()
    ]


@router.get("/algorithms", response_model=list[PMICAlgorithmInfo])
def get_pmic_algorithms() -> list[PMICAlgorithmInfo]:
    """List all supported PMIC scheduling algorithms and their classifications."""
    return ALGORITHMS_INFO


@router.post("/optimize", response_model=PMICScheduleResponse)
def optimize_pmic_schedule(body: PMICOptimizeRequest) -> PMICScheduleResponse:
    """Run a specific scheduling algorithm on a PMIC scenario or user power limit."""
    custom_scenario = None
    effective_global = body.power_limit_mw if body.power_limit_mw is not None else body.global_power_cap_mw
    if effective_global is not None or body.supply_power_caps_mw or body.controller_power_caps_mw:
        if effective_global is not None and effective_global <= 0:
            raise HTTPException(
                status_code=422,
                detail="Global power limit must be greater than 0 mW.",
            )
        try:
            custom_scenario = create_custom_power_scenario(
                power_limit_mw=effective_global,
                power_limit_mode=body.power_limit_mode,
                supply_power_caps_mw=body.supply_power_caps_mw,
                controller_power_caps_mw=body.controller_power_caps_mw,
            )
        except SchedulingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    else:
        if body.scenario_id not in PMIC_SCENARIOS:
            raise HTTPException(
                status_code=422,
                detail=f"Unknown scenario_id '{body.scenario_id}'. Valid choices: {list(PMIC_SCENARIOS.keys())}",
            )

    canonical = _canonical_algo_id(body.algorithm)
    if canonical not in ALGORITHM_TYPE_MAP:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown algorithm '{body.algorithm}'. Valid choices: {list(ALGORITHM_TYPE_MAP.keys())}",
        )

    try:
        inventory = load_pmic_inventory()
        result = run_pmic_optimizer(
            inventory=inventory,
            scenario_id=body.scenario_id or "nominal_unconstrained",
            algorithm=canonical,
            timeout_s=body.timeout_s,
            scenario=custom_scenario,
        )
        return _build_schedule_response(result, scenario=custom_scenario)
    except SchedulingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during PMIC optimization: %s", exc)
        raise HTTPException(status_code=500, detail=f"Scheduling optimization error: {exc}") from exc


@router.post("/recommend", response_model=PMICRecommendResponse)
def recommend_pmic_schedule(body: PMICRecommendRequest) -> PMICRecommendResponse:
    """Evaluate and recommend the lowest-makespan schedule for an explicit user global and/or per-controller power limit.

    Enforces baseline domain constraints and controller concurrency.
    Reports OPTIMAL only when mathematically proven by CP-SAT.
    """
    effective_global = body.power_limit_mw if body.power_limit_mw is not None else body.global_power_cap_mw
    if effective_global is None and not body.supply_power_caps_mw and not body.controller_power_caps_mw:
        raise HTTPException(
            status_code=422,
            detail="At least one of power_limit_mw (global_power_cap_mw) or supply_power_caps_mw must be provided.",
        )
    if effective_global is not None and effective_global <= 0:
        raise HTTPException(
            status_code=422,
            detail="Global power limit must be greater than 0 mW.",
        )

    try:
        inventory = load_pmic_inventory()
        rec = run_pmic_recommendation(
            inventory=inventory,
            power_limit_mw=effective_global,
            power_limit_mode=body.power_limit_mode,
            supply_power_caps_mw=body.supply_power_caps_mw,
            controller_power_caps_mw=body.controller_power_caps_mw,
        )

        winning_res = rec["winning_schedule"]
        recommended_resp = _build_schedule_response(winning_res, scenario=rec["scenario"]) if winning_res is not None else None

        comparison_items: list[PMICComparisonItem] = []
        order = ["serial", "first_fit", "first_fit_decreasing", "longest_processing_time", "cpsat"]
        best_algo, tied_algorithms, recommendation_reason = _comparison_choice(rec["comparison_results"])

        for algo_key in order:
            res = rec["comparison_results"].get(algo_key)
            if res is None:
                continue
            comparison_items.append(_comparison_item(res, rec["scenario"]))

        sc = rec["scenario"]
        sc_resp = PMICScenarioConfigResponse(
            scenario_id=sc.scenario_id,
            scenario_label=sc.scenario_label,
            description=sc.description,
            global_power_cap_mw=sc.global_power_cap_mw,
            domain_power_caps_mw=sc.domain_power_caps_mw,
            controller_exclusivity=sc.controller_exclusivity,
            max_sessions=sc.max_sessions,
            is_modeled_scenario=sc.is_modeled_scenario,
            power_limit_mode=sc.power_limit_mode,
            supply_power_caps_mw=dict(sc.supply_power_caps_mw),
            controller_power_caps_mw=dict(sc.controller_power_caps_mw),
        )

        comp_resp = PMICComparisonResponse(
            scenario=sc_resp,
            serial_baseline_ms=THEORETICAL_SERIAL_BASELINE_MS,
            algorithms=comparison_items,
            best_feasible_algorithm=best_algo,
            tied_best_algorithms=tied_algorithms,
            recommendation_reason=recommendation_reason,
            silicon_disclaimer=SILICON_DISCLAIMER,
        )

        winning_algo = winning_res.algorithm if winning_res is not None else "none"
        winning_algo_canonical = _canonical_algo_id(winning_algo)

        return PMICRecommendResponse(
            power_limit_mw=rec["power_limit_mw"],
            power_limit_mode=rec.get("power_limit_mode", "active"),
            is_feasible=rec["is_feasible"],
            feasibility_status=rec["feasibility_status"],
            solver_status=rec["solver_status"],
            winning_algorithm=winning_algo_canonical,
            winning_algorithm_code=ALGORITHM_CODE_MAP.get(winning_algo_canonical, winning_algo.upper()),
            winning_algorithm_type=ALGORITHM_TYPE_MAP.get(winning_algo_canonical, "none"),
            total_makespan_ms=round(winning_res.total_makespan_ms, 5) if winning_res else 0.0,
            peak_power_mw=round(winning_res.peak_power_mw, 3) if winning_res else 0.0,
            peak_total_power_mw=rec.get("peak_total_power_mw"),
            power_headroom_mw=rec["power_headroom_mw"],
            supply_power_headroom_mw=dict(rec.get("supply_power_headroom_mw") or {}),
            supply_peak_active_power_mw=dict(rec.get("supply_peak_active_power_mw") or {}),
            supply_peak_total_power_mw=dict(rec.get("supply_peak_total_power_mw") or {}),
            controller_power_headroom_mw=dict(rec.get("controller_power_headroom_mw") or {}),
            time_savings_vs_serial_pct=round(winning_res.time_savings_vs_serial_pct, 2) if winning_res else 0.0,
            session_count=winning_res.session_count if winning_res else 0,
            optimality_claim=rec["optimality_claim"],
            recommendation_reason=recommendation_reason,
            tied_best_algorithms=tied_algorithms,
            rejection_reason=rec["rejection_reason"],
            controller_allocation_summary=rec["controller_allocation_summary"],
            recommended_schedule=recommended_resp,
            comparison=comp_resp,
            silicon_disclaimer=rec["silicon_disclaimer"],
        )
    except SchedulingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during PMIC recommendation: %s", exc)
        raise HTTPException(status_code=500, detail=f"PMIC recommendation error: {exc}") from exc


@router.get("/schedules/{algorithm}", response_model=PMICScheduleResponse)
def get_pmic_schedule(
    algorithm: str,
    scenario_id: str = Query(default="nominal_unconstrained"),
    timeout_s: float = Query(default=10.0),
) -> PMICScheduleResponse:
    """Convenience GET endpoint to obtain a schedule for a specific algorithm and scenario."""
    req = PMICOptimizeRequest(scenario_id=scenario_id, algorithm=algorithm, timeout_s=timeout_s)
    return optimize_pmic_schedule(req)


@router.get("/comparison", response_model=PMICComparisonResponse)
def get_pmic_comparison(
    scenario_id: str = Query(default="nominal_unconstrained"),
) -> PMICComparisonResponse:
    """Run all supported algorithms on the target scenario for comparative analysis."""
    if scenario_id not in PMIC_SCENARIOS:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown scenario_id '{scenario_id}'. Valid choices: {list(PMIC_SCENARIOS.keys())}",
        )

    try:
        inventory = load_pmic_inventory()
        results = run_all_pmic_comparisons(inventory=inventory, scenario_id=scenario_id)

        items: list[PMICComparisonItem] = []

        order = ["serial", "first_fit", "first_fit_decreasing", "longest_processing_time", "cpsat"]
        scenario = PMIC_SCENARIOS[scenario_id]
        best_algo, tied_algorithms, recommendation_reason = _comparison_choice(results)

        for algo_key in order:
            res = results.get(algo_key)
            if res is None:
                continue
            items.append(_comparison_item(res, scenario))

        sc = PMIC_SCENARIOS[scenario_id]
        sc_resp = PMICScenarioConfigResponse(
            scenario_id=sc.scenario_id,
            scenario_label=sc.scenario_label,
            description=sc.description,
            global_power_cap_mw=sc.global_power_cap_mw,
            domain_power_caps_mw=sc.domain_power_caps_mw,
            controller_exclusivity=sc.controller_exclusivity,
            max_sessions=sc.max_sessions,
            is_modeled_scenario=sc.is_modeled_scenario,
            power_limit_mode=sc.power_limit_mode,
            supply_power_caps_mw=dict(sc.supply_power_caps_mw),
            controller_power_caps_mw=dict(sc.controller_power_caps_mw),
        )

        return PMICComparisonResponse(
            scenario=sc_resp,
            serial_baseline_ms=THEORETICAL_SERIAL_BASELINE_MS,
            algorithms=items,
            best_feasible_algorithm=best_algo,
            tied_best_algorithms=tied_algorithms,
            recommendation_reason=recommendation_reason,
            silicon_disclaimer=SILICON_DISCLAIMER,
        )

    except SchedulingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Unexpected error during PMIC comparison: %s", exc)
        raise HTTPException(status_code=500, detail=f"PMIC comparison error: {exc}") from exc
