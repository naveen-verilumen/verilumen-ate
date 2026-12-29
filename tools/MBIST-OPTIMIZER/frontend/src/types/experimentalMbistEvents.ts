export interface ExperimentalMbistSummary {
  injected_events: number;
  represented_dies: number;
  represented_memories: number;
  represented_fault_classes: number;
}

export interface ExperimentalMbistEvent {
  event_id: string;
  dataset_version: string;
  die_id: string;
  lot_id: string;
  wafer_id: number;
  site: number;
  source_die_x: number;
  source_die_y: number;
  original_result: string;
  original_first_fail: string;
  original_blocks_failed: number;
  original_mbist_fail: number;
  memory_id: string;
  memory_type: string;
  bitcell: string;
  words: number;
  word_width: number;
  ports: number;
  fault_id: string;
  fault_class: string;
  fault_name: string;
  fault_tier: string;
  simulator_primitive_support: string;
  memory_config_compatibility: string;
  physical_silicon_qualification: string;
  failure_address: number;
  failing_bit: number;
  bit_location: string;
  injected_aggressor_address: number | null;
  march_algorithm: string;
  march_algorithm_name: string;
  march_qualification_status: string;
  march_operation: string;
  march_element_index: number;
  expected_state: number;
  observed_state: number;
  event_status: string;
  detection_claim: string;
  provenance: string;
  generation_seed: string;
  source_relationship: string;
}

export interface ExperimentalDieRollup {
  die_id: string;
  lot_id: string;
  wafer_id: number;
  site: number;
  original_first_fail: string;
  injected_event_count: number;
  distinct_memory_count: number;
  distinct_fault_class_count: number;
}

export interface ExperimentalMemoryRollup {
  memory_id: string;
  memory_type: string;
  words: number;
  word_width: number;
  ports: number;
  injected_event_count: number;
  distinct_die_count: number;
  distinct_fault_class_count: number;
}

export interface ExperimentalFaultRollup {
  fault_class: string;
  fault_tier: string;
  simulator_primitive_support: string;
  injected_event_count: number;
  distinct_die_count: number;
  distinct_memory_count: number;
}

export interface Stage3eAlgorithmEvidence {
  status: string;
  first_differing_read: string | null;
  evidence_trace_id: string | null;
  evidence_reference: string;
}

export interface ExperimentalEventAnnotation {
  event_id: string;
  fault_id: string;
  fault_class: string;
  detection_claim: string;
  march_c_minus_status: string;
  march_ss_status: string;
  mats_plus_status: string;
  march_c_minus: Stage3eAlgorithmEvidence;
  march_ss: Stage3eAlgorithmEvidence;
  mats_plus: Stage3eAlgorithmEvidence;
  evidence_limitation: string;
}

export interface ExperimentalMbistAnnotationReport {
  notice: string;
  evidence_source: string;
  detection_claim: string;
  annotations: ExperimentalEventAnnotation[];
  stage3e_traces: {
    stage3e_fault_id: string;
    scenario_id: string;
    fault_class: string;
    primitive: string;
    march_c_minus: Stage3eAlgorithmEvidence;
    march_ss: Stage3eAlgorithmEvidence;
    mats_plus: Stage3eAlgorithmEvidence;
  }[];
}

export interface ExperimentalMbistReport {
  notice: string;
  compatibility_note: string;
  qualification_note: string;
  dataset_version: string;
  generation_seed: string;
  provenance: string;
  detection_claim: string;
  physical_silicon_qualification: string;
  source_file: string;
  summary: ExperimentalMbistSummary;
  events: ExperimentalMbistEvent[];
  dies: ExperimentalDieRollup[];
  memories: ExperimentalMemoryRollup[];
  fault_classes: ExperimentalFaultRollup[];
}
