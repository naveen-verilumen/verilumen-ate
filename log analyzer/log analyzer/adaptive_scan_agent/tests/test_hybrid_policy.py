"""Evaluation-only hybrid prior. Production policies stay unchanged."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from api.schemas import StartSessionRequest
from evaluation.hybrid_policy import (
    HYBRID_CARRIER_POLICY,
    assert_log_odds_between,
    evaluation_history,
    fold_histories,
    formula_history,
    hybrid_log_odds_prior,
)
from ml.phase3_data import load_catalog
from ml.phase3_eval import lodo_partitions, lolo_partitions
from recommendation.adaptive_engine import ForestNaiveBayesEngine
from recommendation.frequency_policy import (
    POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
    POLICY_RANDOM_FOREST_NAIVE_BAYES,
    POLICIES,
)
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_relationships import PROBABILITY_CLIP, HistoryRelationship, logit, sigmoid
from recommendation.phase5_eval import EVALUATION_SEEDS
from recommendation.policies import DEFAULT_DASHBOARD_POLICY, DASHBOARD_POLICIES
from recommendation.recommender import AdaptiveHistory, AdaptivePatternAgent

ROOT = Path(__file__).resolve().parents[1]


def _relationship(width: int = 4) -> HistoryRelationship:
    labels = np.zeros((12, width), dtype=np.float64)
    labels[:6, 0] = 1
    labels[:4, 1] = 1
    labels[4:6, 2] = 1
    labels[5, 3] = 1
    compare = np.zeros((12, width), dtype=np.uint8)
    compare[[0, 1, 2, 3, 6, 7, 8, 9, 10, 11], 0] = 1
    return HistoryRelationship.from_history(labels, compare, np.zeros(labels.shape, dtype=np.uint32))


def _pair() -> tuple[AdaptiveHistory, AdaptiveHistory]:
    relationship = _relationship()
    frequency = np.array([0.70, 0.40, 0.15, 0.05], dtype=np.float64)
    forest = np.array([0.20, 0.55, 0.80, 0.11], dtype=np.float64)
    shared = {
        "relationship": relationship,
        "structured_failure_count": np.array([6.0, 4.0, 2.0, 1.0]),
        "structured_failure_rate": frequency,
        "history_size": 12,
    }
    return (
        AdaptiveHistory(prior=frequency, policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES, **shared),
        AdaptiveHistory(prior=forest, policy=POLICY_RANDOM_FOREST_NAIVE_BAYES, **shared),
    )


def _ids(prior: np.ndarray) -> list[int]:
    return rank_patterns(prior, list(range(1, prior.shape[0] + 1)))


def _walk(history: AdaptiveHistory, results: list[str]) -> list[int]:
    agent = AdaptivePatternAgent(history)
    agent.start_new_die("DIE_04", "LOT_1")
    chosen = []
    for _step in range(len(results)):
        recommendation = agent.recommend_next(top_n=len(results))
        chosen.append(recommendation.pattern_id)
        agent.observe(recommendation.pattern_id, results[recommendation.pattern_id - 1])
    return chosen


def test_hybrid_uses_log_odds_not_a_probability_average() -> None:
    rf = np.array([0.20, 0.80])
    freq = np.array([0.80, 0.20])
    alpha = 0.25
    mixed = hybrid_log_odds_prior(rf, freq, alpha)
    linear = alpha * rf + (1.0 - alpha) * freq
    expected = sigmoid(alpha * logit(rf) + (1.0 - alpha) * logit(freq))
    assert np.allclose(mixed, expected)
    assert not np.allclose(mixed, linear)


def test_alpha_endpoints_match_the_clipped_priors() -> None:
    rf = np.array([0.20, 0.55, 0.80, 0.11])
    freq = np.array([0.70, 0.40, 0.15, 0.05])
    assert np.allclose(hybrid_log_odds_prior(rf, freq, 0.0), freq)
    assert np.allclose(hybrid_log_odds_prior(rf, freq, 1.0), rf)
    frequency, forest = _pair()
    assert evaluation_history(frequency, forest, 0.0) is frequency
    assert evaluation_history(frequency, forest, 1.0) is forest
    results = ["PASS", "FAIL", "PASS", "FAIL"]
    assert _walk(formula_history(frequency, forest, 0.0), results) == _walk(frequency, results)
    assert _walk(formula_history(frequency, forest, 1.0), results) == _walk(forest, results)


def test_intermediate_alpha_stays_between_the_log_odds() -> None:
    rf = np.array([0.20, 0.55, 0.80, 0.11])
    freq = np.array([0.70, 0.40, 0.15, 0.05])
    for alpha in (0.25, 0.50, 0.75):
        assert_log_odds_between(rf, freq, alpha)
        mixed = logit(hybrid_log_odds_prior(rf, freq, alpha))
        assert np.allclose(mixed, alpha * logit(rf) + (1.0 - alpha) * logit(freq))


def test_clipping_is_applied_before_the_logit() -> None:
    rf = np.array([0.0, 1.0, 0.5])
    freq = np.array([1.0, 0.0, 0.5])
    mixed = hybrid_log_odds_prior(rf, freq, 0.5)
    assert np.allclose(mixed, np.array([0.5, 0.5, 0.5]))
    assert np.allclose(
        hybrid_log_odds_prior(rf, freq, 0.0),
        np.clip(freq, PROBABILITY_CLIP, 1.0 - PROBABILITY_CLIP),
    )
    assert np.allclose(
        hybrid_log_odds_prior(rf, freq, 1.0),
        np.clip(rf, PROBABILITY_CLIP, 1.0 - PROBABILITY_CLIP),
    )


def test_naive_bayes_update_is_the_existing_engine() -> None:
    frequency, forest = _pair()
    history = formula_history(frequency, forest, 0.5)
    agent = AdaptivePatternAgent(history)
    agent.start_new_die("DIE_04", "LOT_1")
    first = agent.recommend_next(top_n=4)
    assert first.source == "static_prior"
    assert first.pattern_id == _ids(history.prior)[0]
    static_ids = [pattern_id for pattern_id, _score, _rank in first.top_patterns]
    agent.observe(first.pattern_id, "PASS")
    second = agent.recommend_next(top_n=4)
    assert second.source == "naive_bayes_update"
    engine = ForestNaiveBayesEngine(history.prior, history.relationship)
    probabilities = engine.probabilities(agent.state.scoring_state())
    assert second.score == pytest.approx(float(probabilities[second.pattern_id - 1]))
    adaptive_ids = [pattern_id for pattern_id, _score, _rank in second.top_patterns]
    removal = [pattern_id for pattern_id in static_ids if pattern_id != first.pattern_id]
    assert adaptive_ids != removal


def test_hidden_labels_and_future_results_do_not_change_the_recommendation() -> None:
    frequency, forest = _pair()
    history = formula_history(frequency, forest, 0.5)
    hidden = np.array([1, 0, 1, 0])
    agent = AdaptivePatternAgent(history)
    agent.start_new_die("DIE_04", "LOT_1")
    before = agent.recommend_next(top_n=4).pattern_id
    hidden[:] = 1 - hidden
    assert agent.recommend_next(top_n=4).pattern_id == before

    future = ["PASS", "FAIL", "PASS", "FAIL"]
    flipped = ["PASS", "FAIL", "PASS", "PASS"]
    left = AdaptivePatternAgent(history)
    right = AdaptivePatternAgent(history)
    left.start_new_die("DIE_04", "LOT_1")
    right.start_new_die("DIE_04", "LOT_1")
    assert left.recommend_next(top_n=4).pattern_id == right.recommend_next(top_n=4).pattern_id
    selected = left.recommend_next(top_n=4).pattern_id
    assert selected != 4
    left.observe(selected, future[selected - 1])
    right.observe(selected, flipped[selected - 1])
    assert left.recommend_next(top_n=4).pattern_id == right.recommend_next(top_n=4).pattern_id
    assert left.recommend_next(top_n=4).score == pytest.approx(right.recommend_next(top_n=4).score)


def test_only_the_observed_result_changes_the_update() -> None:
    frequency, forest = _pair()
    history = formula_history(frequency, forest, 0.25)
    passed = AdaptivePatternAgent(history)
    failed = AdaptivePatternAgent(history)
    passed.start_new_die("DIE_04", "LOT_1")
    failed.start_new_die("DIE_04", "LOT_1")
    pattern_id = passed.recommend_next(top_n=4).pattern_id
    assert failed.recommend_next(top_n=4).pattern_id == pattern_id
    passed.observe(pattern_id, "PASS")
    failed.observe(pattern_id, "FAIL")
    assert passed.recommend_next(top_n=4).score != pytest.approx(failed.recommend_next(top_n=4).score)


def test_hybrid_trajectory_is_deterministic_across_the_established_seeds() -> None:
    frequency, forest = _pair()
    history = formula_history(frequency, forest, 0.5)
    results = ["FAIL", "PASS", "PASS", "FAIL"]
    sequences = []
    for seed in EVALUATION_SEEDS:
        np.random.seed(seed)
        sequences.append(_walk(history, results))
    assert sequences[0] == sequences[1] == sequences[2] == sequences[3] == sequences[4]
    assert len(set(sequences[0])) == 4


def test_production_registry_does_not_include_the_hybrid() -> None:
    assert DEFAULT_DASHBOARD_POLICY == "ml_adaptive"
    assert set(DASHBOARD_POLICIES) == {"ml_adaptive", "frequency_adaptive"}
    assert StartSessionRequest.model_fields["policy"].default == "ml_adaptive"
    assert POLICIES == frozenset(
        {POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES, POLICY_RANDOM_FOREST_NAIVE_BAYES}
    )
    frequency, forest = _pair()
    mixed = formula_history(frequency, forest, 0.5)
    assert mixed.policy == HYBRID_CARRIER_POLICY
    assert mixed.policy == POLICY_RANDOM_FOREST_NAIVE_BAYES
    assert "hybrid_50" not in DASHBOARD_POLICIES


def _die_index(catalog, lot_id: str, die_id: str) -> int:
    return next(
        index
        for index, (lot, die) in enumerate(zip(catalog.lot_key, catalog.die_key))
        if lot == lot_id and die == die_id
    )


def test_lodo_priors_ignore_the_held_out_die_labels() -> None:
    catalog = load_catalog(ROOT)
    die = _die_index(catalog, "LOT_1", "DIE_04")
    history = [index for index in range(catalog.n_dies) if index != die]
    frequency, forest = fold_histories(catalog, "lodo", [die], history)
    assert frequency.history_size == catalog.n_dies - 1
    assert forest.history_size == catalog.n_dies - 1
    assert die not in history
    original = catalog.label[die].copy()
    try:
        catalog.label[die] = 1 - original
        rebuilt_frequency, rebuilt_forest = fold_histories(catalog, "lodo", [die], history)
    finally:
        catalog.label[die] = original
    assert np.array_equal(frequency.prior, rebuilt_frequency.prior)
    assert np.allclose(forest.prior, rebuilt_forest.prior)
    assert np.array_equal(frequency.relationship.llr_fail, rebuilt_frequency.relationship.llr_fail)
    assert np.allclose(forest.relationship.llr_fail, rebuilt_forest.relationship.llr_fail)


def test_lolo_history_excludes_the_held_out_lot() -> None:
    catalog = load_catalog(ROOT)
    lot, held, history = lolo_partitions(catalog)[0]
    assert set(held).isdisjoint(history)
    assert all(catalog.lot_directory[index] == lot for index in held)
    assert all(catalog.lot_directory[index] != lot for index in history)
    frequency, forest = fold_histories(catalog, "lolo", held, history)
    assert frequency.history_size == len(history)
    assert forest.history_size == len(history)
    original = catalog.label[held[0]].copy()
    try:
        catalog.label[held[0]] = 1 - original
        rebuilt_frequency, rebuilt_forest = fold_histories(catalog, "lolo", held, history)
    finally:
        catalog.label[held[0]] = original
    assert np.array_equal(frequency.prior, rebuilt_frequency.prior)
    assert np.allclose(forest.prior, rebuilt_forest.prior)
    for partition_die, partition_history in lodo_partitions(catalog):
        assert partition_die not in partition_history
