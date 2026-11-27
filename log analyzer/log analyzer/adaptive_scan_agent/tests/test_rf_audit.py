"""The RF audit reproduces the live prior and does not replace it."""

import pytest

from evaluation.rf_audit import EXPECTED_PROBABILITY, EXPECTED_RANK, PROBABILITY_TOLERANCE, run_rf_audit
from ml.phase3_data import feature_columns
from ml.phase3_eval import forest_pipeline


@pytest.fixture(scope="module")
def audit() -> dict:
    return run_rf_audit()


def test_live_forest_configuration_is_unchanged() -> None:
    pipeline = forest_pipeline()
    forest = pipeline.named_steps["clf"]
    assert forest.n_estimators == 100
    assert forest.max_depth == 8
    assert forest.min_samples_leaf == 5
    assert forest.class_weight == "balanced_subsample"
    assert forest.random_state == 42
    assert forest.n_jobs == -1
    assert pipeline.named_steps["imputer"].strategy == "median"


def test_feature_list_has_thirty_historical_columns() -> None:
    names = feature_columns(True)
    assert len(names) == 30
    assert names[:5] == (
        "pattern_id",
        "historical_structured_failure_count",
        "historical_structured_failure_rate",
        "historical_structured_lot_count",
        "historical_mean_fail_records_on_structured_hits",
    )
    assert names[5:28] == tuple(f"hist_vector_{index}" for index in range(1, 24))
    assert names[28:] == (
        "same_lot_historical_structured_failure_count",
        "same_lot_historical_structured_failure_rate",
    )


def test_holdout_is_excluded_and_probabilities_match(audit: dict) -> None:
    assert audit["lot_id"] == "LOT_1"
    assert audit["die_id"] == "DIE_04"
    assert audit["holdout_in_history"] is False
    assert audit["history_die_count"] == 53
    assert audit["training_rows"] == 53 * 200
    assert audit["current_die_features"] == []
    by_pattern = {row["pattern_id"]: row for row in audit["focus"]}
    for pattern_id, expected in EXPECTED_PROBABILITY.items():
        assert by_pattern[pattern_id]["rf_probability"] == pytest.approx(expected, abs=PROBABILITY_TOLERANCE)
        assert by_pattern[pattern_id]["rf_rank"] == EXPECTED_RANK[pattern_id]
    assert by_pattern[38]["rf_rank"] == 1


def test_audit_models_stay_outside_the_live_policy(audit: dict) -> None:
    assert audit["naive_bayes_applied"] is False
    assert audit["live_model_replaced"] is False
    assert audit["protected_files_unchanged"] is True
    assert audit["model"]["n_estimators"] == 100
    assert audit["model"]["class_weight"] == "balanced_subsample"
    for row in audit["ablations"]:
        assert row["replaces_live_model"] is False
        assert row["label"] == "RF Explainability Audit — temporary analysis model"
    variants = {row["variant"] for row in audit["ablations"]}
    assert variants == {
        "full",
        "remove_pattern_id",
        "remove_vector",
        "remove_severity",
        "remove_frequency",
        "frequency_severity",
        "frequency_only",
        "frequency_vector",
    }
    full = next(row for row in audit["ablations"] if row["variant"] == "full")
    assert full["mean_absolute_rank_change_from_full"] == 0
    assert full["features"] == audit["feature_names"]


def test_importance_and_inversions_are_internally_consistent(audit: dict) -> None:
    rows = audit["feature_importance"]["rows"]
    assert len(rows) == 30
    assert sum(row["importance"] for row in rows) == pytest.approx(1.0)
    assert rows[0]["rank"] == 1
    assert rows[0]["cumulative_importance"] == pytest.approx(rows[0]["importance"])
    grouped = sum(group["importance"] for group in audit["feature_importance"]["groups"].values())
    assert grouped == pytest.approx(1.0)
    inversions = audit["inversions"]
    assert inversions["count"] > 0
    assert inversions["count"] <= inversions["strict_frequency_pairs"]
    for example in inversions["strongest_examples"]:
        assert example["higher_frequency_rate"] > example["lower_frequency_rate"]
        assert example["higher_frequency_probability"] < example["lower_frequency_probability"]
    assert len(inversions["strongest_examples"]) == 10


def test_tree_average_matches_the_forest_probability(audit: dict) -> None:
    for row in audit["trees"]:
        assert row["tree_count"] == 100
        assert row["positive_tree_count"] + row["negative_tree_count"] == 100
        assert row["mean_tree_probability"] == pytest.approx(row["rf_probability"], abs=1e-8)
        assert row["min_tree_probability"] <= row["mean_tree_probability"] <= row["max_tree_probability"]
