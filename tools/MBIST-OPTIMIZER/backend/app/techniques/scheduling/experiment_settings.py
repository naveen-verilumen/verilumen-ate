"""Seed lists and solver time budgets. These helpers do not train a model or run CP-SAT."""

from __future__ import annotations

import math

from app.core.errors import SchedulingError

AUTOMATIC_SEEDS = (7, 11, 19, 42, 123)
SEED_NOTE = (
    "Automatic mode uses this fixed seed list for the whole run. "
    "Five seeds do not guarantee convergence or generalization."
)
BUDGET_NOTE = "This is an engineering default, not a guarantee of the best schedule."


def resolve_seeds(seed_mode: str | None, seeds: list[int] | None, fallback: list[int]) -> tuple[str, list[int]]:
    """Return the mode and the exact seed list for one run. The list is a new copy."""
    if seed_mode == "automatic":
        return "automatic", list(AUTOMATIC_SEEDS)
    if seed_mode == "manual":
        return "manual", exact_seed_list(seeds)
    if seed_mode is None:
        if seeds is not None:
            return "manual", exact_seed_list(seeds)
        return "config_file", exact_seed_list(fallback)
    raise SchedulingError("Seed mode must be automatic or manual. The seed list was not changed.")


def exact_seed_list(seeds: list[int] | None) -> list[int]:
    if not seeds:
        raise SchedulingError("At least one seed is required. No seed was substituted.")
    chosen: list[int] = []
    seen: set[int] = set()
    for seed in seeds:
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise SchedulingError("Each seed must be an integer. The seed list was not changed.")
        if seed < 0 or seed > 2_147_483_647:
            raise SchedulingError(f"Seed {seed} is outside 0..2147483647. It was not replaced.")
        if seed in seen:
            raise SchedulingError(f"Seed {seed} is repeated. Duplicates were not removed.")
        seen.add(seed)
        chosen.append(seed)
    return chosen


def automatic_solver_budget(memory_count: int) -> tuple[float, str]:
    if isinstance(memory_count, bool) or not isinstance(memory_count, int) or memory_count < 0:
        raise SchedulingError("Memory count must be a non-negative integer.")
    if memory_count <= 100:
        return 2.0, f"Up to 100 memories: 2 seconds. {BUDGET_NOTE}"
    if memory_count <= 500:
        return 5.0, f"101 to 500 memories: 5 seconds. {BUDGET_NOTE}"
    if memory_count <= 1200:
        return 10.0, f"501 to 1,200 memories: 10 seconds. {BUDGET_NOTE}"
    return 15.0, f"Above 1,200 memories: 15 seconds. {BUDGET_NOTE}"


def resolve_time_limit(time_limit_mode: str | None, memory_count: int, requested_s: float | None) -> dict:
    automatic_s, automatic_reason = automatic_solver_budget(memory_count)
    if time_limit_mode == "automatic":
        chosen = automatic_s
        reason = automatic_reason
        mode = "automatic"
    elif time_limit_mode == "manual":
        chosen = _positive_seconds(requested_s)
        reason = "Manual override. The automatic budget was not applied."
        mode = "manual"
    elif time_limit_mode is None:
        chosen = 2.0 if requested_s is None else _positive_seconds(requested_s)
        reason = "Request time limit. Automatic sizing was not selected."
        mode = "request"
    else:
        raise SchedulingError("Time-limit mode must be automatic or manual.")
    return {
        "time_limit_mode": mode,
        "time_limit_s": chosen,
        "automatic_time_limit_s": automatic_s,
        "time_limit_reason": reason,
        "memory_count": memory_count,
        "optimal_setting_claimed": False,
    }


def optimality_proven(solver_status: str, optimality: str) -> bool:
    return solver_status == "OPTIMAL" and optimality == "global"


def _positive_seconds(value: float | None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SchedulingError("Manual solver time must be a positive number of seconds.")
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise SchedulingError("Manual solver time must be a positive number of seconds.")
    return seconds
