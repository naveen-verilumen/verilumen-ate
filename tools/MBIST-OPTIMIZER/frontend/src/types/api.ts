export type ChartPoint = { name: string; value: number };

export type ChartSpec = {
  id: string;
  title: string;
  unit: string;
  note: string;
  points: ChartPoint[];
  average?: number | null;
  median?: number | null;
  maximum?: number | null;
};

export type NumericSummary = {
  count: number;
  mean: number;
  std: number;
  minimum: number;
  median: number;
  maximum: number;
};

export type ColumnInfo = {
  name: string;
  dtype: string;
  missing: number;
  unique: number;
  description: string;
  numeric: NumericSummary | null;
  categories: { name: string; count: number }[] | null;
};

export type KeyCheck = { name: string; status: "pass" | "warn" | "fail"; detail: string };

export type FileOverview = {
  file_name: string;
  row_count: number;
  column_count: number;
  missing_cells: number;
  duplicate_rows: number;
  description: string;
};

export type DatasetSummary = {
  synthetic_notice: string;
  files: FileOverview[];
  validation_status: "pass" | "warn" | "fail";
};

export type TableSummary = {
  file_name: string;
  description: string;
  synthetic_notice: string;
  row_count: number;
  column_count: number;
  missing_cells: number;
  duplicate_rows: number;
  columns: ColumnInfo[];
  distributions: ChartSpec[];
  keys: KeyCheck[];
  notes: string[];
  sample_rows: Record<string, string | number | boolean | null>[];
};

export type QualityCheck = {
  id: string;
  name: string;
  status: "pass" | "warn" | "fail";
  expected: string | null;
  actual: string;
  detail: string;
};

export type ValidationReport = {
  status: "pass" | "warn" | "fail";
  passed: number;
  warnings: number;
  failures: number;
  synthetic_notice: string;
  checks: QualityCheck[];
};

export type TimeQuantity = {
  id: string;
  label: string;
  description: string;
  value: number;
  unit: string;
};

export type DashboardOverview = {
  synthetic_notice: string;
  memory_count: number;
  die_count: number;
  fault_event_count: number;
  lot_count: number;
  wafer_count: number;
  controller_count: number;
  validation_status: "pass" | "warn" | "fail";
  validation_warnings: number;
  validation_failures: number;
  attention: string[];
  time_quantities: TimeQuantity[];
  distributions: ChartSpec[];
  limitations: string[];
  optimization_executed: boolean;
  mbist_failing_dies?: number;
  mbist_passing_dies?: number;
  mbist_die_fail_rate_pct?: number;
  fault_events_status?: string;
};

export type EvidenceItem = {
  label: string;
  value: string;
  kind: "calculated" | "documented" | "unavailable" | "limitation";
};

export type SupportField = {
  table: string;
  column: string;
  present: boolean;
  role: string;
  note: string;
};

export type TechniqueProfile = {
  id: string;
  title: string;
  status: "not_run" | "descriptive_only" | "blocked";
  status_label: string;
  objective: string;
  why: string;
  rule_applied: string;
  result_summary: string;
  baseline_comparison: string;
  constraint_status: string;
  recommendation: string;
  flags: { label: string; value: string }[];
  evidence: EvidenceItem[];
  fields: SupportField[];
  charts: ChartSpec[];
  assumptions: string[];
  limitations: string[];
};

export type ConstraintSheet = {
  config_file: string;
  config_file_present: boolean;
  objective: {
    statement: string;
    session_duration: string;
    total_time: string;
    not_the_same_as: string[];
  };
  baselines: {
    id: string;
    label: string;
    value: number | null;
    unit: string;
    kind: "dataset_fact" | "not_calculated";
    description: string;
  }[];
  global_power_cap: {
    value_mw: number | null;
    status: "unset" | "experimental_assumption" | "user_entered";
    origin: string | null;
    silicon_limit: boolean;
  };
  experimental_power_scenario: {
    value_mw: number;
    status: "experimental_assumption";
    origin: string;
    applied: boolean;
  };
  controller_constraint: {
    enabled: boolean;
    status: "experimental_assumption";
    hardware_confirmed: boolean;
    description: string;
  };
  zones: {
    zone_id: string;
    memory_count: number;
    power_sum_mw: number;
    max_memory_power_mw: number;
    limit_mw: number | null;
    limit_status: "unset" | "user_entered";
    validation: "unvalidated" | "single_memory_screen_passed" | "infeasible";
    memories: { mem_id: string; test_power_mw: number; controller_id: string; march_ss_time_us: number }[];
  }[];
  scheduling_rules: string[];
  validation: {
    status: "invalid" | "power_feasibility_not_claimed" | "experimental";
    production_ready: boolean;
    optimizer_ran: boolean;
    power_constrained_feasibility_claimed: boolean;
    single_memory_power_screen: "not_applicable" | "passed" | "failed";
    issues: { code: string; severity: "error" | "warning"; message: string }[];
  };
  assumptions: string[];
  warnings: string[];
  optimizer_implemented: boolean;
};

export type MarchTraversalCounts = {
  ascending: number;
  descending: number;
  either: number;
  full: number;
};

export type MarchAlgorithmTiming = {
  algorithm_id: string;
  name: string;
  logical_operations_expression: string;
  logical_operations_per_address: number;
  reads_expression: string;
  writes_expression: string;
  reads_per_address: number;
  writes_per_address: number;
  per_background: boolean;
  traversals: MarchTraversalCounts;
  timing_status: "blocked" | "verified_for_this_project";
  timing_status_label: string;
  cycle_equation: string | null;
  execution_time_equation: string | null;
  execution_time_available: boolean;
};

export type MarchMemoryAlgorithmResult = {
  algorithm_id: string;
  logical_operations: number;
  reads: number;
  writes: number;
  cycles: number | null;
  execution_time_us: number | null;
  timing_status: "blocked" | "verified_for_this_project";
};

export type MarchMemoryTimingExample = {
  mem_id: string;
  mem_type: string;
  words: number;
  width_bits: number;
  ports: number;
  test_clock_mhz: number;
  algorithms: MarchMemoryAlgorithmResult[];
};

export type MarchSelectionStatus =
  | "ELIGIBLE"
  | "CONDITIONALLY_ELIGIBLE"
  | "INSUFFICIENT_EVIDENCE"
  | "UNSUPPORTED_CONFIGURATION"
  | "NO_VALID_CANDIDATE";

export type MarchSelectionCandidate = {
  algorithm_name: string;
  detection_complete: boolean;
  timing_status: "blocked" | "verified_for_this_project";
  logical_operations: number;
  logical_operations_role: "count";
  execution_time_us: number | null;
};

export type MarchSelectionEvidence = {
  fault_id: string;
  algorithm_name: string;
  simulation_status: "DETECTED" | "NOT_DETECTED" | "UNSUPPORTED" | "UNKNOWN";
  trace_reference: string | null;
  sequence_support: string | null;
  evidence_note: string | null;
};

export type MarchSelectionTiming = {
  algorithm_name: string;
  timing_status: "blocked" | "verified_for_this_project";
  execution_time_equation: string | null;
  execution_time_us: number | null;
};

export type MarchSelectionRejection = {
  algorithm_name: string;
  reason: "NOT_DETECTED" | "UNSUPPORTED" | "TIME_NOT_COMPARABLE" | "TIME_BLOCKED";
};

export type MarchSelectionResult = {
  selection_status: MarchSelectionStatus;
  selected_algorithm: string | null;
  candidates: MarchSelectionCandidate[];
  detection_evidence: MarchSelectionEvidence[];
  timing_availability: MarchSelectionTiming[];
  rejected_candidates: MarchSelectionRejection[];
  unsupported_requirements: string[];
  explanation: string;
  mem_id: string | null;
  mem_type: string | null;
};

export type MarchSelectionRequestBody = {
  words: number;
  width_bits: number;
  ports: number;
  test_clock_mhz: number;
  required_fault_instances: string[];
};

export type MarchTimingCatalog = {
  algorithms: MarchAlgorithmTiming[];
  rows_checked: number;
  rows_matched: number;
  max_abs_time_error_us: number;
  width_changes_cycle_count: boolean;
  examples: MarchMemoryTimingExample[];
  limitations: string[];
};

export type ReportComparison = {
  synthetic_notice: string;
  note: string;
  optimization_executed: boolean;
  rows: {
    technique: string;
    status: string;
    data_used: string;
    result_calculated: string;
    blocking_gap: string;
    claimed_time_reduction_percent: number | null;
  }[];
  time_quantities: TimeQuantity[];
};
