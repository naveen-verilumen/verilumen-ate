from typing import Any, Literal

from pydantic import BaseModel, Field


class ChartPoint(BaseModel):
    name: str
    value: float


class ChartSpec(BaseModel):
    id: str
    title: str
    unit: str
    note: str
    points: list[ChartPoint]
    average: float | None = None
    median: float | None = None
    maximum: float | None = None


class NumericSummary(BaseModel):
    count: int
    mean: float
    std: float
    minimum: float
    median: float
    maximum: float


class CategoryCount(BaseModel):
    name: str
    count: int


class ColumnInfo(BaseModel):
    name: str
    dtype: str
    missing: int
    unique: int
    description: str
    numeric: NumericSummary | None = None
    categories: list[CategoryCount] | None = None


class KeyCheck(BaseModel):
    name: str
    status: Literal["pass", "warn", "fail"]
    detail: str


class FileOverview(BaseModel):
    file_name: str
    row_count: int
    column_count: int
    missing_cells: int
    duplicate_rows: int
    description: str


class DatasetSummary(BaseModel):
    synthetic_notice: str
    files: list[FileOverview]
    validation_status: Literal["pass", "warn", "fail"]


class TableSummary(BaseModel):
    file_name: str
    description: str
    synthetic_notice: str
    row_count: int
    column_count: int
    missing_cells: int
    duplicate_rows: int
    columns: list[ColumnInfo]
    distributions: list[ChartSpec]
    keys: list[KeyCheck]
    notes: list[str]
    sample_rows: list[dict[str, Any]]


class MemoryInventoryRecord(BaseModel):
    """Configuration fields for one memories.csv row. Absent cells stay null."""

    mem_id: str
    mem_type: str | None = None
    words: int | None = None
    width_bits: int | None = None
    ports: int | None = None
    test_clock_mhz: float | None = None


class QualityCheck(BaseModel):
    id: str
    name: str
    status: Literal["pass", "warn", "fail"]
    expected: str | None = None
    actual: str
    detail: str


class ValidationReport(BaseModel):
    status: Literal["pass", "warn", "fail"]
    passed: int
    warnings: int
    failures: int
    synthetic_notice: str
    checks: list[QualityCheck]


class TimeQuantity(BaseModel):
    id: str
    label: str
    description: str
    value: float
    unit: str


class DashboardOverview(BaseModel):
    synthetic_notice: str
    memory_count: int
    die_count: int
    fault_event_count: int
    lot_count: int
    wafer_count: int
    controller_count: int
    validation_status: Literal["pass", "warn", "fail"]
    validation_warnings: int
    validation_failures: int
    attention: list[str]
    time_quantities: list[TimeQuantity]
    distributions: list[ChartSpec]
    limitations: list[str]
    optimization_executed: bool = False
    mbist_failing_dies: int = Field(21, description="Count of dies failing ATE MBIST in source datalog")
    mbist_passing_dies: int = Field(2979, description="Count of dies passing ATE MBIST in source datalog")
    mbist_die_fail_rate_pct: float = Field(0.70, description="Percentage of dies failing ATE MBIST (21 / 3,000 * 100)")
    fault_events_status: str | None = Field(
        default="UNAVAILABLE_IN_TESTER_DATALOG",
        description="Explicit notice explaining per-memory fault events were not logged in ATE datalog",
    )


class EvidenceItem(BaseModel):
    label: str
    value: str
    kind: Literal["calculated", "documented", "unavailable", "limitation"]


class SupportField(BaseModel):
    table: str
    column: str
    present: bool
    role: str
    note: str


class DisplayFlag(BaseModel):
    label: str
    value: str


class TechniqueProfile(BaseModel):
    id: str
    title: str
    status: Literal["not_run", "descriptive_only", "blocked"]
    status_label: str
    objective: str
    why: str
    rule_applied: str
    result_summary: str
    baseline_comparison: str
    constraint_status: str
    recommendation: str
    schedule_produced: bool = False
    pruning_recommended: bool = False
    model_trained: bool = False
    power_cap_mw: float | None = None
    claimed_time_reduction_percent: float | None = None
    march_ss_forced_true: bool | None = None
    bira_records_present: bool = False
    bisr_records_present: bool = False
    flags: list[DisplayFlag] = Field(default_factory=list)
    evidence: list[EvidenceItem]
    fields: list[SupportField]
    charts: list[ChartSpec]
    assumptions: list[str]
    limitations: list[str]


class ReadinessRow(BaseModel):
    technique: str
    status: str
    data_used: str
    result_calculated: str
    blocking_gap: str
    claimed_time_reduction_percent: float | None = None


class ReportComparison(BaseModel):
    synthetic_notice: str
    note: str
    optimization_executed: bool = False
    rows: list[ReadinessRow]
    time_quantities: list[TimeQuantity]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str = "mbist-optimizer"
    dataset_loaded: bool
    files: list[str]
    detail: str | None = None


class MarchTraversalCounts(BaseModel):
    ascending: int
    descending: int
    either: int
    full: int


class MarchAlgorithmTiming(BaseModel):
    algorithm_id: str
    name: str
    logical_operations_expression: str
    logical_operations_per_address: int
    reads_expression: str
    writes_expression: str
    reads_per_address: int
    writes_per_address: int
    per_background: bool
    traversals: MarchTraversalCounts
    timing_status: Literal["blocked", "verified_for_this_project"]
    timing_status_label: str
    cycle_equation: str | None = None
    execution_time_equation: str | None = None
    execution_time_available: bool


class MarchMemoryAlgorithmResult(BaseModel):
    algorithm_id: str
    logical_operations: int
    reads: int
    writes: int
    cycles: int | None = None
    execution_time_us: float | None = None
    timing_status: Literal["blocked", "verified_for_this_project"]


class MarchMemoryTimingExample(BaseModel):
    mem_id: str
    mem_type: str
    words: int
    width_bits: int
    ports: int
    test_clock_mhz: float
    algorithms: list[MarchMemoryAlgorithmResult]


class MarchTimingCatalog(BaseModel):
    algorithms: list[MarchAlgorithmTiming]
    rows_checked: int
    rows_matched: int
    max_abs_time_error_us: float
    width_changes_cycle_count: bool
    examples: list[MarchMemoryTimingExample]
    limitations: list[str]


class MarchSelectionRequest(BaseModel):
    words: int = Field(ge=1)
    width_bits: int = Field(ge=1)
    ports: int = Field(ge=1)
    test_clock_mhz: float = Field(gt=0)
    required_fault_instances: list[str] = Field(min_length=1)
    required_fault_types: list[str] = Field(default_factory=list)
    mem_id: str | None = None
    mem_type: str | None = None


class MarchSelectionCandidate(BaseModel):
    algorithm_name: str
    detection_complete: bool
    timing_status: Literal["blocked", "verified_for_this_project"]
    logical_operations: int
    logical_operations_role: Literal["count"] = "count"
    execution_time_us: float | None = None


class MarchSelectionEvidence(BaseModel):
    fault_id: str
    algorithm_name: str
    simulation_status: Literal["DETECTED", "NOT_DETECTED", "UNSUPPORTED", "UNKNOWN"]
    trace_reference: str | None = None
    sequence_support: str | None = None
    evidence_note: str | None = None


class MarchSelectionTiming(BaseModel):
    algorithm_name: str
    timing_status: Literal["blocked", "verified_for_this_project"]
    execution_time_equation: str | None = None
    execution_time_us: float | None = None


class MarchSelectionRejection(BaseModel):
    algorithm_name: str
    reason: Literal["NOT_DETECTED", "UNSUPPORTED", "TIME_NOT_COMPARABLE", "TIME_BLOCKED"]


class MarchSelectionResult(BaseModel):
    selection_status: Literal[
        "ELIGIBLE",
        "CONDITIONALLY_ELIGIBLE",
        "INSUFFICIENT_EVIDENCE",
        "UNSUPPORTED_CONFIGURATION",
        "NO_VALID_CANDIDATE",
    ]
    selected_algorithm: str | None = None
    candidates: list[MarchSelectionCandidate]
    detection_evidence: list[MarchSelectionEvidence]
    timing_availability: list[MarchSelectionTiming]
    rejected_candidates: list[MarchSelectionRejection]
    unsupported_requirements: list[str]
    explanation: str
    mem_id: str | None = None
    mem_type: str | None = None
