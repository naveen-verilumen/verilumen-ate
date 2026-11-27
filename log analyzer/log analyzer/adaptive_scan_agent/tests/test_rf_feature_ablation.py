"""Column and holdout checks for the offline forest ablation."""

import numpy as np

from evaluation.rf_feature_ablation import (
    FREQUENCY_COLUMNS,
    LOT_COLUMNS,
    SEVERITY_COLUMN,
    VARIANTS,
    ablation_columns,
    execute_compare_order,
    same_lot_history,
)
from ml.phase3_data import N_PATTERNS, SAME_LOT_COLUMNS, VECTOR_FEATURE_COLUMNS, Catalog, feature_columns
from ml.phase3_eval import features_for_patterns
from recommendation.phase4_relationships import HistoryRelationship


def test_each_selector_keeps_the_intended_columns() -> None:
    full = feature_columns(True)
    assert ablation_columns("FULL") == full
    assert ablation_columns("FREQUENCY_ONLY") == FREQUENCY_COLUMNS
    assert ablation_columns("COUNT_RATE_LOT") == LOT_COLUMNS
    assert "pattern_id" not in ablation_columns("NO_PATTERN_ID")
    assert SEVERITY_COLUMN not in ablation_columns("NO_SEVERITY")
    assert set(VECTOR_FEATURE_COLUMNS).isdisjoint(ablation_columns("NO_VECTOR"))
    assert set(SAME_LOT_COLUMNS).isdisjoint(ablation_columns("NO_SAME_LOT"))
    combined = ablation_columns("NO_PATTERN_ID_NO_VECTOR_NO_SAME_LOT")
    assert "pattern_id" not in combined
    assert set(VECTOR_FEATURE_COLUMNS).isdisjoint(combined)
    assert set(SAME_LOT_COLUMNS).isdisjoint(combined)
    assert SEVERITY_COLUMN in combined
    assert len(VARIANTS) == 9


def test_forbidden_features_do_not_remain() -> None:
    forbidden = {
        "NO_PATTERN_ID": {"pattern_id"},
        "NO_VECTOR": set(VECTOR_FEATURE_COLUMNS),
        "NO_SAME_LOT": set(SAME_LOT_COLUMNS),
        "NO_SEVERITY": {SEVERITY_COLUMN},
        "FREQUENCY_ONLY": set(feature_columns(True)) - set(FREQUENCY_COLUMNS),
        "COUNT_RATE_LOT": set(feature_columns(True)) - set(LOT_COLUMNS),
        "NO_PATTERN_ID_NO_VECTOR": {"pattern_id", *VECTOR_FEATURE_COLUMNS},
        "NO_PATTERN_ID_NO_VECTOR_NO_SAME_LOT": {"pattern_id", *VECTOR_FEATURE_COLUMNS, *SAME_LOT_COLUMNS},
    }
    for variant, removed in forbidden.items():
        kept = set(ablation_columns(variant))
        assert kept.isdisjoint(removed)
        assert kept <= set(feature_columns(True))


def test_held_out_die_and_same_lot_history_are_excluded() -> None:
    catalog = _catalog()
    history = [1, 2]
    assert same_lot_history(catalog, 0, history) == [1]
    features = features_for_patterns(catalog, 0, history, True)
    names = {name: index for index, name in enumerate(feature_columns(True))}
    assert features[0, names["historical_structured_failure_count"]] == 1
    assert features[0, names["same_lot_historical_structured_failure_count"]] == 1
    assert features[1, names["same_lot_historical_structured_failure_count"]] == 1
    assert features[5, names["historical_structured_failure_count"]] == 1
    assert features[5, names["same_lot_historical_structured_failure_count"]] == 0


def test_adaptive_order_is_a_permutation_of_all_patterns() -> None:
    labels = np.zeros((3, N_PATTERNS), dtype=np.int8)
    labels[:, 0] = 1
    relationship = HistoryRelationship.from_history(labels, labels.copy(), np.zeros_like(labels, dtype=np.uint32))
    prior = np.linspace(0.1, 0.9, N_PATTERNS)
    compare = ["PASS"] * N_PATTERNS
    compare[0] = "FAIL"
    order = execute_compare_order(prior, relationship, compare)
    assert order[0] == N_PATTERNS
    assert len(order) == N_PATTERNS
    assert len(set(order)) == N_PATTERNS


def _catalog() -> Catalog:
    label = np.zeros((3, N_PATTERNS), dtype=np.int8)
    label[0, 0] = 1
    label[1, 0] = 1
    label[1, 1] = 1
    label[2, 5] = 1
    return Catalog(
        lot_directory=["LOT_1_A", "LOT_1_A", "LOT_2_B"],
        lot_key=["LOT_1", "LOT_1", "LOT_2"],
        die_key=["DIE_01", "DIE_02", "DIE_03"],
        die_filename=["DIE_01_FAIL.log", "DIE_02_FAIL.log", "DIE_03_FAIL.log"],
        die_label=["a", "b", "c"],
        label=label,
        fail_records=np.zeros((3, N_PATTERNS)),
        vector_mask=np.zeros((3, N_PATTERNS), dtype=np.uint32),
    )
