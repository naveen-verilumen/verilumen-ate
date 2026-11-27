"""Checkpoint resume uses small stand-ins. It does not train the 54-die run."""

import json
from pathlib import Path

import numpy as np
import pytest

from ml.phase3_data import N_PATTERNS, Catalog, load_catalog
from rl.evaluate import lodo_partitions
from rl_dqn.agent import DQNConfig
from rl_dqn.checkpoints import CheckpointMismatch
from rl_dqn.evaluate import run_lodo

ROOT = Path(__file__).resolve().parents[1]


class _Agent:
    learn_steps = 4
    last_loss = 0.25


def _catalog(dies: int = 6) -> Catalog:
    labels = np.zeros((dies, N_PATTERNS), dtype=np.int8)
    labels[:, :3] = 1
    return Catalog(
        lot_directory=[f"LOT_{index}" for index in range(dies)],
        lot_key=[f"LOT_{index}" for index in range(dies)],
        die_key=[f"DIE_{index:02d}" for index in range(dies)],
        die_filename=[f"die_{index}" for index in range(dies)],
        die_label=["FAIL"] * dies,
        label=labels,
        fail_records=np.zeros((dies, N_PATTERNS)),
        vector_mask=np.zeros((dies, N_PATTERNS), dtype=np.uint32),
    )


def _install(monkeypatch, trained: list[int], fail: set[int] | None = None) -> None:
    blocked = set(fail or ())

    def cross_fit(catalog, history):
        return {die: np.linspace(0.1, 0.9, N_PATTERNS) for die in history}

    def train_fold(catalog, history, scores, reward, config):
        holdout = next(index for index in range(catalog.n_dies) if index not in history)
        if holdout in blocked:
            blocked.remove(holdout)
            raise RuntimeError(f"interrupted holdout {holdout}")
        trained.append(holdout)
        return _Agent()

    def holdout_order(agent, catalog, holdout, history, reward):
        order = list(range(1, N_PATTERNS + 1))
        scores = np.linspace(0.2, 0.8, N_PATTERNS)
        count_rate = np.column_stack([np.ones(N_PATTERNS), np.full(N_PATTERNS, 0.1)])
        return order, scores, count_rate

    monkeypatch.setattr("rl_dqn.evaluate.cross_fit_scores", cross_fit)
    monkeypatch.setattr("rl_dqn.evaluate.train_fold", train_fold)
    monkeypatch.setattr("rl_dqn.evaluate.holdout_order", holdout_order)


def test_completed_fold_is_saved_and_skipped(tmp_path, monkeypatch):
    trained: list[int] = []
    _install(monkeypatch, trained)
    catalog = _catalog()
    first = run_lodo(catalog, DQNConfig(seed=7), max_folds=1, checkpoint_dir=tmp_path)
    assert trained == [0]
    saved = json.loads((tmp_path / "fold_000.json").read_text(encoding="utf-8"))
    assert saved["status"] == "complete"
    assert saved["result"]["die_key"] == "DIE_00"
    assert saved["result"]["learn_steps"] == 4
    assert not list(tmp_path.glob("*.tmp"))
    second = run_lodo(catalog, DQNConfig(seed=7), max_folds=1, checkpoint_dir=tmp_path)
    assert trained == [0]
    assert second["folds"][0]["die_key"] == first["folds"][0]["die_key"]
    assert list(tmp_path.glob("fold_*.json")) == [tmp_path / "fold_000.json"]


def test_interrupted_fold_is_retried_without_duplicating_the_completed_one(tmp_path, monkeypatch):
    trained: list[int] = []
    _install(monkeypatch, trained, fail={1})
    catalog = _catalog()
    with pytest.raises(RuntimeError, match="interrupted holdout 1"):
        run_lodo(catalog, DQNConfig(seed=7), max_folds=2, checkpoint_dir=tmp_path)
    assert trained == [0]
    assert (tmp_path / "fold_000.json").is_file()
    assert not (tmp_path / "fold_001.json").is_file()
    status = json.loads((tmp_path / "status.json").read_text(encoding="utf-8"))
    assert status["state"] == "failed"
    assert status["running_fold"] == 1
    assert status["last_completed_fold"] == 0
    run_lodo(catalog, DQNConfig(seed=7), max_folds=2, checkpoint_dir=tmp_path)
    assert trained == [0, 1]
    assert sorted(path.name for path in tmp_path.glob("fold_*.json")) == ["fold_000.json", "fold_001.json"]


def test_mismatched_configuration_is_rejected(tmp_path, monkeypatch):
    trained: list[int] = []
    _install(monkeypatch, trained)
    catalog = _catalog()
    run_lodo(catalog, DQNConfig(seed=7), max_folds=1, checkpoint_dir=tmp_path)
    with pytest.raises(CheckpointMismatch, match="does not match"):
        run_lodo(catalog, DQNConfig(seed=8), max_folds=1, checkpoint_dir=tmp_path)
    assert trained == [0]


def test_invalid_checkpoint_is_not_treated_as_complete(tmp_path, monkeypatch):
    trained: list[int] = []
    _install(monkeypatch, trained)
    catalog = _catalog()
    run_lodo(catalog, DQNConfig(seed=7), max_folds=1, checkpoint_dir=tmp_path)
    (tmp_path / "fold_000.json").write_text("{", encoding="utf-8")
    with pytest.raises(CheckpointMismatch, match="not valid JSON"):
        run_lodo(catalog, DQNConfig(seed=7), max_folds=1, checkpoint_dir=tmp_path)
    assert trained == [0]


def test_fold_file_claiming_another_holdout_is_rejected(tmp_path, monkeypatch):
    trained: list[int] = []
    _install(monkeypatch, trained)
    catalog = _catalog()
    run_lodo(catalog, DQNConfig(seed=7), max_folds=1, checkpoint_dir=tmp_path)
    payload = json.loads((tmp_path / "fold_000.json").read_text(encoding="utf-8"))
    payload["result"]["fold"] = 1
    (tmp_path / "fold_000.json").write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CheckpointMismatch, match="records fold"):
        run_lodo(catalog, DQNConfig(seed=7), max_folds=1, checkpoint_dir=tmp_path)


def test_lodo_order_is_one_held_out_die_at_a_time():
    catalog = load_catalog(ROOT)
    parts = lodo_partitions(catalog)
    holdouts = [holdout for holdout, history in parts]
    identities = [(catalog.lot_directory[holdout], catalog.die_key[holdout]) for holdout in holdouts]
    assert holdouts == list(range(catalog.n_dies))
    assert catalog.n_dies == 54
    assert len(set(identities)) == 54
    assert all(holdout not in history for holdout, history in parts)
