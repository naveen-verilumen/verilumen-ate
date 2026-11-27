export interface ScoreField {
  label: string
  value: string
}

export interface Recommendation {
  pattern_id: number
  label: string
  adaptive_score: number
  adaptive_score_display: string
  static_score_display?: string
  rank: number
  rank_display: string
  execution_step: number
  source: string
  source_label: string
  historical_structured_failure_count?: number | null
  history_die_count?: number | null
  frequency_display?: string
  rate_display?: string
  observations_applied?: boolean
  rf_score?: number
  rf_score_display?: string
  lot_breakdown?: LotFailure[]
}

export interface Explanation {
  pattern_id: number
  label: string
  static_probability: number
  likelihood_ratio_log_odds: number
  adaptive_probability: number
  evidence: string
  summary: string
  fields: ScoreField[]
  historical_structured_failure_count?: number | null
  historical_structured_failure_rate?: number | null
  history_die_count?: number | null
  frequency_display?: string
  rate_display?: string
  observations_applied?: boolean
}

export interface LotFailure {
  lot_id: string
  failure_count: number
  history_dies: number
  failure_rate: number
  display: string
}

export interface TopPattern {
  rank: number
  rank_display: string
  pattern_id: number
  label: string
  adaptive_score: number
  adaptive_score_display: string
  static_score: number
  static_score_display: string
  score_change: number
  score_change_display: string
  likelihood_ratio_log_odds: number
  evidence: string
  changed: boolean
  historical_structured_failure_count?: number | null
  history_die_count?: number | null
  frequency_display?: string
  rate_display?: string
  rf_score?: number
  rf_score_display?: string
  lot_breakdown?: LotFailure[]
}

export interface RfRankingRow {
  rank: number
  rank_display: string
  historical_rank?: number | null
  historical_rank_display?: string
  pattern_id: number
  label: string
  rf_score: number
  rf_score_display: string
  historical_structured_failure_count?: number | null
  historical_structured_failure_rate?: number | null
  history_die_count?: number | null
  frequency_display?: string
  rate_display?: string
  result: 'PASS' | 'FAIL' | null
  lot_breakdown?: LotFailure[]
}

export interface RankRow {
  rank: number
  rank_display: string
  pattern_id: number
  label: string
  changed: boolean
}

export interface ChartRow {
  pattern_id: number
  label: string
  static_rank: number
  adaptive_rank: number
  changed: boolean
}

export interface TimelineRow {
  step: number
  pattern_id: number
  label: string
  result: 'PASS' | 'FAIL'
  score_before: number | null
  score_before_display: string
  new_rank: number | null
  new_rank_display: string
}

export interface ModelOverview {
  model_name: string
  n_estimators: number
  max_depth?: number | null
  min_samples_leaf?: number | null
  class_weight?: string | null
  random_state?: number | null
  target: string
  prediction_output: string
  active_feature_count: number
  ranking_rule: string
}

export interface FlowStep {
  explanation: string
  flow_steps: string[]
  tree_count: number
}

export interface FeatureInput {
  name: string
  value: number
  formatted_value: string
  definition: string
}

export interface TreeScoreRow {
  tree: number
  class_1_score: number
  class_1_score_display: string
  contribution: number
  contribution_display: string
}

export interface TreeBreakdown {
  tree_count: number
  sum_tree_scores: number
  sum_tree_scores_display: string
  mean_tree_score: number
  mean_tree_score_display: string
  rf_score: number
  rf_score_display: string
  verification: 'MATCH' | 'MISMATCH' | string
  tolerance: string
  trees: TreeScoreRow[]
}

export interface GlobalFeatureImportance {
  feature: string
  importance: number
  importance_display: string
  definition: string
}

export interface ModelJustification {
  pattern_id: number
  label: string
  rf_score: number
  rf_score_display: string
  original_rank: number
  original_rank_display: string
  historical_structured_failure_count?: number | null
  historical_structured_failure_rate?: number | null
  history_die_count?: number | null
  frequency_display?: string
  rate_display?: string
  narrative: string
  model_overview: ModelOverview
  decision_trees_flow: FlowStep
  feature_inputs: FeatureInput[]
  tree_breakdown: TreeBreakdown
  global_feature_importances: GlobalFeatureImportance[]
}

export interface SessionView {
  session_id: string
  session_active: boolean
  lot_id: string
  die_id: string
  policy?: string
  policy_name?: string
  pattern_count: number
  number_remaining: number
  number_executed: number
  observed_passes: number
  observed_failures: number
  observations_available: number
  hidden_future_results: string
  simulation_available: boolean
  complete: boolean
  recommendation: Recommendation | null
  explanation: Explanation | null
  top_patterns: TopPattern[]
  static_ranking: RankRow[]
  adaptive_ranking: RankRow[]
  ranking_changes: number
  patterns_moved: number
  average_rank_movement: number
  rank_chart: ChartRow[]
  timeline: TimelineRow[]
  rf_ranking?: RfRankingRow[]
  model_justification?: ModelJustification | null
}

export interface CatalogLot {
  lot_id: string
  dies: string[]
}

export interface EvaluationPoint {
  step: number
  value: number
}

export interface EvaluationSeries {
  name: string
  points: EvaluationPoint[]
}

export interface EvaluationCurve {
  label: string
  note: string
  series: EvaluationSeries[]
}
