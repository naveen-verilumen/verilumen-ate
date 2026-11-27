"""Durable per-fold results for the DQN leave-one-die-out run.

A fold counts as complete only after its JSON file is replaced in place.
The October 26 console log is not a checkpoint. A file from another
configuration is rejected instead of being mixed into this run.
"""

from __future__ import annotations

import json
from pathlib import Path

from ml.phase3_data import Catalog
from rl.reward import PRIMARY_HIT_WEIGHT
from rl_dqn.agent import DQNConfig
from rl_dqn.state import STATE_FEATURES

CHECKPOINT_PROTOCOL = 1


class CheckpointMismatch(RuntimeError):
    """Saved fold metadata does not belong to this experiment."""


def experiment_identity(catalog: Catalog, config: DQNConfig, step_cost: float, max_folds: int | None) -> dict:
    """Fingerprint of the protocol. It does not include a wall-clock time."""
    return {
        "protocol_version": CHECKPOINT_PROTOCOL,
        "protocol": "leave_one_die_out",
        "algorithm": "deep_q_network",
        "pattern_count": int(catalog.label.shape[1]),
        "n_dies": int(catalog.n_dies),
        "max_folds": None if max_folds is None else int(max_folds),
        "die_order": [
            {
                "fold": index,
                "die_key": str(catalog.die_key[index]),
                "lot_directory": str(catalog.lot_directory[index]),
            }
            for index in range(catalog.n_dies)
        ],
        "config": {
            "seed": int(config.seed),
            "gamma": float(config.gamma),
            "learning_rate": float(config.learning_rate),
            "batch_size": int(config.batch_size),
            "replay_capacity": int(config.replay_capacity),
            "hidden": int(config.hidden),
            "epsilon_start": float(config.epsilon_start),
            "epsilon_end": float(config.epsilon_end),
            "epsilon_decay_steps": int(config.epsilon_decay_steps),
            "target_update_interval": int(config.target_update_interval),
            "gradient_clip": float(config.gradient_clip),
            "episodes_per_die": int(config.episodes_per_die),
        },
        "step_cost": float(step_cost),
        "hit_weight": float(PRIMARY_HIT_WEIGHT),
        "reward": "hit_weight * structured_label - step_cost",
        "state_features": list(STATE_FEATURES),
        "seed_policy": (
            "DQNConfig.seed initializes the network and the training generator. "
            "Greedy evaluation forces epsilon 0. Bit-for-bit replay across library "
            "versions is not claimed."
        ),
    }


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _read_json(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CheckpointMismatch(f"{path.name} is not valid JSON and is not a completed fold") from exc
    if not isinstance(payload, dict):
        raise CheckpointMismatch(f"{path.name} is not a checkpoint object")
    return payload


def fold_path(directory: Path, fold: int) -> Path:
    return directory / f"fold_{int(fold):03d}.json"


def ensure_identity(directory: Path, identity: dict) -> None:
    """Write the fingerprint once. A different fingerprint stops the run."""
    path = directory / "identity.json"
    if not path.is_file():
        _atomic_write(path, json.dumps(identity, indent=2) + "\n")
        return
    saved = _read_json(path)
    if _canonical(saved) != _canonical(identity):
        raise CheckpointMismatch(
            f"{path} does not match this dataset, reward, or DQN configuration. "
            "Use a new experiment directory. Completed folds were not reused."
        )


def write_status(
    directory: Path,
    identity: dict,
    *,
    state: str,
    running_fold: int | None,
    last_completed_fold: int | None,
    completed_folds: list[int],
    error: str | None = None,
) -> None:
    _atomic_write(
        directory / "status.json",
        json.dumps(
            {
                "protocol_version": CHECKPOINT_PROTOCOL,
                "state": state,
                "running_fold": running_fold,
                "last_completed_fold": last_completed_fold,
                "completed_folds": list(completed_folds),
                "error": error,
                "identity_matches": True,
                "n_dies": identity["n_dies"],
            },
            indent=2,
        )
        + "\n",
    )


def save_completed_fold(directory: Path, identity: dict, row: dict) -> None:
    """Mark the fold complete only after the destination file is replaced."""
    fold = int(row["fold"])
    payload = {
        "status": "complete",
        "protocol_version": CHECKPOINT_PROTOCOL,
        "identity": identity,
        "result": row,
    }
    _atomic_write(fold_path(directory, fold), json.dumps(payload, indent=2) + "\n")


def load_completed_folds(directory: Path, identity: dict) -> dict[int, dict]:
    """Return validated complete folds. Incomplete or foreign files are not reused."""
    if not directory.exists():
        return {}
    ensure_identity(directory, identity)
    completed: dict[int, dict] = {}
    for path in sorted(directory.glob("fold_*.json")):
        if path.suffix != ".json" or ".tmp" in path.name:
            continue
        payload = _read_json(path)
        if payload.get("status") != "complete":
            continue
        if payload.get("protocol_version") != CHECKPOINT_PROTOCOL:
            raise CheckpointMismatch(f"{path.name} uses a different checkpoint protocol")
        if _canonical(payload.get("identity", {})) != _canonical(identity):
            raise CheckpointMismatch(f"{path.name} was produced by a different experiment")
        result = payload.get("result")
        if not isinstance(result, dict):
            raise CheckpointMismatch(f"{path.name} has no result")
        fold = result.get("fold")
        expected = int(path.stem.split("_")[1])
        if fold != expected:
            raise CheckpointMismatch(f"{path.name} records fold {fold}")
        if fold in completed:
            raise CheckpointMismatch(f"fold {fold} is stored more than once")
        order = identity["die_order"]
        if not isinstance(fold, int) or fold < 0 or fold >= len(order):
            raise CheckpointMismatch(f"{path.name} is outside this die order")
        if result.get("die_key") != order[fold]["die_key"]:
            raise CheckpointMismatch(f"{path.name} does not match the held-out die")
        if result.get("lot_directory") != order[fold]["lot_directory"]:
            raise CheckpointMismatch(f"{path.name} does not match the held-out lot")
        if "scores" not in result or "orders" not in result:
            raise CheckpointMismatch(f"{path.name} is missing scores or orders")
        completed[fold] = result
    return completed
