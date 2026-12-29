"""Additive Pydantic schemas for Phase 5 Optional Cycle-Level Power Analysis."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.pmic_cycle_aggregation import CycleAggregatedPowerReport
from app.schemas.pmic_scheduling import PMICScheduleResponse


class CyclePowerAnalysisRequest(BaseModel):
    scenario_id: str | None = Field(
        default=None,
        description="Canonical PMIC scenario ID (e.g. 'sensitivity_moderate').",
    )
    power_limit_mw: float | None = Field(
        default=None,
        description="Optional explicit global power limit in mW (creates isolated custom scenario).",
    )
    global_power_cap_mw: float | None = Field(
        default=None,
        description="Optional alias for explicit global power limit in mW.",
    )
    supply_power_caps_mw: dict[str, float] | None = Field(
        default=None,
        description="Optional per-supply power limits in mW.",
    )
    controller_power_caps_mw: dict[str, float] | None = Field(
        default=None,
        description="Deprecated optional per-controller power limits in mW.",
    )
    power_limit_mode: str = Field(
        default="active",
        description="Global power limit mode: 'active' (default) or 'total' (active + leakage).",
    )
    algorithm: str = Field(
        default="cpsat",
        description="Scheduling algorithm ('cpsat', 'first_fit_decreasing', 'longest_processing_time', 'first_fit', 'serial').",
    )
    timeout_s: float = Field(default=10.0, ge=0.5, le=60.0)
    march_algorithm: str = Field(
        default="MARCH_SS",
        description="March algorithm for cycle-level expansion (currently only 'MARCH_SS' is modeled).",
    )
    include_intervals: bool = Field(
        default=False,
        description="Opt-in flag to include full piecewise-constant interval timeline.",
    )
    schedule: PMICScheduleResponse | None = Field(
        default=None,
        description="Completed schedule from a prior scheduling run; when supplied, cycle-level power analysis reuses it directly without rerunning scheduling.",
    )


class CyclePowerAnalysisResponse(BaseModel):
    algorithm: str
    scenario_id: str
    scenario_label: str
    march_algorithm: str
    is_feasible: bool
    feasibility_status: str
    solver_status: str
    rejection_reason: str | None = None
    total_makespan_ms: float
    session_count: int
    peak_session_power_mw: float
    cycle_analysis: CycleAggregatedPowerReport | None = None
    is_synthetic: bool = True
    march_ss_limitation: str
    provenance: str = "SYNTHETIC_OPT_IN_CYCLE_LEVEL_POWER_ANALYSIS"
    silicon_disclaimer: str
