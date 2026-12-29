"""Additive Pydantic schemas for Phase 4 Cycle-Level Power Aggregation.

Combines Phase 2 time-resolved schedule power intervals with Phase 3 cycle
timelines using existing power values only. All outputs are synthetic.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ActiveMemoryCycleSnapshot(BaseModel):
    memory_id: str
    controller_id: str
    power_domain_id: str
    march_algorithm: str
    local_cycle_index: int
    operation: str
    active_power_mw: float
    voltage_nominal_v: float
    current_ma: float


class AggregatedCycleInterval(BaseModel):
    interval_index: int
    session_index: int
    start_us: float
    end_us: float
    duration_us: float
    aligned_start_tick: int
    aligned_end_tick: int
    aligned_tick_count: int
    active_power_mw: float
    idle_leakage_power_mw: float
    total_power_mw: float
    active_current_ma: float
    total_current_ma: float
    per_memory_power_mw: dict[str, float] = Field(default_factory=dict)
    per_controller_power_mw: dict[str, float] = Field(default_factory=dict)
    per_domain_power_mw: dict[str, float] = Field(default_factory=dict)
    active_cycle_snapshots: list[ActiveMemoryCycleSnapshot] = Field(default_factory=list)


class CycleAggregatedPowerReport(BaseModel):
    algorithm: str
    march_algorithm: str
    scenario_id: str
    scenario_label: str
    aligned_grid_mhz: float
    aligned_tick_us: float
    total_makespan_us: float
    total_makespan_ms: float
    total_aligned_ticks: int
    interval_count: int
    peak_active_power_mw: float
    peak_total_power_mw: float
    peak_active_current_ma: float
    peak_total_current_ma: float
    peak_timestamp_us: float
    peak_aligned_tick: int
    peak_session_index: int
    peak_interval_index: int
    peak_active_memories: list[ActiveMemoryCycleSnapshot] = Field(default_factory=list)
    time_weighted_avg_active_power_mw: float
    time_weighted_avg_total_power_mw: float
    total_active_energy_uj: float
    total_leakage_energy_uj: float
    total_energy_uj: float
    per_memory_active_energy_uj: dict[str, float] = Field(default_factory=dict)
    per_controller_peak_power_mw: dict[str, float] = Field(default_factory=dict)
    per_controller_avg_power_mw: dict[str, float] = Field(default_factory=dict)
    per_domain_peak_power_mw: dict[str, float] = Field(default_factory=dict)
    per_domain_avg_power_mw: dict[str, float] = Field(default_factory=dict)
    timeline_aligned: bool
    intervals: list[AggregatedCycleInterval] = Field(default_factory=list)
    is_synthetic: bool = True
    provenance: str = "SYNTHETIC_PHASE4_CYCLE_POWER_AGGREGATION_EXISTING_VALUES_ONLY"
    silicon_disclaimer: str
