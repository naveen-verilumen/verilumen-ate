"""Phase 2 — Additive Time-Resolved MBIST Power Evaluator.

Computes piecewise-constant per-memory, per-controller, per-domain, and total
chip power over time for an existing PMICScheduleResult using ONLY existing
memory durations, active_power_mw, and leakage_power_mw from PMIC-7A-SYNTH-V1.2.

Does not modify scheduling algorithms, constraints, KPIs, datasets, or APIs.
"""

from __future__ import annotations

import csv
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.core.errors import DatasetLoadError, SchedulingError
from app.data.pmic_adapter import load_pmic_inventory
from app.schemas.pmic_time_power import (
    MemoryPowerProfileEntry,
    TimePowerInterval,
    TimeResolvedPowerEvaluation,
)
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.pmic_engine import PMICScheduleResult, SILICON_DISCLAIMER

DEFAULT_POWER_PROFILES_PATH = (
    PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "power_profiles.csv"
    if (PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "power_profiles.csv").is_file()
    else Path("data/PMIC Dataset/generated/power_profiles.csv")
)


def load_pmic_power_profiles(
    power_profiles_path: Path | None = None,
    inventory: Inventory | None = None,
) -> dict[str, MemoryPowerProfileEntry]:
    """Load existing per-memory active_power_mw and leakage_power_mw from power_profiles.csv."""
    path = power_profiles_path or DEFAULT_POWER_PROFILES_PATH
    if not path.is_file():
        raise DatasetLoadError(f"PMIC power profiles file not found: {path}")

    inv = inventory if inventory is not None else load_pmic_inventory()
    ctrl_by_mem = {inv.mem_id[i]: inv.controller[i] for i in range(inv.n)}

    profiles: dict[str, MemoryPowerProfileEntry] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            mem_id = row["memory_id"].strip()
            profiles[mem_id] = MemoryPowerProfileEntry(
                memory_id=mem_id,
                controller_id=ctrl_by_mem.get(mem_id, "UNKNOWN"),
                power_domain_id=row["power_domain_id"].strip(),
                active_power_mw=float(row["active_power_mw"]),
                leakage_power_mw=float(row["leakage_power_mw"]),
                voltage_nominal_v=float(row["voltage_nominal_v"]),
            )
    return profiles


def evaluate_schedule_time_power(
    schedule: PMICScheduleResult,
    inventory: Inventory | None = None,
    power_profiles: dict[str, MemoryPowerProfileEntry] | None = None,
) -> TimeResolvedPowerEvaluation:
    """Evaluate piecewise-constant time-resolved power across synchronized sessions.

    Within each session starting at `t_session`:
    - Memory `m` is active on `[t_session, t_session + duration_us[m])` and draws `active_power_mw`.
    - Outside its active window (finished early in the session or in another session),
      memory `m` draws `leakage_power_mw`.
    """
    if not schedule.validation.is_valid or not schedule.sessions:
        raise SchedulingError(
            "Cannot evaluate time-resolved power for an infeasible or empty schedule."
        )

    inv = inventory if inventory is not None else load_pmic_inventory()
    profiles = power_profiles if power_profiles is not None else load_pmic_power_profiles(inventory=inv)

    dur_by_mem = {inv.mem_id[i]: float(inv.duration_us[i]) for i in range(inv.n)}
    ctrl_by_mem = {inv.mem_id[i]: inv.controller[i] for i in range(inv.n)}
    dom_by_mem = {inv.mem_id[i]: inv.domain[i] for i in range(inv.n)}
    all_controllers = sorted(set(inv.controller))
    all_domains = sorted(set(inv.domain))

    missing = [m for m in inv.mem_id if m not in profiles]
    if missing:
        raise DatasetLoadError(f"Missing power profile entries for memories: {missing}")

    # Build exact active [start_us, end_us] windows for each memory in each session
    active_windows: dict[str, tuple[float, float]] = {}
    session_spans: list[tuple[int, float, float]] = []
    cursor_us = 0.0

    for s in schedule.sessions:
        s_start = cursor_us
        s_end = round(s_start + s.duration_us, 6)
        session_spans.append((s.session_index, s_start, s_end))
        for m in s.memory_ids:
            if m not in dur_by_mem:
                raise SchedulingError(f"Unknown memory_id '{m}' in schedule.")
            m_end = round(s_start + dur_by_mem[m], 6)
            active_windows[m] = (s_start, m_end)
        cursor_us = s_end

    total_makespan_us = cursor_us

    # Collect all sorted unique boundary timestamps (session starts/ends and memory finishes)
    boundaries_set = {0.0, round(total_makespan_us, 6)}
    for _, s_start, s_end in session_spans:
        boundaries_set.add(round(s_start, 6))
        boundaries_set.add(round(s_end, 6))
    for m_start, m_end in active_windows.values():
        boundaries_set.add(round(m_start, 6))
        boundaries_set.add(round(m_end, 6))

    boundaries = sorted(boundaries_set)

    intervals: list[TimePowerInterval] = []
    peak_active_mw = 0.0
    peak_total_mw = 0.0
    active_energy_mw_us = 0.0
    leakage_energy_mw_us = 0.0

    ctrl_peak_mw: dict[str, float] = {c: 0.0 for c in all_controllers}
    ctrl_energy_mw_us: dict[str, float] = {c: 0.0 for c in all_controllers}

    interval_idx = 1
    for j in range(len(boundaries) - 1):
        t0 = boundaries[j]
        t1 = boundaries[j + 1]
        dt = round(t1 - t0, 6)
        if dt <= 1e-9:
            continue
        t_mid = (t0 + t1) / 2.0

        # Identify parent session
        sess_idx = next(
            (idx for idx, s_start, s_end in session_spans if s_start <= t_mid < s_end),
            session_spans[-1][0],
        )

        active_ids: list[str] = []
        idle_ids: list[str] = []
        per_mem: dict[str, float] = {}
        per_ctrl: dict[str, float] = {c: 0.0 for c in all_controllers}
        per_ctrl_active: dict[str, float] = {c: 0.0 for c in all_controllers}
        per_dom: dict[str, float] = {d: 0.0 for d in all_domains}

        active_sum = 0.0
        leak_sum = 0.0

        for m in inv.mem_id:
            prof = profiles[m]
            w_start, w_end = active_windows[m]
            is_active = w_start <= t_mid < w_end
            if is_active:
                pwr = prof.active_power_mw
                active_ids.append(m)
                active_sum += pwr
                per_ctrl_active[ctrl_by_mem[m]] += pwr
            else:
                pwr = prof.leakage_power_mw
                idle_ids.append(m)
                leak_sum += pwr

            per_mem[m] = round(pwr, 4)
            per_ctrl[ctrl_by_mem[m]] += pwr
            per_dom[dom_by_mem[m]] += pwr

        tot_pwr = active_sum + leak_sum
        peak_active_mw = max(peak_active_mw, active_sum)
        peak_total_mw = max(peak_total_mw, tot_pwr)

        active_energy_mw_us += active_sum * dt
        leakage_energy_mw_us += leak_sum * dt

        for c in all_controllers:
            ctrl_peak_mw[c] = max(ctrl_peak_mw[c], per_ctrl[c])
            ctrl_energy_mw_us[c] += per_ctrl[c] * dt

        intervals.append(
            TimePowerInterval(
                interval_index=interval_idx,
                session_index=sess_idx,
                start_us=round(t0, 4),
                end_us=round(t1, 4),
                duration_us=round(dt, 4),
                active_memory_ids=active_ids,
                idle_memory_ids=idle_ids,
                active_power_mw=round(active_sum, 4),
                idle_leakage_power_mw=round(leak_sum, 4),
                total_power_mw=round(tot_pwr, 4),
                per_memory_power_mw=per_mem,
                per_controller_power_mw={c: round(v, 4) for c, v in per_ctrl.items()},
                per_controller_active_power_mw={c: round(v, 4) for c, v in per_ctrl_active.items()},
                per_domain_power_mw={d: round(v, 4) for d, v in per_dom.items()},
            )
        )
        interval_idx += 1

    total_energy_mw_us = active_energy_mw_us + leakage_energy_mw_us

    return TimeResolvedPowerEvaluation(
        algorithm=schedule.algorithm,
        scenario_id=schedule.scenario_id,
        scenario_label=schedule.scenario_label,
        total_makespan_us=round(total_makespan_us, 4),
        total_makespan_ms=round(total_makespan_us / 1000.0, 5),
        interval_count=len(intervals),
        peak_active_power_mw=round(peak_active_mw, 4),
        peak_total_power_mw=round(peak_total_mw, 4),
        time_weighted_avg_active_power_mw=round(active_energy_mw_us / total_makespan_us, 4),
        time_weighted_avg_total_power_mw=round(total_energy_mw_us / total_makespan_us, 4),
        total_active_energy_uj=round(active_energy_mw_us / 1000.0, 6),
        total_leakage_energy_uj=round(leakage_energy_mw_us / 1000.0, 6),
        total_energy_uj=round(total_energy_mw_us / 1000.0, 6),
        per_controller_peak_power_mw={c: round(v, 4) for c, v in ctrl_peak_mw.items()},
        per_controller_avg_power_mw={
            c: round(v / total_makespan_us, 4) for c, v in ctrl_energy_mw_us.items()
        },
        intervals=intervals,
        is_synthetic=True,
        silicon_disclaimer=SILICON_DISCLAIMER,
    )
