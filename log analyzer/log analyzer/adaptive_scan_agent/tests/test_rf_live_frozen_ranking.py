"""The live RF ranking is fixed for a session. PASS and FAIL only remove a pattern."""

import numpy as np
from fastapi.testclient import TestClient

from api.app import create_app
from recommendation.rf_live import RandomForestLiveAgent, RandomForestLiveHistory

SCORES = {18: 0.568, 79: 0.558, 108: 0.554, 127: 0.527, 38: 0.524}
PATTERN_COUNT = 200


def _prior() -> np.ndarray:
    prior = np.full(PATTERN_COUNT, 0.01, dtype=np.float64)
    for pattern_id, score in SCORES.items():
        prior[pattern_id - 1] = score
    return prior


def _history() -> RandomForestLiveHistory:
    prior = _prior()
    return RandomForestLiveHistory(
        prior=prior,
        structured_failure_count=np.zeros(PATTERN_COUNT),
        structured_failure_rate=np.zeros(PATTERN_COUNT),
        history_size=53,
        lot_breakdown=tuple(tuple() for _ in range(PATTERN_COUNT)),
        history_indices=tuple(range(53)),
    )


def _queue(agent: RandomForestLiveAgent) -> list[tuple[int, float]]:
    current = agent.recommend_next(top_n=agent.state.number_remaining)
    return [(pattern_id, score) for pattern_id, score, _rank in current.top_patterns]


def test_agent_keeps_rf_order_and_scores_after_pass_and_fail() -> None:
    history = _history()
    prior_before = history.prior.copy()
    passed = RandomForestLiveAgent(history)
    failed = RandomForestLiveAgent(history)
    passed.start_new_die("TEST_A", "LOT_1")
    failed.start_new_die("TEST_B", "LOT_1")

    initial = _queue(passed)
    assert [pattern_id for pattern_id, _ in initial[:5]] == [18, 79, 108, 127, 38]

    passed.observe(18, "PASS")
    failed.observe(18, "FAIL")
    after_pass = _queue(passed)
    after_fail = _queue(failed)

    expected = [row for row in initial if row[0] != 18]
    assert after_pass == expected
    assert after_fail == expected
    assert [pattern_id for pattern_id, _ in after_pass[:4]] == [79, 108, 127, 38]
    assert [score for _, score in after_pass[:4]] == [0.558, 0.554, 0.527, 0.524]
    np.testing.assert_array_equal(history.prior, prior_before)


def test_every_step_only_removes_the_executed_pattern() -> None:
    agent = RandomForestLiveAgent(_history())
    agent.start_new_die("TEST_A", "LOT_1")
    remaining = _queue(agent)
    for step, result in enumerate(["PASS", "FAIL", "FAIL", "PASS", "FAIL", "PASS"]):
        executed = remaining[0][0]
        agent.observe(executed, result)
        remaining = [row for row in remaining if row[0] != executed]
        assert _queue(agent) == remaining, f"queue changed beyond removal at step {step + 1}"


def test_api_queue_is_identical_after_pass_or_fail() -> None:
    history = _history()

    def history_for_new_die(lot_id: str):
        return history, None

    app = create_app(
        history_for_die=lambda lot_id, die_id: (history, ["PASS"] * PATTERN_COUNT),
        history_for_new_die=history_for_new_die,
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_01"]}],
        evaluation_curve={"label": "fixture", "note": "fixture", "series": []},
        pattern_count=PATTERN_COUNT,
    )
    client = TestClient(app)
    first = client.post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    second = client.post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    initial = [(row["pattern_id"], row["rf_score"]) for row in first["top_patterns"]]
    assert initial[:5] == list(SCORES.items())

    passed = client.post(
        "/api/session/observe",
        json={"session_id": first["session_id"], "pattern_id": 18, "result": "PASS"},
    ).json()
    failed = client.post(
        "/api/session/observe",
        json={"session_id": second["session_id"], "pattern_id": 18, "result": "FAIL"},
    ).json()

    def rows(view: dict) -> list[tuple[int, int, float]]:
        return [(row["rank"], row["pattern_id"], row["rf_score"]) for row in view["top_patterns"]]

    expected_ids = [pattern_id for pattern_id, _ in initial if pattern_id != 18]
    shown_ids = [pattern_id for _, pattern_id, _ in rows(passed)]
    assert shown_ids[: len(expected_ids)] == expected_ids
    assert rows(passed) == rows(failed)
    assert rows(passed)[:4] == [(1, 79, 0.558), (2, 108, 0.554), (3, 127, 0.527), (4, 38, 0.524)]
    assert passed["recommendation"]["pattern_id"] == 79
    assert passed["recommendation"]["rf_score"] == 0.558
    assert all(not row["changed"] for row in passed["top_patterns"])

    def ranking(view: dict) -> list[tuple[int, int, float]]:
        return [(row["rank"], row["pattern_id"], row["rf_score"]) for row in view["rf_ranking"]]

    assert len(first["rf_ranking"]) == PATTERN_COUNT
    assert ranking(first)[:5] == [(1, 18, 0.568), (2, 79, 0.558), (3, 108, 0.554), (4, 127, 0.527), (5, 38, 0.524)]
    assert all(row["result"] is None for row in first["rf_ranking"])
    assert ranking(passed) == ranking(first)
    assert ranking(failed) == ranking(first)
    results_pass = {row["pattern_id"]: row["result"] for row in passed["rf_ranking"] if row["result"]}
    results_fail = {row["pattern_id"]: row["result"] for row in failed["rf_ranking"] if row["result"]}
    assert results_pass == {18: "PASS"}
    assert results_fail == {18: "FAIL"}

    reset = client.post("/api/session/reset", json={"session_id": first["session_id"]}).json()
    assert ranking(reset) == ranking(first)
    assert all(row["result"] is None for row in reset["rf_ranking"])

