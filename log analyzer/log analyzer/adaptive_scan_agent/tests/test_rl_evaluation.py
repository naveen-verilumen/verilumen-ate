import math

import numpy as np
import pytest
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from ml.phase3_data import N_PATTERNS, Catalog, features_for_patterns
from ml.phase3_eval import capture_curve, forest_pipeline
from recommendation.policies import DASHBOARD_POLICIES, DEFAULT_DASHBOARD_POLICY
from recommendation.rf_live import RandomForestLiveAgent, RandomForestLiveHistory
from rl.bandit import FEATURE_NAMES
from rl.evaluate import (
    EXPERIMENT_CONFIGS,
    PRIMARY_CONFIG,
    baseline_orders,
    cross_fit_groups,
    evaluate_fold,
    paired_summary,
    production_decision,
    render_report,
    run_lodo,
    score_order,
)
from rl.reward import SENSITIVITY_STEP_COSTS


def synthetic_catalog() -> Catalog:
    labels = np.zeros((6, N_PATTERNS), dtype=np.int8)
    labels[0, 0:8] = 1
    labels[1, 2:10] = 1
    labels[2, 50:60] = 1
    labels[4, 10:15] = 1
    labels[5, 20:25] = 1
    fail = np.zeros((6, N_PATTERNS), dtype=np.float64)
    fail[:, 100:130] = 4
    fail[0, 0] = 0
    lots = ["LOT_1_A", "LOT_1_A", "LOT_2_B", "LOT_2_B", "LOT_3_C", "LOT_3_C"]
    keys = ["LOT_1", "LOT_1", "LOT_2", "LOT_2", "LOT_3", "LOT_3"]
    return Catalog(
        lot_directory=lots,
        lot_key=keys,
        die_key=[f"DIE_{index + 1:02d}" for index in range(6)],
        die_filename=[f"die_{index}" for index in range(6)],
        die_label=["FAIL", "FAIL", "FAIL", "GOOD", "FAIL", "FAIL"],
        label=labels,
        fail_records=fail,
        vector_mask=np.zeros((6, N_PATTERNS), dtype=np.uint32),
    )


def tiny_forest() -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("clf", RandomForestClassifier(n_estimators=2, max_depth=2, random_state=0, n_jobs=1)),
        ]
    )


def test_patterns_to_50_uses_ceil_and_the_existing_curve() -> None:
    labels = np.zeros(N_PATTERNS, dtype=int)
    labels[:3] = 1
    order = list(range(1, N_PATTERNS + 1))
    scored = score_order(order, labels)
    slots = np.arange(N_PATTERNS)
    assert scored["patterns_to_50pct"] == capture_curve(slots, labels)["patterns_to_50pct"] == 2
    assert scored["patterns_to_first"] == 1
    assert scored["precision_at_10"] == pytest.approx(0.3)
    assert scored["recall_at_10"] == pytest.approx(1)
    assert scored["curve_area"] == pytest.approx(199 / 200)
    assert scored["discovery_eligible"] is True


def test_zero_positive_dies_are_excluded_from_discovery_and_kept_for_precision() -> None:
    labels = np.zeros(N_PATTERNS, dtype=int)
    scored = score_order(list(range(1, N_PATTERNS + 1)), labels)
    assert scored["patterns_to_50pct"] is None
    assert scored["patterns_to_first"] is None
    assert scored["curve_area"] is None
    assert scored["recall_at_10"] is None
    assert scored["precision_at_10"] == 0
    assert scored["discovery_eligible"] is False


def test_curve_area_is_the_mean_of_the_cumulative_fractions() -> None:
    labels = np.zeros(N_PATTERNS, dtype=int)
    labels[-1] = 1
    scored = score_order(list(range(1, N_PATTERNS + 1)), labels)
    assert scored["patterns_to_first"] == N_PATTERNS
    assert scored["patterns_to_50pct"] == N_PATTERNS
    assert scored["curve_area"] == pytest.approx(1 / N_PATTERNS)


def test_paired_interval_and_win_counts() -> None:
    summary = paired_summary([1.0, 2.0, 3.0], lower_is_better=True)
    half = 1.96 * 1.0 / math.sqrt(3)
    assert summary["mean_rl_minus_rf"] == pytest.approx(2)
    assert summary["std"] == pytest.approx(1)
    assert summary["ci95_normal"][0] == pytest.approx(2 - half)
    assert summary["ci95_normal"][1] == pytest.approx(2 + half)
    assert summary["rl_better"] == 0
    assert summary["rf_better"] == 3
    assert "not used as a significance test" in summary["interval_method"]


def test_primary_config_is_fixed_and_sensitivity_is_not_a_selector() -> None:
    assert PRIMARY_CONFIG.step_cost == 0.01
    assert PRIMARY_CONFIG.seed == 42
    assert SENSITIVITY_STEP_COSTS == (0.0, 0.01, 0.05)
    keys = {config.key for config in EXPERIMENT_CONFIGS}
    assert keys == {f"cost_{cost:.2f}_seed_{seed}" for cost in SENSITIVITY_STEP_COSTS for seed in (42, 43, 44)}
    assert sum(config.key == PRIMARY_CONFIG.key for config in EXPERIMENT_CONFIGS) == 1


def test_decision_never_replaces_the_live_policy() -> None:
    favorable = production_decision(
        {"patterns_to_50pct": {"mean_rl_minus_rf": -2.0, "ci95_normal": [-3.0, -1.0]}}
    )
    unfavorable = production_decision(
        {"patterns_to_50pct": {"mean_rl_minus_rf": -1.0, "ci95_normal": [-4.0, 2.0]}}
    )
    assert favorable["replace_live_policy"] is False
    assert favorable["rl_for_production"] == "follow_up_only"
    assert unfavorable["replace_live_policy"] is False
    assert unfavorable["rl_for_production"] == "reject"
    assert unfavorable["live_policy"] == "random_forest"


def test_cross_fit_groups_score_each_die_from_the_other_group() -> None:
    groups = cross_fit_groups([4, 1, 3, 0, 2])
    seen = []
    for fit_on, score_for in groups:
        assert len(fit_on) >= 2
        assert set(fit_on).isdisjoint(score_for)
        seen.extend(score_for)
    assert sorted(seen) == [0, 1, 2, 3, 4]


def test_baselines_are_complete_permutations() -> None:
    scores = np.linspace(0.2, 0.0, N_PATTERNS)
    count = np.arange(N_PATTERNS, dtype=float)
    orders = baseline_orders(3, scores, count, count / 10)
    assert set(orders) == {"random_forest_static", "random", "sequential", "historical_frequency_static"}
    for order in orders.values():
        assert sorted(order) == list(range(1, N_PATTERNS + 1))
    assert orders["sequential"] == list(range(1, N_PATTERNS + 1))
    assert orders["random_forest_static"][0] == 1


def test_training_features_exclude_the_die_and_the_holdout(monkeypatch: pytest.MonkeyPatch) -> None:
    catalog = synthetic_catalog()
    holdout = 3
    seen_partitions: list[list[int]] = []
    seen_features: list[tuple[int, list[int]]] = []
    real_matrix = __import__("rl.evaluate", fromlist=["training_matrix"]).training_matrix
    real_features = features_for_patterns

    def spy_matrix(cat, partition, include_same_lot):
        seen_partitions.append(list(partition))
        assert holdout not in partition
        return real_matrix(cat, partition, include_same_lot)

    def spy_features(cat, die_index, history, include_same_lot):
        seen_features.append((die_index, list(history)))
        assert die_index not in history
        assert holdout not in history or die_index == holdout
        if die_index != holdout:
            assert holdout not in history
        return real_features(cat, die_index, history, include_same_lot)

    monkeypatch.setattr("rl.evaluate.forest_pipeline", tiny_forest)
    monkeypatch.setattr("rl.evaluate.training_matrix", spy_matrix)
    monkeypatch.setattr("rl.evaluate.features_for_patterns", spy_features)
    fold = evaluate_fold(catalog, holdout, (PRIMARY_CONFIG,))
    assert seen_partitions
    assert seen_features
    assert fold["configs"][PRIMARY_CONFIG.key]["holdout_updates"] == 0
    assert len(fold["configs"][PRIMARY_CONFIG.key]["order"]) == N_PATTERNS
    assert fold["history_size"] == 5


def test_own_labels_do_not_change_a_die_feature_row_and_history_labels_do() -> None:
    catalog = synthetic_catalog()
    base = features_for_patterns(catalog, 1, [0, 2], True)
    flipped_self = synthetic_catalog()
    flipped_self.label[1] = 1 - flipped_self.label[1]
    assert np.array_equal(
        base, features_for_patterns(flipped_self, 1, [0, 2], True), equal_nan=True
    )
    flipped_history = synthetic_catalog()
    flipped_history.label[0] = 1 - flipped_history.label[0]
    changed = features_for_patterns(flipped_history, 1, [0, 2], True)
    assert not np.array_equal(base, changed, equal_nan=True)


def test_holdout_labels_do_not_change_weights_or_the_order(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rl.evaluate.forest_pipeline", tiny_forest)
    original = synthetic_catalog()
    flipped = synthetic_catalog()
    flipped.label[0] = 1 - flipped.label[0]
    first = evaluate_fold(original, 0, (PRIMARY_CONFIG,))
    second = evaluate_fold(flipped, 0, (PRIMARY_CONFIG,))
    assert first["configs"][PRIMARY_CONFIG.key]["coefficients"] == second["configs"][PRIMARY_CONFIG.key]["coefficients"]
    assert first["configs"][PRIMARY_CONFIG.key]["order"] == second["configs"][PRIMARY_CONFIG.key]["order"]
    assert first["configs"][PRIMARY_CONFIG.key]["holdout_updates"] == 0


def test_changing_a_training_die_label_changes_the_learned_weights(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("rl.evaluate.forest_pipeline", tiny_forest)
    original = synthetic_catalog()
    flipped = synthetic_catalog()
    flipped.label[1] = 1 - flipped.label[1]
    first = evaluate_fold(original, 0, (PRIMARY_CONFIG,))
    second = evaluate_fold(flipped, 0, (PRIMARY_CONFIG,))
    assert first["configs"][PRIMARY_CONFIG.key]["coefficients"] != second["configs"][PRIMARY_CONFIG.key]["coefficients"]


def test_live_dashboard_policy_names_and_rf_source_stay_in_place() -> None:
    assert DEFAULT_DASHBOARD_POLICY == "ml_adaptive"
    assert set(DASHBOARD_POLICIES) == {"ml_adaptive", "frequency_adaptive"}
    history = RandomForestLiveHistory(
        prior=np.array([0.2, 0.4]),
        structured_failure_count=np.zeros(2),
        structured_failure_rate=np.zeros(2),
        history_size=1,
        lot_breakdown=((), ()),
        history_indices=(0,),
    )
    agent = RandomForestLiveAgent(history)
    agent.start_new_die("TEST", "LOT_1")
    assert agent.policy == "random_forest"
    assert agent.recommend_next().source == "random_forest"
    pipeline = forest_pipeline()
    forest = pipeline.named_steps["clf"]
    assert forest.n_estimators == 100
    assert forest.max_depth == 8
    assert forest.min_samples_leaf == 5


def test_report_keeps_the_primary_config_even_when_another_cell_looks_better() -> None:
    def block(mean: float) -> dict:
        return {"n": 2, "mean": mean, "std": 1.0}

    def paired(diff: float) -> dict:
        return {
            "mean_rl_minus_rf": diff,
            "ci95_normal": [diff - 0.1, diff + 0.1],
            "rl_better": 1,
            "ties": 0,
            "rf_better": 1,
            "n": 2,
        }

    names = ("rl", "random_forest_static", "random", "sequential", "historical_frequency_static")
    metrics = {
        "patterns_to_50pct": block(40),
        "patterns_to_first": block(10),
        "precision_at_10": block(0.2),
        "recall_at_10": block(0.1),
            "curve_area": block(0.5),
            "discovery_eligible_dies": 1,
            "zero_positive_dies_excluded_from_discovery": 0,
        }
    primary = {
        "primary": True,
        "policies": {name: metrics for name in names},
        "paired_vs_random_forest_static": {metric: paired(1.0) for metric in metrics},
        "dies": [
            {
                "die_key": "DIE_01",
                "lot_directory": "LOT_1_A",
                "positives": 2,
                "discovery_eligible": True,
                "rl": {"patterns_to_50pct": 40},
                "random_forest_static": {"patterns_to_50pct": 39},
            }
        ],
    }
    other = {
        "primary": False,
        "policies": {"rl": {"patterns_to_50pct": block(10)}},
        "paired_vs_random_forest_static": {"patterns_to_50pct": paired(-5.0)},
    }
    text = render_report(
        {
            "primary_config": PRIMARY_CONFIG.key,
            "decision": production_decision(primary["paired_vs_random_forest_static"]),
            "definitions": {
                "patterns_to_50pct": "ceil definition",
                "curve_area": "mean fraction",
                "paired_interval": "normal approximation",
                "archived_baselines": "not paired",
            },
            "train_epsilon": 0.1,
            "diagnostics": {
                "training_note": "Total reward does not depend on order.",
                "mean_coefficient": {"rf_score": 0.2},
                "primary_dies_whose_order_matches_rf": 0,
            },
            "dies": 1,
            "configs": {PRIMARY_CONFIG.key: primary, "cost_0.00_seed_42": other},
        }
    )
    assert "not used for selection" in text
    assert "Reject the bandit" in text
    assert "cost_0.00_seed_42" in text


def test_lodo_progress_reports_each_fold_start_and_completion(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    metrics = {
        "discovery_eligible": True,
        "positives": 8,
        "precision_at_10": 0.1,
        "precision_at_5": 0.1,
        "precision_at_20": 0.1,
        "patterns_to_50pct": 10.0,
        "patterns_to_first": 2.0,
        "recall_at_10": 0.2,
        "curve_area": 0.5,
        "mean_rank_of_positives": 20.0,
    }

    def fake_fold(catalog, holdout: int, configs) -> dict:
        per_config = {}
        for config in configs:
            per_config[config.key] = {
                "order_equals_rf": False,
                "metrics": dict(metrics),
                "updates": 1,
                "holdout_updates": 0,
                "order": [1],
                "coefficients": {name: 0.0 for name in FEATURE_NAMES},
            }
        return {
            "fold": holdout,
            "history_size": catalog.n_dies - 1,
            "baselines": {name: dict(metrics) for name in (
                "random_forest_static",
                "random",
                "sequential",
                "historical_frequency_static",
            )},
            "baseline_orders": {"random_forest_static": [1]},
            "configs": per_config,
            "primary": {
                "coefficients": {name: 0.0 for name in FEATURE_NAMES},
                "order_equals_rf": False,
            },
            "timing": {"rf_seconds": 0.0, "train_seconds": 0.0, "inference_seconds": 0.0},
        }

    monkeypatch.setattr("rl.evaluate.evaluate_fold", fake_fold)
    run_lodo(synthetic_catalog(), configs=(PRIMARY_CONFIG,))
    output = capsys.readouterr().out
    assert "fold 1/6" in output
    assert "fold 6/6" in output
    assert "started" in output
    assert "completed" in output
    assert "elapsed_seconds=" in output
