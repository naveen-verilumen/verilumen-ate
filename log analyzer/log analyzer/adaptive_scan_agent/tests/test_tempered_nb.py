"""Checks that tempering scales only the Naive Bayes likelihood ratio."""

import inspect

import numpy as np

from evaluation.tempered_nb import TemperedNaiveBayesEngine, execute_tempered_order
from ml.phase3_data import Catalog
from ml.phase3_eval import lodo_partitions
from recommendation.phase4_engine import METHOD_NAIVE_BAYES, AdaptiveRecommendationEngine
from recommendation.phase4_relationships import HistoryRelationship, logit
from recommendation.phase4_state import AdaptiveDieState, PatternReveal
from recommendation.state import AgentDieState


def _relationship() -> tuple[np.ndarray, HistoryRelationship]:
    labels = np.array(
        [
            [1, 0, 1, 0],
            [0, 1, 0, 1],
            [1, 1, 0, 0],
        ],
        dtype=np.int8,
    )
    relationship = HistoryRelationship.from_history(labels, labels.copy(), np.zeros_like(labels, dtype=np.uint32))
    prior = np.array([0.2, 0.4, 0.6, 0.8])
    return prior, relationship


def _observed_state() -> AdaptiveDieState:
    state = AdaptiveDieState("LOT", "DIE", 4)
    state.record(PatternReveal(pattern_id=1, observed_result="FAIL", fail_records=1, total_records=1))
    return state


def test_tau_one_matches_standard_naive_bayes() -> None:
    prior, relationship = _relationship()
    state = _observed_state()
    standard = AdaptiveRecommendationEngine(prior, relationship, METHOD_NAIVE_BAYES)
    tempered = TemperedNaiveBayesEngine(prior, relationship, 1.0)
    assert np.allclose(tempered.ranking_values(state), standard.ranking_values(state))
    assert tempered.recommend(state) == standard.recommend(state)


def test_tau_scales_the_likelihood_ratio_only() -> None:
    prior, relationship = _relationship()
    state = _observed_state()
    standard = AdaptiveRecommendationEngine(prior, relationship, METHOD_NAIVE_BAYES)
    base = logit(prior)
    standard_ratio = standard.ranking_values(state) - base
    half = TemperedNaiveBayesEngine(prior, relationship, 0.5).ranking_values(state) - base
    quarter = TemperedNaiveBayesEngine(prior, relationship, 0.25).ranking_values(state) - base
    assert np.allclose(half, 0.5 * standard_ratio)
    assert np.allclose(quarter, 0.25 * standard_ratio)


def test_tau_does_not_modify_the_prior_or_relationship_tables() -> None:
    prior, relationship = _relationship()
    prior_before = prior.copy()
    table_before = relationship.llr_fail.copy()
    state = _observed_state()
    engine = TemperedNaiveBayesEngine(prior, relationship, 0.5)
    engine.ranking_values(state)
    engine.recommend(state)
    assert np.array_equal(prior, prior_before)
    assert np.array_equal(engine.prior, prior_before)
    assert np.array_equal(relationship.llr_fail, table_before)
    assert engine.relationship is relationship


def test_unexecuted_patterns_remain_unavailable_until_observed() -> None:
    prior, relationship = _relationship()
    compare = ["FAIL", "PASS", "FAIL", "PASS"]
    order = execute_tempered_order(prior, relationship, compare, 0.5)
    assert len(order) == 4
    assert len(set(order)) == 4
    state = AgentDieState("DIE", "LOT", 4)
    engine = TemperedNaiveBayesEngine(prior, relationship, 0.5)
    state.record_observation(order[0], compare[order[0] - 1])
    assert order[0] not in engine.recommend(state.scoring_state())


def test_structured_label_is_not_a_live_updater_argument() -> None:
    signature = inspect.signature(execute_tempered_order)
    assert list(signature.parameters) == ["prior", "relationship", "compare", "tau"]
    observed = inspect.signature(AgentDieState.record_observation)
    assert list(observed.parameters) == ["self", "pattern_id", "result"]


def test_lodo_holdout_boundaries_remain_unchanged() -> None:
    catalog = Catalog(
        lot_directory=["LOT_A", "LOT_A", "LOT_B"],
        lot_key=["A", "A", "B"],
        die_key=["DIE_01", "DIE_02", "DIE_03"],
        die_filename=["a.log", "b.log", "c.log"],
        die_label=["s1", "s2", "s3"],
        label=np.zeros((3, 4), dtype=np.int8),
        fail_records=np.zeros((3, 4)),
        vector_mask=np.zeros((3, 4), dtype=np.uint32),
    )
    for holdout, history in lodo_partitions(catalog):
        assert holdout not in history
        assert set(history) | {holdout} == {0, 1, 2}
