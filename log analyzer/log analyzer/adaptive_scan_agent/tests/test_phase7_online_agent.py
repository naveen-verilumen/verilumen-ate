"""Phase 7 checks that the public agent boundary holds during online evaluation."""

import json
from pathlib import Path

import numpy as np

from evaluation.phase7_online import run_online_session
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.recommender import AdaptiveHistory, AdaptivePatternAgent, static_top_pattern
from simulation.pattern_simulator import PatternSimulator

ROOT = Path(__file__).resolve().parents[1]


def _history(prior: np.ndarray | None = None) -> AdaptiveHistory:
    labels = np.array([[1, 0, 1, 0]] * 3 + [[0, 1, 0, 1]] * 3, dtype=np.int8)
    relationship = HistoryRelationship.from_history(labels, labels.copy(), np.zeros_like(labels, dtype=np.uint32))
    return AdaptiveHistory(prior=np.full(4, 0.5) if prior is None else prior, relationship=relationship)


def _run(compare: list[str], labels: list[int], prior: np.ndarray | None = None):
    history = _history(prior)
    agent = AdaptivePatternAgent(history)
    seen = []

    def metric_label(pattern_id: int) -> int:
        assert agent.state is not None
        assert agent.state.was_executed(pattern_id)
        seen.append(pattern_id)
        return labels[pattern_id - 1]

    static_order = rank_patterns(history.prior, [1, 2, 3, 4])
    session = run_online_session(
        agent,
        "DIE_01",
        "LOT_10",
        compare,
        metric_label,
        static_order,
        fold=0,
    )
    return agent, session, seen


def test_metric_labels_are_read_only_after_observe_and_do_not_change_the_sequence() -> None:
    compare = ["FAIL", "PASS", "FAIL", "PASS"]
    _agent_a, session_a, seen_a = _run(compare, [1, 0, 1, 0])
    _agent_b, session_b, seen_b = _run(compare, [0, 1, 0, 1])
    assert [step["pattern_id"] for step in session_a["steps"]] == [step["pattern_id"] for step in session_b["steps"]]
    assert seen_a == [step["pattern_id"] for step in session_a["steps"]]
    assert seen_b == seen_a
    assert session_a["steps"][0]["cumulative_structured_failures"] != session_b["steps"][0]["cumulative_structured_failures"]


def test_future_outcomes_do_not_change_the_current_recommendation() -> None:
    prior = np.array([0.1, 0.2, 0.3, 0.4])
    simulators = [
        PatternSimulator(["FAIL", "FAIL", "FAIL", "PASS"], hidden_labels=[1, 1, 1, 0]),
        PatternSimulator(["PASS", "PASS", "PASS", "FAIL"], hidden_labels=[0, 0, 0, 1]),
    ]
    agents = [AdaptivePatternAgent(_history(prior)) for _ in simulators]
    opened = []
    for agent in agents:
        agent.start_new_die("DIE_A", "LOT_1")
        opened.append(agent.recommend_next())
    assert opened[0].pattern_id == opened[1].pattern_id == static_top_pattern(prior)
    selected = opened[0].pattern_id
    simulator_results = [simulator.result_for(selected) for simulator in simulators]
    assert simulator_results[0] != simulator_results[1]
    for agent in agents:
        agent.observe(selected, "PASS")
    assert agents[0].recommend_next().top_patterns == agents[1].recommend_next().top_patterns
    for agent in agents:
        assert set(agent.state.observed_results) == {selected}
        assert agent.state.number_remaining == 3


def test_online_state_partition_and_no_duplicate_recommendations() -> None:
    _agent, session, _seen = _run(["FAIL", "PASS", "FAIL", "PASS"], [1, 0, 1, 0])
    pattern_ids = [step["pattern_id"] for step in session["steps"]]
    assert len(pattern_ids) == len(set(pattern_ids)) == 4
    failures = 0
    passes = 0
    for step in session["steps"]:
        if step["observation"] == "FAIL":
            failures += 1
        else:
            passes += 1
        assert step["cumulative_observed_failures"] == failures
        assert step["cumulative_observed_passes"] == passes
        assert failures + passes == step["step"]
        assert step["remaining_patterns"] == 4 - step["step"]
    assert session["total_patterns_executed"] == 4


def test_first_recommendation_equals_the_static_order() -> None:
    prior = np.array([0.05, 0.2, 0.9, 0.1])
    _agent, session, _seen = _run(["PASS", "PASS", "FAIL", "PASS"], [0, 0, 1, 0], prior)
    assert session["steps"][0]["pattern_id"] == static_top_pattern(prior)
    assert session["steps"][0]["pattern_id"] == 3


def test_adaptation_is_more_than_deleting_the_executed_pattern() -> None:
    _agent, session, _seen = _run(["FAIL", "PASS", "FAIL", "PASS"], [1, 0, 1, 0])
    assert session["steps"][0]["pattern_id"] == 1
    assert session["first_divergence_step"] == 2
    assert session["steps"][1]["pattern_id"] == 3
    assert session["relative_ranking_changes"] >= 1
    assert session["recommendations_different_from_static"] >= 1


def test_saved_phase7_report_uses_the_agent_and_covers_every_die() -> None:
    path = ROOT / "reports" / "phase7_online_results.json"
    assert path.is_file()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["agent_interface"] == ["start_new_die", "recommend_next", "observe"]
    assert payload["dies"] == 54
    assert payload["online_checks"]["first_recommendation_matches_static_prior"] is True
    assert payload["online_checks"]["history_excludes_held_out_die"] is True
    assert "adaptive_agent" in payload["methods"]
    for name in (
        "phase7_online_report.md",
        "phase7_online_predictions.csv",
        "phase7_cumulative_failures.csv",
        "phase7_per_die_results.csv",
    ):
        assert (ROOT / "reports" / name).is_file()
    assert (ROOT / "docs" / "PHASE7_ONLINE_AGENT_EVALUATION.md").is_file()
    predictions = (ROOT / "reports" / "phase7_online_predictions.csv").read_text(encoding="utf-8").splitlines()
    assert len(predictions) == 54 * 200 + 1
