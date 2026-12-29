"""HTTP models for the Technique 1 scheduling engine."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ScenarioInfo(BaseModel):
    scenario_id: str
    scenario_label: str
    description: str
    power_cap_mw: float | None
    power_cap_status: str
    power_cap_origin: str | None = None
    controller_enabled: bool
    controller_hardware_confirmed: bool
    zone_limits_mw: dict[str, float]
    zone_limits_status: str
    file_modified: bool
    unconstrained_diagnostic: bool
    power_constrained_feasibility_claimed: bool
    silicon_power_limit: bool
    experimental_power_cap_mw: float


class SessionView(BaseModel):
    session_index: int
    start_us: float
    duration_us: float
    power_mw: float
    power_is_measured: bool
    memory_count: int
    controller_ids: list[str]
    controller_conflicts: int
    zone_power_mw: dict[str, float]
    constraint_violations: list[str]
    memory_ids: list[str] = Field(default_factory=list)


class ScheduleMetricsModel(BaseModel):
    algorithm: str
    scenario_id: str
    total_sessions: int
    inventory_makespan_us: float
    inventory_makespan_ms: float
    serial_baseline_us: float
    serial_baseline_ms: float
    absolute_time_saved_us: float
    absolute_time_saved_ms: float
    percent_time_saved: float | None
    savings_compared_with: str
    not_compared_with: list[str]
    maximum_session_power_mw: float
    average_session_power_mw: float
    session_power_is_measured: bool
    controller_conflicts: int
    controller_constraint_enabled: bool
    controller_hardware_confirmed: bool
    zone_power_violations: int | None
    zone_limits_status: str
    duplicate_memory_count: int
    unscheduled_memory_count: int
    unscheduled_memory_ids: list[str]
    feasibility_status: str
    feasible: bool
    power_validation: str
    power_constrained_feasibility_claimed: bool
    production_ready: bool
    silicon_power_limit: bool
    execution_time_s: float
    solver_status: str | None = None
    labels: list[str]
    disclaimer: str
    sessions: list[SessionView]


class AssignmentRow(BaseModel):
    mem_id: str
    session_index: int
    march_ss_time_us: float
    test_power_mw: float
    controller_id: str
    irdrop_zone: str
    power_domain: str
    mem_type: str


class ScheduleDetails(BaseModel):
    metrics: ScheduleMetricsModel
    assignments: list[AssignmentRow]
    scenario: ScenarioInfo
    die_march_mean_ms: float
    die_total_mean_ms: float
    synthetic_notice: str
    model_inference: dict | None = None


class ScheduleComparison(BaseModel):
    scenario: ScenarioInfo
    serial_baseline_ms: float
    die_march_mean_ms: float
    die_total_mean_ms: float
    die_metrics_not_used_for_savings: bool
    algorithms: list[ScheduleMetricsModel]
    synthetic_notice: str


class GraphReport(BaseModel):
    node_count: int
    knn_k: int
    numeric_features: list[str]
    categorical_features: list[str]
    category_cardinalities: dict[str, int]
    numeric_normalization: str
    categorical_encoding: str
    edge_types: list[str]
    edge_counts: dict[str, int]
    edge_count: int
    validation_ok: bool
    issues: list[str]
    notes: list[str]
    synthetic_power: bool
    measured_silicon_power: bool
    architecture: dict


class GraphViewNode(BaseModel):
    index: int
    mem_id: str
    mem_type: str
    total_bits: float
    march_ss_time_us: float
    test_power_mw: float
    controller_id: str
    power_domain: str
    irdrop_zone: str
    x_mm: float
    y_mm: float


class GraphViewEdge(BaseModel):
    source: int
    target: int
    edge_type: str


class GraphView(BaseModel):
    display_only: bool
    scheduler_graph_unchanged: bool
    node_count_in_engine: int
    displayed_node_count: int
    edge_counts_in_engine: dict[str, int]
    displayed_edge_count: int
    edge_types: list[str]
    seed: int
    max_nodes: int
    max_edges_per_type: int
    nodes: list[GraphViewNode]
    edges: list[GraphViewEdge]
    synthetic_power: bool
    measured_silicon_power: bool
    notes: list[str]


class SavedTrainingFile(BaseModel):
    source_file: str
    scenario_id: str | None = None
    status: str | None = None
    message: str | None = None
    configuration_version: str | None = None
    history: list[dict] = Field(default_factory=list)
    update_metrics: list[dict] = Field(default_factory=list)
    training_duration_recorded: bool
    production_generalization_claimed: bool = False


class SavedTrainingReport(BaseModel):
    records: list[SavedTrainingFile]
    v2_records: list[SavedTrainingFile] = Field(default_factory=list)
    production_generalization_claimed: bool = False


class TrainingConfigurationSummary(BaseModel):
    configuration_version: str
    label: str
    configuration_path: str
    configuration_sha256: str
    reward_version: str
    seeds: list[int]
    updates: int
    episodes_per_update: int
    evaluation_rollouts: int
    checkpoint_output_directory: str
    gamma: float
    gae_lambda: float
    publishes_to_registry: bool
    activates_checkpoint: bool
    experimental: bool


class TrainingConfigurationCatalog(BaseModel):
    default_configuration_version: str
    configurations: list[TrainingConfigurationSummary]


class PowerModelReport(BaseModel):
    status: str
    model_trained: bool
    algorithm: str | None
    reason: str


class ExperimentRecord(BaseModel):
    seed_mode: str | None = None
    seeds: list[int] = Field(default_factory=list)
    seed_count: int = 0
    seed_changed_during_run: bool = False
    convergence_guaranteed: bool = False
    generalization_guaranteed: bool = False
    time_limit_mode: str | None = None
    time_limit_s: float | None = None
    automatic_time_limit_s: float | None = None
    time_limit_reason: str | None = None
    memory_count: int | None = None
    optimal_setting_claimed: bool = False
    solver_status: str | None = None
    optimality: str | None = None
    optimality_proven: bool = False
    configuration_version: str | None = None
    configuration_path: str | None = None
    configuration_sha256: str | None = None
    scenario_id: str | None = None
    reward_version: str | None = None
    hyperparameters: dict = Field(default_factory=dict)
    note: str = ""


class ExperimentDefaults(BaseModel):
    automatic_seeds: list[int]
    seed_count: int
    convergence_guaranteed: bool = False
    generalization_guaranteed: bool = False
    memory_count: int
    automatic_time_limit_s: float
    time_limit_reason: str
    optimal_setting_claimed: bool = False
    note: str


class TrainingRequest(BaseModel):
    scenario_id: str = "configured"
    seed_mode: str | None = None
    seeds: list[int] | None = None
    updates: int | None = None
    episodes_per_update: int | None = None
    configuration_version: str | None = None


class BaselineRequest(BaseModel):
    scenario_id: str = "configured"


class PPOScheduleRequest(BaseModel):
    scenario_id: str = "configured"
    seed: int | None = None
    seed_mode: str | None = None
    seeds: list[int] | None = None
    greedy: bool = True


class RefineRequest(BaseModel):
    scenario_id: str = "configured"
    algorithm: str = "memory_id_first_fit"
    time_limit_mode: str | None = None
    time_limit_s: float | None = None
    seed: int | None = None


class TrainingStatusModel(BaseModel):
    state: str
    message: str
    scenario_id: str | None = None
    configuration_version: str | None = None
    configuration_sha256: str | None = None
    config: dict = Field(default_factory=dict)
    history: list[dict] = Field(default_factory=list)
    checkpoints: list[str] = Field(default_factory=list)
    experiment: ExperimentRecord | None = None
    current_seed: int | None = None
    current_update: int | None = None
    current_episode: int | None = None
    completed_updates: int | None = None
    completed_episodes: int | None = None
    latest_ppo_metrics: dict | None = None
    production_ready: bool = False
    production_generalization_claimed: bool = False


class SeedEvaluation(BaseModel):
    seed: int
    status: str
    message: str
    schedule: ScheduleDetails | None = None


class SeedEvaluationReport(BaseModel):
    experiment: ExperimentRecord
    results: list[SeedEvaluation]


class RefineResponse(BaseModel):
    solver_status: str
    optimality: str
    improved: bool
    adopted: bool
    message: str
    schedule: ScheduleDetails
    experiment: ExperimentRecord


class WorkspaceReport(BaseModel):
    scenario: ScenarioInfo
    scenarios: list[ScenarioInfo]
    graph: GraphReport
    power_model: PowerModelReport
    training: TrainingStatusModel
    comparison: ScheduleComparison | None = None
    synthetic_notice: str


class ModelActionRequest(BaseModel):
    version: str
    confirm_inferior: bool = False


class InferSavedRequest(BaseModel):
    scenario_id: str = "configured"
