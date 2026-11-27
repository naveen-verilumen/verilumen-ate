"""Request and response schemas for the review API.

These models describe the HTTP contract. They do not score patterns.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ErrorBody(BaseModel):
    """Client-facing error. The API does not return a Python traceback."""

    detail: str


class StartSessionRequest(BaseModel):
    """Catalog die to replay. Extra fields are rejected so labels cannot be attached."""

    model_config = ConfigDict(extra="forbid")

    lot_id: str = Field(description="Catalog lot id, for example LOT_1.")
    die_id: str = Field(description="Catalog die id, for example DIE_04.")
    policy: str = Field(
        default="ml_adaptive",
        description="ml_adaptive or frequency_adaptive. Omitted requests use ml_adaptive.",
    )


class StartNewDieRequest(BaseModel):
    """Start one unseen die in a lot. The die id is an identity, not a model feature."""

    model_config = ConfigDict(extra="forbid")

    lot_id: str = Field(description="Catalog lot id used as the historical lot context.")
    die_id: str | None = Field(
        default=None,
        description="Tester die id. Omitted requests receive a generated test id.",
    )
    policy: str = Field(
        default="ml_adaptive",
        description="Production new-die sessions use ml_adaptive.",
    )


class ObserveRequest(BaseModel):
    """One revealed PASS or FAIL for a pattern on an existing session.

    The body accepts only the session, the pattern, and the compare result.
    Structured labels, future results, and ground truth are rejected.
    """

    model_config = ConfigDict(extra="forbid")

    session_id: str
    pattern_id: int = Field(description="Pattern id, numbered from 1.")
    result: str = Field(description="PASS or FAIL returned for this pattern.")


class SessionRequest(BaseModel):
    """Identify one in-memory session. Extra fields are rejected."""

    model_config = ConfigDict(extra="forbid")

    session_id: str


class HealthResponse(BaseModel):
    status: str
    agent: str
    policy: str
    mode: str


class PatternEntry(BaseModel):
    pattern_id: int


class LotEntry(BaseModel):
    lot_id: str
    dies: list[str]


class CatalogResponse(BaseModel):
    """Lots, dies, and pattern ids. No structured labels."""

    pattern_count: int
    patterns: list[PatternEntry]
    lots: list[LotEntry]


class ScoreField(BaseModel):
    label: str
    value: str


class ExplanationResponse(BaseModel):
    """Values taken from the agent score, the static prior, and the agent's evidence string."""

    pattern_id: int
    label: str
    static_probability: float
    likelihood_ratio_log_odds: float
    adaptive_probability: float
    evidence: str
    summary: str
    fields: list[ScoreField]
    historical_structured_failure_count: int | None = None
    historical_structured_failure_rate: float | None = None
    history_die_count: int | None = None
    frequency_display: str = ""
    rate_display: str = ""
    observations_applied: bool = False


class LotFailureResponse(BaseModel):
    """Historical structured-failure die count for one lot and one pattern."""

    lot_id: str
    failure_count: int
    history_dies: int
    failure_rate: float
    display: str


class RecommendationResponse(BaseModel):
    pattern_id: int
    label: str
    adaptive_score: float
    adaptive_score_display: str
    static_score: float
    static_score_display: str
    rank: int
    rank_display: str
    execution_step: int
    source: str
    source_label: str
    historical_structured_failure_count: int | None = None
    history_die_count: int | None = None
    frequency_display: str = ""
    rate_display: str = ""
    observations_applied: bool = False
    rf_score: float | None = None
    rf_score_display: str = ""
    lot_breakdown: list[LotFailureResponse] = Field(default_factory=list)


class TopPatternResponse(BaseModel):
    rank: int
    rank_display: str
    pattern_id: int
    label: str
    adaptive_score: float
    adaptive_score_display: str
    static_score: float
    static_score_display: str
    score_change: float
    score_change_display: str
    likelihood_ratio_log_odds: float
    evidence: str
    changed: bool
    historical_structured_failure_count: int | None = None
    history_die_count: int | None = None
    frequency_display: str = ""
    rate_display: str = ""
    rf_score: float | None = None
    rf_score_display: str = ""
    lot_breakdown: list[LotFailureResponse] = Field(default_factory=list)


class RfRankingRowResponse(BaseModel):
    """One pattern in the frozen session RF order. ``rank`` never changes during a session."""

    rank: int
    rank_display: str
    historical_rank: int | None = None
    historical_rank_display: str = ""
    pattern_id: int
    label: str
    rf_score: float
    rf_score_display: str
    historical_structured_failure_count: int | None = None
    historical_structured_failure_rate: float | None = None
    history_die_count: int | None = None
    frequency_display: str = ""
    rate_display: str = ""
    result: str | None = None
    lot_breakdown: list[LotFailureResponse] = Field(default_factory=list)


class RankRowResponse(BaseModel):
    rank: int
    rank_display: str
    pattern_id: int
    label: str
    changed: bool


class ChartRowResponse(BaseModel):
    pattern_id: int
    label: str
    static_rank: int
    adaptive_rank: int
    changed: bool


class ObservationResponse(BaseModel):
    step: int
    pattern_id: int
    label: str
    result: str
    score_before: float | None
    score_before_display: str
    new_rank: int | None
    new_rank_display: str


class ModelOverviewResponse(BaseModel):
    model_name: str
    n_estimators: int
    max_depth: int | None = None
    min_samples_leaf: int | None = None
    class_weight: str | None = None
    random_state: int | None = None
    target: str
    prediction_output: str
    active_feature_count: int
    ranking_rule: str


class FlowStepResponse(BaseModel):
    explanation: str
    flow_steps: list[str]
    tree_count: int


class FeatureInputResponse(BaseModel):
    name: str
    value: float
    formatted_value: str
    definition: str


class TreeScoreRowResponse(BaseModel):
    tree: int
    class_1_score: float
    class_1_score_display: str
    contribution: float
    contribution_display: str


class TreeBreakdownResponse(BaseModel):
    tree_count: int
    sum_tree_scores: float
    sum_tree_scores_display: str
    mean_tree_score: float
    mean_tree_score_display: str
    rf_score: float
    rf_score_display: str
    verification: str
    tolerance: str
    trees: list[TreeScoreRowResponse]


class GlobalFeatureImportanceResponse(BaseModel):
    feature: str
    importance: float
    importance_display: str
    definition: str


class ModelJustificationResponse(BaseModel):
    pattern_id: int
    label: str
    rf_score: float
    rf_score_display: str
    original_rank: int
    original_rank_display: str
    historical_structured_failure_count: int | None = None
    historical_structured_failure_rate: float | None = None
    history_die_count: int | None = None
    frequency_display: str = ""
    rate_display: str = ""
    narrative: str
    model_overview: ModelOverviewResponse
    decision_trees_flow: FlowStepResponse
    feature_inputs: list[FeatureInputResponse]
    tree_breakdown: TreeBreakdownResponse
    global_feature_importances: list[GlobalFeatureImportanceResponse] = Field(default_factory=list)


class SessionResponse(BaseModel):
    """State of one die session. Hidden future results are not part of this model."""

    session_id: str
    lot_id: str
    die_id: str
    policy: str = "ml_adaptive"
    policy_name: str = "ML Adaptive"
    status: str
    created_at: str
    recommendation: RecommendationResponse | None
    score: float | None
    rank: int | None
    source: str | None
    executed_count: int
    remaining_count: int
    pass_count: int
    fail_count: int
    executed_patterns: list[int]
    observed_pass_count: int
    observed_fail_count: int
    observations: list[ObservationResponse]
    current_recommendation: RecommendationResponse | None
    recommendation_source: str | None
    session_active: bool
    pattern_count: int
    number_executed: int
    number_remaining: int
    observed_passes: int
    observed_failures: int
    observations_available: int
    hidden_future_results: str
    simulation_available: bool
    complete: bool
    explanation: ExplanationResponse | None
    top_patterns: list[TopPatternResponse]
    static_ranking: list[RankRowResponse]
    adaptive_ranking: list[RankRowResponse]
    ranking_changes: int
    patterns_moved: int
    average_rank_movement: float
    rank_chart: list[ChartRowResponse]
    timeline: list[ObservationResponse]
    rf_ranking: list[RfRankingRowResponse] = Field(default_factory=list)
    model_justification: ModelJustificationResponse | None = None


class RecommendationViewResponse(BaseModel):
    """Current recommendation for one session."""

    session_id: str
    policy: str = "ml_adaptive"
    policy_name: str = "ML Adaptive"
    pattern_id: int | None
    adaptive_score: float | None
    rank: int | None
    static_score: float | None
    source: str | None
    executed_count: int
    remaining_count: int
    explanation: ExplanationResponse | None
    recommendation: RecommendationResponse | None
    top_patterns: list[TopPatternResponse]


class SimulateResponse(SessionResponse):
    """Session view returned by the simulation-only endpoint."""

    simulation: str = "SIMULATION ONLY"


class CurvePoint(BaseModel):
    step: int
    value: float


class CurveSeries(BaseModel):
    name: str
    points: list[CurvePoint]


class EvaluationCurveResponse(BaseModel):
    """Saved evaluation curve. It is not an input to the live agent."""

    label: str
    note: str
    series: list[CurveSeries]
