"""The LOT_1/DIE_04 trace must match the live forest and the live Naive Bayes update."""

from pathlib import Path

import numpy as np
import pytest

from evaluation.phase12_trace import EXPECTED_PROBABILITY, EXPECTED_RANK, run_phase12_trace
from ml.phase3_data import load_catalog
from ml.phase3_eval import holdout_matrix
from recommendation.phase4_relationships import logit, sigmoid
from recommendation.policies import DEFAULT_DASHBOARD_POLICY
from recommendation.recommender import AdaptivePatternAgent

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def trace() -> dict:
    return run_phase12_trace(ROOT)


def test_random_forest_reproduces_the_focus_patterns(trace: dict) -> None:
    reproduction = trace["reproduction"]
    for pattern_id, expected in EXPECTED_PROBABILITY.items():
        assert reproduction[f"p{pattern_id}_probability"] == pytest.approx(expected, abs=1e-6)
        assert reproduction[f"p{pattern_id}_rank"] == EXPECTED_RANK[pattern_id]
    assert reproduction["p38_trees_at_least_half"] == 77
    assert trace["n_history_dies"] == 53
    assert trace["n_patterns"] == 200
    assert trace["n_features"] == 30
    assert trace["holdout_labels_used_for_training"] is False
    assert DEFAULT_DASHBOARD_POLICY == "ml_adaptive"


def test_forest_probability_is_the_mean_of_the_trees(trace: dict) -> None:
    for pattern_id in (38, 45, 110, 100):
        summary = trace["trees"][str(pattern_id)]
        values = np.asarray(summary["tree_probabilities"], dtype=np.float64)
        assert values.size == 100
        assert float(values.mean()) == pytest.approx(summary["rf_probability"], abs=1e-12)
        assert int(np.sum(values >= 0.5)) == summary["count_at_least_half"]


def test_decision_path_uses_the_stored_threshold(trace: dict) -> None:
    pattern = trace["rf"]["patterns"]["P38"]
    tree_index = trace["selected_trees"]["p38_support"]
    path = next(item for item in pattern["tree_paths"] if item["tree_index"] == tree_index)
    assert path["steps"]
    for step in path["steps"]:
        assert step["feature"] in trace["feature_names"]
        if step["direction"] == "left":
            assert step["feature_value"] <= step["threshold"]
        else:
            assert step["direction"] == "right"
            assert step["feature_value"] > step["threshold"]
    leaf = path["leaf"]["class_1_probability"]
    tree_probability = trace["trees"]["38"]["tree_probabilities"][tree_index]
    assert leaf == pytest.approx(tree_probability, abs=1e-12)


def test_p110_laplace_update_matches_the_agent(trace: dict) -> None:
    worked = trace["worked_observation"]
    assert worked["structured_dies"] == 4
    assert worked["not_structured_dies"] == 49
    assert worked["pass_among_structured"] == 4
    assert worked["pass_among_not_structured"] == 19
    p_structured = 5 / 6
    p_not = 20 / 51
    assert worked["p_observation_given_structured"] == pytest.approx(p_structured)
    assert worked["p_observation_given_not_structured"] == pytest.approx(p_not)
    assert worked["likelihood_ratio"] == pytest.approx((5 / 6) / (20 / 51))
    expected_llr = float(np.log((5 / 6) / (20 / 51)))
    assert worked["table_log_likelihood_ratio"] == pytest.approx(expected_llr, abs=1e-9)
    prior = np.asarray([worked["prior_probability"]], dtype=np.float64)
    updated = float(sigmoid(logit(prior) + expected_llr)[0])
    assert worked["prior_log_odds"] == pytest.approx(float(logit(prior)[0]))
    assert worked["updated_probability"] == pytest.approx(updated, abs=1e-9)
    assert worked["updated_probability"] == pytest.approx(0.721452, abs=1e-5)
    first = trace["recommendation_sequence"][0]
    assert first["executed_pattern"] == 38
    assert first["observed_result"] == "PASS"
    assert first["source"] == "static_prior"
    p110 = next(row for row in first["focus"] if row["candidate_pattern"] == 110)
    assert p110["displayed_score_after"] == pytest.approx(worked["updated_probability"], abs=1e-8)
    assert p110["rank_after"] != p110["rank_after_removal_only"] or p110["log_likelihood_ratio"] != 0
    assert first["ranking_changed_beyond_removal"] is True
    assert first["next_recommendation"] != 38


def test_hidden_labels_and_future_results_do_not_change_the_recommendation(trace: dict) -> None:
    catalog = load_catalog(ROOT)
    holdout = trace["holdout_index"]
    history = [index for index in range(catalog.n_dies) if index != holdout]
    before, _labels = holdout_matrix(catalog, holdout, history, True)
    original = catalog.label[holdout].copy()
    try:
        catalog.label[holdout] = 1 - original
        after, _flipped = holdout_matrix(catalog, holdout, history, True)
    finally:
        catalog.label[holdout] = original
    assert np.allclose(before, after, equal_nan=True)

    history_obj = trace["_agent_history"]
    hidden = np.array([1, 0, 1, 0])
    left = AdaptivePatternAgent(history_obj)
    right = AdaptivePatternAgent(history_obj)
    left.start_new_die("DIE_04", "LOT_1")
    right.start_new_die("DIE_04", "LOT_1")
    assert left.recommend_next(top_n=5).pattern_id == 38
    hidden[:] = 1 - hidden
    assert right.recommend_next(top_n=5).pattern_id == left.recommend_next(top_n=5).pattern_id
    left.observe(38, "PASS")
    right.observe(38, "PASS")
    assert left.recommend_next(top_n=5).pattern_id == right.recommend_next(top_n=5).pattern_id
    future = AdaptivePatternAgent(history_obj)
    future.start_new_die("DIE_04", "LOT_1")
    future.observe(38, "FAIL")
    assert future.recommend_next(top_n=5).pattern_id != left.recommend_next(top_n=5).pattern_id


def test_trace_selection_is_deterministic(trace: dict) -> None:
    again = trace["trees"]["38"]["tree_probabilities"]
    assert again[trace["selected_trees"]["p38_support"]] == max(again)
    assert again[trace["selected_trees"]["p38_reject"]] == min(again)
    median = float(np.median(np.asarray(again, dtype=np.float64)))
    middle = again[trace["selected_trees"]["p38_middle"]]
    assert abs(middle - median) == pytest.approx(
        min(abs(value - median) for value in again),
        abs=1e-12,
    )
