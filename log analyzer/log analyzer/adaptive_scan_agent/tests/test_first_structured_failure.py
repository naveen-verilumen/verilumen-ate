"""Offline checks for patterns-to-first-structured-failure."""

import inspect

import numpy as np

from evaluation.first_structured_failure import (
    assert_lodo_boundaries,
    evaluate_after_policy,
    first_failure_outcome,
    patterns_to_first_structured_failure,
    summarize_first_failure,
)
from evaluation.phase7_online import METRIC_FIELDS
from ml.phase3_data import Catalog
from ml.phase3_eval import capture_curve, ranking_at_k
from recommendation.recommender import AdaptivePatternAgent


def test_first_structured_failure_at_position_1() -> None:
    labels = [0, 0, 1, 0]
    assert patterns_to_first_structured_failure([3, 1, 2, 4], labels) == 1


def test_first_structured_failure_at_position_5() -> None:
    labels = [0, 0, 0, 0, 0, 0, 1, 0]
    order = [1, 2, 3, 4, 7, 5, 6, 8]
    assert patterns_to_first_structured_failure(order, labels) == 5


def test_fail_die_with_no_structured_failure_in_the_order_is_not_zero() -> None:
    labels = [0, 0, 1, 0]
    outcome = first_failure_outcome([1, 2, 4], labels)
    assert outcome["patterns_to_first_structured_failure"] is None
    assert outcome["outcome"] == "no structured failure found within 3 patterns"
    assert outcome["patterns_to_first_structured_failure"] != 0


def test_good_die_does_not_receive_a_fake_first_failure() -> None:
    labels = [0, 0, 0, 0]
    outcome = first_failure_outcome([1, 2, 3, 4], labels)
    assert outcome["patterns_to_first_structured_failure"] is None
    assert outcome["outcome"] == "no structured failure found within 4 patterns"
    assert outcome["patterns_to_first_structured_failure"] != 0


def test_evaluator_uses_only_the_structured_label() -> None:
    structured = [0, 0, 0]
    assert patterns_to_first_structured_failure([1, 2, 3], structured) is None
    signature = inspect.signature(patterns_to_first_structured_failure)
    assert list(signature.parameters) == ["order", "structured_labels"]


def test_policy_does_not_receive_the_hidden_structured_label() -> None:
    def policy(*args, **kwargs):
        assert args == ()
        assert kwargs == {}
        return [2, 1, 3]

    outcome = evaluate_after_policy(policy, [0, 1, 0])
    assert outcome["patterns_to_first_structured_failure"] == 1
    observed = inspect.signature(AdaptivePatternAgent.observe)
    assert list(observed.parameters) == ["self", "pattern_id", "result"]


def test_existing_metrics_remain_unchanged() -> None:
    labels = np.array([0, 1, 0, 1, 0])
    order = np.array([0, 2, 1, 4, 3])
    capture = capture_curve(order, labels)
    ranking = ranking_at_k(order, labels)
    assert capture["patterns_to_50pct"] == 3
    assert capture["patterns_to_100pct"] == 5
    assert ranking["mrr_first_positive"] == 1 / 3
    assert "patterns_to_50pct" in METRIC_FIELDS
    assert "patterns_to_first_structured_failure" not in METRIC_FIELDS


def test_lodo_holdout_boundaries_remain_unchanged() -> None:
    catalog = Catalog(
        lot_directory=["LOT_A", "LOT_A", "LOT_B"],
        lot_key=["A", "A", "B"],
        die_key=["DIE_01", "DIE_02", "DIE_03"],
        die_filename=["DIE_01_GOOD.log", "DIE_02_FAIL.log", "DIE_03_GOOD.log"],
        die_label=["s1", "s2", "s3"],
        label=np.zeros((3, 4), dtype=np.int8),
        fail_records=np.zeros((3, 4)),
        vector_mask=np.zeros((3, 4), dtype=np.uint32),
    )
    assert_lodo_boundaries(catalog)


def test_summary_uses_positive_steps_only() -> None:
    summary = summarize_first_failure([1, 5, 3])
    assert summary["dies_evaluated"] == 3
    assert summary["mean"] == 3
    assert summary["median"] == 3
    assert summary["min"] == 1
    assert summary["max"] == 5
    assert summary["std"] == float(np.std([1, 5, 3], ddof=0))
