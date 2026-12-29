"""Response models for the experimental injected MBIST event report."""

from pydantic import BaseModel, Field


class ExperimentalMbistSummary(BaseModel):
    injected_events: int
    represented_dies: int
    represented_memories: int
    represented_fault_classes: int


class ExperimentalMbistEvent(BaseModel):
    event_id: str
    dataset_version: str
    die_id: str
    lot_id: str
    wafer_id: int
    site: int
    source_die_x: int
    source_die_y: int
    original_result: str
    original_first_fail: str
    original_blocks_failed: int
    original_mbist_fail: int
    memory_id: str
    memory_type: str
    bitcell: str
    words: int
    word_width: int
    ports: int
    fault_id: str
    fault_class: str
    fault_name: str
    fault_tier: str
    simulator_primitive_support: str
    memory_config_compatibility: str
    physical_silicon_qualification: str
    failure_address: int
    failing_bit: int
    bit_location: str
    injected_aggressor_address: int | None = None
    march_algorithm: str
    march_algorithm_name: str
    march_qualification_status: str
    march_operation: str
    march_element_index: int
    expected_state: int
    observed_state: int
    event_status: str
    detection_claim: str
    provenance: str
    generation_seed: str
    source_relationship: str


class ExperimentalDieRollup(BaseModel):
    die_id: str
    lot_id: str
    wafer_id: int
    site: int
    original_first_fail: str
    injected_event_count: int
    distinct_memory_count: int
    distinct_fault_class_count: int


class ExperimentalMemoryRollup(BaseModel):
    memory_id: str
    memory_type: str
    words: int
    word_width: int
    ports: int
    injected_event_count: int
    distinct_die_count: int
    distinct_fault_class_count: int


class ExperimentalFaultRollup(BaseModel):
    fault_class: str
    fault_tier: str
    simulator_primitive_support: str
    injected_event_count: int
    distinct_die_count: int
    distinct_memory_count: int


class ExperimentalMbistReport(BaseModel):
    notice: str
    compatibility_note: str
    qualification_note: str
    dataset_version: str
    generation_seed: str
    provenance: str
    detection_claim: str
    physical_silicon_qualification: str
    source_file: str
    summary: ExperimentalMbistSummary
    events: list[ExperimentalMbistEvent] = Field(default_factory=list)
    dies: list[ExperimentalDieRollup] = Field(default_factory=list)
    memories: list[ExperimentalMemoryRollup] = Field(default_factory=list)
    fault_classes: list[ExperimentalFaultRollup] = Field(default_factory=list)


class Stage3eAlgorithmEvidence(BaseModel):
    status: str
    first_differing_read: str | None = None
    evidence_trace_id: str | None = None
    evidence_reference: str


class Stage3eTraceRecord(BaseModel):
    stage3e_fault_id: str
    scenario_id: str
    fault_class: str
    primitive: str
    march_c_minus: Stage3eAlgorithmEvidence
    march_ss: Stage3eAlgorithmEvidence
    mats_plus: Stage3eAlgorithmEvidence


class ExperimentalEventAnnotation(BaseModel):
    event_id: str
    fault_id: str
    fault_class: str
    detection_claim: str
    march_c_minus_status: str
    march_ss_status: str
    mats_plus_status: str
    march_c_minus: Stage3eAlgorithmEvidence
    march_ss: Stage3eAlgorithmEvidence
    mats_plus: Stage3eAlgorithmEvidence
    evidence_limitation: str


class ExperimentalMbistAnnotationReport(BaseModel):
    notice: str
    evidence_source: str
    detection_claim: str
    annotations: list[ExperimentalEventAnnotation]
    stage3e_traces: list[Stage3eTraceRecord]
