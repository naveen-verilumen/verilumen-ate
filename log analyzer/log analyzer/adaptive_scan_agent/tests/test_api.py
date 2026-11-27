"""Phase 9 HTTP contract. Scoring stays in AdaptivePatternAgent."""

import json

import numpy as np
from fastapi.testclient import TestClient

from api.app import create_app
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.recommender import AdaptiveHistory

FORBIDDEN_KEYS = {
    "ground_truth",
    "failed_patterns",
    "structured_label",
    "structured_pattern_failure",
    "hidden_labels",
    "future_results",
    "training_labels",
    "fail_records",
    "compare_results",
    "source_die",
}


def _history() -> AdaptiveHistory:
    labels = np.array([[1, 0, 1, 0]] * 3 + [[0, 1, 0, 1]] * 3, dtype=np.int8)
    relationship = HistoryRelationship.from_history(labels, labels.copy(), np.zeros_like(labels, dtype=np.uint32))
    return AdaptiveHistory(prior=np.full(4, 0.5), relationship=relationship)


def _client(compare: list[str] | None = None) -> TestClient:
    hidden = ["PASS", "FAIL", "FAIL", "FAIL"] if compare is None else compare

    def history_for_die(lot_id: str, die_id: str):
        if (lot_id, die_id) != ("LOT_1", "DIE_04"):
            raise LookupError(f"Die {lot_id} / {die_id} is not in the catalog.")
        return _history(), list(hidden)

    app = create_app(
        history_for_die=history_for_die,
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
        evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
        pattern_count=4,
    )
    return TestClient(app)


def _assert_no_hidden(payload: object) -> None:
    if isinstance(payload, dict):
        for key, value in payload.items():
            assert key not in FORBIDDEN_KEYS
            _assert_no_hidden(value)
    elif isinstance(payload, list):
        for item in payload:
            _assert_no_hidden(item)


def test_health_names_the_synthetic_review_policy() -> None:
    body = _client().get("/api/health").json()
    assert body == {
        "status": "ok",
        "agent": "AdaptivePatternAgent",
        "policy": "ml_adaptive",
        "mode": "synthetic_review",
    }


def test_catalog_lists_pattern_ids_without_labels() -> None:
    body = _client().get("/api/catalog").json()
    assert body["pattern_count"] == 4
    assert body["patterns"] == [{"pattern_id": 1}, {"pattern_id": 2}, {"pattern_id": 3}, {"pattern_id": 4}]
    assert body["lots"] == [{"lot_id": "LOT_1", "dies": ["DIE_04"]}]
    _assert_no_hidden(body)


def test_start_observe_fail_reset_and_react_fields() -> None:
    client = _client()
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"})
    assert started.status_code == 200
    body = started.json()
    assert body["source"] == "random_forest"
    assert body["score"] == body["recommendation"]["adaptive_score"]
    assert body["rank"] == 1
    assert body["executed_count"] == 0
    assert body["remaining_count"] == 4
    assert body["pass_count"] == 0
    assert body["fail_count"] == 0
    assert body["executed_patterns"] == []
    assert body["recommendation"]["pattern_id"] == 1
    assert body["recommendation"]["static_score"] == body["recommendation"]["adaptive_score"]
    for key in (
        "session_id",
        "lot_id",
        "die_id",
        "recommendation",
        "explanation",
        "timeline",
        "top_patterns",
        "static_ranking",
        "adaptive_ranking",
        "rank_chart",
        "number_executed",
        "number_remaining",
        "hidden_future_results",
    ):
        assert key in body
    _assert_no_hidden(body)
    session_id = body["session_id"]

    viewed = client.get("/api/session/recommendation", params={"session_id": session_id}).json()
    assert viewed["pattern_id"] == 1
    assert viewed["source"] == "random_forest"
    assert viewed["static_score"] == viewed["adaptive_score"]

    passed = client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": 1, "result": "PASS"},
    ).json()
    assert passed["executed_count"] == 1
    assert passed["pass_count"] == 1
    assert passed["source"] == "random_forest"
    assert passed["recommendation"]["pattern_id"] == 2
    assert passed["observations"][0]["result"] == "PASS"
    _assert_no_hidden(passed)

    failed = client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": 2, "result": "FAIL"},
    ).json()
    assert failed["fail_count"] == 1
    assert failed["recommendation"]["pattern_id"] == 3
    assert failed["executed_patterns"] == [1, 2]
    state = client.get("/api/session/state", params={"session_id": session_id}).json()
    assert state["observed_pass_count"] == 1
    assert state["observed_fail_count"] == 1
    assert state["current_recommendation"]["pattern_id"] == 3
    assert state["recommendation_source"] == "random_forest"
    _assert_no_hidden(state)

    fresh = client.post("/api/session/reset", json={"session_id": session_id}).json()
    assert fresh["executed_count"] == 0
    assert fresh["remaining_count"] == 4
    assert fresh["pass_count"] == 0
    assert fresh["fail_count"] == 0
    assert fresh["recommendation"]["pattern_id"] == 1
    assert fresh["source"] == "random_forest"
    again = client.get("/api/session/recommendation", params={"session_id": session_id}).json()
    assert again["pattern_id"] == 1
    assert again["source"] == "random_forest"


def test_invalid_duplicate_and_hidden_fields_are_rejected_without_a_traceback() -> None:
    client = _client()
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    session_id = started["session_id"]
    invalid_pattern = client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": 9, "result": "PASS"},
    )
    assert invalid_pattern.status_code == 400
    assert invalid_pattern.json()["detail"] == "That pattern is not on this die."
    invalid_result = client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": 1, "result": "MAYBE"},
    )
    assert invalid_result.status_code == 400
    assert "Traceback" not in invalid_result.text
    rejected = client.post(
        "/api/session/observe",
        json={
            "session_id": session_id,
            "pattern_id": 1,
            "result": "PASS",
            "structured_pattern_failure": 1,
            "ground_truth": [1, 0, 1, 0],
        },
    )
    assert rejected.status_code == 400
    assert rejected.json() == {"detail": "The request includes a field the API does not accept."}
    assert client.get("/api/session/state", params={"session_id": session_id}).json()["executed_count"] == 0

    client.post("/api/session/observe", json={"session_id": session_id, "pattern_id": 1, "result": "PASS"})
    duplicate = client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": 1, "result": "FAIL"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Pattern P1 was already executed."
    missing = client.get("/api/session/state", params={"session_id": "missing"})
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Session not found."}


def test_simulation_reveals_one_result_and_a_finished_die_stops() -> None:
    client = _client(["PASS", "PASS", "PASS", "PASS"])
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    session_id = started["session_id"]
    simulated = client.post("/api/session/simulate", json={"session_id": session_id})
    assert simulated.status_code == 200
    body = simulated.json()
    assert body["simulation"] == "SIMULATION ONLY"
    assert len(body["timeline"]) == 1
    assert body["observations_available"] == 1
    assert "compare_results" not in json.dumps(body)
    _assert_no_hidden(body)
    for _ in range(3):
        assert client.post("/api/session/simulate", json={"session_id": session_id}).status_code == 200
    blocked = client.post("/api/session/simulate", json={"session_id": session_id})
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "No patterns remain."


def test_openapi_documents_the_session_api() -> None:
    spec = _client().get("/openapi.json").json()
    paths = spec["paths"]
    for path in (
        "/api/health",
        "/api/catalog",
        "/api/session/start",
        "/api/session/state",
        "/api/session/recommendation",
        "/api/session/observe",
        "/api/session/reset",
        "/api/session/simulate",
    ):
        assert path in paths
    assert "SIMULATION ONLY" in paths["/api/session/simulate"]["post"]["summary"]
    assert "StartSessionRequest" in spec["components"]["schemas"]
    assert "ObserveRequest" in spec["components"]["schemas"]
    assert "SessionResponse" in spec["components"]["schemas"]
