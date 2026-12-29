from typing import Literal

from pydantic import BaseModel, Field


class ObjectiveDefinition(BaseModel):
    id: Literal["minimize_inventory_scheduling_makespan"]
    statement: str
    session_duration: str
    total_time: str
    not_the_same_as: list[str]


class BaselineMetric(BaseModel):
    id: str
    label: str
    value: float | None
    unit: str
    kind: Literal["dataset_fact", "not_calculated"]
    description: str


class ExperimentalScenario(BaseModel):
    id: str
    value_mw: float
    status: Literal["experimental_assumption"]
    origin: str
    applied: bool


class PowerCapState(BaseModel):
    value_mw: float | None
    status: Literal["unset", "experimental_assumption", "user_entered"]
    origin: str | None
    silicon_limit: bool = False


class ControllerConstraintState(BaseModel):
    enabled: bool
    rule: Literal["at_most_one_memory_per_serial_controller_per_session"]
    status: Literal["experimental_assumption"]
    hardware_confirmed: bool = False
    description: str


class ZoneMemory(BaseModel):
    mem_id: str
    test_power_mw: float
    controller_id: str
    march_ss_time_us: float


class ZoneReport(BaseModel):
    zone_id: str
    memory_count: int
    power_sum_mw: float
    max_memory_power_mw: float
    limit_mw: float | None
    limit_status: Literal["unset", "user_entered"]
    validation: Literal["unvalidated", "single_memory_screen_passed", "infeasible"]
    memories: list[ZoneMemory]


class ValidationIssue(BaseModel):
    code: str
    severity: Literal["error", "warning"]
    message: str


class ValidationResult(BaseModel):
    status: Literal["invalid", "power_feasibility_not_claimed", "experimental"]
    production_ready: bool = False
    optimizer_ran: bool = False
    power_constrained_feasibility_claimed: bool = False
    single_memory_power_screen: Literal["not_applicable", "passed", "failed"]
    issues: list[ValidationIssue]


class ConstraintSheet(BaseModel):
    config_file: str
    config_file_present: bool
    objective: ObjectiveDefinition
    baselines: list[BaselineMetric]
    global_power_cap: PowerCapState
    experimental_power_scenario: ExperimentalScenario
    controller_constraint: ControllerConstraintState
    zones: list[ZoneReport]
    scheduling_rules: list[str]
    validation: ValidationResult
    assumptions: list[str]
    warnings: list[str]
    optimizer_implemented: bool = False


class PowerCapUpdate(BaseModel):
    value_mw: float | None = None
    use_experimental_scenario: bool = False


class ControllerUpdate(BaseModel):
    enabled: bool


class ZoneLimitUpdate(BaseModel):
    limit_mw: float = Field(description="User-entered zone limit in milliwatts. Not a silicon default.")


class ValidateRequest(BaseModel):
    memory_ids: list[str] | None = None
    global_power_cap_mw: float | None = None
    power_cap_unset: bool = False
    use_experimental_scenario: bool = False
    controller_constraint_enabled: bool | None = None
    zone_limits_mw: dict[str, float | None] | None = None
