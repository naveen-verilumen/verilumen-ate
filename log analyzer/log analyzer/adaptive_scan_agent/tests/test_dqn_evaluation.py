"""Metric compatibility and a tiny one-fold smoke. Not a research result."""

import numpy as np
import pytest
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from ml.phase3_data import N_PATTERNS, Catalog
from rl.evaluate import score_order
from rl_dqn.agent import DQNConfig
from rl_dqn.evaluate import load_bandit_orders, production_decision, render_report, run_lodo


def _catalog() -> Catalog:
    labels = np.zeros((6, N_PATTERNS), dtype=np.int8)
    labels[0, :10] = 1
    labels[1, 20:30] = 1
    labels[2, 40:45] = 1
    labels[4, 5:12] = 1
    labels[5, 70:78] = 1
    fail = np.zeros((6, N_PATTERNS))
    fail[:, 100:110] = 2
    lots = ["LOT_1_A", "LOT_1_A", "LOT_2_B", "LOT_2_B", "LOT_3_C", "LOT_3_C"]
    return Catalog(
        lot_directory=lots,
        lot_key=["LOT_1", "LOT_1", "LOT_2", "LOT_2", "LOT_3", "LOT_3"],
        die_key=[f"DIE_{index + 1:02d}" for index in range(6)],
        die_filename=[f"die_{index}" for index in range(6)],
        die_label=["FAIL", "FAIL", "FAIL", "GOOD", "FAIL", "FAIL"],
        label=labels,
        fail_records=fail,
        vector_mask=np.zeros((6, N_PATTERNS), dtype=np.uint32),
    )


def _tiny_forest() -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("clf", RandomForestClassifier(n_estimators=2, max_depth=2, random_state=0, n_jobs=1)),
        ]
    )


def test_zero_positive_order_stays_in_precision_and_drops_discovery() -> None:
    scored = score_order(list(range(1, N_PATTERNS + 1)), np.zeros(N_PATTERNS, dtype=int))
    assert scored["discovery_eligible"] is False
    assert scored["patterns_to_50pct"] is None
    assert scored["precision_at_10"] == 0.0


def test_decision_never_replaces_the_live_policy() -> None:
    reject = production_decision(
        {"patterns_to_50pct": {"mean_candidate_minus_rf": 3.0, "ci95_bootstrap": [1.0, 5.0], "ci95_normal": [1.0, 5.0]}}
    )
    follow = production_decision(
        {
            "patterns_to_50pct": {
                "mean_candidate_minus_rf": -2.0,
                "ci95_bootstrap": [-4.0, -0.5],
                "ci95_normal": [-4.0, -0.5],
            }
        }
    )
    assert reject["replace_live_policy"] is False
    assert reject["dqn_for_production"] == "reject"
    assert follow["replace_live_policy"] is False
    assert follow["dqn_for_production"] == "follow_up_only"


def test_bandit_order_loader_reads_primary_orders_only(tmp_path) -> None:
    path = tmp_path / "rl_policy_results.json"
    path.write_text(
        '{"folds": [{"fold": 1, "primary_order": [2, 1]}, {"fold": 0, "primary_order": []}]}',
        encoding="utf-8",
    )
    assert load_bandit_orders(path) == {1: [2, 1]}


def test_one_fold_smoke_trains_a_finite_policy_and_scores_baselines(monkeypatch) -> None:
    monkeypatch.setattr("rl.evaluate.forest_pipeline", _tiny_forest)
    results = run_lodo(
        _catalog(),
        DQNConfig(
            seed=0,
            hidden=4,
            batch_size=8,
            replay_capacity=128,
            target_update_interval=20,
            epsilon_decay_steps=50,
            episodes_per_die=1,
            learning_rate=1e-3,
        ),
        bandit_orders={0: list(range(1, N_PATTERNS + 1))},
        max_folds=1,
        progress=lambda _message: None,
    )
    fold = results["folds"][0]
    assert fold["final_loss"] is None or np.isfinite(fold["final_loss"])
    assert len(fold["dqn_order"]) == N_PATTERNS
    assert len(set(fold["dqn_order"])) == N_PATTERNS
    assert results["decision"]["replace_live_policy"] is False
    assert "dqn" in results["policies"]
    assert "random_forest_static" in results["policies"]
    assert "random" in results["policies"]
    assert "contextual_bandit" in results["policies"]
    text = render_report(results)
    assert "replace_live_policy: false" in text
    assert "Deep Q-Network" in text
    assert results["folds"][0]["scores"]["dqn"]["precision_at_10"] is not None
