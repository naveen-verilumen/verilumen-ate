"""Phase 6 inference uses the existing random-forest prior and Naive Bayes update."""

from pathlib import Path

import numpy as np

from ml.phase3_data import load_catalog
from ml.phase3_eval import fit_predict, forest_pipeline, holdout_matrix, training_matrix
from recommendation.phase4_engine import METHOD_NAIVE_BAYES, AdaptiveRecommendationEngine, rank_patterns
from recommendation.phase4_state import AdaptiveDieState
from recommendation.recommender import AdaptivePatternAgent, forest_naive_bayes_history, static_top_pattern

ROOT = Path(__file__).resolve().parents[1]


def test_first_recommendation_matches_the_fitted_forest_prior() -> None:
    catalog = load_catalog(ROOT)
    holdout = 0
    history = [index for index in range(catalog.n_dies) if index != holdout]
    train_x, train_y = training_matrix(catalog, history, True)
    features, holdout_labels = holdout_matrix(catalog, holdout, history, True)
    _pipeline, expected = fit_predict(forest_pipeline(), train_x, train_y, features)
    prepared = forest_naive_bayes_history(catalog, holdout_index=holdout)
    assert np.allclose(prepared.prior, expected)
    assert holdout_labels.shape == (catalog.label.shape[1],)
    agent = AdaptivePatternAgent(prepared)
    agent.start_new_die(catalog.die_key[holdout], catalog.lot_key[holdout])
    recommendation = agent.recommend_next()
    assert recommendation.source == "static_prior"
    assert recommendation.pattern_id == static_top_pattern(expected)
    assert recommendation.pattern_id == rank_patterns(expected, list(range(1, len(expected) + 1)))[0]


def test_adaptive_ranking_matches_the_phase4_engine() -> None:
    catalog = load_catalog(ROOT)
    prepared = forest_naive_bayes_history(catalog, holdout_index=1)
    agent = AdaptivePatternAgent(prepared)
    agent.start_new_die("DIE_PHASE6", "LOT_10")
    engine = AdaptiveRecommendationEngine(prepared.prior, prepared.relationship, METHOD_NAIVE_BAYES)
    empty = AdaptiveDieState("LOT_10", "DIE_PHASE6", pattern_count=prepared.prior.shape[0])
    assert agent.recommend_next().pattern_id == engine.recommend(empty)[0]
    observed = agent.recommend_next().pattern_id
    agent.observe(observed, "PASS")
    scoring = agent.state.scoring_state()
    assert agent.recommend_next().pattern_id == engine.recommend(scoring)[0]
    assert observed not in agent.state.remaining_patterns()
