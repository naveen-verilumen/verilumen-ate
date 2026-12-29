"""PMIC Power-Aware MBIST Scheduling Backend Engine.

Implements exact combinatorial optimization (OR-Tools CP-SAT) alongside
deterministic heuristics (FFD, First-Fit, LPT, Serial) for the 24-memory
PMIC-7A heterogeneous SoC architecture across all verified power scenarios.
"""

from __future__ import annotations

import csv
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ortools.sat.python import cp_model

from app.core.config import PROJECT_ROOT
from app.core.errors import DatasetLoadError, SchedulingError
from app.data.pmic_adapter import (
    EXPECTED_CONTROLLERS,
    EXPECTED_MEMORY_COUNT,
    EXPECTED_POWER_DOMAINS,
    load_pmic_inventory,
)
from app.techniques.scheduling.inventory import Inventory

# Provenance and disclosure constants
THEORETICAL_SERIAL_BASELINE_MS: float = 46.85824
THEORETICAL_PARALLEL_LOWER_BOUND_MS: float = 14.41792
FEASIBLE_SYNCHRONIZED_OPTIMAL_MS: float = 18.02240
SYNCHRONIZATION_PENALTY_GAP_MS: float = 3.60448
SILICON_DISCLAIMER: str = (
    "SYNTHETIC_MODEL_ONLY_NOT_PHYSICAL_ATE_MEASUREMENT: Modeled test times and power "
    "are engineering assumptions. Results do not represent physical tester execution."
)


@dataclass(frozen=True)
class PMICScenarioConfig:
    scenario_id: str
    scenario_label: str
    description: str
    global_power_cap_mw: float | None
    domain_power_caps_mw: dict[str, float]
    controller_exclusivity: bool = True
    max_sessions: int = 24
    is_modeled_scenario: bool = True
    power_limit_mode: str = "active"  # "active" (default) | "total" (active + leakage)
    supply_power_caps_mw: dict[str, float] = field(default_factory=dict)
    controller_power_caps_mw: dict[str, float] = field(default_factory=dict)
    controller_concurrency_limits: dict[str, int] = field(default_factory=dict)
    leakage_by_memory: dict[str, float] | None = None


VALID_POWER_LIMIT_MODES = ("active", "total")
DEFAULT_POWER_PROFILES_PATH = (
    PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "power_profiles.csv"
    if (PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "power_profiles.csv").is_file()
    else Path("data/PMIC Dataset/generated/power_profiles.csv")
)


def _load_leakage_by_inventory(
    inventory: Inventory,
    leakage_override: dict[str, float] | None = None,
) -> list[float]:
    """Load per-memory leakage_power_mw aligned with inventory indices."""
    if leakage_override is not None:
        missing = [m for m in inventory.mem_id if m not in leakage_override]
        if missing:
            raise DatasetLoadError(f"Missing leakage_power_mw entries for memories: {missing}")
        return [float(leakage_override[m]) for m in inventory.mem_id]
    if not DEFAULT_POWER_PROFILES_PATH.is_file():
        raise DatasetLoadError(f"PMIC power profiles file not found: {DEFAULT_POWER_PROFILES_PATH}")
    leakage_map: dict[str, float] = {}
    with DEFAULT_POWER_PROFILES_PATH.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            leakage_map[row["memory_id"].strip()] = float(row["leakage_power_mw"])
    missing = [m for m in inventory.mem_id if m not in leakage_map]
    if missing:
        raise DatasetLoadError(f"Missing leakage_power_mw entries for memories: {missing}")
    return [leakage_map[m] for m in inventory.mem_id]


def _resolve_power_state(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> tuple[list[float], float, dict[str, float], list[float]]:
    """Return (leakage_by_idx, total_leakage, ctrl_leakage_map, marginal_delta_by_idx)."""
    controllers = sorted(set(inventory.controller))
    if scenario.power_limit_mode != "total":
        leakage_by_idx = [0.0] * inventory.n
        ctrl_leakage = {c: 0.0 for c in controllers}
        delta_by_idx = [float(inventory.power_mw[i]) for i in range(inventory.n)]
        return leakage_by_idx, 0.0, ctrl_leakage, delta_by_idx

    leakage_by_idx = _load_leakage_by_inventory(inventory, scenario.leakage_by_memory)
    total_leakage = sum(leakage_by_idx)
    ctrl_leakage = {c: 0.0 for c in controllers}
    for i in range(inventory.n):
        ctrl_leakage[inventory.controller[i]] += leakage_by_idx[i]
    delta_by_idx = [float(inventory.power_mw[i]) - leakage_by_idx[i] for i in range(inventory.n)]
    return leakage_by_idx, total_leakage, ctrl_leakage, delta_by_idx


def _try_load_leakage_by_inventory(
    inventory: Inventory,
    leakage_override: dict[str, float] | None = None,
) -> list[float] | None:
    """Return per-memory leakage_power_mw when available, or None for custom inventories without leakage data."""
    try:
        return _load_leakage_by_inventory(inventory, leakage_override)
    except DatasetLoadError:
        return None


def _compute_supply_leakage_map(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
    leakage_by_idx: list[float],
) -> dict[str, float]:
    """Return per-supply idle leakage map under scenario.power_limit_mode."""
    supplies = sorted(set(inventory.domain))
    if scenario.power_limit_mode != "total":
        return {d: 0.0 for d in supplies}
    supply_leakage = {d: 0.0 for d in supplies}
    for i in range(inventory.n):
        supply_leakage[inventory.domain[i]] += leakage_by_idx[i]
    return supply_leakage


def _validate_supply_caps_for_inventory(
    supply_power_caps_mw: dict[str, float],
    inventory: Inventory,
) -> None:
    """Validate per-supply power caps against dynamically discovered inventory power domains."""
    known = set(inventory.domain)
    for supply_id, cap in supply_power_caps_mw.items():
        if supply_id not in known:
            raise SchedulingError(
                f"Unknown supply_id '{supply_id}' in supply_power_caps_mw. "
                f"Valid power supplies for this dataset: {sorted(known)}"
            )
        if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not math.isfinite(float(cap)) or float(cap) <= 0:
            raise SchedulingError(
                f"Power supply limit for '{supply_id}' must be a finite number greater than 0 mW."
            )


def _compute_supply_peak_active_powers(
    sessions: list[PMICSession],
    inventory: Inventory,
) -> dict[str, float]:
    """Compute peak per-supply active power across sessions."""
    supplies = sorted(set(inventory.domain))
    if not sessions:
        return {d: 0.0 for d in supplies}
    idx_by_mem = {inventory.mem_id[i]: i for i in range(inventory.n)}
    peaks = {d: 0.0 for d in supplies}
    for s in sessions:
        sess_sup = {d: 0.0 for d in supplies}
        for m in s.memory_ids:
            idx = idx_by_mem[m]
            d = inventory.domain[idx]
            sess_sup[d] += float(inventory.power_mw[idx])
        for d in supplies:
            peaks[d] = max(peaks[d], sess_sup[d])
    return {d: round(v, 4) for d, v in peaks.items()}


def _compute_supply_peak_total_powers(
    sessions: list[PMICSession],
    inventory: Inventory,
    leakage_override: dict[str, float] | None = None,
) -> dict[str, float]:
    """Compute peak per-supply total power (active + supply leakage) across sessions."""
    supplies = sorted(set(inventory.domain))
    if not sessions:
        return {d: 0.0 for d in supplies}
    leakage_by_idx = _try_load_leakage_by_inventory(inventory, leakage_override)
    if leakage_by_idx is None:
        return {}
    supply_leakage = {d: 0.0 for d in supplies}
    for i in range(inventory.n):
        supply_leakage[inventory.domain[i]] += leakage_by_idx[i]
    idx_by_mem = {inventory.mem_id[i]: i for i in range(inventory.n)}
    peaks = {d: 0.0 for d in supplies}
    for s in sessions:
        sess_sup = {d: supply_leakage[d] for d in supplies}
        for m in s.memory_ids:
            idx = idx_by_mem[m]
            d = inventory.domain[idx]
            sess_sup[d] += float(inventory.power_mw[idx]) - leakage_by_idx[idx]
        for d in supplies:
            peaks[d] = max(peaks[d], sess_sup[d])
    return {d: round(v, 4) for d, v in peaks.items()}


def _compute_supply_headroom(
    sessions: list[PMICSession],
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> dict[str, float]:
    """Compute headroom strictly for power supplies with explicit user-defined caps."""
    if not scenario.supply_power_caps_mw or not sessions:
        return {}
    if scenario.power_limit_mode == "total":
        peaks = _compute_supply_peak_total_powers(sessions, inventory, scenario.leakage_by_memory)
    else:
        peaks = _compute_supply_peak_active_powers(sessions, inventory)
    return {
        d: round(float(cap) - peaks.get(d, 0.0), 3)
        for d, cap in sorted(scenario.supply_power_caps_mw.items())
    }


def _validate_controller_caps_for_inventory(
    controller_power_caps_mw: dict[str, float],
    inventory: Inventory,
) -> None:
    """Validate per-controller power caps against dynamically discovered inventory controllers."""
    known = set(inventory.controller)
    for ctrl_id, cap in controller_power_caps_mw.items():
        if ctrl_id not in known:
            raise SchedulingError(
                f"Unknown controller_id '{ctrl_id}' in controller_power_caps_mw. "
                f"Valid controllers for this dataset: {sorted(known)}"
            )
        if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not math.isfinite(float(cap)) or float(cap) <= 0:
            raise SchedulingError(
                f"Controller power limit for '{ctrl_id}' must be a finite number greater than 0 mW."
            )


def _compute_controller_peak_powers(
    sessions: list[PMICSession],
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> dict[str, float]:
    """Compute peak per-controller power across sessions under scenario.power_limit_mode."""
    controllers = sorted(set(inventory.controller))
    if not sessions:
        return {c: 0.0 for c in controllers}
    _, _, ctrl_leakage, delta_by_idx = _resolve_power_state(inventory, scenario)
    idx_by_mem = {inventory.mem_id[i]: i for i in range(inventory.n)}
    peaks = {c: 0.0 for c in controllers}
    for s in sessions:
        sess_ctrl = {c: ctrl_leakage[c] for c in controllers}
        for m in s.memory_ids:
            idx = idx_by_mem[m]
            c = inventory.controller[idx]
            sess_ctrl[c] += delta_by_idx[idx]
        for c in controllers:
            peaks[c] = max(peaks[c], sess_ctrl[c])
    return {c: round(v, 4) for c, v in peaks.items()}


def _compute_controller_headroom(
    sessions: list[PMICSession],
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> dict[str, float]:
    """Compute headroom strictly for controllers with explicit user-defined caps."""
    if not scenario.controller_power_caps_mw or not sessions:
        return {}
    peaks = _compute_controller_peak_powers(sessions, inventory, scenario)
    return {
        c: round(float(cap) - peaks.get(c, 0.0), 3)
        for c, cap in sorted(scenario.controller_power_caps_mw.items())
    }


def _compute_schedule_peak_total_power(sessions: list[PMICSession], inventory: Inventory) -> float:
    """Compute peak total chip power (active + idle leakage) across all sessions."""
    if not sessions:
        return 0.0
    leakage_by_idx = _load_leakage_by_inventory(inventory)
    total_leakage = sum(leakage_by_idx)
    idx_by_mem = {inventory.mem_id[i]: i for i in range(inventory.n)}
    peak_total = 0.0
    for s in sessions:
        sess_total = total_leakage + sum(
            float(inventory.power_mw[idx_by_mem[m]]) - leakage_by_idx[idx_by_mem[m]]
            for m in s.memory_ids
        )
        peak_total = max(peak_total, sess_total)
    return round(peak_total, 4)


# Canonical PMIC-7A Scenarios
PMIC_SCENARIOS: dict[str, PMICScenarioConfig] = {
    "nominal_unconstrained": PMICScenarioConfig(
        scenario_id="nominal_unconstrained",
        scenario_label="Nominal Unconstrained (80.0 mW)",
        description=(
            "Nominal probe cap (80.0 mW) and nominal domain caps. Controller exclusivity "
            "(C <= 1) is the binding constraint. Synchronized optimum is 18.02240 ms."
        ),
        global_power_cap_mw=80.0,
        domain_power_caps_mw={"VDD_CORE": 50.0, "VDD_AON": 25.0, "VDD_IO_ANA": 35.0},
        controller_exclusivity=True,
    ),
    "sensitivity_moderate": PMICScenarioConfig(
        scenario_id="sensitivity_moderate",
        scenario_label="Sensitivity Moderate Margin (11.0 mW)",
        description=(
            "Moderate global probe margin of 11.0 mW. Constrains simultaneous multi-controller "
            "activation, requiring interleaving of Core SRAM and Analog tests."
        ),
        global_power_cap_mw=11.0,
        domain_power_caps_mw={"VDD_CORE": 50.0, "VDD_AON": 25.0, "VDD_IO_ANA": 35.0},
        controller_exclusivity=True,
    ),
    "sensitivity_strict": PMICScenarioConfig(
        scenario_id="sensitivity_strict",
        scenario_label="Sensitivity Strict Sensitivity (8.0 mW)",
        description=(
            "Strict global probe cap of 8.0 mW. Completely serializes Core SRAM controllers "
            "(4.5 + 4.5 = 9.0 > 8.0 mW), locking makespan to at least 28.83584 ms."
        ),
        global_power_cap_mw=8.0,
        domain_power_caps_mw={"VDD_CORE": 50.0, "VDD_AON": 25.0, "VDD_IO_ANA": 35.0},
        controller_exclusivity=True,
    ),
    "core_throttled_4mw": PMICScenarioConfig(
        scenario_id="core_throttled_4mw",
        scenario_label="Core Domain Throttled (4.0 mW) [Infeasible]",
        description=(
            "Throttled digital core cap of 4.0 mW. Because each individual Core SRAM bank consumes "
            "4.5 mW, even a single memory exceeds the cap. Mathematically infeasible."
        ),
        global_power_cap_mw=80.0,
        domain_power_caps_mw={"VDD_CORE": 4.0, "VDD_AON": 2.5, "VDD_IO_ANA": 3.0},
        controller_exclusivity=True,
    ),
    "core_throttled_5mw": PMICScenarioConfig(
        scenario_id="core_throttled_5mw",
        scenario_label="Core Domain Throttled Experimental Modeled (5.0 mW)",
        description=(
            "Experimental modeled cap of 5.0 mW for VDD_CORE (permits exactly one Core SRAM "
            "at 4.5 mW per session). Illustrative scenario only; not a silicon-measured limit."
        ),
        global_power_cap_mw=80.0,
        domain_power_caps_mw={"VDD_CORE": 5.0, "VDD_AON": 2.5, "VDD_IO_ANA": 3.0},
        controller_exclusivity=True,
    ),
}


@dataclass
class PMICSession:
    session_index: int
    memory_ids: list[str] = field(default_factory=list)
    controller_ids: list[str] = field(default_factory=list)
    power_domains: list[str] = field(default_factory=list)
    duration_ms: float = 0.0
    duration_us: float = 0.0
    total_power_mw: float = 0.0
    domain_power_mw: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_index": self.session_index,
            "memory_ids": list(self.memory_ids),
            "controller_ids": list(self.controller_ids),
            "power_domains": list(self.power_domains),
            "duration_ms": round(self.duration_ms, 5),
            "duration_us": round(self.duration_us, 2),
            "total_power_mw": round(self.total_power_mw, 3),
            "domain_power_mw": {k: round(v, 3) for k, v in self.domain_power_mw.items()},
        }


@dataclass(frozen=True)
class PMICConstraintValidation:
    is_valid: bool
    complete_coverage: bool
    zero_omissions: bool
    zero_duplicates: bool
    controller_exclusivity_satisfied: bool
    global_power_satisfied: bool
    domain_power_satisfied: bool
    violations: list[str]
    supply_power_satisfied: bool = True
    controller_power_satisfied: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "complete_coverage": self.complete_coverage,
            "zero_omissions": self.zero_omissions,
            "zero_duplicates": self.zero_duplicates,
            "controller_exclusivity_satisfied": self.controller_exclusivity_satisfied,
            "global_power_satisfied": self.global_power_satisfied,
            "domain_power_satisfied": self.domain_power_satisfied,
            "supply_power_satisfied": self.supply_power_satisfied,
            "controller_power_satisfied": self.controller_power_satisfied,
            "violations": list(self.violations),
        }


@dataclass
class PMICScheduleResult:
    algorithm: str
    scenario_id: str
    scenario_label: str
    feasibility_status: str  # "OPTIMAL", "FEASIBLE", "INFEASIBLE"
    solver_status: str       # "OPTIMAL", "FEASIBLE", "INFEASIBLE", "NOT_APPLICABLE"
    rejection_reason: str | None
    session_count: int
    total_makespan_ms: float
    total_makespan_us: float
    peak_power_mw: float
    sessions: list[PMICSession]
    validation: PMICConstraintValidation
    optimization_runtime_s: float
    theoretical_asynch_lower_bound_ms: float = THEORETICAL_PARALLEL_LOWER_BOUND_MS
    theoretical_serial_baseline_ms: float = THEORETICAL_SERIAL_BASELINE_MS
    time_savings_vs_serial_pct: float = 0.0
    silicon_disclaimer: str = SILICON_DISCLAIMER
    supply_power_headroom_mw: dict[str, float] = field(default_factory=dict)
    supply_peak_active_power_mw: dict[str, float] = field(default_factory=dict)
    supply_peak_total_power_mw: dict[str, float] = field(default_factory=dict)
    controller_power_headroom_mw: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "algorithm": self.algorithm,
            "scenario_id": self.scenario_id,
            "scenario_label": self.scenario_label,
            "feasibility_status": self.feasibility_status,
            "solver_status": self.solver_status,
            "rejection_reason": self.rejection_reason,
            "session_count": self.session_count,
            "total_makespan_ms": round(self.total_makespan_ms, 5),
            "total_makespan_us": round(self.total_makespan_us, 2),
            "peak_power_mw": round(self.peak_power_mw, 3),
            "sessions": [s.to_dict() for s in self.sessions],
            "validation": self.validation.to_dict(),
            "optimization_runtime_s": round(self.optimization_runtime_s, 6),
            "theoretical_asynch_lower_bound_ms": self.theoretical_asynch_lower_bound_ms,
            "theoretical_serial_baseline_ms": self.theoretical_serial_baseline_ms,
            "time_savings_vs_serial_pct": round(self.time_savings_vs_serial_pct, 2),
            "silicon_disclaimer": self.silicon_disclaimer,
        }


def validate_schedule(
    sessions: list[PMICSession],
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> PMICConstraintValidation:
    """Rigorous verification of all architectural and power constraints across sessions."""
    violations: list[str] = []

    # 1. Coverage, omissions, duplicates
    all_scheduled: list[str] = []
    for s in sessions:
        all_scheduled.extend(s.memory_ids)

    scheduled_set = set(all_scheduled)
    expected_set = set(inventory.mem_id)

    zero_omissions = (expected_set <= scheduled_set)
    if not zero_omissions:
        missing = expected_set - scheduled_set
        violations.append(f"Omitted memories: {sorted(missing)}")

    zero_duplicates = (len(all_scheduled) == len(scheduled_set))
    if not zero_duplicates:
        dups = [x for x in set(all_scheduled) if all_scheduled.count(x) > 1]
        violations.append(f"Duplicate memory assignments: {sorted(dups)}")

    complete_coverage = zero_omissions and zero_duplicates and (len(scheduled_set) == inventory.n)

    # 2. Per-session controller concurrency, global, domain, supply, and controller power budgets
    ctrl_ok = True
    global_pwr_ok = True
    domain_pwr_ok = True
    supply_pwr_ok = True
    ctrl_pwr_ok = True

    leakage_by_idx, total_leakage_mw, ctrl_leakage, delta_by_idx = _resolve_power_state(inventory, scenario)
    supply_leakage = _compute_supply_leakage_map(inventory, scenario, leakage_by_idx)
    idx_by_mem = {inventory.mem_id[i]: i for i in range(inventory.n)}
    controllers = sorted(set(inventory.controller))
    supplies = sorted(set(inventory.domain))

    for s in sessions:
        # Controller concurrency: C <= K_c (default 1 when controller_exclusivity=True)
        if scenario.controller_exclusivity or scenario.controller_concurrency_limits:
            c_counts: dict[str, int] = {}
            for c in s.controller_ids:
                c_counts[c] = c_counts.get(c, 0) + 1
            for c, cnt in c_counts.items():
                limit = scenario.controller_concurrency_limits.get(c, 1 if scenario.controller_exclusivity else inventory.n)
                if cnt > limit:
                    ctrl_ok = False
                    violations.append(
                        f"Session {s.session_index} violates controller concurrency for '{c}': {cnt} > {limit}."
                    )

        # Global power cap
        if scenario.global_power_cap_mw is not None:
            sess_total = total_leakage_mw + sum(delta_by_idx[idx_by_mem[m]] for m in s.memory_ids)
            if sess_total > scenario.global_power_cap_mw + 1e-6:
                global_pwr_ok = False
                mode_label = "total power (active + leakage)" if scenario.power_limit_mode == "total" else "active power"
                violations.append(
                    f"Session {s.session_index} exceeds global {mode_label} cap: "
                    f"{sess_total:.3f} mW > {scenario.global_power_cap_mw:.3f} mW."
                )

        # Per-controller power caps
        if scenario.controller_power_caps_mw:
            sess_ctrl_pwr = {c: ctrl_leakage.get(c, 0.0) for c in controllers}
            for m in s.memory_ids:
                idx = idx_by_mem[m]
                c = inventory.controller[idx]
                sess_ctrl_pwr[c] = sess_ctrl_pwr.get(c, 0.0) + delta_by_idx[idx]
            for c, cap in sorted(scenario.controller_power_caps_mw.items()):
                c_pwr = sess_ctrl_pwr.get(c, 0.0)
                if c_pwr > cap + 1e-6:
                    ctrl_pwr_ok = False
                    mode_label = "total power (active + leakage)" if scenario.power_limit_mode == "total" else "active power"
                    violations.append(
                        f"Session {s.session_index} exceeds controller '{c}' {mode_label} cap: "
                        f"{c_pwr:.3f} mW > {cap:.3f} mW."
                    )

        # Per-supply power caps (Active or Total mode)
        if scenario.supply_power_caps_mw:
            sess_sup_pwr = {d: supply_leakage.get(d, 0.0) for d in supplies}
            for m in s.memory_ids:
                idx = idx_by_mem[m]
                d = inventory.domain[idx]
                sess_sup_pwr[d] = sess_sup_pwr.get(d, 0.0) + delta_by_idx[idx]
            for d, cap in sorted(scenario.supply_power_caps_mw.items()):
                s_pwr = sess_sup_pwr.get(d, 0.0)
                if s_pwr > cap + 1e-6:
                    supply_pwr_ok = False
                    mode_label = "total power (active + leakage)" if scenario.power_limit_mode == "total" else "active power"
                    violations.append(
                        f"Session {s.session_index} exceeds power supply '{d}' {mode_label} cap: "
                        f"{s_pwr:.3f} mW > {cap:.3f} mW."
                    )

        # Individual domain power caps
        for d, cap in scenario.domain_power_caps_mw.items():
            d_pwr = s.domain_power_mw.get(d, 0.0)
            if d_pwr > cap + 1e-6:
                domain_pwr_ok = False
                violations.append(
                    f"Session {s.session_index} exceeds domain '{d}' power cap: {d_pwr:.3f} mW > {cap:.3f} mW."
                )

    is_valid = complete_coverage and ctrl_ok and global_pwr_ok and domain_pwr_ok and supply_pwr_ok and ctrl_pwr_ok

    return PMICConstraintValidation(
        is_valid=is_valid,
        complete_coverage=complete_coverage,
        zero_omissions=zero_omissions,
        zero_duplicates=zero_duplicates,
        controller_exclusivity_satisfied=ctrl_ok,
        global_power_satisfied=global_pwr_ok,
        domain_power_satisfied=domain_pwr_ok,
        supply_power_satisfied=supply_pwr_ok,
        controller_power_satisfied=ctrl_pwr_ok,
        violations=violations,
    )


def _check_single_memory_feasibility(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> str | None:
    """Preflight check: Determine if any individual memory violates global, supply, controller, or domain power caps."""
    leakage_by_idx, total_leakage_mw, ctrl_leakage, delta_by_idx = _resolve_power_state(inventory, scenario)
    supply_leakage = _compute_supply_leakage_map(inventory, scenario, leakage_by_idx)
    mode_label = "total power (active + leakage)" if scenario.power_limit_mode == "total" else "active power"

    for i in range(inventory.n):
        mem_id = inventory.mem_id[i]
        pwr = float(inventory.power_mw[i])
        delta = delta_by_idx[i]
        ctrl = inventory.controller[i]
        dom = inventory.domain[i]

        if scenario.global_power_cap_mw is not None:
            req_global = total_leakage_mw + delta
            if req_global > scenario.global_power_cap_mw + 1e-6:
                return (
                    f"Memory {mem_id} requires {req_global:.2f} mW global {mode_label}, "
                    f"exceeding global power cap of {scenario.global_power_cap_mw:.2f} mW."
                )

        sup_cap = scenario.supply_power_caps_mw.get(dom)
        if sup_cap is not None:
            req_sup = supply_leakage.get(dom, 0.0) + delta
            if req_sup > sup_cap + 1e-6:
                return (
                    f"Memory {mem_id} on power supply '{dom}' requires {req_sup:.2f} mW {mode_label}, "
                    f"exceeding power supply '{dom}' cap of {sup_cap:.2f} mW."
                )

        ctrl_cap = scenario.controller_power_caps_mw.get(ctrl)
        if ctrl_cap is not None:
            req_ctrl = ctrl_leakage.get(ctrl, 0.0) + delta
            if req_ctrl > ctrl_cap + 1e-6:
                return (
                    f"Memory {mem_id} on controller '{ctrl}' requires {req_ctrl:.2f} mW {mode_label}, "
                    f"exceeding controller '{ctrl}' cap of {ctrl_cap:.2f} mW."
                )

        dom_cap = scenario.domain_power_caps_mw.get(dom)
        if dom_cap is not None and pwr > dom_cap + 1e-6:
            return (
                f"Memory {mem_id} requires {pwr:.2f} mW, exceeding domain '{dom}' cap of "
                f"{dom_cap:.2f} mW."
            )

    return None


def _build_sessions_from_indices(
    session_indices: list[list[int]],
    inventory: Inventory,
) -> list[PMICSession]:
    """Convert raw integer memory indices into structured PMICSessions."""
    sessions: list[PMICSession] = []
    for s_idx, indices in enumerate(session_indices):
        if not indices:
            continue
        mem_ids = [inventory.mem_id[i] for i in indices]
        ctrl_ids = [inventory.controller[i] for i in indices]
        dom_ids = [inventory.domain[i] for i in indices]

        dur_us = float(inventory.duration_us[indices].max())
        dur_ms = dur_us / 1000.0

        pwr_tot = float(inventory.power_mw[indices].sum())

        dom_pwr: dict[str, float] = {}
        for d in set(dom_ids):
            dom_pwr[d] = float(inventory.power_mw[[i for i in indices if inventory.domain[i] == d]].sum())

        sessions.append(
            PMICSession(
                session_index=s_idx + 1,
                memory_ids=mem_ids,
                controller_ids=ctrl_ids,
                power_domains=dom_ids,
                duration_ms=dur_ms,
                duration_us=dur_us,
                total_power_mw=pwr_tot,
                domain_power_mw=dom_pwr,
            )
        )
    return sessions


def run_serial_schedule(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> PMICScheduleResult:
    """Execute reference serial schedule (1 memory per session)."""
    started = time.perf_counter()

    # Preflight feasibility
    infeasibility_reason = _check_single_memory_feasibility(inventory, scenario)
    if infeasibility_reason is not None:
        elapsed = time.perf_counter() - started
        return PMICScheduleResult(
            algorithm="serial",
            scenario_id=scenario.scenario_id,
            scenario_label=scenario.scenario_label,
            feasibility_status="INFEASIBLE",
            solver_status="NOT_APPLICABLE",
            rejection_reason=infeasibility_reason,
            session_count=0,
            total_makespan_ms=0.0,
            total_makespan_us=0.0,
            peak_power_mw=0.0,
            sessions=[],
            validation=PMICConstraintValidation(
                is_valid=False,
                complete_coverage=False,
                zero_omissions=False,
                zero_duplicates=True,
                controller_exclusivity_satisfied=True,
                global_power_satisfied=False,
                domain_power_satisfied=False,
                violations=[infeasibility_reason],
            ),
            optimization_runtime_s=elapsed,
            time_savings_vs_serial_pct=0.0,
        )

    # 1 memory per session
    raw_sessions = [[i] for i in range(inventory.n)]
    sessions = _build_sessions_from_indices(raw_sessions, inventory)
    validation = validate_schedule(sessions, inventory, scenario)

    makespan_us = sum(s.duration_us for s in sessions)
    makespan_ms = makespan_us / 1000.0
    peak_pwr = max((s.total_power_mw for s in sessions), default=0.0)

    elapsed = time.perf_counter() - started
    return PMICScheduleResult(
        algorithm="serial",
        scenario_id=scenario.scenario_id,
        scenario_label=scenario.scenario_label,
        feasibility_status="FEASIBLE" if validation.is_valid else "INFEASIBLE",
        solver_status="NOT_APPLICABLE",
        rejection_reason=None if validation.is_valid else "; ".join(validation.violations),
        session_count=len(sessions),
        total_makespan_ms=makespan_ms,
        total_makespan_us=makespan_us,
        peak_power_mw=peak_pwr,
        sessions=sessions,
        validation=validation,
        optimization_runtime_s=elapsed,
        time_savings_vs_serial_pct=0.0,
        supply_power_headroom_mw=_compute_supply_headroom(sessions, inventory, scenario),
        supply_peak_active_power_mw=_compute_supply_peak_active_powers(sessions, inventory),
        supply_peak_total_power_mw=_compute_supply_peak_total_powers(sessions, inventory, scenario.leakage_by_memory),
        controller_power_headroom_mw=_compute_controller_headroom(sessions, inventory, scenario),
    )


def _run_greedy_heuristic(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
    ordering: list[int],
    algorithm_name: str,
    choose_shortest_session: bool = False,
) -> PMICScheduleResult:
    """Generic bin-packing engine with strict multi-domain and controller checks."""
    started = time.perf_counter()

    infeasibility_reason = _check_single_memory_feasibility(inventory, scenario)
    if infeasibility_reason is not None:
        elapsed = time.perf_counter() - started
        return PMICScheduleResult(
            algorithm=algorithm_name,
            scenario_id=scenario.scenario_id,
            scenario_label=scenario.scenario_label,
            feasibility_status="INFEASIBLE",
            solver_status="NOT_APPLICABLE",
            rejection_reason=infeasibility_reason,
            session_count=0,
            total_makespan_ms=0.0,
            total_makespan_us=0.0,
            peak_power_mw=0.0,
            sessions=[],
            validation=PMICConstraintValidation(
                is_valid=False,
                complete_coverage=False,
                zero_omissions=False,
                zero_duplicates=True,
                controller_exclusivity_satisfied=True,
                global_power_satisfied=False,
                domain_power_satisfied=False,
                violations=[infeasibility_reason],
            ),
            optimization_runtime_s=elapsed,
            time_savings_vs_serial_pct=0.0,
        )

    # Session tracking: list of dicts with members, controllers, total power, supply power, controller power, domain power
    raw_sessions: list[dict[str, Any]] = []
    leakage_by_idx, total_leakage_mw, ctrl_leakage, delta_by_idx = _resolve_power_state(inventory, scenario)
    supply_leakage = _compute_supply_leakage_map(inventory, scenario, leakage_by_idx)

    def can_place(session_dict: dict[str, Any], cand_idx: int) -> bool:
        c = inventory.controller[cand_idx]
        p = float(inventory.power_mw[cand_idx])
        delta = delta_by_idx[cand_idx]
        d = inventory.domain[cand_idx]

        # Controller concurrency
        if scenario.controller_exclusivity or scenario.controller_concurrency_limits:
            c_limit = scenario.controller_concurrency_limits.get(
                c, 1 if scenario.controller_exclusivity else inventory.n
            )
            if session_dict["ctrl_counts"].get(c, 0) + 1 > c_limit:
                return False

        # Global power cap
        if scenario.global_power_cap_mw is not None:
            if session_dict["total_chip_power"] + delta > scenario.global_power_cap_mw + 1e-6:
                return False

        # Per-supply power cap (Active or Total mode)
        sup_cap = scenario.supply_power_caps_mw.get(d)
        if sup_cap is not None:
            cur_s_pwr = session_dict["sup_power"].get(d, supply_leakage.get(d, 0.0))
            if cur_s_pwr + delta > sup_cap + 1e-6:
                return False

        # Per-controller power cap
        ctrl_cap = scenario.controller_power_caps_mw.get(c)
        if ctrl_cap is not None:
            cur_c_pwr = session_dict["ctrl_power"].get(c, ctrl_leakage.get(c, 0.0))
            if cur_c_pwr + delta > ctrl_cap + 1e-6:
                return False

        # Domain power caps
        dom_cap = scenario.domain_power_caps_mw.get(d)
        if dom_cap is not None:
            cur_d_pwr = session_dict["dom_power"].get(d, 0.0)
            if cur_d_pwr + p > dom_cap + 1e-6:
                return False

        return True

    for mem_idx in ordering:
        feasible_sessions = [s_i for s_i, s_dict in enumerate(raw_sessions) if can_place(s_dict, mem_idx)]

        if feasible_sessions:
            if not choose_shortest_session:
                chosen = feasible_sessions[0]
            else:
                chosen = min(
                    feasible_sessions,
                    key=lambda pos: (
                        max(inventory.duration_us[i] for i in raw_sessions[pos]["members"]),
                        pos,
                    ),
                )
            target = raw_sessions[chosen]
            c = inventory.controller[mem_idx]
            p = float(inventory.power_mw[mem_idx])
            delta = delta_by_idx[mem_idx]
            d = inventory.domain[mem_idx]
            target["members"].append(mem_idx)
            target["ctrl_counts"][c] = target["ctrl_counts"].get(c, 0) + 1
            target["power"] += p
            target["total_chip_power"] += delta
            target["sup_power"][d] = target["sup_power"].get(d, supply_leakage.get(d, 0.0)) + delta
            target["ctrl_power"][c] = target["ctrl_power"].get(c, ctrl_leakage.get(c, 0.0)) + delta
            target["dom_power"][d] = target["dom_power"].get(d, 0.0) + p
        else:
            c = inventory.controller[mem_idx]
            p = float(inventory.power_mw[mem_idx])
            delta = delta_by_idx[mem_idx]
            d = inventory.domain[mem_idx]
            raw_sessions.append({
                "members": [mem_idx],
                "ctrl_counts": {c: 1},
                "power": p,
                "total_chip_power": total_leakage_mw + delta,
                "sup_power": {d: supply_leakage.get(d, 0.0) + delta},
                "ctrl_power": {c: ctrl_leakage.get(c, 0.0) + delta},
                "dom_power": {d: p},
            })

    session_list = _build_sessions_from_indices([s["members"] for s in raw_sessions], inventory)
    validation = validate_schedule(session_list, inventory, scenario)

    makespan_us = sum(s.duration_us for s in session_list)
    makespan_ms = makespan_us / 1000.0
    peak_pwr = max((s.total_power_mw for s in session_list), default=0.0)

    serial_ms = inventory.serial_us / 1000.0
    savings_pct = max(0.0, (1.0 - makespan_ms / serial_ms) * 100.0) if serial_ms > 0 else 0.0

    elapsed = time.perf_counter() - started
    return PMICScheduleResult(
        algorithm=algorithm_name,
        scenario_id=scenario.scenario_id,
        scenario_label=scenario.scenario_label,
        feasibility_status="FEASIBLE" if validation.is_valid else "INFEASIBLE",
        solver_status="NOT_APPLICABLE",
        rejection_reason=None if validation.is_valid else "; ".join(validation.violations),
        session_count=len(session_list),
        total_makespan_ms=makespan_ms,
        total_makespan_us=makespan_us,
        peak_power_mw=peak_pwr,
        sessions=session_list,
        validation=validation,
        optimization_runtime_s=elapsed,
        time_savings_vs_serial_pct=savings_pct,
        supply_power_headroom_mw=_compute_supply_headroom(session_list, inventory, scenario),
        supply_peak_active_power_mw=_compute_supply_peak_active_powers(session_list, inventory),
        supply_peak_total_power_mw=_compute_supply_peak_total_powers(session_list, inventory, scenario.leakage_by_memory),
        controller_power_headroom_mw=_compute_controller_headroom(session_list, inventory, scenario),
    )


def run_first_fit_schedule(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> PMICScheduleResult:
    """First-Fit: Pack memories in catalog order."""
    ordering = list(range(inventory.n))
    return _run_greedy_heuristic(inventory, scenario, ordering, "first_fit", choose_shortest_session=False)


def run_first_fit_decreasing_schedule(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> PMICScheduleResult:
    """First-Fit Decreasing (FFD): Pack memories sorted by duration descending, then power descending."""
    ordering = sorted(
        range(inventory.n),
        key=lambda i: (-inventory.duration_us[i], -inventory.power_mw[i], inventory.mem_id[i]),
    )
    return _run_greedy_heuristic(inventory, scenario, ordering, "first_fit_decreasing", choose_shortest_session=False)


def run_longest_processing_time_schedule(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
) -> PMICScheduleResult:
    """Longest Processing Time (LPT): Pack memories sorted by duration descending, minimizing session peak duration."""
    ordering = sorted(
        range(inventory.n),
        key=lambda i: (-inventory.duration_us[i], inventory.mem_id[i]),
    )
    return _run_greedy_heuristic(inventory, scenario, ordering, "longest_processing_time", choose_shortest_session=True)


def run_cpsat_schedule(
    inventory: Inventory,
    scenario: PMICScenarioConfig,
    timeout_s: float = 10.0,
) -> PMICScheduleResult:
    """Primary Production Optimizer: Exact Mixed-Integer Programming with OR-Tools CP-SAT.

    Finds the provably optimal synchronized block schedule minimizing total makespan
    subject to controller exclusivity, global power limits, and individual domain caps.
    """
    started = time.perf_counter()

    # Preflight single-memory feasibility
    infeasibility_reason = _check_single_memory_feasibility(inventory, scenario)
    if infeasibility_reason is not None:
        elapsed = time.perf_counter() - started
        return PMICScheduleResult(
            algorithm="cpsat",
            scenario_id=scenario.scenario_id,
            scenario_label=scenario.scenario_label,
            feasibility_status="INFEASIBLE",
            solver_status="INFEASIBLE",
            rejection_reason=infeasibility_reason,
            session_count=0,
            total_makespan_ms=0.0,
            total_makespan_us=0.0,
            peak_power_mw=0.0,
            sessions=[],
            validation=PMICConstraintValidation(
                is_valid=False,
                complete_coverage=False,
                zero_omissions=False,
                zero_duplicates=True,
                controller_exclusivity_satisfied=True,
                global_power_satisfied=False,
                domain_power_satisfied=False,
                violations=[infeasibility_reason],
            ),
            optimization_runtime_s=elapsed,
            time_savings_vs_serial_pct=0.0,
        )

    model = cp_model.CpModel()
    n = inventory.n
    max_sessions = max(scenario.max_sessions, n) if n > scenario.max_sessions else min(scenario.max_sessions, n)

    # Decision variables: x[i, s] == 1 if memory i is assigned to session s
    x: dict[tuple[int, int], cp_model.IntVar] = {}
    for i in range(n):
        for s in range(max_sessions):
            x[i, s] = model.NewBoolVar(f"x_{i}_{s}")

    # Constraint 1: Complete assignment — each memory in exactly one session
    for i in range(n):
        model.Add(sum(x[i, s] for s in range(max_sessions)) == 1)

    # Constraint 2: Controller concurrency — at most K_c memories per controller per session
    controllers = sorted(list(set(inventory.controller)))
    if scenario.controller_exclusivity or scenario.controller_concurrency_limits:
        for s in range(max_sessions):
            for c in controllers:
                limit = scenario.controller_concurrency_limits.get(c, 1 if scenario.controller_exclusivity else n)
                c_indices = [i for i in range(n) if inventory.controller[i] == c]
                model.Add(sum(x[i, s] for i in c_indices) <= limit)

    # Integer scaling for exact arithmetic
    # Power in mW scaled by 1,000 (0.001 mW precision)
    POWER_SCALE = 1000
    # Durations in us scaled by 100 (0.01 us precision)
    TIME_SCALE = 100

    leakage_by_idx, total_leakage_mw, ctrl_leakage, delta_by_idx = _resolve_power_state(inventory, scenario)
    supply_leakage = _compute_supply_leakage_map(inventory, scenario, leakage_by_idx)
    scaled_total_leak = int(round(total_leakage_mw * POWER_SCALE))
    scaled_delta = [int(round(delta_by_idx[i] * POWER_SCALE)) for i in range(n)]

    # Constraint 3: Global power cap per session
    if scenario.global_power_cap_mw is not None:
        scaled_global_cap = int(round(scenario.global_power_cap_mw * POWER_SCALE))
        for s in range(max_sessions):
            model.Add(
                scaled_total_leak + sum(scaled_delta[i] * x[i, s] for i in range(n))
                <= scaled_global_cap
            )

    # Constraint 4: Per-domain baseline power caps per session
    domains = sorted(list(set(inventory.domain)))
    for s in range(max_sessions):
        for d in domains:
            cap = scenario.domain_power_caps_mw.get(d)
            if cap is not None:
                scaled_cap = int(round(cap * POWER_SCALE))
                d_indices = [i for i in range(n) if inventory.domain[i] == d]
                model.Add(
                    sum(int(round(inventory.power_mw[i] * POWER_SCALE)) * x[i, s] for i in d_indices)
                    <= scaled_cap
                )

    # Constraint 4b: User-defined per-supply power caps per session (Active or Total mode)
    if scenario.supply_power_caps_mw:
        for d, cap in sorted(scenario.supply_power_caps_mw.items()):
            scaled_sup_cap = int(round(cap * POWER_SCALE))
            scaled_sup_leak = int(round(supply_leakage.get(d, 0.0) * POWER_SCALE))
            d_indices = [i for i in range(n) if inventory.domain[i] == d]
            for s in range(max_sessions):
                model.Add(
                    scaled_sup_leak + sum(scaled_delta[i] * x[i, s] for i in d_indices)
                    <= scaled_sup_cap
                )

    # Constraint 5: Per-controller power caps per session (Active or Total mode)
    if scenario.controller_power_caps_mw:
        for c, cap in sorted(scenario.controller_power_caps_mw.items()):
            scaled_ctrl_cap = int(round(cap * POWER_SCALE))
            scaled_ctrl_leak = int(round(ctrl_leakage.get(c, 0.0) * POWER_SCALE))
            c_indices = [i for i in range(n) if inventory.controller[i] == c]
            for s in range(max_sessions):
                model.Add(
                    scaled_ctrl_leak + sum(scaled_delta[i] * x[i, s] for i in c_indices)
                    <= scaled_ctrl_cap
                )

    # Session duration variables: dur[s] >= duration[i] * x[i, s]
    scaled_times = [int(round(inventory.duration_us[i] * TIME_SCALE)) for i in range(n)]
    max_scaled_time = max(scaled_times)

    dur = [model.NewIntVar(0, max_scaled_time, f"dur_{s}") for s in range(max_sessions)]
    for s in range(max_sessions):
        for i in range(n):
            model.Add(dur[s] >= scaled_times[i] * x[i, s])

    # Symmetry breaking: non-increasing session durations eliminates S! permutations
    for s in range(max_sessions - 1):
        model.Add(dur[s] >= dur[s + 1])

    # Objective: Minimize total synchronized makespan
    model.Minimize(sum(dur))

    # Solver invocation
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(timeout_s)
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 1

    status = solver.Solve(model)
    elapsed = time.perf_counter() - started

    if status == cp_model.OPTIMAL:
        feasibility_status = "OPTIMAL"
        solver_status_str = "OPTIMAL"
    elif status == cp_model.FEASIBLE:
        feasibility_status = "FEASIBLE"
        solver_status_str = "FEASIBLE"
    elif status == cp_model.INFEASIBLE:
        notes: list[str] = []
        if scenario.supply_power_caps_mw:
            notes.append(f"supply_power_caps_mw={dict(sorted(scenario.supply_power_caps_mw.items()))}")
        if scenario.controller_power_caps_mw:
            notes.append(f"controller_power_caps_mw={dict(sorted(scenario.controller_power_caps_mw.items()))}")
        cap_note = f" ({', '.join(notes)})" if notes else ""
        return PMICScheduleResult(
            algorithm="cpsat",
            scenario_id=scenario.scenario_id,
            scenario_label=scenario.scenario_label,
            feasibility_status="INFEASIBLE",
            solver_status="INFEASIBLE",
            rejection_reason=f"CP-SAT mathematically proved problem infeasible under active constraints{cap_note}.",
            session_count=0,
            total_makespan_ms=0.0,
            total_makespan_us=0.0,
            peak_power_mw=0.0,
            sessions=[],
            validation=PMICConstraintValidation(
                is_valid=False,
                complete_coverage=False,
                zero_omissions=False,
                zero_duplicates=True,
                controller_exclusivity_satisfied=True,
                global_power_satisfied=False,
                domain_power_satisfied=False,
                violations=["CP-SAT proved problem infeasible."],
            ),
            optimization_runtime_s=elapsed,
            time_savings_vs_serial_pct=0.0,
        )
    else:  # UNKNOWN / TIMEOUT
        return PMICScheduleResult(
            algorithm="cpsat",
            scenario_id=scenario.scenario_id,
            scenario_label=scenario.scenario_label,
            feasibility_status="TIMEOUT",
            solver_status="TIMEOUT",
            rejection_reason=f"CP-SAT solver timed out after {timeout_s:.1f}s without finding a solution.",
            session_count=0,
            total_makespan_ms=0.0,
            total_makespan_us=0.0,
            peak_power_mw=0.0,
            sessions=[],
            validation=PMICConstraintValidation(
                is_valid=False,
                complete_coverage=False,
                zero_omissions=False,
                zero_duplicates=True,
                controller_exclusivity_satisfied=True,
                global_power_satisfied=False,
                domain_power_satisfied=False,
                violations=["CP-SAT timed out."],
            ),
            optimization_runtime_s=elapsed,
            time_savings_vs_serial_pct=0.0,
        )

    # Extract solution
    raw_sessions_list: list[list[int]] = []
    for s in range(max_sessions):
        members = [i for i in range(n) if solver.Value(x[i, s]) == 1]
        if members:
            raw_sessions_list.append(members)

    sessions = _build_sessions_from_indices(raw_sessions_list, inventory)
    validation = validate_schedule(sessions, inventory, scenario)

    makespan_us = sum(s.duration_us for s in sessions)
    makespan_ms = makespan_us / 1000.0
    peak_pwr = max((s.total_power_mw for s in sessions), default=0.0)

    serial_ms = inventory.serial_us / 1000.0
    savings_pct = max(0.0, (1.0 - makespan_ms / serial_ms) * 100.0) if serial_ms > 0 else 0.0

    return PMICScheduleResult(
        algorithm="cpsat",
        scenario_id=scenario.scenario_id,
        scenario_label=scenario.scenario_label,
        feasibility_status=feasibility_status,
        solver_status=solver_status_str,
        rejection_reason=None if validation.is_valid else "; ".join(validation.violations),
        session_count=len(sessions),
        total_makespan_ms=makespan_ms,
        total_makespan_us=makespan_us,
        peak_power_mw=peak_pwr,
        sessions=sessions,
        validation=validation,
        optimization_runtime_s=elapsed,
        time_savings_vs_serial_pct=savings_pct,
        supply_power_headroom_mw=_compute_supply_headroom(sessions, inventory, scenario),
        supply_peak_active_power_mw=_compute_supply_peak_active_powers(sessions, inventory),
        supply_peak_total_power_mw=_compute_supply_peak_total_powers(sessions, inventory, scenario.leakage_by_memory),
        controller_power_headroom_mw=_compute_controller_headroom(sessions, inventory, scenario),
    )


def run_pmic_optimizer(
    inventory: Inventory | None = None,
    scenario_id: str = "nominal_unconstrained",
    algorithm: str = "cpsat",
    timeout_s: float = 10.0,
    scenario: PMICScenarioConfig | None = None,
) -> PMICScheduleResult:
    """Unified entry point to run a specific algorithm on a specific PMIC scenario."""
    inv = inventory if inventory is not None else load_pmic_inventory()
    if scenario is not None:
        sc = scenario
    else:
        sc = PMIC_SCENARIOS.get(scenario_id)
        if sc is None:
            valid_ids = list(PMIC_SCENARIOS.keys())
            raise SchedulingError(f"Unknown scenario_id '{scenario_id}'. Valid choices: {valid_ids}")

    if sc.supply_power_caps_mw:
        _validate_supply_caps_for_inventory(sc.supply_power_caps_mw, inv)
    if sc.controller_power_caps_mw:
        _validate_controller_caps_for_inventory(sc.controller_power_caps_mw, inv)

    algo_lower = algorithm.lower().strip()
    if algo_lower in ("cpsat", "cp_sat", "optimal"):
        return run_cpsat_schedule(inv, sc, timeout_s=timeout_s)
    elif algo_lower in ("first_fit_decreasing", "ffd"):
        return run_first_fit_decreasing_schedule(inv, sc)
    elif algo_lower in ("first_fit", "ff"):
        return run_first_fit_schedule(inv, sc)
    elif algo_lower in ("longest_processing_time", "lpt"):
        return run_longest_processing_time_schedule(inv, sc)
    elif algo_lower == "serial":
        return run_serial_schedule(inv, sc)
    else:
        valid_algos = ["cpsat", "first_fit_decreasing", "first_fit", "longest_processing_time", "serial"]
        raise SchedulingError(f"Unknown algorithm '{algorithm}'. Valid choices: {valid_algos}")


def create_custom_power_scenario(
    power_limit_mw: float | None = None,
    power_limit_mode: str = "active",
    supply_power_caps_mw: dict[str, float] | None = None,
    controller_power_caps_mw: dict[str, float] | None = None,
    controller_concurrency_limits: dict[str, int] | None = None,
    leakage_by_memory: dict[str, float] | None = None,
) -> PMICScenarioConfig:
    """Create an isolated scenario configuration for user-specified global and/or per-supply limits.

    Preserves existing canonical PMIC_SCENARIOS completely unchanged.
    Enforces baseline SoC domain caps (VDD_CORE: 50.0 mW, VDD_AON: 25.0 mW, VDD_IO_ANA: 35.0 mW)
    alongside the user-entered global and per-supply power limits.
    """
    sup_caps = {str(k).strip(): float(v) for k, v in (supply_power_caps_mw or {}).items()}
    ctrl_caps = {str(k).strip(): float(v) for k, v in (controller_power_caps_mw or {}).items()}
    if power_limit_mw is None and not sup_caps and not ctrl_caps:
        raise SchedulingError("At least one of global power limit or supply_power_caps_mw must be provided.")
    if power_limit_mw is not None:
        if isinstance(power_limit_mw, bool) or not math.isfinite(float(power_limit_mw)) or float(power_limit_mw) <= 0:
            raise SchedulingError("Global power limit must be greater than 0 mW.")
    for sid, cap in sup_caps.items():
        if not sid:
            raise SchedulingError("Power supply ID in supply_power_caps_mw must not be empty.")
        if isinstance(cap, bool) or not math.isfinite(cap) or cap <= 0:
            raise SchedulingError(f"Power supply limit for '{sid}' must be greater than 0 mW.")
    for cid, cap in ctrl_caps.items():
        if not cid:
            raise SchedulingError("Controller ID in controller_power_caps_mw must not be empty.")
        if isinstance(cap, bool) or not math.isfinite(cap) or cap <= 0:
            raise SchedulingError(f"Controller power limit for '{cid}' must be greater than 0 mW.")

    mode = power_limit_mode.lower().strip()
    if mode not in VALID_POWER_LIMIT_MODES:
        raise SchedulingError(
            f"Unknown power_limit_mode '{power_limit_mode}'. Valid choices: {list(VALID_POWER_LIMIT_MODES)}"
        )

    global_cap = float(power_limit_mw) if power_limit_mw is not None else None
    global_tag = f"{global_cap:.2f}mw" if global_cap is not None else "unbounded_global"
    sup_tag = "_supply" if sup_caps else ""
    ctrl_tag = "_ctrl" if ctrl_caps else ""
    mode_tag = "_total" if mode == "total" else ""

    if mode == "total" or sup_caps or ctrl_caps:
        fallback_label = "Per-Supply" if sup_caps else "Per-Controller"
        return PMICScenarioConfig(
            scenario_id=f"custom_{global_tag}{sup_tag}{ctrl_tag}{mode_tag}",
            scenario_label=(
                f"User {'Total ' if mode == 'total' else ''}Power Limit "
                f"({f'{global_cap:.2f} mW' if global_cap is not None else fallback_label})"
            ),
            description=(
                f"User-specified {'total (active + leakage)' if mode == 'total' else 'active'} power constraints. "
                "Existing baseline domain constraints (VDD_CORE: 50.0 mW, VDD_AON: 25.0 mW, "
                "VDD_IO_ANA: 35.0 mW) and controller concurrency remain independently enforced."
            ),
            global_power_cap_mw=global_cap,
            domain_power_caps_mw={"VDD_CORE": 50.0, "VDD_AON": 25.0, "VDD_IO_ANA": 35.0},
            controller_exclusivity=True,
            max_sessions=24,
            is_modeled_scenario=True,
            power_limit_mode=mode,
            supply_power_caps_mw=sup_caps,
            controller_power_caps_mw=ctrl_caps,
            controller_concurrency_limits=dict(controller_concurrency_limits or {}),
            leakage_by_memory=leakage_by_memory,
        )

    assert global_cap is not None
    return PMICScenarioConfig(
        scenario_id=f"custom_{global_cap:.2f}mw",
        scenario_label=f"User Power Limit ({global_cap:.2f} mW)",
        description=(
            f"User-specified global power limit of {global_cap:.2f} mW. "
            "Existing baseline domain constraints (VDD_CORE: 50.0 mW, VDD_AON: 25.0 mW, "
            "VDD_IO_ANA: 35.0 mW) and controller exclusivity remain independently enforced."
        ),
        global_power_cap_mw=global_cap,
        domain_power_caps_mw={"VDD_CORE": 50.0, "VDD_AON": 25.0, "VDD_IO_ANA": 35.0},
        controller_exclusivity=True,
        max_sessions=24,
        is_modeled_scenario=True,
        power_limit_mode="active",
        controller_concurrency_limits=dict(controller_concurrency_limits or {}),
        leakage_by_memory=leakage_by_memory,
    )


# Used only after the lowest makespan is shared. This is not a quality ranking.
DOCUMENTED_MAKESPAN_TIE_ORDER = (
    "first_fit_decreasing",
    "longest_processing_time",
    "first_fit",
    "cpsat",
    "serial",
)
MAKESPAN_TIE_EPSILON_MS = 1e-6


def select_recommended_schedule(
    candidates: list[PMICScheduleResult],
) -> tuple[PMICScheduleResult, str, list[str]]:
    """Choose the lowest-makespan schedule, then a documented tie-break.

    The primary key is the unrounded makespan. A tie is not broken by dictionary
    order. If one tied schedule has solver status OPTIMAL, that proof selects it.
    Otherwise the fixed order FFD, LPT, FF, CP-SAT, Serial selects it.
    """
    best_ms = min(candidate.total_makespan_ms for candidate in candidates)
    tied = [
        candidate
        for candidate in candidates
        if abs(candidate.total_makespan_ms - best_ms) <= MAKESPAN_TIE_EPSILON_MS
    ]
    tied_ids = [candidate.algorithm for candidate in tied]
    if len(tied) == 1:
        return tied[0], "unique", tied_ids

    proven = [candidate for candidate in tied if candidate.solver_status == "OPTIMAL"]
    if len(proven) == 1:
        return proven[0], "proven_optimal", tied_ids

    rank = {name: index for index, name in enumerate(DOCUMENTED_MAKESPAN_TIE_ORDER)}
    pool = proven if len(proven) > 1 else tied
    chosen = min(pool, key=lambda candidate: (rank.get(candidate.algorithm, len(rank)), candidate.algorithm))
    return chosen, "documented_order", tied_ids


def run_pmic_recommendation(
    inventory: Inventory | None,
    power_limit_mw: float | None = None,
    timeout_s: float = 10.0,
    power_limit_mode: str = "active",
    supply_power_caps_mw: dict[str, float] | None = None,
    controller_power_caps_mw: dict[str, float] | None = None,
    controller_concurrency_limits: dict[str, int] | None = None,
    leakage_by_memory: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Execute live scheduling engine to automatically determine the lowest-makespan schedule.

    Evaluates CP-SAT exact optimizer and deterministic heuristics against the custom scenario.
    Reports OPTIMAL only when CP-SAT solver status is OPTIMAL.
    """
    inv = inventory if inventory is not None else load_pmic_inventory()
    if supply_power_caps_mw:
        _validate_supply_caps_for_inventory(supply_power_caps_mw, inv)
    if controller_power_caps_mw:
        _validate_controller_caps_for_inventory(controller_power_caps_mw, inv)
    scenario = create_custom_power_scenario(
        power_limit_mw=power_limit_mw,
        power_limit_mode=power_limit_mode,
        supply_power_caps_mw=supply_power_caps_mw,
        controller_power_caps_mw=controller_power_caps_mw,
        controller_concurrency_limits=controller_concurrency_limits,
        leakage_by_memory=leakage_by_memory,
    )

    # Execute actual algorithms through solver pipeline
    res_cpsat = run_cpsat_schedule(inv, scenario, timeout_s=timeout_s)
    res_ffd = run_first_fit_decreasing_schedule(inv, scenario)
    res_lpt = run_longest_processing_time_schedule(inv, scenario)
    res_ff = run_first_fit_schedule(inv, scenario)
    res_serial = run_serial_schedule(inv, scenario)

    comparison_results: dict[str, PMICScheduleResult] = {
        "cpsat": res_cpsat,
        "first_fit_decreasing": res_ffd,
        "longest_processing_time": res_lpt,
        "first_fit": res_ff,
        "serial": res_serial,
    }

    # Filter for valid feasible candidate schedules
    valid_candidates = [
        res
        for res in comparison_results.values()
        if res.validation.is_valid and res.feasibility_status in ("OPTIMAL", "FEASIBLE") and res.total_makespan_ms > 0
    ]

    if valid_candidates:
        winning, tie_break, tied_algorithms = select_recommended_schedule(valid_candidates)
        is_feasible = True

        # Rigorous solver status semantics: only claim OPTIMAL if CP-SAT proved optimal
        if winning.algorithm == "cpsat" and res_cpsat.solver_status == "OPTIMAL":
            feasibility_status = "OPTIMAL"
            solver_status = "OPTIMAL"
            optimality_claim = "Proven optimal under the specified mathematical scheduling model and modeled constraints."
        else:
            feasibility_status = "FEASIBLE"
            solver_status = winning.solver_status
            algo_label = winning.algorithm.replace("_", " ").title()
            optimality_claim = f"Valid schedule found by {algo_label}. Optimality not mathematically proven."

        rejection_reason = None
        if power_limit_mode == "total":
            _, total_leak, _, delta_idx = _resolve_power_state(inv, scenario)
            idx_by_mem = {inv.mem_id[i]: i for i in range(inv.n)}
            peak_total_mw = round(
                max(
                    (total_leak + sum(delta_idx[idx_by_mem[m]] for m in s.memory_ids) for s in winning.sessions),
                    default=0.0,
                ),
                4,
            )
            headroom = round(float(power_limit_mw) - peak_total_mw, 3) if power_limit_mw is not None else None
        else:
            peak_total_mw = None
            headroom = round(float(power_limit_mw) - winning.peak_power_mw, 3) if power_limit_mw is not None else None
        sup_headroom = _compute_supply_headroom(winning.sessions, inv, scenario)
        sup_peak_active = _compute_supply_peak_active_powers(winning.sessions, inv)
        sup_peak_total = _compute_supply_peak_total_powers(winning.sessions, inv, scenario.leakage_by_memory)
        ctrl_headroom = _compute_controller_headroom(winning.sessions, inv, scenario)

        # Controller allocation counts across all sessions
        ctrl_summary: dict[str, int] = {}
        for s in winning.sessions:
            for c in s.controller_ids:
                ctrl_summary[c] = ctrl_summary.get(c, 0) + 1
    else:
        is_feasible = False
        winning = None
        tie_break = None
        tied_algorithms = []
        headroom = None
        peak_total_mw = None
        ctrl_summary = {}
        sup_headroom = {}
        sup_peak_active = {}
        sup_peak_total = {}
        ctrl_headroom = {}

        if res_cpsat.feasibility_status == "TIMEOUT":
            feasibility_status = "TIMEOUT"
            solver_status = "TIMEOUT"
            rejection_reason = res_cpsat.rejection_reason or "Solver timed out without finding a feasible schedule."
            optimality_claim = "Solver timed out without finding a feasible schedule."
        else:
            feasibility_status = "INFEASIBLE"
            solver_status = res_cpsat.solver_status
            rejection_reason = res_cpsat.rejection_reason or "No legally feasible schedule exists under active power and controller constraints."
            optimality_claim = "Mathematically proven infeasible under modeled constraints."

    return {
        "scenario": scenario,
        "power_limit_mw": float(power_limit_mw) if power_limit_mw is not None else None,
        "power_limit_mode": scenario.power_limit_mode,
        "peak_total_power_mw": peak_total_mw,
        "is_feasible": is_feasible,
        "feasibility_status": feasibility_status,
        "solver_status": solver_status,
        "optimality_claim": optimality_claim,
        "rejection_reason": rejection_reason,
        "winning_schedule": winning,
        "recommendation_tie_break": tie_break,
        "tied_algorithms": tied_algorithms,
        "power_headroom_mw": headroom,
        "supply_power_headroom_mw": sup_headroom,
        "supply_peak_active_power_mw": sup_peak_active,
        "supply_peak_total_power_mw": sup_peak_total,
        "controller_power_headroom_mw": ctrl_headroom,
        "controller_allocation_summary": ctrl_summary,
        "comparison_results": comparison_results,
        "silicon_disclaimer": SILICON_DISCLAIMER,
    }


def run_all_pmic_comparisons(
    inventory: Inventory | None = None,
    scenario_id: str = "nominal_unconstrained",
    scenario: PMICScenarioConfig | None = None,
) -> dict[str, PMICScheduleResult]:
    """Run all supported algorithms on the target scenario for comparative analysis."""
    inv = inventory if inventory is not None else load_pmic_inventory()
    results: dict[str, PMICScheduleResult] = {
        "serial": run_pmic_optimizer(inv, scenario_id=scenario_id, algorithm="serial", scenario=scenario),
        "first_fit": run_pmic_optimizer(inv, scenario_id=scenario_id, algorithm="first_fit", scenario=scenario),
        "first_fit_decreasing": run_pmic_optimizer(inv, scenario_id=scenario_id, algorithm="first_fit_decreasing", scenario=scenario),
        "longest_processing_time": run_pmic_optimizer(inv, scenario_id=scenario_id, algorithm="longest_processing_time", scenario=scenario),
        "cpsat": run_pmic_optimizer(inv, scenario_id=scenario_id, algorithm="cpsat", scenario=scenario),
    }
    return results

