"""Scheduling objective and constraints. This module does not build a schedule."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, Field

from app.core.errors import ConstraintConfigError
from app.data.checks import json_number
from app.data.loader import DatasetBundle
from app.schemas.scheduling_constraints import (
    BaselineMetric,
    ConstraintSheet,
    ControllerConstraintState,
    ExperimentalScenario,
    ObjectiveDefinition,
    PowerCapState,
    ValidationIssue,
    ValidationResult,
    ZoneMemory,
    ZoneReport,
)

EXPERIMENTAL_POWER_CAP_MW = 171.179
EXPERIMENTAL_POWER_CAP_ORIGIN = (
    "Experimental scenario copied from validate_mbist_methods.py, which set the cap to 8% of "
    "summed inventory test_power_mw (about 171.179 mW on this file). It is not a measured or "
    "approved silicon power limit."
)
USER_ENTERED_ORIGIN = "Entered on the scheduling constraint sheet. Not a measured silicon limit."
CONTROLLER_RULE = "at_most_one_memory_per_serial_controller_per_session"

SCHEDULING_RULES = [
    "Every memory is scheduled exactly once.",
    "No memory is duplicated.",
    "No memory is omitted.",
    "When a global power cap is set, every session must keep the sum of test_power_mw at or below that cap.",
    "When the controller constraint is enabled, a session contains at most one memory from each controller_id.",
    "When an IR-drop zone limit is set, memories from that zone in a session must stay within the limit.",
    "Invalid or missing inputs are reported.",
    "An infeasible configuration is reported and is not silently rewritten.",
]


class StoredConstraints(BaseModel):
    objective_id: str = "minimize_inventory_scheduling_makespan"
    global_power_cap_mw: float | None = None
    global_power_cap_status: str = "unset"
    global_power_cap_origin: str | None = None
    controller_constraint_enabled: bool = False
    zone_limits_mw: dict[str, float] = Field(default_factory=dict)


def default_constraints() -> StoredConstraints:
    return StoredConstraints()


def _finite_mw(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConstraintConfigError(f"{label} must be a finite number greater than 0 mW.")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ConstraintConfigError(f"{label} must be a finite number greater than 0 mW.")
    return round(number, 3)


class ConstraintStore:
    """JSON file under config/. Reads do not rewrite the file."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> StoredConstraints:
        if not self.path.is_file():
            return default_constraints()
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConstraintConfigError(
                "scheduling_constraints.json could not be parsed. It was not replaced."
            ) from exc
        except OSError as exc:
            raise ConstraintConfigError("scheduling_constraints.json could not be read.") from exc
        if not isinstance(payload, dict):
            raise ConstraintConfigError("scheduling_constraints.json must be a JSON object.")
        try:
            stored = StoredConstraints.model_validate(payload)
        except Exception as exc:
            raise ConstraintConfigError(
                "scheduling_constraints.json does not match the constraint schema. It was not replaced."
            ) from exc
        self._check_stored(stored)
        return stored

    def save(self, stored: StoredConstraints) -> None:
        self._check_stored(stored)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(stored.model_dump_json(indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.path)

    def _check_stored(self, stored: StoredConstraints) -> None:
        if stored.objective_id != "minimize_inventory_scheduling_makespan":
            raise ConstraintConfigError("The only supported objective is inventory scheduling makespan.")
        if stored.global_power_cap_status not in {"unset", "experimental_assumption", "user_entered"}:
            raise ConstraintConfigError("Power-cap status cannot be marked as a silicon limit.")
        if stored.global_power_cap_mw is None:
            if stored.global_power_cap_status != "unset":
                raise ConstraintConfigError("An unset power cap must use status 'unset'.")
        else:
            stored.global_power_cap_mw = _finite_mw(stored.global_power_cap_mw, "Global power cap")
            if stored.global_power_cap_status == "unset":
                raise ConstraintConfigError("A numeric power cap cannot have status 'unset'.")
        for zone_id, limit in list(stored.zone_limits_mw.items()):
            if not str(zone_id).strip():
                raise ConstraintConfigError("A zone limit is missing its zone id.")
            stored.zone_limits_mw[zone_id] = _finite_mw(limit, f"Zone limit {zone_id}")


def apply_power_cap(stored: StoredConstraints, value_mw: float | None, use_scenario: bool) -> StoredConstraints:
    if use_scenario and value_mw is not None:
        raise ConstraintConfigError("Choose either the experimental scenario or a numeric cap, not both.")
    updated = stored.model_copy(deep=True)
    if use_scenario:
        updated.global_power_cap_mw = EXPERIMENTAL_POWER_CAP_MW
        updated.global_power_cap_status = "experimental_assumption"
        updated.global_power_cap_origin = EXPERIMENTAL_POWER_CAP_ORIGIN
        return updated
    if value_mw is None:
        updated.global_power_cap_mw = None
        updated.global_power_cap_status = "unset"
        updated.global_power_cap_origin = None
        return updated
    updated.global_power_cap_mw = _finite_mw(value_mw, "Global power cap")
    updated.global_power_cap_status = "user_entered"
    updated.global_power_cap_origin = USER_ENTERED_ORIGIN
    return updated


def set_zone_limit(stored: StoredConstraints, zone_id: str, limit_mw: float, known_zones: set[str]) -> StoredConstraints:
    if zone_id not in known_zones:
        raise ConstraintConfigError(f"Unknown IR-drop zone: {zone_id}. No limit was stored.")
    updated = stored.model_copy(deep=True)
    updated.zone_limits_mw[zone_id] = _finite_mw(limit_mw, f"Zone limit {zone_id}")
    return updated


def clear_zone_limit(stored: StoredConstraints, zone_id: str, known_zones: set[str]) -> StoredConstraints:
    if zone_id not in known_zones:
        raise ConstraintConfigError(f"Unknown IR-drop zone: {zone_id}.")
    updated = stored.model_copy(deep=True)
    updated.zone_limits_mw.pop(zone_id, None)
    return updated


def _issue(code: str, severity: str, message: str) -> ValidationIssue:
    return ValidationIssue(code=code, severity=severity, message=message)  # type: ignore[arg-type]


def _bad_power_rows(memories: pd.DataFrame) -> list[str]:
    problems: list[str] = []
    if "test_power_mw" not in memories.columns:
        return ["test_power_mw is missing from memories.csv."]
    series = memories["test_power_mw"]
    for mem_id, value in zip(memories["mem_id"], series, strict=True):
        if value is None or (isinstance(value, float) and math.isnan(value)) or pd.isna(value):
            problems.append(f"{mem_id} has no test_power_mw.")
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            problems.append(f"{mem_id} has a non-numeric test_power_mw.")
            continue
        if not math.isfinite(number):
            problems.append(f"{mem_id} has a non-finite test_power_mw.")
        elif number < 0:
            problems.append(f"{mem_id} has negative test_power_mw ({number}).")
    return problems


def _bad_time_rows(memories: pd.DataFrame) -> list[str]:
    problems: list[str] = []
    if "march_ss_time_us" not in memories.columns:
        return ["march_ss_time_us is missing from memories.csv."]
    for mem_id, value in zip(memories["mem_id"], memories["march_ss_time_us"], strict=True):
        if pd.isna(value):
            problems.append(f"{mem_id} has no march_ss_time_us.")
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            problems.append(f"{mem_id} has a non-numeric march_ss_time_us.")
            continue
        if not math.isfinite(number) or number <= 0:
            problems.append(f"{mem_id} has march_ss_time_us {number}, which cannot define a session duration.")
    return problems


def validate_constraints(
    stored: StoredConstraints,
    memories: pd.DataFrame,
    memory_ids: list[str] | None = None,
) -> ValidationResult:
    issues: list[ValidationIssue] = []
    if memories["mem_id"].duplicated().any():
        duplicated = memories.loc[memories["mem_id"].duplicated(keep=False), "mem_id"].unique().tolist()
        issues.append(
            _issue(
                "duplicate_memory_ids",
                "error",
                "Inventory mem_id values repeat: " + ", ".join(map(str, duplicated[:10])),
            )
        )
    power_problems = _bad_power_rows(memories)
    if power_problems:
        preview = "; ".join(power_problems[:8])
        extra = len(power_problems) - 8
        if extra > 0:
            preview += f"; and {extra} more"
        issues.append(_issue("invalid_power_values", "error", preview))
    time_problems = _bad_time_rows(memories)
    if time_problems:
        issues.append(_issue("invalid_march_time", "error", "; ".join(time_problems[:8])))

    if memory_ids is not None:
        counts: dict[str, int] = {}
        for mem_id in memory_ids:
            counts[mem_id] = counts.get(mem_id, 0) + 1
        duplicates = sorted(mem_id for mem_id, count in counts.items() if count > 1)
        if duplicates:
            issues.append(
                _issue(
                    "duplicate_schedule_ids",
                    "error",
                    "Proposed memory list repeats: " + ", ".join(duplicates[:10]),
                )
            )
        inventory = set(memories["mem_id"].astype(str))
        unknown = sorted(set(counts) - inventory)
        missing = sorted(inventory - set(counts))
        if unknown:
            issues.append(
                _issue(
                    "unknown_memory_ids",
                    "error",
                    "Proposed memory list contains ids that are not in the inventory: " + ", ".join(unknown[:10]),
                )
            )
        if missing:
            issues.append(
                _issue(
                    "missing_memory_ids",
                    "error",
                    f"{len(missing)} inventory memories are omitted. First ids: " + ", ".join(missing[:10]),
                )
            )

    screen = "not_applicable"
    cap = stored.global_power_cap_mw
    if cap is None or stored.global_power_cap_status == "unset":
        issues.append(
            _issue(
                "power_cap_unset",
                "warning",
                "Global power cap is unset. Power-constrained feasibility is not claimed.",
            )
        )
    else:
        over = memories.loc[memories["test_power_mw"] > cap, "mem_id"].astype(str).tolist()
        if over:
            screen = "failed"
            issues.append(
                _issue(
                    "memory_exceeds_global_cap",
                    "error",
                    f"{len(over)} memories exceed the global cap of {cap} mW. "
                    "The cap was not raised. First ids: " + ", ".join(over[:10]),
                )
            )
        else:
            screen = "passed"
            issues.append(
                _issue(
                    "power_cap_experimental",
                    "warning",
                    f"Global cap {cap} mW is {stored.global_power_cap_status.replace('_', ' ')}. "
                    "No memory exceeds it alone. Concurrent session sums were not checked, and the cap "
                    "is not an approved silicon limit.",
                )
            )

    if stored.controller_constraint_enabled:
        blank = memories["controller_id"].isna() | (memories["controller_id"].astype(str).str.strip() == "")
        if bool(blank.any()):
            issues.append(
                _issue(
                    "missing_controller_id",
                    "error",
                    f"{int(blank.sum())} memories have no controller_id while the controller constraint is enabled.",
                )
            )
        issues.append(
            _issue(
                "controller_rule_unconfirmed",
                "warning",
                "The one-memory-per-controller rule is enabled as an experimental assumption. "
                "Hardware architecture has not confirmed it.",
            )
        )
    else:
        issues.append(
            _issue(
                "controller_rule_disabled",
                "warning",
                "The controller constraint is disabled. Sessions are not required to separate controllers.",
            )
        )

    known_zones = set(memories["irdrop_zone"].astype(str))
    for zone_id in stored.zone_limits_mw:
        if zone_id not in known_zones:
            issues.append(
                _issue(
                    "unknown_zone_limit",
                    "error",
                    f"Zone limit {zone_id} does not match an irdrop_zone in the inventory.",
                )
            )
    unset_zones = sorted(known_zones - set(stored.zone_limits_mw))
    if unset_zones:
        issues.append(
            _issue(
                "zone_limits_unset",
                "warning",
                f"{len(unset_zones)} IR-drop zones have no power limit and are unvalidated: " + ", ".join(unset_zones),
            )
        )
    for zone_id, limit in stored.zone_limits_mw.items():
        members = memories.loc[memories["irdrop_zone"].astype(str) == zone_id]
        over = members.loc[members["test_power_mw"] > limit, "mem_id"].astype(str).tolist()
        if over:
            issues.append(
                _issue(
                    "memory_exceeds_zone_limit",
                    "error",
                    f"{len(over)} memories in {zone_id} exceed the zone limit of {limit} mW. "
                    "First ids: " + ", ".join(over[:10]),
                )
            )

    errors = [item for item in issues if item.severity == "error"]
    if errors:
        status = "invalid"
    elif cap is None:
        status = "power_feasibility_not_claimed"
    else:
        status = "experimental"
    return ValidationResult(
        status=status,  # type: ignore[arg-type]
        production_ready=False,
        optimizer_ran=False,
        power_constrained_feasibility_claimed=False,
        single_memory_power_screen=screen,  # type: ignore[arg-type]
        issues=issues,
    )


def _zones(memories: pd.DataFrame, stored: StoredConstraints) -> list[ZoneReport]:
    reports: list[ZoneReport] = []
    for zone_id, group in memories.groupby(memories["irdrop_zone"].astype(str), sort=True):
        limit = stored.zone_limits_mw.get(str(zone_id))
        max_power = float(group["test_power_mw"].max())
        if limit is None:
            validation = "unvalidated"
            limit_status = "unset"
        elif max_power > limit:
            validation = "infeasible"
            limit_status = "user_entered"
        else:
            validation = "single_memory_screen_passed"
            limit_status = "user_entered"
        memories_in_zone = [
            ZoneMemory(
                mem_id=str(row.mem_id),
                test_power_mw=json_number(row.test_power_mw, 3),
                controller_id=str(row.controller_id),
                march_ss_time_us=json_number(row.march_ss_time_us, 2),
            )
            for row in group.sort_values("mem_id").itertuples(index=False)
        ]
        reports.append(
            ZoneReport(
                zone_id=str(zone_id),
                memory_count=int(len(group)),
                power_sum_mw=json_number(group["test_power_mw"].sum(), 3),
                max_memory_power_mw=json_number(max_power, 3),
                limit_mw=limit,
                limit_status=limit_status,  # type: ignore[arg-type]
                validation=validation,  # type: ignore[arg-type]
                memories=memories_in_zone,
            )
        )
    return reports


def _baselines(bundle: DatasetBundle) -> list[BaselineMetric]:
    memories, dies = bundle.memories, bundle.dies
    serial_ms = float(memories["march_ss_time_us"].sum()) / 1000.0
    return [
        BaselineMetric(
            id="inventory-serial-march",
            label="Serial inventory March SS time",
            value=json_number(serial_ms, 3),
            unit="ms",
            kind="dataset_fact",
            description="Sum of march_ss_time_us converted to milliseconds. Every memory runs alone. This is not a schedule makespan.",
        ),
        BaselineMetric(
            id="die-mean-march",
            label="Mean die-level March time",
            value=json_number(float(dies["t_march_ms"].mean()), 3),
            unit="ms",
            kind="dataset_fact",
            description="Mean of t_march_ms. A different quantity from inventory March SS time.",
        ),
        BaselineMetric(
            id="die-mean-total",
            label="Mean die-level total baseline time",
            value=json_number(float(dies["t_total_baseline_ms"].mean()), 3),
            unit="ms",
            kind="dataset_fact",
            description="Mean of t_total_baseline_ms. Includes March, retention, repair, and setup. Not an inventory makespan.",
        ),
        BaselineMetric(
            id="inventory-makespan",
            label="Inventory scheduling makespan",
            value=None,
            unit="ms",
            kind="not_calculated",
            description="Sum of per-session maxima of march_ss_time_us. No schedule has been built, so this value is not calculated.",
        ),
    ]


def build_sheet(stored: StoredConstraints, bundle: DatasetBundle, path: Path, memory_ids: list[str] | None = None) -> ConstraintSheet:
    validation = validate_constraints(stored, bundle.memories, memory_ids)
    cap_status = stored.global_power_cap_status
    if cap_status not in {"unset", "experimental_assumption", "user_entered"}:
        cap_status = "unset"
    assumptions = [
        "Inventory scheduling makespan is the objective. It is not complete production test time.",
        EXPERIMENTAL_POWER_CAP_ORIGIN,
        "At most one memory per serial controller in a session is an experimental assumption until hardware confirms it.",
        "IR-drop zone labels come from the inventory. Per-zone limits do not. Unset zones stay unvalidated.",
    ]
    warnings = [item.message for item in validation.issues if item.severity == "warning"]
    return ConstraintSheet(
        config_file="config/scheduling_constraints.json",
        config_file_present=path.is_file(),
        objective=ObjectiveDefinition(
            id="minimize_inventory_scheduling_makespan",
            statement="Minimize inventory scheduling makespan.",
            session_duration="Session duration = maximum march_ss_time_us among memories in that session.",
            total_time="Total scheduling time = sum of session durations.",
            not_the_same_as=[
                "Mean die-level March time (t_march_ms).",
                "Mean die-level total baseline time (t_total_baseline_ms).",
                "Serial inventory March SS time, which is the sum of march_ss_time_us with no concurrency.",
            ],
        ),
        baselines=_baselines(bundle),
        global_power_cap=PowerCapState(
            value_mw=stored.global_power_cap_mw,
            status=cap_status,  # type: ignore[arg-type]
            origin=stored.global_power_cap_origin,
            silicon_limit=False,
        ),
        experimental_power_scenario=ExperimentalScenario(
            id="validation_script_8_percent",
            value_mw=EXPERIMENTAL_POWER_CAP_MW,
            status="experimental_assumption",
            origin=EXPERIMENTAL_POWER_CAP_ORIGIN,
            applied=stored.global_power_cap_mw is not None
            and round(stored.global_power_cap_mw, 3) == EXPERIMENTAL_POWER_CAP_MW
            and stored.global_power_cap_status == "experimental_assumption",
        ),
        controller_constraint=ControllerConstraintState(
            enabled=stored.controller_constraint_enabled,
            rule=CONTROLLER_RULE,
            status="experimental_assumption",
            hardware_confirmed=False,
            description="At most one memory per serial controller in a session.",
        ),
        zones=_zones(bundle.memories, stored),
        scheduling_rules=list(SCHEDULING_RULES),
        validation=validation,
        assumptions=assumptions,
        warnings=warnings,
        optimizer_implemented=True,
    )
