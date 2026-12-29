"""Additive Pydantic schemas for Phase 3 Cycle-Level MBIST Data Generator.

Records reuse existing March sequences, timing calculations, and memory power
profiles only. No read/write-specific power values are invented.
"""

from __future__ import annotations

from pydantic import BaseModel


class CycleOperationRecord(BaseModel):
    memory_id: str
    controller_id: str
    power_domain_id: str
    march_algorithm: str
    background_index: int
    port_index: int
    march_element_index: int
    address: int
    operation: str
    cycle_index: int
    timestamp_us: float
    cycle_duration_us: float
    active_power_mw: float
    leakage_power_mw: float
    voltage_nominal_v: float
    is_synthetic: bool = True
    provenance: str = "SYNTHETIC_CYCLE_LEVEL_SEQUENCE_EXPANSION_EXISTING_POWER_ONLY"


class MemoryCycleTraceSummary(BaseModel):
    memory_id: str
    controller_id: str
    power_domain_id: str
    march_algorithm: str
    test_clock_mhz: float
    words: int
    test_ports: int
    backgrounds: int
    ops_per_address: int
    total_cycles: int
    read_count: int
    write_count: int
    total_duration_us: float
    active_power_mw: float
    leakage_power_mw: float
    voltage_nominal_v: float
    is_synthetic: bool = True
    provenance: str = "SYNTHETIC_CYCLE_LEVEL_SEQUENCE_EXPANSION_EXISTING_POWER_ONLY"
    silicon_disclaimer: str


class CycleDatasetSummary(BaseModel):
    march_algorithm: str
    memory_count: int
    total_cycles: int
    total_duration_us: float
    memory_summaries: list[MemoryCycleTraceSummary]
    is_synthetic: bool = True
    provenance: str = "SYNTHETIC_CYCLE_LEVEL_SEQUENCE_EXPANSION_EXISTING_POWER_ONLY"
    silicon_disclaimer: str
