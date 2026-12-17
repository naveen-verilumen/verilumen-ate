"""Pydantic response schemas for the Historical STIL Ranking Dashboard API."""

from typing import List, Optional
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    agent: str = "stil_prioritization"
    dataset_root: str


class RankedEntitySchema(BaseModel):
    entity_id: str
    entity_type: str
    executions: int
    passes: int
    failures: int
    raw_failure_rate: float
    smoothed_failure_rate: float
    rank: int


class RankingResponse(BaseModel):
    execution_mode: str
    dies_included: int
    alpha: float
    beta: float
    total_items: int
    items: List[RankedEntitySchema]


class DieSummarySchema(BaseModel):
    die_id: str
    execution_mode: str
    overall_result: str
    executed_patterns: int
    pass_count: int
    fail_count: int
    unknown_count: int
    first_failing_pattern: Optional[str]
    total_execution_time_s: float


class DieSummaryResponse(BaseModel):
    execution_mode: str
    total_dies: int
    dies: List[DieSummarySchema]
