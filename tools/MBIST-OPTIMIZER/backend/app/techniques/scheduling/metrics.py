"""Schedule metrics. Savings are against the inventory serial March SS sum only."""

from __future__ import annotations

from collections import Counter

import numpy as np

from app.techniques.scheduling.inventory import Inventory, session_duration, session_power
from app.techniques.scheduling.scenarios import ActiveRules

DISCLAIMER = (
    "Inventory makespan is the sum of per-session maximum march_ss_time_us. "
    "It is not die-level t_march_ms and it is not die-level t_total_baseline_ms. "
    "test_power_mw is a synthetic per-memory estimate, not measured session power. "
    "Meeting an experimental cap is not an approved silicon limit. This result is not production-ready."
)


def _round(value: float, digits: int = 3) -> float:
    if not np.isfinite(value):
        return value
    return round(float(value), digits)


def evaluate_schedule(
    sessions: list[list[int]],
    omitted: list[int],
    inventory: Inventory,
    rules: ActiveRules,
    algorithm: str,
    elapsed_s: float,
    solver_status: str | None = None,
) -> dict:
    assigned = [index for session in sessions for index in session]
    counts = Counter(assigned)
    duplicates = sum(count - 1 for count in counts.values() if count > 1)
    assigned_set = set(assigned)
    missing_ids = {inventory.mem_id[index] for index in range(inventory.n) if index not in assigned_set}
    missing_ids.update(inventory.mem_id[index] for index in omitted if index not in assigned_set)
    unscheduled_ids = sorted(missing_ids)
    powers = [session_power(session, inventory) for session in sessions if session]
    durations = [session_duration(session, inventory) for session in sessions if session]
    makespan_us = float(sum(durations))
    serial_us = float(inventory.serial_us)
    saved_us = serial_us - makespan_us
    controller_conflicts = 0
    zone_violations = 0
    zone_checked = bool(rules.zone_limits_mw)
    session_zone_power: list[dict[str, float]] = []
    for session in sessions:
        if not session:
            continue
        controller_counts = Counter(inventory.controller[index] for index in session)
        controller_conflicts += sum(count - 1 for count in controller_counts.values() if count > 1)
        zone_power: dict[str, float] = {}
        for index in session:
            zone = inventory.zone[index]
            zone_power[zone] = zone_power.get(zone, 0.0) + float(inventory.power_mw[index])
        if zone_checked:
            for zone, total in zone_power.items():
                limit = rules.zone_limits_mw.get(zone)
                if limit is not None and total > limit + 1e-9:
                    zone_violations += 1
        session_zone_power.append({key: _round(value) for key, value in sorted(zone_power.items())})
    power_violation = bool(rules.power_enforced and any(power > (rules.power_cap_mw or 0) + 1e-9 for power in powers))
    controller_violation = bool(rules.controller_enabled and controller_conflicts > 0)
    zone_violation = bool(zone_checked and zone_violations > 0)
    assignment_ok = duplicates == 0 and not unscheduled_ids and len(assigned) == inventory.n
    constraint_ok = not power_violation and not controller_violation and not zone_violation
    feasible = assignment_ok and constraint_ok
    if not rules.power_enforced:
        feasibility_status = (
            "assignment_complete_power_not_validated" if feasible else "infeasible"
        )
        power_validation = "not_validated"
    else:
        feasibility_status = "feasible_under_configured_constraints" if feasible else "infeasible"
        power_validation = "enforced"
    labels = ["synthetic_dataset"]
    if rules.unconstrained_diagnostic:
        labels.extend(["unconstrained", "power_not_validated"])
    if rules.power_cap_status == "experimental_assumption":
        labels.append("experimental_constraint_scenario")
    if rules.controller_enabled:
        labels.append("controller_rule_experimental")
    if not rules.zone_limits_mw:
        labels.append("zone_limits_unvalidated")
    labels.append("feasible" if feasible else "infeasible")
    start = 0.0
    session_rows = []
    zone_cursor = 0
    for position, session in enumerate(session for session in sessions if session):
        duration = durations[position]
        controller_counts = Counter(inventory.controller[index] for index in session)
        session_conflicts = sum(count - 1 for count in controller_counts.values() if count > 1)
        zone_power = session_zone_power[zone_cursor]
        zone_cursor += 1
        violations = []
        if rules.power_enforced and powers[position] > (rules.power_cap_mw or 0) + 1e-9:
            violations.append("power")
        if rules.controller_enabled and session_conflicts:
            violations.append("controller")
        if zone_checked:
            for zone, total in zone_power.items():
                limit = rules.zone_limits_mw.get(zone)
                if limit is not None and total > limit + 1e-9:
                    violations.append(f"zone:{zone}")
        session_rows.append(
            {
                "session_index": position,
                "start_us": _round(start, 3),
                "duration_us": _round(duration, 3),
                "power_mw": _round(powers[position], 3),
                "power_is_measured": False,
                "memory_count": len(session),
                "controller_ids": sorted(controller_counts),
                "controller_conflicts": session_conflicts,
                "zone_power_mw": zone_power,
                "constraint_violations": violations,
                "memory_ids": [inventory.mem_id[index] for index in session],
            }
        )
        start += duration
    return {
        "algorithm": algorithm,
        "scenario_id": rules.scenario_id,
        "total_sessions": len(session_rows),
        "inventory_makespan_us": _round(makespan_us, 3),
        "inventory_makespan_ms": _round(makespan_us / 1000.0, 3),
        "serial_baseline_us": _round(serial_us, 3),
        "serial_baseline_ms": _round(serial_us / 1000.0, 3),
        "absolute_time_saved_us": _round(saved_us, 3),
        "absolute_time_saved_ms": _round(saved_us / 1000.0, 3),
        "percent_time_saved": _round(100.0 * saved_us / serial_us, 3) if serial_us else None,
        "savings_compared_with": "serial_inventory_march_ss",
        "not_compared_with": ["die_mean_t_march_ms", "die_mean_t_total_baseline_ms"],
        "maximum_session_power_mw": _round(max(powers) if powers else 0.0, 3),
        "average_session_power_mw": _round(float(np.mean(powers)) if powers else 0.0, 3),
        "session_power_is_measured": False,
        "controller_conflicts": controller_conflicts,
        "controller_constraint_enabled": rules.controller_enabled,
        "controller_hardware_confirmed": False,
        "zone_power_violations": zone_violations if zone_checked else None,
        "zone_limits_status": "enforced" if zone_checked else "unvalidated",
        "duplicate_memory_count": duplicates,
        "unscheduled_memory_count": len(unscheduled_ids),
        "unscheduled_memory_ids": unscheduled_ids,
        "feasibility_status": feasibility_status,
        "feasible": feasible,
        "power_validation": power_validation,
        "power_constrained_feasibility_claimed": bool(rules.power_enforced and feasible),
        "production_ready": False,
        "silicon_power_limit": False,
        "execution_time_s": _round(elapsed_s, 6),
        "solver_status": solver_status,
        "labels": labels,
        "disclaimer": DISCLAIMER,
        "sessions": session_rows,
    }


def violation_count(metrics: dict) -> int:
    power = 0 if metrics["power_validation"] != "enforced" else sum(
        1 for session in metrics["sessions"] if "power" in session["constraint_violations"]
    )
    return (
        metrics["duplicate_memory_count"]
        + metrics["unscheduled_memory_count"]
        + power
        + (metrics["controller_conflicts"] if metrics["controller_constraint_enabled"] else 0)
        + (metrics["zone_power_violations"] or 0)
    )
