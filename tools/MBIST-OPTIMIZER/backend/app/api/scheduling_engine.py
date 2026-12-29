"""Technique 1 HTTP API. Runs do not modify memories.csv or the shipped constraint file."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import settings
from app.core.errors import ConstraintConfigError, SchedulingError
from app.schemas.scheduling_engine import (
    BaselineRequest,
    ExperimentDefaults,
    GraphReport,
    GraphView,
    PowerModelReport,
    PPOScheduleRequest,
    RefineRequest,
    RefineResponse,
    SavedTrainingReport,
    TrainingConfigurationCatalog,
    ScheduleComparison,
    ScheduleDetails,
    SeedEvaluationReport,
    TrainingRequest,
    TrainingStatusModel,
    WorkspaceReport,
    ModelActionRequest,
    InferSavedRequest,
)
from app.techniques.scheduling.baselines import ALGORITHMS
from app.techniques.scheduling.graph import EDGE_TYPES
from app.techniques.scheduling.engine import ScheduleEngine
from app.techniques.scheduling.power_model import power_model_report

router = APIRouter(prefix="/scheduling", tags=["scheduling-engine"])
_engine = ScheduleEngine(settings)


def get_engine() -> ScheduleEngine:
    return _engine


def _call(func):
    try:
        return func()
    except SchedulingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ConstraintConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/workspace", response_model=WorkspaceReport)
def workspace(scenario_id: str = Query(default="configured"), engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.workspace(scenario_id))


@router.get("/graph", response_model=GraphReport)
def graph(engine: ScheduleEngine = Depends(get_engine)):
    return _call(engine.graph_report)


@router.post("/graph/validate", response_model=GraphReport)
def validate_graph(engine: ScheduleEngine = Depends(get_engine)):
    return _call(engine.graph_report)


@router.get("/graph/view", response_model=GraphView)
def graph_view(
    max_nodes: int = Query(default=160, ge=10, le=400),
    max_edges_per_type: int = Query(default=180, ge=0, le=800),
    seed: int = Query(default=7),
    edge_types: str = Query(default=""),
    engine: ScheduleEngine = Depends(get_engine),
):
    selected = [item.strip() for item in edge_types.split(",") if item.strip()] or list(EDGE_TYPES)
    return _call(lambda: engine.graph_view(max_nodes, max_edges_per_type, seed, selected))


@router.get("/train/saved", response_model=SavedTrainingReport)
def saved_training(engine: ScheduleEngine = Depends(get_engine)):
    return _call(engine.saved_training)


@router.get("/power-model", response_model=PowerModelReport)
def power_model():
    return power_model_report()


@router.get("/experiments")
def experiments(engine: ScheduleEngine = Depends(get_engine)):
    return _call(engine.experiments)


@router.post("/baselines", response_model=ScheduleComparison)
def baselines(body: BaselineRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.run_baselines(body.scenario_id))


@router.get("/comparison", response_model=ScheduleComparison)
def comparison(scenario_id: str = Query(default="configured"), engine: ScheduleEngine = Depends(get_engine)):
    def run():
        cached = engine._comparisons.get(scenario_id)
        return cached if cached is not None else engine.run_baselines(scenario_id)

    return _call(run)


@router.get("/schedules/{algorithm}", response_model=ScheduleDetails)
def schedule_details(
    algorithm: str,
    scenario_id: str = Query(default="configured"),
    seed: int | None = None,
    engine: ScheduleEngine = Depends(get_engine),
):
    if algorithm in ALGORITHMS:
        return _call(lambda: engine.run_baseline(scenario_id, algorithm))
    if algorithm == "ppo":
        return _call(lambda: engine.ppo_schedule(scenario_id, seed, True))
    if algorithm == "ppo_v2_placement_first":
        return _call(lambda: engine.ppo_v2_schedule(scenario_id, "placement_first", seed))
    if algorithm == "ppo_v2_sampled":
        return _call(lambda: engine.ppo_v2_schedule(scenario_id, "sampled", seed))
    raise HTTPException(status_code=422, detail="Unknown algorithm.")


@router.post("/train", response_model=TrainingStatusModel)
def train(body: TrainingRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(
        lambda: engine.start_training(
            body.scenario_id,
            body.seeds,
            body.updates,
            body.episodes_per_update,
            body.seed_mode,
            body.configuration_version,
        )
    )


@router.get("/train/status", response_model=TrainingStatusModel)
def train_status(engine: ScheduleEngine = Depends(get_engine)):
    return engine.training_status()


@router.get("/train/configurations", response_model=TrainingConfigurationCatalog)
def train_configurations(engine: ScheduleEngine = Depends(get_engine)):
    return _call(engine.training_configurations)


@router.get("/experiment-defaults", response_model=ExperimentDefaults)
def experiment_defaults(engine: ScheduleEngine = Depends(get_engine)):
    return _call(engine.experiment_defaults)


@router.post("/ppo/evaluate", response_model=SeedEvaluationReport)
def evaluate_seeds(body: PPOScheduleRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.evaluate_seeds(body.scenario_id, body.seed_mode, body.seeds, body.greedy))


@router.post("/ppo/schedule", response_model=ScheduleDetails)
def ppo_schedule(body: PPOScheduleRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.ppo_schedule(body.scenario_id, body.seed, body.greedy))


@router.post("/cpsat", response_model=RefineResponse)
def cpsat(body: RefineRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.refine(body.scenario_id, body.algorithm, body.time_limit_s, body.seed, body.time_limit_mode))


@router.get("/models")
def model_catalog(engine: ScheduleEngine = Depends(get_engine)):
    return engine.model_catalog()


@router.get("/models/active")
def active_model(engine: ScheduleEngine = Depends(get_engine)):
    return engine.active_model()


@router.get("/models/inference-status")
def inference_status(engine: ScheduleEngine = Depends(get_engine)):
    return engine.inference_status()


@router.post("/models/promote")
def promote_model(body: ModelActionRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.promote_model(body.version, body.confirm_inferior))


@router.post("/models/rollback")
def rollback_model(body: ModelActionRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.rollback_model(body.version))


@router.post("/models/deprecate")
def deprecate_model(body: ModelActionRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.deprecate_model(body.version))


@router.post("/models/infer", response_model=ScheduleDetails)
def infer_saved(body: InferSavedRequest, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.infer_saved_model(body.scenario_id))


@router.get("/models/{version}/evaluation")
def model_evaluation(version: str, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.model_detail(version)["evaluation"])


@router.get("/models/{version}/compatibility")
def model_compatibility(version: str, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.validate_model(version))


@router.get("/models/{version}")
def model_detail(version: str, engine: ScheduleEngine = Depends(get_engine)):
    return _call(lambda: engine.model_detail(version))
