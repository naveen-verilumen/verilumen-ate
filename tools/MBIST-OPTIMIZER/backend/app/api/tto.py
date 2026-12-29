"""TTO B06 metrics derived from the PMIC scheduling engine."""

from __future__ import annotations

import threading

from fastapi import APIRouter, Query

from app.api.pmic_scheduling import get_pmic_comparison

router = APIRouter(prefix="/tto", tags=["tto"])

DEFAULT_SCENARIO = "nominal_unconstrained"
_cache: dict[str, dict] = {}
_lock = threading.Lock()


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _compute(scenario_id: str) -> dict:
    comparison = get_pmic_comparison(scenario_id)
    baseline = comparison.serial_baseline_ms
    best = next(
        (item for item in comparison.algorithms if item.algorithm == comparison.best_feasible_algorithm),
        None,
    )
    optimized = best.makespan_ms if best is not None else None
    return {
        "status": "ok" if best is not None else "infeasible",
        "source": "demo",
        "block_id": "mbist",
        "flow_code": "B06",
        "baseline_ms": baseline,
        "optimized_ms": optimized,
        "saved_ms": round(baseline - optimized, 5) if optimized is not None else None,
        "escape_risk_ppm": None,
        "escape_risk_status": "not_modeled",
        "scenario_id": comparison.scenario.scenario_id,
        "scenario_label": comparison.scenario.scenario_label,
        "global_power_cap_mw": comparison.scenario.global_power_cap_mw,
        "algorithm": best.algorithm if best is not None else None,
        "solver_status": best.solver_status if best is not None else None,
        "is_synthetic": True,
        "evidence": (
            "backend/app/techniques/scheduling/pmic_engine.py: theoretical serial March SS baseline "
            "versus the lowest-makespan valid schedule for this PMIC-7A scenario."
        ),
        "silicon_disclaimer": comparison.silicon_disclaimer,
    }


@router.get("/optimization")
def tto_optimization(scenario_id: str = Query(default=DEFAULT_SCENARIO)) -> dict:
    """Return modeled B06 scheduling savings for a canonical PMIC scenario."""
    with _lock:
        cached = _cache.get(scenario_id)
    if cached is None:
        cached = _compute(scenario_id)
        with _lock:
            _cache[scenario_id] = cached
    return cached
