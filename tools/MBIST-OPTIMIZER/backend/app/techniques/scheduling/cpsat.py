"""CP-SAT local refinement. Constraints from the active scenario are not removed."""

from __future__ import annotations

import time
from collections import Counter

from ortools.sat.python import cp_model

from app.techniques.scheduling.inventory import Inventory, fits_alone, session_duration
from app.techniques.scheduling.scenarios import ActiveRules

POWER_SCALE = 1000
WINDOW = 6


def refine_schedule(
    sessions: list[list[int]],
    omitted: list[int],
    inventory: Inventory,
    rules: ActiveRules,
    time_limit_s: float,
) -> dict:
    started = time.perf_counter()
    blocked = [
        inventory.mem_id[index]
        for index in range(inventory.n)
        if not fits_alone(index, inventory, rules.power_cap_mw, rules.zone_limits_mw)
    ]
    if blocked:
        return {
            "solver_status": "INFEASIBLE",
            "optimality": "not_solved",
            "improved": False,
            "adopted": False,
            "message": (
                "At least one memory exceeds an enabled cap on its own. "
                "No constraint was removed and no memory was dropped from the report. "
                "Unschedulable memories: " + ", ".join(blocked[:12])
            ),
            "sessions": sessions,
            "omitted": sorted(set(omitted) | {inventory.index_of(mem_id) for mem_id in blocked}),
            "elapsed_s": time.perf_counter() - started,
        }
    working = [list(session) for session in sessions if session]
    pending = [index for index in omitted if index not in {item for session in working for item in session}]
    if pending:
        for index in pending:
            working.append([index])
    if not working:
        return {
            "solver_status": "INFEASIBLE",
            "optimality": "not_solved",
            "improved": False,
            "adopted": False,
            "message": "There is no memory assignment to refine.",
            "sessions": [],
            "omitted": list(omitted),
            "elapsed_s": time.perf_counter() - started,
        }
    incumbent_makespan = _makespan(working, inventory)
    statuses: list[str] = []
    improved = False
    covered_all = len(working) <= WINDOW
    cursor = 0
    while cursor < len(working):
        remaining_s = time_limit_s - (time.perf_counter() - started)
        if remaining_s <= 0:
            statuses.append("UNKNOWN")
            break
        window = working[cursor : cursor + WINDOW]
        members = [index for session in window for index in session]
        replacement, status = _solve_window(members, window, inventory, rules, remaining_s)
        statuses.append(status)
        if replacement is not None:
            new_makespan_piece = _makespan(replacement, inventory)
            old_piece = _makespan(window, inventory)
            if new_makespan_piece <= old_piece + 1e-6:
                if new_makespan_piece < old_piece - 1e-6:
                    improved = True
                working = working[:cursor] + replacement + working[cursor + len(window) :]
                cursor += max(len(replacement), 1)
                continue
        cursor += WINDOW
    final_makespan = _makespan(working, inventory)
    adopted = final_makespan <= incumbent_makespan + 1e-6
    if not adopted:
        working = [list(session) for session in sessions if session]
        improved = False
    status = _combine_status(statuses)
    optimality = "global" if covered_all and status == "OPTIMAL" else "local_window"
    if status == "INFEASIBLE":
        optimality = "infeasible"
    return {
        "solver_status": status,
        "optimality": optimality,
        "improved": improved and adopted,
        "adopted": adopted,
        "message": _message(status, improved and adopted, optimality),
        "sessions": working if adopted else [list(session) for session in sessions if session],
        "omitted": [],
        "elapsed_s": time.perf_counter() - started,
    }


def _solve_window(members, incumbent, inventory, rules, time_limit_s):
    if not members:
        return incumbent, "OPTIMAL"
    lower = _lower_bound(members, inventory, rules)
    slot_count = min(len(members), max(len(incumbent), lower) + 1)
    if slot_count * len(members) > 25000:
        slot_count = max(lower, len(incumbent))
    model = cp_model.CpModel()
    assignment = [
        [model.NewBoolVar(f"x_{index}_{slot}") for slot in range(slot_count)]
        for index in range(len(members))
    ]
    for index in range(len(members)):
        model.Add(sum(assignment[index]) == 1)
    durations = []
    horizon = sum(int(round(inventory.duration_us[index])) for index in members) + 1
    for slot in range(slot_count):
        duration = model.NewIntVar(0, horizon, f"d_{slot}")
        durations.append(duration)
        for index, memory in enumerate(members):
            model.Add(duration >= int(round(float(inventory.duration_us[memory])))).OnlyEnforceIf(assignment[index][slot])
    if rules.power_cap_mw is not None:
        cap_units = int(round(rules.power_cap_mw * POWER_SCALE))
        for slot in range(slot_count):
            model.Add(
                sum(int(round(float(inventory.power_mw[memory]) * POWER_SCALE)) * assignment[index][slot] for index, memory in enumerate(members))
                <= cap_units
            )
    if rules.controller_enabled:
        groups: dict[str, list[int]] = {}
        for index, memory in enumerate(members):
            groups.setdefault(inventory.controller[memory], []).append(index)
        for indexes in groups.values():
            if len(indexes) < 2:
                continue
            for slot in range(slot_count):
                model.Add(sum(assignment[index][slot] for index in indexes) <= 1)
    if rules.zone_limits_mw:
        zones: dict[str, list[int]] = {}
        for index, memory in enumerate(members):
            zones.setdefault(inventory.zone[memory], []).append(index)
        for zone, indexes in zones.items():
            limit = rules.zone_limits_mw.get(zone)
            if limit is None:
                continue
            limit_units = int(round(limit * POWER_SCALE))
            for slot in range(slot_count):
                model.Add(
                    sum(
                        int(round(float(inventory.power_mw[members[index]]) * POWER_SCALE)) * assignment[index][slot]
                        for index in indexes
                    )
                    <= limit_units
                )
    model.Minimize(sum(durations))
    hint_slots = _hint_slots(members, incumbent, slot_count)
    for index, slot in enumerate(hint_slots):
        if slot is None or slot >= slot_count:
            continue
        model.AddHint(assignment[index][slot], 1)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(time_limit_s, 0.01)
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 7
    status = solver.Solve(model)
    name = solver.StatusName(status)
    if name not in {"OPTIMAL", "FEASIBLE"}:
        return None, name
    groups: list[list[int]] = [[] for _ in range(slot_count)]
    for index, memory in enumerate(members):
        for slot in range(slot_count):
            if solver.Value(assignment[index][slot]):
                groups[slot].append(memory)
                break
    groups = [group for group in groups if group]
    if not _groups_respect_rules(groups, inventory, rules):
        return None, "REJECTED_FLOAT_CHECK"
    return groups, name


def _hint_slots(members, incumbent, slot_count):
    location = {}
    for slot, session in enumerate(incumbent):
        if slot >= slot_count:
            break
        for memory in session:
            location[memory] = slot
    return [location.get(memory) for memory in members]


def _groups_respect_rules(groups, inventory: Inventory, rules: ActiveRules) -> bool:
    for group in groups:
        if rules.power_cap_mw is not None and float(inventory.power_mw[group].sum()) > rules.power_cap_mw + 1e-6:
            return False
        if rules.controller_enabled and len({inventory.controller[index] for index in group}) != len(group):
            return False
        if rules.zone_limits_mw:
            totals: dict[str, float] = {}
            for index in group:
                zone = inventory.zone[index]
                totals[zone] = totals.get(zone, 0.0) + float(inventory.power_mw[index])
            for zone, total in totals.items():
                limit = rules.zone_limits_mw.get(zone)
                if limit is not None and total > limit + 1e-6:
                    return False
    return True


def _lower_bound(members, inventory: Inventory, rules: ActiveRules) -> int:
    bound = 1
    if rules.controller_enabled:
        counts = Counter(inventory.controller[index] for index in members)
        bound = max(bound, max(counts.values()) if counts else 1)
    if rules.power_cap_mw:
        total = float(inventory.power_mw[members].sum())
        bound = max(bound, int(total // rules.power_cap_mw) + (1 if total % rules.power_cap_mw > 1e-9 else 0))
    for zone, limit in rules.zone_limits_mw.items():
        total = float(sum(inventory.power_mw[index] for index in members if inventory.zone[index] == zone))
        if limit > 0 and total > 0:
            bound = max(bound, int(total // limit) + (1 if total % limit > 1e-9 else 0))
    return max(1, bound)


def _makespan(sessions, inventory: Inventory) -> float:
    return float(sum(session_duration(session, inventory) for session in sessions if session))


def _combine_status(statuses: list[str]) -> str:
    if not statuses:
        return "UNKNOWN"
    if any(status == "INFEASIBLE" for status in statuses):
        return "INFEASIBLE"
    if any(status == "UNKNOWN" for status in statuses):
        return "UNKNOWN"
    if all(status == "OPTIMAL" for status in statuses):
        return "OPTIMAL"
    if any(status in {"OPTIMAL", "FEASIBLE"} for status in statuses):
        return "FEASIBLE"
    return statuses[-1]


def _message(status: str, improved: bool, optimality: str) -> str:
    if status == "INFEASIBLE":
        return "CP-SAT reported infeasibility. Enabled constraints were not removed."
    if improved:
        return f"CP-SAT returned a shorter feasible schedule ({optimality})."
    if status in {"OPTIMAL", "FEASIBLE"}:
        return f"CP-SAT did not improve the incumbent. The best feasible solution found was kept ({optimality})."
    return "The solver stopped without a better feasible solution. The incumbent was kept and no constraint was removed."
