"""Session isolation for the in-memory review API."""

import threading

import numpy as np
from fastapi.testclient import TestClient

from api.app import create_app
from api.sessions import LiveSession
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.recommender import AdaptiveHistory


def _history() -> AdaptiveHistory:
    labels = np.array([[1, 0, 1, 0]] * 3 + [[0, 1, 0, 1]] * 3, dtype=np.int8)
    relationship = HistoryRelationship.from_history(labels, labels.copy(), np.zeros_like(labels, dtype=np.uint32))
    return AdaptiveHistory(prior=np.full(4, 0.5), relationship=relationship)


def _client() -> TestClient:
    def history_for_die(_lot_id: str, _die_id: str):
        return _history(), ["FAIL", "FAIL", "FAIL", "FAIL"]

    app = create_app(
        history_for_die=history_for_die,
        catalog_lots=[
            {"lot_id": "LOT_1", "dies": ["DIE_04"]},
            {"lot_id": "LOT_2", "dies": ["DIE_01"]},
        ],
        evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
        pattern_count=4,
    )
    return TestClient(app)


def test_sessions_stay_isolated_when_one_observes_and_resets() -> None:
    client = _client()
    first = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    second = client.post("/api/session/start", json={"lot_id": "LOT_2", "die_id": "DIE_01"}).json()
    assert first["session_id"] != second["session_id"]
    assert first["recommendation"]["pattern_id"] == 1
    assert second["recommendation"]["pattern_id"] == 1
    assert second["executed_count"] == 0

    updated = client.post(
        "/api/session/observe",
        json={"session_id": first["session_id"], "pattern_id": 1, "result": "PASS"},
    ).json()
    untouched = client.get("/api/session/state", params={"session_id": second["session_id"]}).json()
    assert updated["executed_count"] == 1
    assert updated["recommendation"]["pattern_id"] == 2
    assert updated["source"] == "random_forest"
    assert untouched["executed_count"] == 0
    assert untouched["executed_patterns"] == []
    assert untouched["recommendation"]["pattern_id"] == 1
    assert untouched["source"] == "random_forest"

    reset = client.post("/api/session/reset", json={"session_id": first["session_id"]}).json()
    still = client.get("/api/session/state", params={"session_id": second["session_id"]}).json()
    assert reset["executed_count"] == 0
    assert reset["recommendation"]["pattern_id"] == 1
    assert reset["source"] == "random_forest"
    assert still["executed_count"] == 0
    assert still["recommendation"]["pattern_id"] == 1
    assert still["session_id"] == second["session_id"]


def test_a_different_hidden_compare_vector_does_not_change_a_manual_observation() -> None:
    def app_for(compare: list[str]) -> TestClient:
        app = create_app(
            history_for_die=lambda _lot, _die: (_history(), list(compare)),
            catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
            evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
            pattern_count=4,
        )
        return TestClient(app)

    left = app_for(["PASS", "FAIL", "FAIL", "FAIL"])
    right = app_for(["FAIL", "PASS", "PASS", "PASS"])
    left_id = left.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()["session_id"]
    right_id = right.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()["session_id"]
    left_body = left.post(
        "/api/session/observe",
        json={"session_id": left_id, "pattern_id": 1, "result": "PASS"},
    ).json()
    right_body = right.post(
        "/api/session/observe",
        json={"session_id": right_id, "pattern_id": 1, "result": "PASS"},
    ).json()
    assert left_body["recommendation"]["pattern_id"] == 2
    assert right_body["recommendation"]["pattern_id"] == 2
    assert [row["pattern_id"] for row in left_body["adaptive_ranking"]] == [2, 3, 4]
    assert [row["pattern_id"] for row in right_body["adaptive_ranking"]] == [2, 3, 4]
    assert left_body["hidden_future_results"] == "NOT AVAILABLE TO AGENT"
    for payload in (left_body, right_body):
        _assert_no_future_keys(payload)


def _assert_no_future_keys(payload: object) -> None:
    forbidden = {"ground_truth", "future_results", "structured_pattern_failure", "compare_results", "fail_records"}
    if isinstance(payload, dict):
        assert forbidden.isdisjoint(payload)
        for value in payload.values():
            _assert_no_future_keys(value)
    elif isinstance(payload, list):
        for item in payload:
            _assert_no_future_keys(item)


def test_concurrent_observations_stay_on_their_own_sessions() -> None:
    history = _history()
    left = LiveSession("LOT_1", "DIE_04", history, ["PASS", "PASS", "PASS", "PASS"])
    right = LiveSession("LOT_2", "DIE_01", history, ["FAIL", "FAIL", "FAIL", "FAIL"])
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def record(session: LiveSession, result: str) -> None:
        try:
            barrier.wait(timeout=5)
            session.observe(1, result)
        except BaseException as exc:  # pragma: no cover - assertion below reports it
            errors.append(exc)

    threads = [
        threading.Thread(target=record, args=(left, "PASS")),
        threading.Thread(target=record, args=(right, "FAIL")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert left.view()["executed_patterns"] == [1]
    assert left.view()["observed_pass_count"] == 1
    assert left.view()["recommendation"]["pattern_id"] == 2
    assert right.view()["executed_patterns"] == [1]
    assert right.view()["observed_fail_count"] == 1
    assert right.view()["recommendation"]["pattern_id"] == 2
