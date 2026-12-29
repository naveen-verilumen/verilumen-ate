export type TestType = "VOH" | "VOL" | "LDO";

export interface OptimizationStep {
  step: number;
  label: string;
  time_ms: number;
  delta_ms: number;
  summary: string;
}

export interface SettleComparisonRow {
  parameter: string;
  baseline: string;
  optimized: string;
  note: string;
}

export interface SettleVerificationRow {
  test_type: string;
  baseline_ms: number;
  optimized_ms: number;
  earlier_ms: number;
  non_slow_total: number;
  earlier_gt_4mv: number;
  optimized_gt_4mv: number;
}

export interface MidpointProofRow {
  test_type: string;
  midpoint_ma: number;
  fail_alone_count: number;
  total_die_pin_pairs: number;
}

export interface UniqueCatchDatasetRow {
  test: string;
  total_fails: number;
  unique_catches: number;
  shared_fails: number;
  example_ecid: string | null;
  example_detail: string | null;
}

export interface CoverageDItem {
  id: string;
  name: string;
  status: string;
  insertion: string;
  limit_text: string;
  total_fails: number;
  unique_catches: number;
  dataset_dice: number;
  example_ecid: string | null;
  example_value: string | null;
  purpose: string;
  time_impact: string;
}

export interface UniqueCatchItem {
  test: string;
  unique_catches: number;
  total_fails: number;
  shared_fails?: number;
  dataset_unique_catches?: number | null;
  dataset_total_fails?: number | null;
  example_ecid?: string | null;
  example_detail?: string | null;
  trimmable: boolean;
  why_example?: string;
  note: string;
}

export interface BusinessImpact {
  tester_hours_saved_per_year: number;
  annual_volume_units: number;
  sites: number;
  die_time_ms: number;
  b04_share_of_die_pct: number;
  serialized_d8_ms: number;
}

export interface MetricsPayload {
  dataset: string;
  total_dice?: number;
  artifact_size_mb: number;
  tto_summary: {
    block_id: string;
    baseline_ms: number;
    optimized_ms: number;
    saved_ms?: number;
    reduction_pct?: number;
    d8_enabled: boolean;
    d8_raw_ms?: number;
    d8_net_ms?: number;
    serialized_d8_ms?: number;
    accuracy_budget_mv: number;
    ground_bounce_limit_mv: number;
    tester_hours_saved_per_year?: number;
    annual_volume_units?: number;
    sites?: number;
    die_time_ms?: number;
    phase_progression_ms: {
      phase0_baseline: number;
      phase1_settle_samples: number;
      phase2_endpoint_loads: number;
      phase3_concurrent: number;
    };
    escape_risk_ppm: number;
    test_escapes: number;
    test_dies_count: number;
  };
  stage1_slow_settle_gate: {
    algorithm: string;
    threshold: number;
    test_roc_auc: number;
    test_pr_auc: number;
    test_f1: number;
    test_recall: number;
    test_precision: number;
    test_positives?: number;
    test_rows?: number;
  };
  stage2_settle_residual: {
    algorithm: string;
    accuracy_budget_mv?: number;
    test_mae_mv: number;
    test_rmse_mv: number;
    non_slow_settle_max_mv: number;
    slow_settle_mae_mv: number;
    slow_settle_max_mv: number;
    within_4mv_pct: number;
    test_r2: number;
  };
  stage3_ground_bounce: {
    risk_algorithm: string;
    shift_algorithm: string;
    ground_bounce_limit_mv?: number;
    threshold: number;
    test_roc_auc: number;
    test_pr_auc: number;
    test_f1: number;
    shift_test_mae_mv: number;
    shift_test_mean_mv: number;
    shift_test_max_mv: number;
    shift_test_exceedances: number;
    shift_test_rows: number;
  };
  settle_verification?: SettleVerificationRow[];
  midpoint_proof?: MidpointProofRow[];
  unique_catches_dataset?: UniqueCatchDatasetRow[];
  coverage_d7_d11?: CoverageDItem[];
}

export interface TtoSummary {
  status: string;
  source: "live" | "demo";
  block_id: string;
  b04_block_code: string;
  baseline_ms: number;
  optimized_ms: number;
  saved_ms: number;
  reduction_pct: number;
  escape_risk_ppm: number;
  test_escapes?: number;
  test_dies_count?: number;
  d8_enabled: boolean;
  d8_raw_ms?: number;
  d8_net_ms?: number;
  optimization_steps?: OptimizationStep[];
  settle_comparison?: SettleComparisonRow[];
  business_impact?: BusinessImpact;
  midpoint_proof?: MidpointProofRow[];
  unique_catches?: UniqueCatchItem[];
  coverage_gaps?: CoverageDItem[];
  accuracy_budget_mv: number;
  ground_bounce_limit_mv: number;
  model_metrics?: MetricsPayload;
}

export interface LoadPointAssessment {
  test_type: string;
  load_ma: number;
  classification: string;
  active_phase2_loads_ma: number[];
  datasheet_light_load_cmos_limit: boolean;
  slope_prediction_allowed: boolean;
  rejected_slope_dppm: number;
  rationale: string;
}

export interface WaveformAnalyzeResult {
  status: string;
  source: "live" | "demo";
  test_type: TestType;
  w_last_v: number;
  measured_eval_v?: number | null;
  predicted_residual_mv: number;
  predicted_settled_v: number;
  slow_settle_prob: number;
  extend_settle_wait: boolean;
  spec_pass: boolean | null;
  result: "PASS" | "FAIL" | "NEEDS FULL WAIT";
  load_point_assessment?: LoadPointAssessment;
}

export interface ThresholdAnalyzeResult {
  status: string;
  source: "live" | "demo";
  pin_id: string;
  mode: string;
  step_time_ms: number;
  vil_limit_v: number;
  vih_limit_v: number;
  vt_fall_v: number | null;
  vt_rise_v: number | null;
  vil_pass_0v99: boolean;
  vih_pass_2v31: boolean;
  vil_margin_mv: number | null;
  vih_margin_mv: number | null;
  overall_pass: boolean;
  result: "PASS" | "FAIL";
}

export interface GroundBounceAnalyzeResult {
  status: string;
  source: "live" | "demo";
  predicted_gb_shift_mv: number;
  gb_risk_prob: number;
  concurrent_allowed: boolean;
  ground_bounce_limit_mv: number;
}

export interface BatchRowResult {
  row_num: number;
  die: string;
  wafer: string;
  test: TestType | "THRESHOLD";
  pin: string;
  measured_v: number | null;
  measured_eval_v: number | null;
  vt_fall_v?: number | null;
  vt_rise_v?: number | null;
  predicted_settled_v: number | null;
  slow_settle_prob: number;
  extend_settle_wait: boolean;
  ground_bounce_flag: string;
  predicted_gb_shift_mv: number | null;
  result: "PASS" | "FAIL" | "NEEDS FULL WAIT";
}

export interface BatchAnalyzeResult {
  status: string;
  source: "live" | "demo";
  warnings?: string[];
  summary: {
    total_rows: number;
    pass_count: number;
    fail_count: number;
    needs_full_wait_count: number;
    slow_settle_count: number;
    gb_evaluated_count: number;
    gb_risk_count: number;
  };
  validation: {
    has_reference_data: boolean;
    reference_dies_count: number;
    escapes_count: number;
    max_error_mv: number | null;
    accuracy_budget_mv: number;
    within_4mv_budget: boolean | null;
  };
  rows: BatchRowResult[];
}
