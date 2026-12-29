"""Versioned state_dict checkpoints. Training publishes a version. Inference only loads one."""

from __future__ import annotations

import hashlib
import json
import os
import pickle
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import torch

from app.core.errors import SchedulingError
from app.techniques.scheduling.baselines import pack
from app.techniques.scheduling.graph import EDGE_TYPES, apply_saved_preprocessing, build_memory_graph
from app.techniques.scheduling.inventory import CATEGORICAL_FEATURES, NUMERIC_FEATURES, Inventory
from app.techniques.scheduling.metrics import evaluate_schedule, violation_count
from app.techniques.scheduling.models import ModelSpec, SchedulingPolicy, critic_input_width
from app.techniques.scheduling.ppo import PPOConfig, apply_saved_critic_width, infer_loaded_policy

PREPROCESSING_VERSION = "technique1-preprocessing-v1"
ARCHITECTURE_VERSION = "gnn-pointer-ppo-v1"
NO_MODEL_MESSAGE = (
    "No compatible trained AI model is available. "
    "Train and evaluate a model before generating an AI schedule."
)
WEIGHT_FILES = ("gnn_weights.pt", "pointer_weights.pt", "ppo_policy.pt")


def dataset_fingerprint(frame: pd.DataFrame) -> dict:
    ordered = frame.sort_values("mem_id") if "mem_id" in frame.columns else frame
    raw = ordered.to_csv(index=False).encode("utf-8")
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "row_count": int(len(ordered)),
        "columns": list(ordered.columns),
    }


def capture_preprocessing(inventory: Inventory, knn_k: int) -> dict:
    graph = build_memory_graph(inventory, knn_k=knn_k)
    mappings = {}
    for name in CATEGORICAL_FEATURES:
        uniques = sorted(set(inventory.categories[name]))
        mappings[name] = {value: index for index, value in enumerate(uniques)}
    return {
        "preprocessing_version": PREPROCESSING_VERSION,
        "numeric_features": list(NUMERIC_FEATURES),
        "categorical_features": list(CATEGORICAL_FEATURES),
        "numeric_mean": [float(value) for value in graph.numeric_mean],
        "numeric_std": [float(value) for value in graph.numeric_std],
        "categorical_mappings": mappings,
        "category_cardinalities": list(graph.category_cardinalities),
        "knn_k": knn_k,
        "edge_types": list(EDGE_TYPES),
        "normalization": "z-score saved from the training inventory; constant columns are 0",
    }


class ModelRegistry:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self._lock = threading.Lock()

    def report(self) -> dict:
        with self._lock:
            registry = self._read()
            self._reconcile(registry)
            return {
                "active_version": registry.get("active_version"),
                "models": [_summary(registry, item) for item in registry.get("models", [])],
                "production_generalization_claimed": False,
            }

    def detail(self, version: str) -> dict:
        with self._lock:
            registry = self._read()
            entry = self._entry(registry, version)
            directory = self._version_dir(version)
            metadata = _read_json(directory / "metadata.json")
            evaluation = _read_json(directory / "evaluation.json")
            return {
                "version": version,
                "status": entry["status"],
                "active": registry.get("active_version") == version,
                "created_at": entry["created_at"],
                "seeds": metadata.get("seeds", []),
                "inference_seed": metadata.get("inference_seed"),
                "dataset_fingerprint": metadata.get("dataset_fingerprint", {}).get("sha256"),
                "preprocessing_version": metadata.get("preprocessing_version"),
                "architecture_version": metadata.get("architecture_version"),
                "evaluation_status": evaluation.get("verdict"),
                "verdict": evaluation.get("verdict"),
                "metadata": metadata,
                "evaluation": evaluation,
                "training_history": metadata.get("training_history", []),
                "production_generalization_claimed": False,
            }

    def publish_trained_run(
        self,
        inventory: Inventory,
        frame: pd.DataFrame,
        rules,
        config: PPOConfig,
        reports_dir: Path,
        history: list[dict],
        training_duration_s: float,
    ) -> dict:
        preprocessing = capture_preprocessing(inventory, config.knn_k)
        fingerprint = dataset_fingerprint(frame)
        seed_results = []
        policies: dict[int, SchedulingPolicy] = {}
        for seed in config.seeds:
            path = reports_dir / f"ppo_{rules.scenario_id}_seed{seed}.pt"
            if not path.is_file():
                raise SchedulingError(f"Training finished without a checkpoint for seed {seed}. No model version was published.")
            policy = _policy_from_training_file(path, config)
            policies[seed] = policy
            graph = apply_saved_preprocessing(inventory, preprocessing)
            if graph.issues:
                raise SchedulingError("Preprocessing could not be applied after training: " + "; ".join(graph.issues))
            sessions, omitted, elapsed = infer_loaded_policy(policy, inventory, rules, graph, seed)
            metrics = evaluate_schedule(sessions, omitted, inventory, rules, f"ppo_seed{seed}", elapsed, None)
            seed_results.append(_metrics_row(seed, metrics, elapsed))
        baselines = []
        for algorithm in ("memory_id_first_fit", "first_fit_decreasing", "longest_processing_time"):
            sessions, omitted, elapsed = pack(inventory, rules, algorithm)
            metrics = evaluate_schedule(sessions, omitted, inventory, rules, algorithm, elapsed, None)
            baselines.append(_metrics_row(None, metrics, elapsed, algorithm=algorithm))
        verdict, inference_seed = _compare(seed_results, baselines)
        status = "experimental" if verdict == "worse" else "evaluated"
        created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        with self._lock:
            registry = self._read()
            version = _next_version(registry)
            metadata = {
                "version": version,
                "status": status,
                "created_at": created_at,
                "architecture_version": ARCHITECTURE_VERSION,
                "preprocessing_version": PREPROCESSING_VERSION,
                "seeds": list(config.seeds),
                "inference_seed": inference_seed,
                "seed_changed_during_run": False,
                "hyperparameters": _hyperparameters(config),
                "dataset_fingerprint": fingerprint,
                "training_duration_s": round(training_duration_s, 3),
                "training_history": history,
                "scenario_id": rules.scenario_id,
                "production_generalization_claimed": False,
                "convergence_guaranteed": False,
                "note": "This checkpoint was saved after training and evaluation. It is not active until it is promoted.",
            }
            evaluation = {
                "scenario_id": rules.scenario_id,
                "verdict": verdict,
                "superior_claimed": False,
                "promoted": False,
                "seeds": seed_results,
                "baselines": baselines,
                "inference_seed": inference_seed,
                "seed_variation": _seed_variation(seed_results),
                "production_generalization_claimed": False,
                "power_note": "Session power is a sum of synthetic test_power_mw, not measured silicon power.",
            }
            self._write_version(version, policies[inference_seed], policies, preprocessing, metadata, evaluation)
            registry.setdefault("models", []).append(
                {
                    "version": version,
                    "status": status,
                    "created_at": created_at,
                    "evaluation_makespan_ms": _seed_makespan(seed_results, inference_seed),
                    "feasible": _seed_feasible(seed_results, inference_seed),
                    "verdict": verdict,
                }
            )
            self._write_registry(registry)
        return {"version": version, "status": status, "verdict": verdict, "active": False}

    def promote(self, version: str, confirm_inferior: bool) -> dict:
        with self._lock:
            registry = self._read()
            entry = self._entry(registry, version)
            if entry["status"] == "deprecated":
                raise SchedulingError("A deprecated model was not promoted. Roll it back if you intend to use it.")
            if entry.get("verdict") == "worse" and not confirm_inferior:
                raise SchedulingError(
                    "This model is worse than the baselines on the saved evaluation. "
                    "It was not promoted. Confirm the inferior model explicitly to activate it."
                )
            for item in registry.get("models", []):
                if item["version"] != version and item["status"] == "active":
                    item["status"] = "evaluated"
            entry["status"] = "active"
            registry["active_version"] = version
            self._write_status_file(version, "active")
            self._write_registry(registry)
            return self._active_payload(registry)

    def deprecate(self, version: str) -> dict:
        with self._lock:
            registry = self._read()
            entry = self._entry(registry, version)
            entry["status"] = "deprecated"
            if registry.get("active_version") == version:
                registry["active_version"] = None
            self._write_status_file(version, "deprecated")
            self._write_registry(registry)
            return self._active_payload(registry)

    def rollback(self, version: str) -> dict:
        with self._lock:
            registry = self._read()
            entry = self._entry(registry, version)
            for item in registry.get("models", []):
                if item["status"] == "active" and item["version"] != version:
                    item["status"] = "evaluated"
            entry["status"] = "active"
            registry["active_version"] = version
            self._write_status_file(version, "active")
            self._write_registry(registry)
            return self._active_payload(registry)

    def active_payload(self) -> dict:
        with self._lock:
            return self._active_payload(self._read())

    def inference_status(self) -> dict:
        active = self.active_payload()
        ready = active.get("active_version") is not None
        return {
            "ready": ready,
            "active_version": active.get("active_version"),
            "message": None if ready else NO_MODEL_MESSAGE,
            "training_during_inference": False,
            "production_generalization_claimed": False,
        }

    def validate_version(self, version: str, frame: pd.DataFrame) -> dict:
        directory = self._version_dir(version)
        problems = _compatibility_problems(directory, frame)
        return {"version": version, "compatible": not problems, "problems": problems}

    def infer(self, inventory: Inventory, frame: pd.DataFrame, rules) -> dict:
        with self._lock:
            registry = self._read()
            version = registry.get("active_version")
            if not version:
                raise SchedulingError(NO_MODEL_MESSAGE)
            directory = self._version_dir(version)
            problems = _compatibility_problems(directory, frame)
            if problems:
                raise SchedulingError("Inference stopped. " + " ".join(problems))
            metadata = _read_json(directory / "metadata.json")
            preprocessing = _read_json(directory / "preprocessing.json")
            policy = _load_policy(directory, metadata)
            graph = apply_saved_preprocessing(inventory, preprocessing)
            if graph.issues:
                raise SchedulingError("Inference stopped. " + " ".join(graph.issues))
            seed = int(metadata["inference_seed"])
            weight_bytes = {name: (directory / name).read_bytes() for name in WEIGHT_FILES}
        sessions, omitted, elapsed = infer_loaded_policy(policy, inventory, rules, graph, seed)
        if {name: (directory / name).read_bytes() for name in WEIGHT_FILES} != weight_bytes:
            raise SchedulingError("Inference changed a checkpoint file. The result was discarded.")
        metrics = evaluate_schedule(sessions, omitted, inventory, rules, f"saved_model:{version}", elapsed, None)
        record = {
            "model_version": version,
            "checkpoint_id": version,
            "dataset_fingerprint": metadata.get("dataset_fingerprint", {}).get("sha256"),
            "preprocessing_version": metadata.get("preprocessing_version"),
            "architecture_version": metadata.get("architecture_version"),
            "scenario_id": rules.scenario_id,
            "random_seed": seed,
            "inference_timestamp": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "inference_runtime_s": round(elapsed, 6),
            "training_started": False,
            "weights_updated": False,
            "active_version_changed": False,
            "production_generalization_claimed": False,
            "metrics": {
                "inventory_makespan_ms": metrics["inventory_makespan_ms"],
                "total_sessions": metrics["total_sessions"],
                "feasible": metrics["feasible"],
                "constraint_violations": violation_count(metrics),
                "maximum_session_power_mw": metrics["maximum_session_power_mw"],
                "average_session_power_mw": metrics["average_session_power_mw"],
            },
        }
        return {"sessions": sessions, "omitted": omitted, "elapsed_s": elapsed, "metrics": metrics, "model_inference": record}

    def _active_payload(self, registry: dict) -> dict:
        version = registry.get("active_version")
        if not version:
            return {"active_version": None, "model": None, "message": NO_MODEL_MESSAGE}
        directory = self._version_dir(version)
        metadata = _read_json(directory / "metadata.json")
        evaluation = _read_json(directory / "evaluation.json")
        return {
            "active_version": version,
            "message": None,
            "model": {
                "name": version,
                "version": version,
                "status": "active",
                "created_at": metadata.get("created_at"),
                "seeds": metadata.get("seeds", []),
                "dataset_fingerprint": metadata.get("dataset_fingerprint", {}).get("sha256"),
                "evaluation_status": evaluation.get("verdict"),
                "preprocessing_version": metadata.get("preprocessing_version"),
                "production_generalization_claimed": False,
            },
        }

    def _write_version(self, version, policy: SchedulingPolicy, policies, preprocessing, metadata, evaluation) -> None:
        checkpoints = self.root / "checkpoints"
        checkpoints.mkdir(parents=True, exist_ok=True)
        staging = checkpoints / f".{version}.partial"
        final = checkpoints / version
        if final.exists():
            raise SchedulingError(f"{version} already exists and was not replaced.")
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        try:
            _save_policy(staging, policy)
            for seed, seed_policy in policies.items():
                seed_dir = staging / "seeds" / f"seed_{seed}"
                seed_dir.mkdir(parents=True)
                _save_policy(seed_dir, seed_policy)
            _write_json(staging / "preprocessing.json", preprocessing)
            _write_json(staging / "metadata.json", metadata)
            _write_json(staging / "evaluation.json", evaluation)
            os.replace(staging, final)
        except Exception:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            raise

    def _write_status_file(self, version: str, status: str) -> None:
        path = self._version_dir(version) / "metadata.json"
        metadata = _read_json(path)
        metadata["status"] = status
        _write_json(path, metadata)

    def _version_dir(self, version: str) -> Path:
        directory = self.root / "checkpoints" / version
        if not directory.is_dir():
            raise SchedulingError(NO_MODEL_MESSAGE if version is None else f"Checkpoint {version} is not on disk.")
        return directory

    def _entry(self, registry: dict, version: str) -> dict:
        for item in registry.get("models", []):
            if item["version"] == version:
                return item
        raise SchedulingError(f"Model version {version} is not in the registry.")

    def _read(self) -> dict:
        path = self.root / "registry.json"
        if not path.is_file():
            return {"active_version": None, "models": []}
        return json.loads(path.read_text(encoding="utf-8"))

    def _write_registry(self, payload: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        temporary = self.root / "registry.json.tmp"
        temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, self.root / "registry.json")

    def _reconcile(self, registry: dict) -> None:
        known = {item["version"] for item in registry.get("models", [])}
        checkpoints = self.root / "checkpoints"
        if not checkpoints.is_dir():
            return
        changed = False
        for directory in checkpoints.iterdir():
            if not directory.is_dir() or directory.name.startswith("."):
                continue
            if directory.name in known or not (directory / "metadata.json").is_file():
                continue
            metadata = _read_json(directory / "metadata.json")
            registry.setdefault("models", []).append(
                {
                    "version": directory.name,
                    "status": metadata.get("status", "evaluated"),
                    "created_at": metadata.get("created_at"),
                    "evaluation_makespan_ms": None,
                    "feasible": None,
                    "verdict": None,
                }
            )
            changed = True
        if changed:
            self._write_registry(registry)


def _save_policy(directory: Path, policy: SchedulingPolicy) -> None:
    torch.save(policy.encoder.state_dict(), directory / "gnn_weights.pt")
    torch.save(policy.pointer.state_dict(), directory / "pointer_weights.pt")
    torch.save(policy.critic.state_dict(), directory / "ppo_policy.pt")


def _load_policy(directory: Path, metadata: dict) -> SchedulingPolicy:
    for name in WEIGHT_FILES:
        if not (directory / name).is_file():
            raise SchedulingError(f"Checkpoint file is missing: {name}")
    spec = ModelSpec()
    hyper = metadata.get("hyperparameters", {})
    spec.hidden_dim = int(hyper.get("hidden_dim", spec.hidden_dim))
    spec.embed_dim = int(hyper.get("embed_dim", spec.embed_dim))
    spec.categorical_embed = int(hyper.get("categorical_embed", spec.categorical_embed))
    if metadata.get("architecture_version") != ARCHITECTURE_VERSION:
        raise SchedulingError("The checkpoint architecture version is not compatible with this scheduler.")
    preprocessing = _read_json(directory / "preprocessing.json")
    cards = preprocessing.get("category_cardinalities")
    if not cards:
        raise SchedulingError("Checkpoint category cardinalities are missing.")
    policy = SchedulingPolicy(list(cards), spec)
    try:
        policy.encoder.load_state_dict(torch.load(directory / "gnn_weights.pt", map_location="cpu", weights_only=True))
        policy.pointer.load_state_dict(torch.load(directory / "pointer_weights.pt", map_location="cpu", weights_only=True))
        critic_state = torch.load(directory / "ppo_policy.pt", map_location="cpu", weights_only=True)
        width = int(critic_state["net.0.weight"].shape[1])
        expected = critic_input_width(spec)
        if width != expected:
            raise SchedulingError(
                f"Refusing to load a {width}-input critic into a {expected}-input critic. The checkpoint was not modified."
            )
        policy.critic.load_state_dict(critic_state)
    except (RuntimeError, OSError, EOFError, pickle.UnpicklingError) as exc:
        raise SchedulingError("A checkpoint file is corrupt and was not loaded.") from exc
    policy.eval()
    return policy


def _policy_from_training_file(path: Path, config: PPOConfig) -> SchedulingPolicy:
    payload = torch.load(path, map_location="cpu", weights_only=False)
    spec = config.spec()
    apply_saved_critic_width(spec, payload["state_dict"])
    policy = SchedulingPolicy(payload["category_cardinalities"], spec)
    policy.load_state_dict(payload["state_dict"])
    policy.eval()
    return policy


def _compatibility_problems(directory: Path, frame: pd.DataFrame) -> list[str]:
    problems = []
    for name in ("metadata.json", "preprocessing.json", "evaluation.json", *WEIGHT_FILES):
        if not (directory / name).is_file():
            problems.append(f"Checkpoint file is missing: {name}")
    if problems:
        return problems
    try:
        metadata = _read_json(directory / "metadata.json")
        preprocessing = _read_json(directory / "preprocessing.json")
    except json.JSONDecodeError:
        return ["A checkpoint JSON file is corrupt."]
    if metadata.get("architecture_version") != ARCHITECTURE_VERSION:
        problems.append("Architecture version does not match this scheduler.")
    if preprocessing.get("preprocessing_version") != PREPROCESSING_VERSION:
        problems.append("Preprocessing version does not match this scheduler.")
    if list(preprocessing.get("numeric_features", [])) != list(NUMERIC_FEATURES):
        problems.append("Numeric feature order does not match the checkpoint.")
    if list(preprocessing.get("categorical_features", [])) != list(CATEGORICAL_FEATURES):
        problems.append("Categorical feature order does not match the checkpoint.")
    if list(preprocessing.get("edge_types", [])) != list(EDGE_TYPES):
        problems.append("Graph edge construction does not match the checkpoint.")
    saved = metadata.get("dataset_fingerprint", {}).get("sha256")
    current = dataset_fingerprint(frame)["sha256"]
    if saved != current:
        problems.append("Dataset fingerprint does not match the checkpoint. The model was not retrained.")
    return problems


def _compare(seed_results: list[dict], baselines: list[dict]) -> tuple[str, int]:
    feasible = [row for row in seed_results if row["feasible"]]
    pool = feasible or seed_results
    chosen = min(pool, key=lambda row: row["makespan_ms"])
    baseline_pool = [row for row in baselines if row["feasible"]] or baselines
    baseline = min(baseline_pool, key=lambda row: row["makespan_ms"])
    if not chosen["feasible"]:
        verdict = "worse"
    elif chosen["makespan_ms"] < baseline["makespan_ms"] - 1e-6:
        verdict = "better"
    elif abs(chosen["makespan_ms"] - baseline["makespan_ms"]) <= max(0.001, 0.01 * baseline["makespan_ms"]):
        verdict = "similar"
    else:
        verdict = "worse"
    return verdict, int(chosen["seed"])


def _metrics_row(seed, metrics: dict, elapsed: float, algorithm: str | None = None) -> dict:
    return {
        "seed": seed,
        "algorithm": algorithm or metrics["algorithm"],
        "makespan_ms": metrics["inventory_makespan_ms"],
        "sessions": metrics["total_sessions"],
        "feasible": metrics["feasible"],
        "constraint_violations": violation_count(metrics),
        "maximum_session_power_mw": metrics["maximum_session_power_mw"],
        "average_session_power_mw": metrics["average_session_power_mw"],
        "runtime_s": round(elapsed, 6),
    }


def _seed_variation(rows: list[dict]) -> dict:
    makespans = [float(row["makespan_ms"]) for row in rows]
    if not makespans:
        return {"seed_count": 0, "makespan_min_ms": None, "makespan_max_ms": None, "makespan_range_ms": None}
    low = min(makespans)
    high = max(makespans)
    return {
        "seed_count": len(makespans),
        "makespan_min_ms": low,
        "makespan_max_ms": high,
        "makespan_range_ms": round(high - low, 6),
    }


def _seed_makespan(rows: list[dict], seed: int):
    for row in rows:
        if row["seed"] == seed:
            return row["makespan_ms"]
    return None


def _seed_feasible(rows: list[dict], seed: int):
    for row in rows:
        if row["seed"] == seed:
            return row["feasible"]
    return None


def _hyperparameters(config: PPOConfig) -> dict:
    payload = {}
    for key, value in config.__dict__.items():
        if key == "seeds":
            payload[key] = list(value)
        else:
            payload[key] = value
    return payload


def _summary(registry: dict, item: dict) -> dict:
    return {
        "version": item["version"],
        "created_at": item.get("created_at"),
        "status": item.get("status"),
        "evaluation_makespan_ms": item.get("evaluation_makespan_ms"),
        "feasible": item.get("feasible"),
        "active": registry.get("active_version") == item["version"],
        "verdict": item.get("verdict"),
    }


def _next_version(registry: dict) -> str:
    numbers = []
    for item in registry.get("models", []):
        name = item["version"]
        if name.startswith("mbist_scheduler_v") and name.removeprefix("mbist_scheduler_v").isdigit():
            numbers.append(int(name.removeprefix("mbist_scheduler_v")))
    return f"mbist_scheduler_v{max(numbers, default=0) + 1}"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
