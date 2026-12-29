"""Phase 4 — Cycle-Level Power Aggregator.

Combines Phase 2 time-resolved schedule power intervals (`time_power.py`) with
Phase 3 cycle timelines (`cycle_generator.py`) using ONLY existing PMIC-7A
durations, active_power_mw, leakage_power_mw, and voltage_nominal_v.

Does not modify Phases 2-3, scheduling engines, datasets, APIs, or KPIs.
"""

from __future__ import annotations

import math
from decimal import Decimal
from functools import reduce

from app.core.errors import SchedulingError
from app.data.pmic_adapter import load_pmic_inventory
from app.schemas.pmic_cycle_aggregation import (
    ActiveMemoryCycleSnapshot,
    AggregatedCycleInterval,
    CycleAggregatedPowerReport,
)
from app.techniques.march_selection.timing import UNIFIED_BACKGROUNDS
from app.techniques.scheduling.cycle_generator import (
    _load_test_ports_map,
    load_qualified_march_sequences,
    summarize_cycle_dataset,
)
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.pmic_engine import PMICScheduleResult, SILICON_DISCLAIMER
from app.techniques.scheduling.time_power import (
    evaluate_schedule_time_power,
    load_pmic_power_profiles,
)


def _compute_aligned_grid_mhz(clocks_mhz: list[float]) -> float:
    """Compute common integer-multiple grid frequency (e.g., LCM of periods -> 100.0 MHz for 20 & 25 MHz)."""
    # Period in nanoseconds = 1000 / clock_mhz; GCD of integer nanoseconds gives aligned tick
    periods_ns = [int(round(1000.0 / c)) for c in clocks_mhz]
    tick_ns = reduce(math.gcd, periods_ns)
    return round(1000.0 / tick_ns, 6)


def _operation_at_cycle(
    cycle_index: int,
    words: int,
    elements: list[list[str]],
) -> str:
    """Deterministically resolve the Phase 3 March operation at `cycle_index` in O(1)."""
    ops_per_addr = sum(len(elem) for elem in elements)
    cycles_per_bg = ops_per_addr * words
    bg_rem = cycle_index % cycles_per_bg
    running = 0
    for elem in elements:
        elem_cycles = len(elem) * words
        if bg_rem < running + elem_cycles:
            in_elem = bg_rem - running
            op_idx = in_elem % len(elem)
            return elem[op_idx]
        running += elem_cycles
    return elements[-1][-1]


def aggregate_cycle_level_power(
    schedule: PMICScheduleResult,
    march_algorithm: str = "MARCH_SS",
    inventory: Inventory | None = None,
) -> CycleAggregatedPowerReport:
    """Aggregate Phase 2 time-resolved power and Phase 3 cycle timelines."""
    if march_algorithm != "MARCH_SS":
        raise SchedulingError(
            f"PMIC-7A schedule durations are defined for MARCH_SS; got '{march_algorithm}'."
        )

    inv = inventory if inventory is not None else load_pmic_inventory()
    profiles = load_pmic_power_profiles(inventory=inv)
    ports_map = _load_test_ports_map()
    elements = load_qualified_march_sequences()[march_algorithm]
    cycle_summary = summarize_cycle_dataset(algorithm_id=march_algorithm)
    phase2_eval = evaluate_schedule_time_power(schedule, inventory=inv, power_profiles=profiles)

    # Validate 1:1 alignment between Phase 2 memory durations and Phase 3 cycle durations
    cycle_by_mem = {m.memory_id: m for m in cycle_summary.memory_summaries}
    clocks_by_mem = {inv.mem_id[i]: float(inv.numeric[idx_c := i, 4]) for i in range(inv.n)}
    words_by_mem = {inv.mem_id[i]: int(inv.numeric[i, 1]) for i in range(inv.n)}
    dur_by_mem = {inv.mem_id[i]: float(inv.duration_us[i]) for i in range(inv.n)}
    ctrl_by_mem = {inv.mem_id[i]: inv.controller[i] for i in range(inv.n)}
    dom_by_mem = {inv.mem_id[i]: inv.domain[i] for i in range(inv.n)}

    timeline_aligned = True
    for m in inv.mem_id:
        cs = cycle_by_mem[m]
        if abs(cs.total_duration_us - dur_by_mem[m]) > 1e-3:
            timeline_aligned = False
            raise SchedulingError(
                f"Timeline alignment mismatch for {m}: Phase 3 {cs.total_duration_us} us != Phase 2 {dur_by_mem[m]} us."
            )

    aligned_grid_mhz = _compute_aligned_grid_mhz(list(clocks_by_mem.values()))
    aligned_tick_us = 1.0 / aligned_grid_mhz

    # Reconstruct exact per-memory [start_us, end_us) windows from schedule sessions
    mem_start_us: dict[str, float] = {}
    cursor_us = 0.0
    for s in schedule.sessions:
        for m in s.memory_ids:
            mem_start_us[m] = cursor_us
        cursor_us = round(cursor_us + s.duration_us, 6)

    all_domains = sorted(set(inv.domain))
    dom_peak_mw: dict[str, float] = {d: 0.0 for d in all_domains}
    dom_energy_mw_us: dict[str, float] = {d: 0.0 for d in all_domains}
    per_mem_active_energy_uj: dict[str, float] = {m: 0.0 for m in inv.mem_id}

    agg_intervals: list[AggregatedCycleInterval] = []
    peak_total_power_mw = -1.0
    peak_active_power_mw = -1.0
    peak_total_current_ma = 0.0
    peak_active_current_ma = 0.0
    peak_timestamp_us = 0.0
    peak_aligned_tick = 0
    peak_session_index = 1
    peak_interval_index = 1
    peak_active_memories: list[ActiveMemoryCycleSnapshot] = []

    for iv in phase2_eval.intervals:
        start_tick = int(round(iv.start_us * aligned_grid_mhz))
        end_tick = int(round(iv.end_us * aligned_grid_mhz))
        tick_count = end_tick - start_tick

        active_curr = 0.0
        leak_curr = 0.0
        snapshots: list[ActiveMemoryCycleSnapshot] = []

        for m in iv.active_memory_ids:
            prof = profiles[m]
            curr_m = prof.active_power_mw / prof.voltage_nominal_v
            active_curr += curr_m
            per_mem_active_energy_uj[m] += prof.active_power_mw * iv.duration_us / 1000.0

            elapsed_us = max(0.0, iv.start_us - mem_start_us[m])
            local_cycle = min(
                cycle_by_mem[m].total_cycles - 1,
                int(round(elapsed_us * clocks_by_mem[m])),
            )
            op = _operation_at_cycle(local_cycle, words_by_mem[m], elements)
            snapshots.append(
                ActiveMemoryCycleSnapshot(
                    memory_id=m,
                    controller_id=ctrl_by_mem[m],
                    power_domain_id=dom_by_mem[m],
                    march_algorithm=march_algorithm,
                    local_cycle_index=local_cycle,
                    operation=op,
                    active_power_mw=prof.active_power_mw,
                    voltage_nominal_v=prof.voltage_nominal_v,
                    current_ma=round(curr_m, 4),
                )
            )

        for m in iv.idle_memory_ids:
            prof = profiles[m]
            leak_curr += prof.leakage_power_mw / prof.voltage_nominal_v

        total_curr = active_curr + leak_curr

        for d in all_domains:
            d_pwr = iv.per_domain_power_mw[d]
            dom_peak_mw[d] = max(dom_peak_mw[d], d_pwr)
            dom_energy_mw_us[d] += d_pwr * iv.duration_us

        if iv.total_power_mw > peak_total_power_mw + 1e-9:
            peak_total_power_mw = iv.total_power_mw
            peak_active_power_mw = iv.active_power_mw
            peak_total_current_ma = total_curr
            peak_active_current_ma = active_curr
            peak_timestamp_us = iv.start_us
            peak_aligned_tick = start_tick
            peak_session_index = iv.session_index
            peak_interval_index = iv.interval_index
            peak_active_memories = snapshots

        agg_intervals.append(
            AggregatedCycleInterval(
                interval_index=iv.interval_index,
                session_index=iv.session_index,
                start_us=iv.start_us,
                end_us=iv.end_us,
                duration_us=iv.duration_us,
                aligned_start_tick=start_tick,
                aligned_end_tick=end_tick,
                aligned_tick_count=tick_count,
                active_power_mw=iv.active_power_mw,
                idle_leakage_power_mw=iv.idle_leakage_power_mw,
                total_power_mw=iv.total_power_mw,
                active_current_ma=round(active_curr, 4),
                total_current_ma=round(total_curr, 4),
                per_memory_power_mw=dict(iv.per_memory_power_mw),
                per_controller_power_mw=dict(iv.per_controller_power_mw),
                per_domain_power_mw=dict(iv.per_domain_power_mw),
                active_cycle_snapshots=snapshots,
            )
        )

    total_aligned_ticks = int(round(phase2_eval.total_makespan_us * aligned_grid_mhz))

    return CycleAggregatedPowerReport(
        algorithm=phase2_eval.algorithm,
        march_algorithm=march_algorithm,
        scenario_id=phase2_eval.scenario_id,
        scenario_label=phase2_eval.scenario_label,
        aligned_grid_mhz=aligned_grid_mhz,
        aligned_tick_us=round(aligned_tick_us, 6),
        total_makespan_us=phase2_eval.total_makespan_us,
        total_makespan_ms=phase2_eval.total_makespan_ms,
        total_aligned_ticks=total_aligned_ticks,
        interval_count=phase2_eval.interval_count,
        peak_active_power_mw=phase2_eval.peak_active_power_mw,
        peak_total_power_mw=phase2_eval.peak_total_power_mw,
        peak_active_current_ma=round(peak_active_current_ma, 4),
        peak_total_current_ma=round(peak_total_current_ma, 4),
        peak_timestamp_us=peak_timestamp_us,
        peak_aligned_tick=peak_aligned_tick,
        peak_session_index=peak_session_index,
        peak_interval_index=peak_interval_index,
        peak_active_memories=peak_active_memories,
        time_weighted_avg_active_power_mw=phase2_eval.time_weighted_avg_active_power_mw,
        time_weighted_avg_total_power_mw=phase2_eval.time_weighted_avg_total_power_mw,
        total_active_energy_uj=phase2_eval.total_active_energy_uj,
        total_leakage_energy_uj=phase2_eval.total_leakage_energy_uj,
        total_energy_uj=phase2_eval.total_energy_uj,
        per_memory_active_energy_uj={m: round(v, 6) for m, v in per_mem_active_energy_uj.items()},
        per_controller_peak_power_mw=dict(phase2_eval.per_controller_peak_power_mw),
        per_controller_avg_power_mw=dict(phase2_eval.per_controller_avg_power_mw),
        per_domain_peak_power_mw={d: round(v, 4) for d, v in dom_peak_mw.items()},
        per_domain_avg_power_mw={
            d: round(v / phase2_eval.total_makespan_us, 4) for d, v in dom_energy_mw_us.items()
        },
        timeline_aligned=timeline_aligned,
        intervals=agg_intervals,
        is_synthetic=True,
        silicon_disclaimer=SILICON_DISCLAIMER,
    )
