"""Response models for the MBIST-failing die report."""

from pydantic import BaseModel, Field


class LotCount(BaseModel):
    lot: str
    mbist_fail_count: int
    share_percent: float


class MbistFailureRecord(BaseModel):
    die_id: str
    lot: str
    wafer: str
    site: str
    x: float | None
    y: float | None
    result: str
    first_fail: str
    blocks_failed: str
    mbist_time_ms: str
    other_failing_blocks: list[str] = Field(default_factory=list)
    failing_memory: str
    failure_address: str
    failure_bit: str
    fault_classification: str
    memory_level_diagnostic: str


class MbistFailureSummary(BaseModel):
    source_file: str
    source_notice: str
    mbist_failing_dies: int
    distinct_lots: int
    distinct_wafers: int
    distinct_sites: int
    identified_failing_memories: int


class MbistFailureReport(BaseModel):
    summary: MbistFailureSummary
    records: list[MbistFailureRecord]
    lots: list[LotCount]
