"""Deterministic schedules. Session duration is the max march_ss_time_us in the session."""

from __future__ import annotations

import time

from app.techniques.scheduling.inventory import Inventory, fits_alone, placement_block_reason
from app.techniques.scheduling.scenarios import ActiveRules

ALGORITHMS = (
    "memory_id_first_fit",
    "first_fit_decreasing",
    "longest_processing_time",
    "serial",
)


def memory_id_order(inventory: Inventory) -> list[int]:
    return list(range(inventory.n))


def duration_order(inventory: Inventory) -> list[int]:
    return sorted(range(inventory.n), key=lambda index: (-inventory.duration_us[index], inventory.mem_id[index]))


def pack(inventory: Inventory, rules: ActiveRules, algorithm: str) -> tuple[list[list[int]], list[int], float]:
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown baseline algorithm: {algorithm}")
    started = time.perf_counter()
    if algorithm == "serial":
        sessions = [[index] for index in memory_id_order(inventory)]
        omitted = [index for index in range(inventory.n) if not fits_alone(index, inventory, rules.power_cap_mw, rules.zone_limits_mw)]
        if omitted:
            omitted_set = set(omitted)
            sessions = [session for session in sessions if session[0] not in omitted_set]
        return sessions, omitted, time.perf_counter() - started
    order = memory_id_order(inventory) if algorithm == "memory_id_first_fit" else duration_order(inventory)
    choose_shortest = algorithm == "longest_processing_time"
    sessions: list[list[int]] = []
    omitted: list[int] = []
    for index in order:
        choice = _choose_session(sessions, index, inventory, rules, choose_shortest)
        if choice is not None:
            sessions[choice].append(index)
            continue
        if fits_alone(index, inventory, rules.power_cap_mw, rules.zone_limits_mw):
            sessions.append([index])
            continue
        omitted.append(index)
    return sessions, omitted, time.perf_counter() - started


def _choose_session(
    sessions: list[list[int]],
    index: int,
    inventory: Inventory,
    rules: ActiveRules,
    choose_shortest: bool,
) -> int | None:
    feasible = [
        position
        for position, members in enumerate(sessions)
        if placement_block_reason(
            members, index, inventory, rules.power_cap_mw, rules.controller_enabled, rules.zone_limits_mw
        )
        is None
    ]
    if not feasible:
        return None
    if not choose_shortest:
        return feasible[0]
    return min(
        feasible,
        key=lambda position: (float(inventory.duration_us[sessions[position]].max()), position),
    )
