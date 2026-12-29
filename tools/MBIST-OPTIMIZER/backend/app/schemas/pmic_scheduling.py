"""Pydantic schemas for the PMIC-7A power-aware scheduling API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PMICScenarioConfigResponse(BaseModel):
    scenario_id: str
    scenario_label: str
    description: str
    global_power_cap_mw: float | None
    domain_power_caps_mw: dict[str, float]
    controller_exclusivity: bool = True
    max_sessions: int = 24
    is_modeled_scenario: bool = True
    power_limit_mode: str = "active"
    supply_power_caps_mw: dict[str, float] = Field(default_factory=dict)
    controller_power_caps_mw: dict[str, float] = Field(default_factory=dict)


class PMICAlgorithmInfo(BaseModel):
    id: str
    code: str
    name: str
    algorithm_type: str  # "exact_optimizer", "heuristic", "baseline"
    description: str


class PMICSessionResponse(BaseModel):
    session_index: int
    memory_ids: list[str] = Field(default_factory=list)
    controller_ids: list[str] = Field(default_factory=list)
    power_domains: list[str] = Field(default_factory=list)
    memory_powers_mw: list[float] = Field(default_factory=list)
    memory_durations_us: list[float] = Field(default_factory=list)
    duration_ms: float
    duration_us: float
    total_power_mw: float
    global_headroom_mw: float | None = None
    domain_power_mw: dict[str, float] = Field(default_factory=dict)
    domain_headroom_mw: dict[str, float] = Field(default_factory=dict)


class PMICConstraintValidationResponse(BaseModel):
    is_valid: bool
    complete_coverage: bool
    zero_omissions: bool
    zero_duplicates: bool
    controller_exclusivity_satisfied: bool
    global_power_satisfied: bool
    domain_power_satisfied: bool
    supply_power_satisfied: bool = True
    controller_power_satisfied: bool = True
    violations: list[str] = Field(default_factory=list)


class PMICScheduleResponse(BaseModel):
    algorithm: str
    algorithm_type: str  # "exact_optimizer", "heuristic", "baseline"
    scenario_id: str
    scenario_label: str
    feasibility_status: str  # "OPTIMAL", "FEASIBLE", "INFEASIBLE", "TIMEOUT"
    solver_status: str       # "OPTIMAL", "FEASIBLE", "INFEASIBLE", "NOT_APPLICABLE", "TIMEOUT"
    optimality_claim: str
    rejection_reason: str | None = None
    session_count: int
    total_makespan_ms: float
    total_makespan_us: float
    peak_power_mw: float  # max(session.total_power_mw for session in sessions)
    sessions: list[PMICSessionResponse] = Field(default_factory=list)
    validation: PMICConstraintValidationResponse
    optimization_runtime_s: float
    theoretical_asynch_lower_bound_ms: float
    theoretical_serial_baseline_ms: float
    time_savings_vs_serial_pct: float
    power_headroom_mw: float | None = None
    power_limit_mode: str = "active"
    peak_total_power_mw: float | None = None
    supply_power_headroom_mw: dict[str, float] = Field(default_factory=dict)
    supply_peak_active_power_mw: dict[str, float] = Field(default_factory=dict)
    supply_peak_total_power_mw: dict[str, float] = Field(default_factory=dict)
    controller_power_headroom_mw: dict[str, float] = Field(default_factory=dict)
    controller_allocation_summary: dict[str, int] = Field(default_factory=dict)
    silicon_disclaimer: str


class PMICOptimizeRequest(BaseModel):
    scenario_id: str | None = "nominal_unconstrained"
    power_limit_mw: float | None = None
    global_power_cap_mw: float | None = None
    supply_power_caps_mw: dict[str, float] | None = None
    controller_power_caps_mw: dict[str, float] | None = None
    power_limit_mode: str = "active"
    algorithm: str = "cpsat"
    timeout_s: float = 10.0


class PMICRecommendRequest(BaseModel):
    power_limit_mw: float | None = Field(default=None, gt=0, description="Explicit user-specified global power limit in mW (must be positive).")
    global_power_cap_mw: float | None = Field(default=None, gt=0, description="Optional alias for global power limit in mW.")
    supply_power_caps_mw: dict[str, float] | None = Field(
        default=None,
        description="Optional per-supply power limits in mW keyed by dynamically discovered power_domain_id.",
    )
    controller_power_caps_mw: dict[str, float] | None = Field(
        default=None,
        description="Deprecated optional per-controller power limits in mW.",
    )
    power_limit_mode: str = Field(
        default="active",
        description="Global power limit mode: 'active' (default, active MBIST power only) or 'total' (active + chip leakage).",
    )


class PMICComparisonItem(BaseModel):
    algorithm: str
    algorithm_code: str
    algorithm_type: str
    makespan_ms: float
    makespan_us: float
    session_count: int
    peak_power_mw: float
    time_savings_vs_serial_pct: float
    feasibility_status: str
    solver_status: str
    rejection_reason: str | None = None
    is_valid: bool
    complete_coverage: bool
    controller_exclusivity_satisfied: bool
    global_power_satisfied: bool
    domain_power_satisfied: bool
    supply_power_satisfied: bool = True
    controller_power_satisfied: bool = True
    violations: list[str] = Field(default_factory=list)
    optimization_runtime_s: float
    sessions: list[PMICSessionResponse] = Field(default_factory=list)


class PMICComparisonResponse(BaseModel):
    scenario: PMICScenarioConfigResponse
    serial_baseline_ms: float
    algorithms: list[PMICComparisonItem]
    best_feasible_algorithm: str | None = None
    tied_best_algorithms: list[str] = Field(default_factory=list)
    recommendation_reason: str | None = None
    silicon_disclaimer: str


class PMICRecommendResponse(BaseModel):
    power_limit_mw: float | None = None
    power_limit_mode: str = "active"
    is_feasible: bool
    feasibility_status: str
    solver_status: str
    winning_algorithm: str
    winning_algorithm_code: str
    winning_algorithm_type: str
    total_makespan_ms: float
    peak_power_mw: float
    peak_total_power_mw: float | None = None
    power_headroom_mw: float | None = None
    supply_power_headroom_mw: dict[str, float] = Field(default_factory=dict)
    supply_peak_active_power_mw: dict[str, float] = Field(default_factory=dict)
    supply_peak_total_power_mw: dict[str, float] = Field(default_factory=dict)
    controller_power_headroom_mw: dict[str, float] = Field(default_factory=dict)
    time_savings_vs_serial_pct: float
    session_count: int
    optimality_claim: str
    recommendation_reason: str | None = None
    tied_best_algorithms: list[str] = Field(default_factory=list)
    rejection_reason: str | None = None
    controller_allocation_summary: dict[str, int] = Field(default_factory=dict)
    recommended_schedule: PMICScheduleResponse | None = None
    comparison: PMICComparisonResponse | None = None
    silicon_disclaimer: str

