"""Scoring-contract tests for historical frequency plus Naive Bayes."""

from pathlib import Path

import numpy as np

from ml.phase3_data import load_catalog
from ml.phase3_eval import lodo_partitions, lolo_partitions
from recommendation.frequency_policy import (
    POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
    POLICY_RANDOM_FOREST_NAIVE_BAYES,
    clip_frequency_prior,
    frequency_sort_order,
    structured_failure_count_and_rate,
)
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_relationships import PROBABILITY_CLIP, HistoryRelationship, logit
from recommendation.recommender import (
    AdaptiveHistory,
    AdaptivePatternAgent,
    forest_naive_bayes_history,
    frequency_naive_bayes_history,
    prepare_adaptive_history,
)

ROOT = Path(__file__).resolve().parents[1]


def test_pattern_with_five_of_fifty_three_ranks_above_three_of_fifty_three() -> None:
    count = np.array([5.0, 3.0])
    rate = count / 53.0
    order = frequency_sort_order(count, rate)
    assert order == [1, 2]
    assert rate[0] == 5.0 / 53.0
    assert rate[1] == 3.0 / 53.0


def test_zero_rate_is_clipped_before_logit() -> None:
    prior = clip_frequency_prior(np.array([0.0, 0.25, 1.0]))
    assert prior[0] == PROBABILITY_CLIP
    assert prior[1] == 0.25
    assert prior[2] == 1.0 - PROBABILITY_CLIP
    assert np.isfinite(logit(prior)).all()


def test_default_policy_is_historical_frequency() -> None:
    catalog = load_catalog(ROOT)
    prepared = prepare_adaptive_history(catalog, holdout_index=0)
    assert prepared.policy == POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES
    agent = AdaptivePatternAgent(prepared)
    assert agent.policy == POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES


def test_policy_must_match_the_prepared_history() -> None:
    catalog = load_catalog(ROOT)
    prepared = frequency_naive_bayes_history(catalog, holdout_index=0)
    try:
        AdaptivePatternAgent(prepared, policy=POLICY_RANDOM_FOREST_NAIVE_BAYES)
    except ValueError as error:
        assert "random_forest_naive_bayes" in str(error)
    else:
        raise AssertionError("a forest policy was accepted on frequency history")


def test_every_held_out_die_starts_at_its_highest_historical_frequency() -> None:
    catalog = load_catalog(ROOT)
    for holdout, history in lodo_partitions(catalog):
        prepared = frequency_naive_bayes_history(catalog, holdout_index=holdout)
        count, rate = structured_failure_count_and_rate(catalog.label[np.asarray(history, dtype=int)])
        assert len(history) == catalog.n_dies - 1
        assert holdout not in history
        assert prepared.relationship.structured_labels.shape[0] == len(history)
        assert np.array_equal(
            prepared.relationship.structured_labels,
            catalog.label[np.asarray(history, dtype=int)].astype(np.float64),
        )
        assert np.allclose(prepared.prior, clip_frequency_prior(rate))
        assert count.shape == (catalog.label.shape[1],)
        assert np.allclose(rate, count / len(history))
        agent = AdaptivePatternAgent(prepared, policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES)
        agent.start_new_die(catalog.die_key[holdout], catalog.lot_key[holdout])
        recommendation = agent.recommend_next(top_n=catalog.label.shape[1])
        assert recommendation.source == "static_prior"
        assert recommendation.pattern_id == frequency_sort_order(count, rate)[0]
        ranked = [pattern_id for pattern_id, _score, _rank in recommendation.top_patterns]
        assert ranked == frequency_sort_order(count, rate)


def test_lolo_history_excludes_the_held_out_lot() -> None:
    catalog = load_catalog(ROOT)
    _lot, held, history = lolo_partitions(catalog)[0]
    prepared = frequency_naive_bayes_history(catalog, history_indices=history)
    count, rate = structured_failure_count_and_rate(catalog.label[np.asarray(history, dtype=int)])
    assert set(held).isdisjoint(history)
    assert len(history) == catalog.n_dies - len(held)
    assert prepared.relationship.structured_labels.shape[0] == len(history)
    assert np.allclose(prepared.prior, clip_frequency_prior(rate))
    assert np.allclose(rate, count / len(history))


def test_held_out_die_labels_do_not_change_the_frequency_prior() -> None:
    catalog = load_catalog(ROOT)
    holdout = next(
        index
        for index, (lot, die) in enumerate(zip(catalog.lot_key, catalog.die_key))
        if lot == "LOT_1" and die == "DIE_04"
    )
    before = frequency_naive_bayes_history(catalog, holdout_index=holdout)
    original = catalog.label[holdout].copy()
    try:
        catalog.label[holdout] = 1 - original
        after = frequency_naive_bayes_history(catalog, holdout_index=holdout)
    finally:
        catalog.label[holdout] = original
    assert np.array_equal(before.prior, after.prior)
    assert np.array_equal(before.relationship.llr_fail, after.relationship.llr_fail)
    assert np.array_equal(before.relationship.llr_pass, after.relationship.llr_pass)


def test_frequency_policy_ranks_p100_above_p38_where_the_forest_does_not() -> None:
    catalog = load_catalog(ROOT)
    holdout = next(
        index
        for index, (lot, die) in enumerate(zip(catalog.lot_key, catalog.die_key))
        if lot == "LOT_1" and die == "DIE_04"
    )
    history = [index for index in range(catalog.n_dies) if index != holdout]
    count, rate = structured_failure_count_and_rate(catalog.label[np.asarray(history, dtype=int)])
    assert count[99] > count[37]
    assert rate[99] > rate[37]
    frequency = frequency_naive_bayes_history(catalog, holdout_index=holdout)
    frequency_order = frequency_sort_order(count, rate)
    assert frequency_order.index(100) < frequency_order.index(38)
    agent = AdaptivePatternAgent(frequency, policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES)
    agent.start_new_die("DIE_04", "LOT_1")
    ranked = [pattern_id for pattern_id, _score, _rank in agent.recommend_next(top_n=200).top_patterns]
    assert ranked.index(100) < ranked.index(38)
    forest = forest_naive_bayes_history(catalog, holdout_index=holdout)
    forest_order = rank_patterns(forest.prior, list(range(1, 201)))
    assert forest.policy == POLICY_RANDOM_FOREST_NAIVE_BAYES
    assert forest_order.index(38) < forest_order.index(100)


def test_one_observation_changes_relative_rank_through_the_likelihood_ratio() -> None:
    labels = np.zeros((12, 4), dtype=np.float64)
    labels[:6, 0] = 1
    labels[:4, 1] = 1
    labels[4:6, 2] = 1
    labels[5, 3] = 1
    compare = np.zeros((12, 4), dtype=np.uint8)
    compare[[0, 1, 2, 3, 6, 7, 8, 9, 10, 11], 0] = 1
    count, rate = structured_failure_count_and_rate(labels)
    prior = clip_frequency_prior(rate)
    relationship = HistoryRelationship.from_history(
        labels,
        compare,
        np.zeros(labels.shape, dtype=np.uint32),
    )
    history = AdaptiveHistory(
        prior=prior,
        relationship=relationship,
        policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
    )
    static_order = frequency_sort_order(count, rate)
    assert static_order[0] == 1
    agent = AdaptivePatternAgent(history, policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES)
    agent.start_new_die("DIE_SYNTH", "LOT_SYNTH")
    first = agent.recommend_next(top_n=4)
    before = [pattern_id for pattern_id, _score, _rank in first.top_patterns]
    assert before == static_order
    agent.observe(1, "PASS")
    second = agent.recommend_next(top_n=3)
    after = [pattern_id for pattern_id, _score, _rank in second.top_patterns]
    removal = [pattern_id for pattern_id in before if pattern_id != 1]
    assert after != removal
    assert second.source == "naive_bayes_update"
    obs_fail, obs_pass, _bits = agent.state.scoring_state().observation_counts()
    llr, _bma = relationship.evidence(obs_fail, obs_pass)
    assert float(np.max(np.abs(llr))) > 0.0
    assert not np.allclose(llr[removal[0] - 1], llr[removal[-1] - 1])
