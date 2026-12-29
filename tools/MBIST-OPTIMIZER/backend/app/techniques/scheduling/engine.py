"""Technique 1 orchestration. The constraint JSON is read and not rewritten by a run."""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict
from pathlib import Path

from app.core.config import PROJECT_ROOT, SYNTHETIC_NOTICE, Settings
from app.core.errors import SchedulingError
from app.data.loader import DatasetRepository
from app.schemas.scheduling_engine import (
    ExperimentDefaults,
    ExperimentRecord,
    GraphReport,
    RefineResponse,
    ScenarioInfo,
    ScheduleComparison,
    ScheduleDetails,
    ScheduleMetricsModel,
    SeedEvaluation,
    SeedEvaluationReport,
    TrainingStatusModel,
    WorkspaceReport,
)
from app.techniques.scheduling.baselines import ALGORITHMS, pack
from app.techniques.scheduling.constraints import ConstraintStore
from app.techniques.scheduling.cpsat import refine_schedule
from app.techniques.scheduling.graph import DEFAULT_KNN_K, build_memory_graph, graph_summary, sample_graph_view
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.metrics import evaluate_schedule
from app.techniques.scheduling.model_store import ModelRegistry
from app.techniques.scheduling.models import ModelSpec
from app.techniques.scheduling.power_model import power_model_report
from app.techniques.scheduling.ppo_v2_inference import run_inference as run_ppo_v2_inference
from app.techniques.scheduling.ppo import (
    IMPLEMENTED_REWARD_VERSION,
    architecture_dict,
    generate_ppo_schedule,
    load_ppo_config,
    resolve_training_configuration,
    train_policies,
)
from app.techniques.scheduling.experiment_settings import (
    AUTOMATIC_SEEDS,
    SEED_NOTE,
    optimality_proven,
    resolve_seeds,
    resolve_time_limit,
)
from app.techniques.scheduling.scenarios import SCENARIO_IDS, ActiveRules, resolve_scenario


class ScheduleEngine:
    def __init__(self, settings: Settings, repository: DatasetRepository | None = None, store: ConstraintStore | None = None) -> None:
        self.settings = settings
        self.repository = repository or DatasetRepository(settings.data_dir)
        self.store = store or ConstraintStore(settings.constraints_path)
        self.reports_dir = Path(settings.reports_dir) / "technique1"
        self.models = ModelRegistry(Path(settings.models_dir))
        self._lock = threading.Lock()
        self._training = TrainingStatusModel(
            state="idle",
            message="No training run has been started in this process.",
        )
        self._comparisons: dict[str, ScheduleComparison] = {}
        self._experiment_seq = 0
        self._training_thread: threading.Thread | None = None
        self._closing = False

    def inventory(self) -> Inventory:
        inventory = Inventory(self.repository.get().memories)
        if not inventory.ok:
            raise SchedulingError("Memory inventory failed validation: " + "; ".join(inventory.issues))
        return inventory

    def rules(self, scenario_id: str) -> ActiveRules:
        return resolve_scenario(self.store.load(), scenario_id)

    def scenario_info(self, scenario_id: str) -> ScenarioInfo:
        return ScenarioInfo.model_validate(self.rules(scenario_id).public_dict())

    def scenarios(self) -> list[ScenarioInfo]:
        return [self.scenario_info(scenario_id) for scenario_id in SCENARIO_IDS]

    def graph_report(self) -> GraphReport:
        inventory = Inventory(self.repository.get().memories)
        graph = build_memory_graph(inventory, knn_k=DEFAULT_KNN_K)
        payload = graph_summary(graph)
        payload["architecture"] = architecture_dict(ModelSpec(), graph.category_cardinalities)
        return GraphReport.model_validate(payload)

    def graph_view(self, max_nodes: int, max_edges_per_type: int, seed: int, edge_types: list[str]) -> dict:
        inventory = Inventory(self.repository.get().memories)
        graph = build_memory_graph(inventory, knn_k=DEFAULT_KNN_K)
        if graph.issues:
            raise SchedulingError("Graph validation failed: " + "; ".join(graph.issues))
        try:
            return sample_graph_view(inventory, graph, edge_types, max_nodes, max_edges_per_type, seed)
        except ValueError as exc:
            raise SchedulingError(str(exc)) from exc

    def saved_training(self) -> dict:
        records = []
        if self.reports_dir.is_dir():
            for path in sorted(self.reports_dir.glob("ppo_*_history.json")):
                records.append(_read_history(path))
        v2_records = []
        v2_dir = self.reports_dir / "ppo_v2"
        if v2_dir.is_dir():
            for path in sorted(v2_dir.glob("ppo_*_history.json")):
                v2_records.append(_read_history(path))
        return {"records": records, "v2_records": v2_records, "production_generalization_claimed": False}

    def training_configurations(self) -> dict:
        """Read V1 and V2 files. Does not start training or write a checkpoint."""
        v2_path = PROJECT_ROOT / "config" / "technique1_training_v2.json"
        try:
            v1 = resolve_training_configuration(None, v1_path=self.settings.training_config_path, v2_path=v2_path)
            v2 = resolve_training_configuration("v2", v1_path=self.settings.training_config_path, v2_path=v2_path)
        except ValueError as exc:
            raise SchedulingError(str(exc)) from exc
        return {
            "default_configuration_version": "v1",
            "configurations": [
                _configuration_summary(v1, "PPO V1 — Existing training configuration", self.reports_dir, True, False),
                _configuration_summary(v2, "PPO V2 — Instrumented experimental configuration", self.reports_dir / "ppo_v2", False, True),
            ],
        }

    def die_means(self) -> tuple[float, float]:
        dies = self.repository.get().dies
        return round(float(dies["t_march_ms"].mean()), 3), round(float(dies["t_total_baseline_ms"].mean()), 3)

    def run_baseline(self, scenario_id: str, algorithm: str) -> ScheduleDetails:
        if algorithm not in ALGORITHMS:
            raise SchedulingError(f"Unknown baseline algorithm: {algorithm}")
        inventory = self.inventory()
        rules = self.rules(scenario_id)
        sessions, omitted, elapsed = pack(inventory, rules, algorithm)
        return self._details(sessions, omitted, inventory, rules, algorithm, elapsed, None)

    def run_baselines(self, scenario_id: str) -> ScheduleComparison:
        rows = [self.run_baseline(scenario_id, algorithm).metrics for algorithm in ALGORITHMS]
        comparison = self._comparison(scenario_id, rows)
        self._comparisons[scenario_id] = comparison
        return comparison

    def refine(
        self,
        scenario_id: str,
        algorithm: str,
        time_limit_s: float | None,
        seed: int | None = None,
        time_limit_mode: str | None = None,
    ) -> RefineResponse:
        inventory = self.inventory()
        budget = resolve_time_limit(time_limit_mode, inventory.n, time_limit_s)
        rules = self.rules(scenario_id)
        model_inference = None
        if algorithm == "saved_model":
            loaded = self.models.infer(inventory, self.repository.get().memories, rules)
            sessions, omitted = loaded["sessions"], loaded["omitted"]
            model_inference = dict(loaded["model_inference"])
        else:
            sessions, omitted, _elapsed = self._source_schedule(inventory, rules, algorithm, seed)
        outcome = refine_schedule(sessions, omitted, inventory, rules, budget["time_limit_s"])
        details = self._details(
            outcome["sessions"],
            outcome["omitted"],
            inventory,
            rules,
            f"cpsat:{algorithm}",
            outcome["elapsed_s"],
            outcome["solver_status"],
        )
        if model_inference is not None:
            model_inference["cpsat"] = {
                "time_limit_mode": budget["time_limit_mode"],
                "time_limit_s": budget["time_limit_s"],
                "time_limit_reason": budget["time_limit_reason"],
                "solver_status": outcome["solver_status"],
                "optimality": outcome["optimality"],
            }
            model_inference["metrics"] = {
                "inventory_makespan_ms": details.metrics.inventory_makespan_ms,
                "total_sessions": details.metrics.total_sessions,
                "feasible": details.metrics.feasible,
                "maximum_session_power_mw": details.metrics.maximum_session_power_mw,
                "average_session_power_mw": details.metrics.average_session_power_mw,
            }
            details = details.model_copy(update={"model_inference": model_inference})
        proven = optimality_proven(outcome["solver_status"], outcome["optimality"])
        experiment = ExperimentRecord(
            seed_mode=None,
            seeds=[] if seed is None else [seed],
            seed_count=0 if seed is None else 1,
            seed_changed_during_run=False,
            time_limit_mode=budget["time_limit_mode"],
            time_limit_s=budget["time_limit_s"],
            automatic_time_limit_s=budget["automatic_time_limit_s"],
            time_limit_reason=budget["time_limit_reason"],
            memory_count=budget["memory_count"],
            optimal_setting_claimed=False,
            solver_status=outcome["solver_status"],
            optimality=outcome["optimality"],
            optimality_proven=proven,
            note="Solver status is the status returned by CP-SAT. A time limit without a proof is not optimality.",
        )
        self._write_experiment(f"cpsat_{scenario_id}_{algorithm}", experiment)
        return RefineResponse(
            solver_status=outcome["solver_status"],
            optimality=outcome["optimality"],
            improved=outcome["improved"],
            adopted=outcome["adopted"],
            message=outcome["message"],
            schedule=details,
            experiment=experiment,
        )

    def experiment_defaults(self) -> ExperimentDefaults:
        inventory = self.inventory()
        budget = resolve_time_limit("automatic", inventory.n, None)
        return ExperimentDefaults(
            automatic_seeds=list(AUTOMATIC_SEEDS),
            seed_count=len(AUTOMATIC_SEEDS),
            memory_count=inventory.n,
            automatic_time_limit_s=budget["time_limit_s"],
            time_limit_reason=budget["time_limit_reason"],
            note=SEED_NOTE,
        )

    def start_training(
        self,
        scenario_id: str,
        seeds: list[int] | None,
        updates: int | None,
        episodes: int | None,
        seed_mode: str | None = None,
        configuration_version: str | None = None,
    ) -> TrainingStatusModel:
        if self._closing:
            raise SchedulingError("The service is shutting down. Training was not started.")
        try:
            selected = resolve_training_configuration(
                configuration_version,
                v1_path=self.settings.training_config_path,
                v2_path=PROJECT_ROOT / "config" / "technique1_training_v2.json",
            )
        except ValueError as exc:
            raise SchedulingError(str(exc)) from exc
        config = selected["config"]
        mode, resolved = resolve_seeds(seed_mode, seeds, list(config.seeds))
        config.seeds = list(resolved)
        if updates is not None:
            config.updates = updates
        if episodes is not None:
            config.episodes_per_update = episodes
        if not config.seeds or config.updates < 1 or config.episodes_per_update < 1:
            raise SchedulingError("Training needs at least one seed, one update, and one episode.")
        if list(config.seeds) != resolved:
            raise SchedulingError("The seed list changed before the run started. Training was not started.")
        if config.reward_version != IMPLEMENTED_REWARD_VERSION:
            raise SchedulingError(
                f"Reward version {config.reward_version!r} is not implemented. Training was not started."
            )
        identity = {
            "configuration_version": selected["configuration_version"],
            "configuration_path": selected["configuration_path"],
            "configuration_sha256": selected["configuration_sha256"],
            "scenario_id": scenario_id,
            "reward_version": config.reward_version,
            "seeds": list(resolved),
            "hyperparameters": asdict(config),
        }
        experiment = ExperimentRecord(
            seed_mode=mode,
            seeds=list(resolved),
            seed_count=len(resolved),
            seed_changed_during_run=False,
            configuration_version=identity["configuration_version"],
            configuration_path=identity["configuration_path"],
            configuration_sha256=identity["configuration_sha256"],
            scenario_id=scenario_id,
            reward_version=config.reward_version,
            hyperparameters=identity["hyperparameters"],
            note=SEED_NOTE,
        )
        self.rules(scenario_id)
        self.inventory()
        version_name = identity["configuration_version"]
        with self._lock:
            if self._training.state == "running":
                raise SchedulingError("Training is already running in this process.")
            self._training = TrainingStatusModel(
                state="running",
                message=(
                    f"PPO {version_name} training is running on the synthetic inventory. "
                    "A finished run is not production evidence."
                ),
                scenario_id=scenario_id,
                configuration_version=version_name,
                configuration_sha256=identity["configuration_sha256"],
                config=identity["hyperparameters"],
                experiment=experiment,
                completed_updates=0,
                completed_episodes=0,
                latest_ppo_metrics=None,
                production_generalization_claimed=False,
            )
        self._write_experiment(
            f"ppo_train_{version_name}_{scenario_id}",
            experiment,
            self.reports_dir / "ppo_v2" if version_name == "v2" else self.reports_dir,
        )
        self._training_started_at = time.perf_counter()
        thread = threading.Thread(
            target=self._train_worker,
            args=(scenario_id, config, experiment, identity),
            daemon=True,
        )
        self._training_thread = thread
        thread.start()
        return self._training

    def startup(self) -> None:
        self._closing = False

    def shutdown(self, timeout_s: float) -> bool:
        """Refuse new training and wait briefly for an active run. Returns True when idle."""
        self._closing = True
        thread = self._training_thread
        if thread is None:
            return True
        thread.join(timeout_s)
        return not thread.is_alive()

    def training_status(self) -> TrainingStatusModel:
        with self._lock:
            return self._training.model_copy(deep=True)

    def ppo_schedule(self, scenario_id: str, seed: int | None, greedy: bool) -> ScheduleDetails:
        config = load_ppo_config(self.settings.training_config_path)
        chosen = seed if seed is not None else config.seeds[0]
        checkpoint = self.reports_dir / f"ppo_{scenario_id}_seed{chosen}.pt"
        if not checkpoint.is_file():
            raise SchedulingError(
                "No trained policy exists for this scenario and seed. "
                "No PPO schedule was fabricated."
            )
        inventory = self.inventory()
        rules = self.rules(scenario_id)
        sessions, omitted, elapsed = generate_ppo_schedule(inventory, rules, checkpoint, greedy=greedy)
        return self._details(sessions, omitted, inventory, rules, f"ppo_seed{chosen}", elapsed, None)

    def ppo_v2_schedule(self, scenario_id: str, decoder: str = "placement_first", seed: int | None = None) -> ScheduleDetails:
        inventory = self.inventory()
        rules = self.rules(scenario_id)
        outcome = run_ppo_v2_inference(inventory, rules, decoder, 40000 if seed is None else seed)
        algorithm = "ppo_v2_placement_first" if decoder == "placement_first" else "ppo_v2_sampled"
        details = self._details(outcome["sessions"], outcome["omitted"], inventory, rules, algorithm, outcome["elapsed_s"], None)
        model = dict(outcome["model"])
        model["scenario_id"] = scenario_id
        model["memory_count"] = inventory.n
        model["inference_runtime_s"] = details.metrics.execution_time_s
        model["simulated_march_makespan_ms"] = details.metrics.inventory_makespan_ms
        return details.model_copy(update={"model_inference": model})

    def evaluate_seeds(self, scenario_id: str, seed_mode: str | None, seeds: list[int] | None, greedy: bool) -> SeedEvaluationReport:
        config = load_ppo_config(self.settings.training_config_path)
        mode, resolved = resolve_seeds(seed_mode, seeds, list(config.seeds))
        results: list[SeedEvaluation] = []
        for seed in resolved:
            checkpoint = self.reports_dir / f"ppo_{scenario_id}_seed{seed}.pt"
            if not checkpoint.is_file():
                results.append(
                    SeedEvaluation(
                        seed=seed,
                        status="not_trained",
                        message="No trained policy exists for this scenario and seed. No schedule was fabricated.",
                    )
                )
                continue
            results.append(
                SeedEvaluation(
                    seed=seed,
                    status="evaluated",
                    message="Greedy policy decode for this seed." if greedy else "Sampled decode for this seed.",
                    schedule=self.ppo_schedule(scenario_id, seed, greedy),
                )
            )
        experiment = ExperimentRecord(
            seed_mode=mode,
            seeds=list(resolved),
            seed_count=len(resolved),
            seed_changed_during_run=False,
            note=SEED_NOTE,
        )
        self._write_experiment(f"ppo_eval_{scenario_id}", experiment)
        return SeedEvaluationReport(experiment=experiment, results=results)

    def model_catalog(self) -> dict:
        return self.models.report()

    def model_detail(self, version: str) -> dict:
        return self.models.detail(version)

    def active_model(self) -> dict:
        return self.models.active_payload()

    def inference_status(self) -> dict:
        return self.models.inference_status()

    def promote_model(self, version: str, confirm_inferior: bool) -> dict:
        return self.models.promote(version, confirm_inferior)

    def rollback_model(self, version: str) -> dict:
        return self.models.rollback(version)

    def deprecate_model(self, version: str) -> dict:
        return self.models.deprecate(version)

    def validate_model(self, version: str) -> dict:
        return self.models.validate_version(version, self.repository.get().memories)

    def infer_saved_model(self, scenario_id: str) -> ScheduleDetails:
        inventory = self.inventory()
        rules = self.rules(scenario_id)
        outcome = self.models.infer(inventory, self.repository.get().memories, rules)
        details = self._details(
            outcome["sessions"],
            outcome["omitted"],
            inventory,
            rules,
            f"saved_model:{outcome['model_inference']['model_version']}",
            outcome["elapsed_s"],
            None,
        )
        return details.model_copy(update={"model_inference": outcome["model_inference"]})

    def _on_training_progress(self, event: dict) -> None:
        with self._lock:
            current = self._training
            phase = event.get("phase")
            version_name = current.configuration_version or "unspecified"
            update = {
                "current_seed": event.get("seed"),
                "current_update": event.get("update"),
                "current_episode": event.get("episode"),
                "message": (
                    f"Training {version_name}, scenario {current.scenario_id}, "
                    f"seed {event.get('seed')}, update {event.get('update')}, episode {event.get('episode')}. "
                    "This run is not production evidence."
                ),
            }
            if phase == "episode_recorded":
                history = list(current.history)
                history.append(
                    {
                        "metric_kind": "sampled_training_episode",
                        "seed": event.get("seed"),
                        "update": event.get("update"),
                        "episode": event.get("episode"),
                        "reward": event.get("episode_reward"),
                        "makespan_ms": event.get("makespan_ms"),
                        "sessions": event.get("sessions"),
                        "feasible": event.get("feasible"),
                        "constraint_violations": event.get("constraint_violations"),
                    }
                )
                update["history"] = history
                update["completed_episodes"] = (current.completed_episodes or 0) + 1
            elif phase == "update_recorded":
                update["completed_updates"] = (current.completed_updates or 0) + 1
                update["latest_ppo_metrics"] = event.get("metrics")
            self._training = current.model_copy(update=update)

    def workspace(self, scenario_id: str) -> WorkspaceReport:
        return WorkspaceReport(
            scenario=self.scenario_info(scenario_id),
            scenarios=self.scenarios(),
            graph=self.graph_report(),
            power_model=power_model_report(),
            training=self.training_status(),
            comparison=self._comparisons.get(scenario_id),
            synthetic_notice=SYNTHETIC_NOTICE,
        )

    def experiments(self) -> dict:
        histories = []
        if self.reports_dir.is_dir():
            histories = sorted(path.name for path in self.reports_dir.glob("ppo_*_history.json"))
        return {
            "constraint_file_is_source_of_truth": True,
            "runs_do_not_overwrite_constraint_file": True,
            "scenarios": [item.model_dump() for item in self.scenarios()],
            "training": self.training_status().model_dump(),
            "saved_training_histories": histories,
            "power_model": power_model_report(),
            "production_ready": False,
        }

    def _train_worker(self, scenario_id: str, config, experiment: ExperimentRecord, identity: dict) -> None:
        version_name = identity["configuration_version"]
        try:
            if list(config.seeds) != list(experiment.seeds):
                raise SchedulingError("The seed list changed during the run. Training stopped without replacing those seeds.")
            if version_name == "v2" and config.checkpoint_output_directory != "ppo_v2":
                raise SchedulingError("V2 refused to write outside ppo_v2. V1 checkpoints were not used.")
            record = train_policies(
                self.inventory(),
                self.rules(scenario_id),
                config,
                self.reports_dir,
                on_progress=self._on_training_progress,
            )
            record.update(
                {
                    "configuration_version": version_name,
                    "configuration_path": identity["configuration_path"],
                    "configuration_sha256": identity["configuration_sha256"],
                    "scenario_id": scenario_id,
                    "reward_version": identity["reward_version"],
                    "hyperparameters": identity["hyperparameters"],
                    "seeds": list(identity["seeds"]),
                    "experiment": experiment.model_dump(),
                }
            )
            started = getattr(self, "_training_started_at", None)
            duration = 0.0 if started is None else time.perf_counter() - started
            if version_name == "v2":
                output = Path(record["checkpoint_directory"]).resolve()
                v1_root = self.reports_dir.resolve()
                if output == v1_root or v1_root not in output.parents or output.name != "ppo_v2":
                    raise SchedulingError("V2 refused to write into the V1 reports directory. No V1 checkpoint was replaced.")
                record["model_version"] = None
                record["published_to_registry"] = False
                history_path = output / f"ppo_{scenario_id}_history.json"
                history_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
                message = (
                    f"{record['message']} Saved the V2 checkpoints under {output.name}. "
                    "They were not added to the model registry and were not activated."
                )
            else:
                published = self.models.publish_trained_run(
                    self.inventory(),
                    self.repository.get().memories,
                    self.rules(scenario_id),
                    config,
                    self.reports_dir,
                    record["history"],
                    duration,
                )
                record["model_version"] = published
                record["published_to_registry"] = True
                history_path = self.reports_dir / f"ppo_{scenario_id}_history.json"
                history_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
                message = (
                    f"{record['message']} Saved {published['version']} with status {published['status']}. "
                    "It was not activated. Promote it explicitly if you want inference to use it."
                )
            status = TrainingStatusModel(
                state="completed",
                message=message,
                scenario_id=scenario_id,
                configuration_version=version_name,
                configuration_sha256=identity["configuration_sha256"],
                config=record["config"],
                history=record["history"],
                checkpoints=record["checkpoints"],
                experiment=experiment,
                production_generalization_claimed=False,
            )
        except Exception as exc:
            failed = experiment.model_copy(update={"note": f"{experiment.note} Training failed: {exc}"})
            self._write_experiment(
                f"ppo_train_{version_name}_{scenario_id}_failed",
                failed,
                self.reports_dir / "ppo_v2" if version_name == "v2" else self.reports_dir,
            )
            status = TrainingStatusModel(
                state="failed",
                message=str(exc),
                scenario_id=scenario_id,
                configuration_version=version_name,
                configuration_sha256=identity["configuration_sha256"],
                experiment=failed,
                production_generalization_claimed=False,
            )
        with self._lock:
            self._training = status

    def _write_experiment(self, name: str, experiment: ExperimentRecord, reports_root: Path | None = None) -> None:
        directory = (self.reports_dir if reports_root is None else reports_root) / "experiments"
        directory.mkdir(parents=True, exist_ok=True)
        safe = "".join(character if character.isalnum() or character in {"-", "_"} else "_" for character in name)
        self._experiment_seq += 1
        path = directory / f"{safe}_{self._experiment_seq}.json"
        path.write_text(json.dumps(experiment.model_dump(), indent=2) + "\n", encoding="utf-8")

    def _source_schedule(self, inventory, rules: ActiveRules, algorithm: str, seed: int | None):
        if algorithm in ALGORITHMS:
            return pack(inventory, rules, algorithm)
        if algorithm == "ppo":
            config = load_ppo_config(self.settings.training_config_path)
            chosen = seed if seed is not None else config.seeds[0]
            checkpoint = self.reports_dir / f"ppo_{rules.scenario_id}_seed{chosen}.pt"
            if not checkpoint.is_file():
                raise SchedulingError("CP-SAT cannot refine a PPO schedule because no checkpoint exists for this scenario.")
            return generate_ppo_schedule(inventory, rules, checkpoint, greedy=True)
        if algorithm == "saved_model":
            outcome = self.models.infer(inventory, self.repository.get().memories, rules)
            return outcome["sessions"], outcome["omitted"], outcome["elapsed_s"]
        raise SchedulingError("Refinement accepts a baseline name, 'ppo', or 'saved_model'.")

    def _details(self, sessions, omitted, inventory, rules, algorithm, elapsed, solver_status) -> ScheduleDetails:
        metrics = evaluate_schedule(sessions, omitted, inventory, rules, algorithm, elapsed, solver_status)
        die_march, die_total = self.die_means()
        assignments = []
        for session in metrics["sessions"]:
            for mem_id in session["memory_ids"]:
                index = inventory.index_of(mem_id)
                assignments.append(
                    {
                        "mem_id": mem_id,
                        "session_index": session["session_index"],
                        "march_ss_time_us": round(float(inventory.duration_us[index]), 3),
                        "test_power_mw": round(float(inventory.power_mw[index]), 3),
                        "controller_id": inventory.controller[index],
                        "irdrop_zone": inventory.zone[index],
                        "power_domain": inventory.domain[index],
                        "mem_type": inventory.categories["mem_type"][index],
                    }
                )
        return ScheduleDetails(
            metrics=ScheduleMetricsModel.model_validate(metrics),
            assignments=assignments,
            scenario=ScenarioInfo.model_validate(rules.public_dict()),
            die_march_mean_ms=die_march,
            die_total_mean_ms=die_total,
            synthetic_notice=SYNTHETIC_NOTICE,
        )

    def _comparison(self, scenario_id: str, rows: list[ScheduleMetricsModel]) -> ScheduleComparison:
        die_march, die_total = self.die_means()
        return ScheduleComparison(
            scenario=self.scenario_info(scenario_id),
            serial_baseline_ms=rows[-1].serial_baseline_ms if rows else 0.0,
            die_march_mean_ms=die_march,
            die_total_mean_ms=die_total,
            die_metrics_not_used_for_savings=True,
            algorithms=rows,
            synthetic_notice=SYNTHETIC_NOTICE,
        )


def _configuration_summary(selected: dict, label: str, output: Path, publishes: bool, experimental: bool) -> dict:
    config = selected["config"]
    try:
        directory = str(output.resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        directory = str(output)
    try:
        configuration_path = str(Path(selected["configuration_path"]).resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        configuration_path = selected["configuration_path"]
    return {
        "configuration_version": selected["configuration_version"],
        "label": label,
        "configuration_path": configuration_path,
        "configuration_sha256": selected["configuration_sha256"],
        "reward_version": config.reward_version,
        "seeds": list(config.seeds),
        "updates": config.updates,
        "episodes_per_update": config.episodes_per_update,
        "evaluation_rollouts": config.evaluation_rollouts,
        "checkpoint_output_directory": directory,
        "gamma": config.gamma,
        "gae_lambda": config.gae_lambda,
        "publishes_to_registry": publishes,
        "activates_checkpoint": False,
        "experimental": experimental,
    }


def _read_history(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {
            "source_file": path.name,
            "scenario_id": None,
            "status": "unreadable",
            "message": "The saved training file could not be parsed. No history was invented.",
            "history": [],
            "update_metrics": [],
            "training_duration_recorded": False,
            "production_generalization_claimed": False,
        }
    history = []
    for row in payload.get("history", []):
        if not isinstance(row, dict):
            continue
        item = dict(row)
        kind = item.get("metric_kind")
        if kind is None:
            item["metric_kind"] = "sampled_training_episode"
        elif kind != "sampled_training_episode":
            continue
        item["training_duration_s"] = item.get("training_duration_s")
        history.append(item)
    duration_recorded = any(row.get("training_duration_s") is not None for row in history)
    update_metrics = [row for row in payload.get("update_metrics", []) if isinstance(row, dict)]
    configuration_version = payload.get("configuration_version")
    if configuration_version not in {"v1", "v2"}:
        configuration_version = "v2" if path.parent.name == "ppo_v2" else "v1"
    return {
        "source_file": path.name,
        "scenario_id": payload.get("scenario_id"),
        "status": payload.get("status"),
        "message": payload.get("message"),
        "configuration_version": configuration_version,
        "history": history,
        "update_metrics": update_metrics,
        "training_duration_recorded": duration_recorded,
        "production_generalization_claimed": False,
    }
