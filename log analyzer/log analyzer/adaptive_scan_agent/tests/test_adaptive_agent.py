"""Phase 6 agent lifecycle, isolation, and a full simulated die."""

import inspect

import numpy as np
import pytest

from recommendation.phase4_engine import METHOD_NAIVE_BAYES, AdaptiveRecommendationEngine
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.phase4_state import AdaptiveDieState
from recommendation.recommender import AdaptiveHistory, AdaptivePatternAgent, static_top_pattern
from simulation.pattern_simulator import PatternSimulator


def _history(prior: np.ndarray | None = None) -> AdaptiveHistory:
    labels = np.array([[1, 0, 1, 0]] * 3 + [[0, 1, 0, 1]] * 3, dtype=np.int8)
    relationship = HistoryRelationship.from_history(labels, labels.copy(), np.zeros_like(labels, dtype=np.uint32))
    if prior is None:
        prior = np.full(4, 0.5)
    return AdaptiveHistory(prior=prior, relationship=relationship)


def _agent(prior: np.ndarray | None = None) -> AdaptivePatternAgent:
    agent = AdaptivePatternAgent(_history(prior))
    agent.start_new_die(die_id="DIE_NEW", lot_id="LOT_10")
    return agent


def test_empty_state_recommends_the_static_prior() -> None:
    prior = np.array([0.2, 0.7, 0.4, 0.1])
    agent = _agent(prior)
    recommendation = agent.recommend_next()
    assert recommendation.pattern_id == static_top_pattern(prior)
    assert recommendation.pattern_id == 2
    assert recommendation.rank == 1
    assert recommendation.source == "static_prior"
    assert recommendation.number_executed == 0
    assert recommendation.number_remaining == 4
    assert recommendation.observations == 0
    engine = AdaptiveRecommendationEngine(prior, agent.history.relationship, METHOD_NAIVE_BAYES)
    empty = AdaptiveDieState("LOT_10", "DIE_NEW", pattern_count=4)
    assert recommendation.pattern_id == engine.recommend(empty)[0]


def test_duplicate_unknown_and_invalid_observations_are_rejected() -> None:
    agent = _agent()
    agent.observe(1, "PASS")
    with pytest.raises(ValueError, match="already executed"):
        agent.observe(1, "FAIL")
    with pytest.raises(ValueError, match="not a candidate"):
        agent.observe(9, "PASS")
    with pytest.raises(ValueError, match="PASS or FAIL"):
        agent.observe(2, "ERROR")
    with pytest.raises(TypeError):
        agent.observe(2, "FAIL", structured_label=1)  # type: ignore[call-arg]
    assert agent.state is not None
    assert agent.state.observed_results == {1: "PASS"}


def test_observation_can_change_the_remaining_order() -> None:
    agent = _agent()
    first = agent.recommend_next()
    assert first.pattern_id == 1
    assert first.source == "static_prior"
    agent.observe(1, "FAIL")
    second = agent.recommend_next()
    assert second.source == "naive_bayes_update"
    assert second.pattern_id == 3
    assert 1 not in [pattern_id for pattern_id, _score, _rank in second.top_patterns]
    assert second.number_executed == 1
    assert second.number_remaining == 3


def test_executed_patterns_never_return() -> None:
    agent = _agent()
    agent.observe(1, "FAIL")
    agent.observe(3, "FAIL")
    remaining = [pattern_id for pattern_id, _score, _rank in agent.recommend_next().top_patterns]
    assert set(remaining) == {2, 4}


def test_same_observations_produce_the_same_ranking() -> None:
    history = _history(np.array([0.2, 0.55, 0.5, 0.1]))
    sequences = []
    for _ in range(2):
        agent = AdaptivePatternAgent(history)
        agent.start_new_die("DIE_01", "LOT_2")
        agent.observe(2, "PASS")
        agent.observe(4, "FAIL")
        sequences.append(agent.recommend_next().top_patterns)
    assert sequences[0] == sequences[1]


def test_hidden_labels_and_future_results_stay_off_the_agent() -> None:
    results = ["FAIL", "PASS", "FAIL", "PASS"]
    first = PatternSimulator(results, hidden_labels=[1, 0, 1, 0])
    second = PatternSimulator(results, hidden_labels=[0, 1, 0, 1])
    agents = []
    runs = []
    for simulator in (first, second):
        agent = _agent()
        runs.append(simulator.run(agent, limit=1))
        agents.append(agent)
    assert [step.pattern_id for step in runs[0]] == [step.pattern_id for step in runs[1]]
    assert runs[0][0].recommendation.score == runs[1][0].recommendation.score
    signature = inspect.signature(AdaptivePatternAgent.observe)
    assert list(signature.parameters) == ["self", "pattern_id", "result"]
    state = agents[0].state
    assert state is not None
    assert set(state.observed_results) == {runs[0][0].pattern_id}
    public = " ".join(state.public_dict())
    assert "ground_truth" not in public
    assert "structured" not in public
    assert "hidden" not in public
    unexecuted = set(state.remaining_patterns())
    assert unexecuted.isdisjoint(state.observed_results)
    assert len(unexecuted) == 3


def test_full_simulated_die_has_no_duplicate_patterns() -> None:
    agent = _agent()
    simulator = PatternSimulator(["FAIL", "PASS", "FAIL", "PASS"], hidden_labels=[1, 0, 1, 0])
    steps = simulator.run(agent)
    pattern_ids = [step.pattern_id for step in steps]
    assert len(pattern_ids) == 4
    assert len(set(pattern_ids)) == 4
    assert set(pattern_ids) == {1, 2, 3, 4}
    assert agent.state is not None
    assert agent.state.number_remaining == 0
    for step in steps:
        assert step.result == {1: "FAIL", 2: "PASS", 3: "FAIL", 4: "PASS"}[step.pattern_id]
    with pytest.raises(ValueError, match="no unexecuted patterns"):
        agent.recommend_next()
