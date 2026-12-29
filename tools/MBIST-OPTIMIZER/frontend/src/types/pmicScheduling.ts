/**
 * TypeScript types for PMIC-7A power-aware scheduling.
 */

export type PowerLimitMode = "active" | "total";

export type PMICScenarioConfigResponse = {
  scenario_id: string;
  scenario_label: string;
  description: string;
  global_power_cap_mw: number | null;
  domain_power_caps_mw: Record<string, number>;
  controller_exclusivity: boolean;
  max_sessions: number;
  is_modeled_scenario: boolean;
  power_limit_mode?: PowerLimitMode;
  supply_power_caps_mw?: Record<string, number>;
};

export type PMICAlgorithmInfo = {
  id: string;
  code: string;
  name: string;
  algorithm_type: "exact_optimizer" | "heuristic" | "baseline";
  description: string;
};

export type PMICSessionResponse = {
  session_index: number;
  memory_ids: string[];
  controller_ids: string[];
  power_domains: string[];
  memory_powers_mw?: number[];
  memory_durations_us?: number[];
  duration_ms: number;
  duration_us: number;
  total_power_mw: number;
  global_headroom_mw: number | null;
  domain_power_mw: Record<string, number>;
  domain_headroom_mw: Record<string, number>;
};

export type PMICConstraintValidationResponse = {
  is_valid: boolean;
  complete_coverage: boolean;
  zero_omissions: boolean;
  zero_duplicates: boolean;
  controller_exclusivity_satisfied: boolean;
  global_power_satisfied: boolean;
  domain_power_satisfied: boolean;
  supply_power_satisfied?: boolean;
  violations: string[];
};

export type PMICScheduleResponse = {
  algorithm: string;
  algorithm_type: string;
  scenario_id: string;
  scenario_label: string;
  feasibility_status: string; // "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "TIMEOUT"
  solver_status: string;
  optimality_claim: string;
  rejection_reason: string | null;
  session_count: number;
  total_makespan_ms: number;
  total_makespan_us: number;
  peak_power_mw: number;
  sessions: PMICSessionResponse[];
  validation: PMICConstraintValidationResponse;
  optimization_runtime_s: number;
  theoretical_asynch_lower_bound_ms: number;
  theoretical_serial_baseline_ms: number;
  time_savings_vs_serial_pct: number;
  power_headroom_mw?: number | null;
  power_limit_mode?: PowerLimitMode;
  peak_total_power_mw?: number | null;
  supply_power_headroom_mw?: Record<string, number>;
  supply_peak_active_power_mw?: Record<string, number>;
  supply_peak_total_power_mw?: Record<string, number>;
  controller_allocation_summary?: Record<string, number>;
  silicon_disclaimer: string;
};

export type PMICComparisonItem = {
  algorithm: string;
  algorithm_code: string;
  algorithm_type: string;
  makespan_ms: number;
  makespan_us: number;
  session_count: number;
  peak_power_mw: number;
  time_savings_vs_serial_pct: number;
  feasibility_status: string;
  solver_status: string;
  rejection_reason: string | null;
  is_valid: boolean;
  complete_coverage: boolean;
  controller_exclusivity_satisfied: boolean;
  global_power_satisfied: boolean;
  domain_power_satisfied: boolean;
  violations: string[];
  optimization_runtime_s: number;
  sessions?: PMICSessionResponse[];
};

export type PMICComparisonResponse = {
  scenario: PMICScenarioConfigResponse;
  serial_baseline_ms: number;
  algorithms: PMICComparisonItem[];
  best_feasible_algorithm: string | null;
  tied_best_algorithms?: string[];
  recommendation_reason?: string | null;
  silicon_disclaimer: string;
};

export type PMICOptimizeRequest = {
  scenario_id?: string | null;
  power_limit_mw?: number | null;
  global_power_cap_mw?: number | null;
  supply_power_caps_mw?: Record<string, number> | null;
  power_limit_mode?: PowerLimitMode;
  algorithm: string;
  timeout_s?: number;
};

export type PMICRecommendRequest = {
  power_limit_mw?: number | null;
  global_power_cap_mw?: number | null;
  supply_power_caps_mw?: Record<string, number> | null;
  power_limit_mode?: PowerLimitMode;
};

export type PMICRecommendResponse = {
  power_limit_mw: number | null;
  power_limit_mode?: PowerLimitMode;
  is_feasible: boolean;
  feasibility_status: string; // "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "TIMEOUT"
  solver_status: string;
  winning_algorithm: string;
  winning_algorithm_code: string;
  winning_algorithm_type: string;
  total_makespan_ms: number;
  peak_power_mw: number;
  peak_total_power_mw?: number | null;
  power_headroom_mw: number | null;
  supply_power_headroom_mw?: Record<string, number>;
  supply_peak_active_power_mw?: Record<string, number>;
  supply_peak_total_power_mw?: Record<string, number>;
  time_savings_vs_serial_pct: number;
  session_count: number;
  optimality_claim: string;
  recommendation_reason?: string | null;
  tied_best_algorithms?: string[];
  rejection_reason: string | null;
  controller_allocation_summary: Record<string, number>;
  recommended_schedule: PMICScheduleResponse | null;
  comparison: PMICComparisonResponse | null;
  silicon_disclaimer: string;
};

