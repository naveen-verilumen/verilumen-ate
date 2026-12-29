/**
 * TypeScript types for Phase 5/6 Opt-In Cycle-Level Power Analysis.
 * Mirrors backend schemas in app/schemas/pmic_cycle_analysis.py and pmic_cycle_aggregation.py.
 */

import type { PMICScheduleResponse, PowerLimitMode } from "./pmicScheduling";

export interface CyclePowerAnalysisRequest {
  scenario_id?: string | null;
  power_limit_mw?: number | null;
  power_limit_mode?: PowerLimitMode;
  algorithm: string;
  timeout_s?: number;
  march_algorithm: string;
  include_intervals: boolean;
  schedule?: PMICScheduleResponse | null;
}

export interface ActiveMemoryCycleSnapshot {
  memory_id: string;
  controller_id: string;
  power_domain_id: string;
  march_algorithm: string;
  local_cycle_index: number;
  operation: string;
  active_power_mw: number;
  voltage_nominal_v: number;
  current_ma: number;
}

export interface AggregatedCycleInterval {
  interval_index: number;
  session_index: number;
  start_us: number;
  end_us: number;
  duration_us: number;
  aligned_start_tick: number;
  aligned_end_tick: number;
  aligned_tick_count: number;
  active_power_mw: number;
  idle_leakage_power_mw: number;
  total_power_mw: number;
  active_current_ma: number;
  total_current_ma: number;
  per_memory_power_mw: Record<string, number>;
  per_controller_power_mw: Record<string, number>;
  per_domain_power_mw: Record<string, number>;
  active_cycle_snapshots: ActiveMemoryCycleSnapshot[];
}

export interface CycleAggregatedPowerReport {
  algorithm: string;
  march_algorithm: string;
  scenario_id: string;
  scenario_label: string;
  aligned_grid_mhz: number;
  aligned_tick_us: number;
  total_makespan_us: number;
  total_makespan_ms: number;
  total_aligned_ticks: number;
  interval_count: number;
  peak_active_power_mw: number;
  peak_total_power_mw: number;
  peak_active_current_ma: number;
  peak_total_current_ma: number;
  peak_timestamp_us: number;
  peak_aligned_tick: number;
  peak_session_index: number;
  peak_interval_index: number;
  peak_active_memories: ActiveMemoryCycleSnapshot[];
  time_weighted_avg_active_power_mw: number;
  time_weighted_avg_total_power_mw: number;
  total_active_energy_uj: number;
  total_leakage_energy_uj: number;
  total_energy_uj: number;
  per_memory_active_energy_uj: Record<string, number>;
  per_controller_peak_power_mw: Record<string, number>;
  per_controller_avg_power_mw: Record<string, number>;
  per_domain_peak_power_mw: Record<string, number>;
  per_domain_avg_power_mw: Record<string, number>;
  timeline_aligned: boolean;
  intervals: AggregatedCycleInterval[];
  is_synthetic: boolean;
  provenance: string;
  silicon_disclaimer: string;
}

export interface CyclePowerAnalysisResponse {
  algorithm: string;
  scenario_id: string;
  scenario_label: string;
  march_algorithm: string;
  is_feasible: boolean;
  feasibility_status: string;
  solver_status: string;
  rejection_reason: string | null;
  total_makespan_ms: number;
  session_count: number;
  peak_session_power_mw: number;
  cycle_analysis: CycleAggregatedPowerReport | null;
  is_synthetic: boolean;
  march_ss_limitation: string;
  provenance: string;
  silicon_disclaimer: string;
}
