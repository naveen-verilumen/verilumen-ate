"""Additive Pydantic schemas for Phase 2 Time-Resolved MBIST Power Evaluation.

All values are derived strictly from existing synthetic PMIC-7A durations,
active_power_mw, and leakage_power_mw. No physical silicon measurements are claimed.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class MemoryPowerProfileEntry(BaseModel):
    memory_id: str
    controller_id: str
    power_domain_id: str
    active_power_mw: float
    leakage_power_mw: float
    voltage_nominal_v: float
    provenance: str = "SYNTHETIC_POWER_PROFILE_CSV"


class TimePowerInterval(BaseModel):
    interval_index: int
    session_index: int
    start_us: float
    end_us: float
    duration_us: float
    active_memory_ids: list[str] = Field(default_factory=list)
    idle_memory_ids: list[str] = Field(default_factory=list)
    active_power_mw: float
    idle_leakage_power_mw: float
    total_power_mw: float
    per_memory_power_mw: dict[str, float] = Field(default_factory=dict)
    per_controller_power_mw: dict[str, float] = Field(default_factory=dict)
    per_controller_active_power_mw: dict[str, float] = Field(default_factory=dict)
    per_domain_power_mw: dict[str, float] = Field(default_factory=dict)


class TimeResolvedPowerEvaluation(BaseModel):
    algorithm: str
    scenario_id: str
    scenario_label: str
    total_makespan_us: float
    total_makespan_ms: float
    interval_count: int
    peak_active_power_mw: float
    peak_total_power_mw: float
    time_weighted_avg_active_power_mw: float
    time_weighted_avg_total_power_mw: float
    total_active_energy_uj: float
    total_leakage_energy_uj: float
    total_energy_uj: float
    per_controller_peak_power_mw: dict[str, float] = Field(default_factory=dict)
    per_controller_avg_power_mw: dict[str, float] = Field(default_factory=dict)
    intervals: list[TimePowerInterval] = Field(default_factory=list)
    is_synthetic: bool = True
    provenance: str = "SYNTHETIC_TIME_RESOLVED_MODEL_NO_NEW_POWER_ASSUMPTIONS"
    silicon_disclaimer: str
