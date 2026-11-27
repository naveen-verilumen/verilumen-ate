"""Phase 3 checks for the initial static model and its leakage boundaries."""

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from ml.phase3_data import feature_columns, features_for_patterns, load_catalog
from ml.phase3_eval import (
    fit_predict,
    holdout_matrix,
    lodo_partitions,
    lolo_partitions,
    ranks_from_scores,
    training_matrix,
)
from ml.static_model import InitialStaticModel, logistic_pipeline
from ml.train import train_baseline
from specification.phase2_contract import (
    ADAPTIVE_FEATURE_COLUMNS,
    FORBIDDEN_FEATURE_COLUMNS,
)
from utils.errors import PhaseNotImplemented

ROOT = Path(__file__).resolve().parents[1]
OBSERVATION_COLUMNS = (
    "pattern_failed",
    "fail_records",
    "pass_records",
    "failure_rate",
    "failing_vector_count",
    "failing_vector_ids",
    "first_failure_cycle",
    "last_failure_cycle",
    "HL_mismatch_count",
    "LH_mismatch_count",
)


def test_catalog_matches_phase2_target_counts() -> None:
    catalog = load_catalog(ROOT)
    phase2 = json.loads((ROOT / "reports" / "phase2_target_analysis.json").read_text(encoding="utf-8"))
    assert catalog.n_dies == 54
    assert catalog.label.shape == (54, 200)
    assert int(catalog.label.sum()) == phase2["positives"]
    assert int(catalog.label.size - catalog.label.sum()) == phase2["negatives"]
    assert catalog.label.size == phase2["rows"]
    assert phase2["positives"] == 945
    assert phase2["negatives"] == 9855


def test_model_features_exclude_labels_and_current_die_outcomes() -> None:
    allowed = set(feature_columns(True))
    blocked = set(FORBIDDEN_FEATURE_COLUMNS) | set(ADAPTIVE_FEATURE_COLUMNS) | set(OBSERVATION_COLUMNS)
    blocked |= {
        "structured_pattern_failure",
        "actual_target",
        "filename_quality_class",
        "ground_truth_failed_patterns",
        "ground_truth_failure_profile",
    }
    assert allowed.isdisjoint(blocked)
    assert "pattern_id" in allowed
    assert "historical_structured_failure_rate" in allowed
    assert "same_lot_historical_structured_failure_rate" in allowed
    assert not any(name.startswith("same_lot_") for name in feature_columns(False))


def test_lodo_and_lolo_partitions() -> None:
    catalog = load_catalog(ROOT)
    lodo = lodo_partitions(catalog)
    assert len(lodo) == 54
    for holdout, history in lodo:
        assert holdout not in history
        assert len(history) == 53
        same_lot = [
            index
            for index in history
            if catalog.lot_directory[index] == catalog.lot_directory[holdout]
        ]
        assert len(same_lot) == 5

    lolo = lolo_partitions(catalog)
    assert len(lolo) == 9
    for lot, held, history in lolo:
        assert len(held) == 6
        assert len(history) == 48
        assert set(held).isdisjoint(history)
        assert {catalog.lot_directory[index] for index in held} == {lot}
        assert all(catalog.lot_directory[index] != lot for index in history)


def test_holdout_die_does_not_change_its_own_features() -> None:
    catalog = load_catalog(ROOT)
    holdout = 4
    history = [index for index in range(catalog.n_dies) if index != holdout]
    before = features_for_patterns(catalog, holdout, history, True).copy()
    catalog.label[holdout, 7] = 1 - int(catalog.label[holdout, 7])
    catalog.fail_records[holdout, 7] = 9999
    catalog.vector_mask[holdout, 7] = np.uint32(1)
    after = features_for_patterns(catalog, holdout, history, True)
    assert np.allclose(before, after, equal_nan=True)


def test_including_the_target_die_in_history_is_rejected() -> None:
    catalog = load_catalog(ROOT)
    with pytest.raises(ValueError, match="target die"):
        features_for_patterns(catalog, 0, [0, 1, 2], True)


def test_training_features_ignore_the_held_out_die() -> None:
    catalog = load_catalog(ROOT)
    holdout = 0
    train_die = 2
    partition = [index for index in range(catalog.n_dies) if index != holdout]
    history = [index for index in partition if index != train_die]
    before = features_for_patterns(catalog, train_die, history, True).copy()
    catalog.label[holdout, 3] = 1 - int(catalog.label[holdout, 3])
    catalog.fail_records[holdout, 3] = 5000
    catalog.vector_mask[holdout, 3] = np.uint32(2)
    after = features_for_patterns(catalog, train_die, history, True)
    assert np.allclose(before, after, equal_nan=True)

    leaky = features_for_patterns(catalog, train_die, history + [holdout], True)
    assert not np.allclose(before, leaky, equal_nan=True)


def test_lolo_history_ignores_the_held_out_lot() -> None:
    catalog = load_catalog(ROOT)
    lot, held, history = lolo_partitions(catalog)[0]
    target = held[0]
    other = held[1]
    before = features_for_patterns(catalog, target, history, True).copy()
    catalog.label[other, 1] = 1 - int(catalog.label[other, 1])
    catalog.fail_records[other, 1] = 4000
    after = features_for_patterns(catalog, target, history, True)
    assert np.allclose(before, after, equal_nan=True)
    names = {name: position for position, name in enumerate(feature_columns(True))}
    assert np.isnan(after[:, names["same_lot_historical_structured_failure_rate"]]).all()
    assert np.all(after[:, names["same_lot_historical_structured_failure_count"]] == 0)
    assert lot == catalog.lot_directory[target]


def test_ranks_are_per_vector_and_prefer_higher_probability() -> None:
    scores = np.zeros(200)
    scores[16] = 0.91
    scores[0] = 0.2
    ranks = ranks_from_scores(scores)
    assert ranks[16] == 1
    assert ranks[0] == 2
    assert sorted(int(rank) for rank in ranks) == list(range(1, 201))
    tied = ranks_from_scores(np.full(200, 0.5))
    assert list(tied) == list(range(1, 201))


def test_one_lodo_fold_probabilities_and_isolation() -> None:
    catalog = load_catalog(ROOT)
    holdout, history = lodo_partitions(catalog)[0]
    train_x, train_y = training_matrix(catalog, history, True)
    assert train_x.shape == (53 * 200, len(feature_columns(True)))
    catalog.label[holdout, 0] = 1 - int(catalog.label[holdout, 0])
    retrained_x, _ = training_matrix(catalog, history, True)
    assert np.allclose(train_x, retrained_x, equal_nan=True)
    features, labels = holdout_matrix(catalog, holdout, history, True)
    pipeline, probabilities = fit_predict(logistic_pipeline(), train_x, train_y, features)
    assert probabilities.shape == (200,)
    assert np.all((probabilities >= 0.0) & (probabilities <= 1.0))
    ranks = ranks_from_scores(probabilities)
    assert sorted(int(rank) for rank in ranks) == list(range(1, 201))
    assert labels.shape == (200,)
    model = InitialStaticModel(pipeline, feature_columns(True))
    scored = model.predict_initial(features)
    assert len(scored) == 200
    assert scored[0] == pytest.approx(float(probabilities[0]))
    with pytest.raises(PhaseNotImplemented):
        model.predict_with_current_die_state(features, {"patterns_already_executed": []})


def test_phase1_training_stub_remains_unimplemented() -> None:
    with pytest.raises(PhaseNotImplemented):
        train_baseline()


def test_saved_dataset_and_predictions() -> None:
    dataset_path = ROOT / "data" / "features" / "ml_training_dataset.csv"
    prediction_path = ROOT / "reports" / "phase3_predictions.csv"
    config_path = ROOT / "models" / "phase3" / "model_config.json"
    assert dataset_path.is_file()
    assert prediction_path.is_file()
    assert config_path.is_file()

    phase2 = json.loads((ROOT / "reports" / "phase2_target_analysis.json").read_text(encoding="utf-8"))
    with dataset_path.open(encoding="utf-8", newline="") as handle:
        dataset_rows = list(csv.DictReader(handle))
    labels = [int(row["structured_pattern_failure"]) for row in dataset_rows]
    assert len(dataset_rows) == phase2["rows"]
    assert sum(labels) == phase2["positives"]
    assert len(labels) - sum(labels) == phase2["negatives"]
    assert "fail_records" in dataset_rows[0]
    assert "historical_structured_failure_rate" in dataset_rows[0]
    assert all(row["feature_history_excludes_this_die"] == "1" for row in dataset_rows)

    config = json.loads(config_path.read_text(encoding="utf-8"))
    blocked = set(FORBIDDEN_FEATURE_COLUMNS) | set(ADAPTIVE_FEATURE_COLUMNS) | set(OBSERVATION_COLUMNS)
    assert set(config["lodo_features"]).isdisjoint(blocked)
    assert set(config["lolo_features"]).isdisjoint(blocked)
    assert not any(name.startswith("same_lot_") for name in config["lolo_features"])
    assert len(config["lodo_folds"]) == 54
    assert len(config["lolo_folds"]) == 9
    assert all(fold["trained_on_holdout"] is False for fold in config["lodo_folds"])
    assert all(fold["n_history_dies"] == 53 for fold in config["lodo_folds"])
    assert all(fold["n_training_rows"] == 53 * 200 for fold in config["lodo_folds"])
    assert all(fold["trained_on_holdout"] is False for fold in config["lolo_folds"])
    assert all(fold["n_history_dies"] == 48 for fold in config["lolo_folds"])
    assert all(fold["same_lot_features"] is False for fold in config["lolo_folds"])
    assert config["no_model_fit_on_all_dies"] is True

    lodo_models = list((ROOT / "models" / "phase3" / "lodo").glob("*.joblib"))
    lolo_models = list((ROOT / "models" / "phase3" / "lolo").glob("*.joblib"))
    assert len(lodo_models) == 54
    assert len(lolo_models) == 9

    with prediction_path.open(encoding="utf-8", newline="") as handle:
        predictions = list(csv.DictReader(handle))
    assert len(predictions) == 54 * 200
    by_die: dict[tuple[str, str], list[dict]] = {}
    for row in predictions:
        probability = float(row["predicted_probability"])
        assert 0.0 <= probability <= 1.0
        by_die.setdefault((row["lot_id"], row["die_id"]), []).append(row)
    assert len(by_die) == 54
    catalog = load_catalog(ROOT)
    for (lot_id, die_id), rows in by_die.items():
        assert len(rows) == 200
        assert sorted(int(row["rank"]) for row in rows) == list(range(1, 201))
        matches = [
            index
            for index in range(catalog.n_dies)
            if catalog.lot_key[index] == lot_id and catalog.die_key[index] == die_id
        ]
        assert len(matches) == 1
        die_index = matches[0]
        for row in rows:
            slot = int(row["pattern_id"]) - 1
            assert int(row["actual_target"]) == int(catalog.label[die_index, slot])
            assert row["fold_id"] == f"lodo:{lot_id}:{die_id}"
