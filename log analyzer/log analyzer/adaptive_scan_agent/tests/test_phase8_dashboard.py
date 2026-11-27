"""Phase 8 dashboard API. The agent remains the only scorer."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.dashboard import load_evaluation_curve
from recommendation.phase4_relationships import HistoryRelationship, logit, sigmoid
from recommendation.recommender import AdaptiveHistory, static_top_pattern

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


def _toy_app(compare: list[str] | None = None) -> TestClient:
    history = _history()
    hidden = ["PASS", "FAIL", "FAIL", "FAIL"] if compare is None else compare

    def history_for_die(lot_id: str, die_id: str):
        if (lot_id, die_id) != ("LOT_1", "DIE_04"):
            raise LookupError(f"Die {lot_id} / {die_id} is not in the catalog.")
        return history, list(hidden)

    app = create_app(
        history_for_die=history_for_die,
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
        evaluation_curve={
            "label": "Evaluation / Simulation",
            "note": "Fixture curve. Not an input to the agent.",
            "series": [{"name": "Adaptive RF + NB", "points": [{"step": 1, "value": 0.0}]}],
        },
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


def test_session_creation_recommends_the_frozen_prior() -> None:
    client = _toy_app()
    missing = client.get("/api/session/state", params={"session_id": "missing"})
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Session not found."

    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"})
    assert started.status_code == 200
    body = started.json()
    assert body["number_executed"] == 0
    assert body["number_remaining"] == 4
    assert body["observed_passes"] == 0
    assert body["observed_failures"] == 0
    assert body["recommendation"]["pattern_id"] == static_top_pattern(np.full(4, 0.5))
    assert body["recommendation"]["source"] == "random_forest"
    assert body["recommendation"]["source_label"] == "RANDOM FOREST"
    assert body["recommendation"]["execution_step"] == 1
    assert body["patterns_moved"] == 0
    assert body["hidden_future_results"] == "NOT AVAILABLE TO AGENT"
    assert body["explanation"]["evidence"] == "Highest RF-ranked remaining pattern."
    assert body["explanation"]["adaptive_probability"] == pytest.approx(body["explanation"]["static_probability"])
    _assert_no_hidden(body)


def test_pass_then_fail_removes_patterns_and_reset_restores_the_frozen_prior() -> None:
    client = _toy_app()
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    first = started["recommendation"]["pattern_id"]
    assert first == 1

    passed = client.post(
        "/api/session/observe",
        json={"session_id": started["session_id"], "pattern_id": first, "result": "PASS"},
    )
    assert passed.status_code == 200
    after_pass = passed.json()
    assert after_pass["number_executed"] == 1
    assert after_pass["number_remaining"] == 3
    assert after_pass["observed_passes"] == 1
    assert after_pass["observed_failures"] == 0
    assert after_pass["recommendation"]["source"] == "random_forest"
    assert after_pass["recommendation"]["source_label"] == "RANDOM FOREST"
    assert after_pass["recommendation"]["pattern_id"] == 2
    assert after_pass["patterns_moved"] == 0
    assert [row["pattern_id"] for row in after_pass["adaptive_ranking"]] == [2, 3, 4]
    assert after_pass["timeline"][0]["result"] == "PASS"
    assert after_pass["timeline"][0]["new_rank_display"] == "—"
    explanation = after_pass["explanation"]
    expected = float(
        sigmoid(
            logit(np.asarray([explanation["static_probability"]]))
            + np.asarray([explanation["likelihood_ratio_log_odds"]])
        )[0]
    )
    assert explanation["adaptive_probability"] == pytest.approx(after_pass["recommendation"]["adaptive_score"])
    assert explanation["adaptive_probability"] == pytest.approx(expected)
    _assert_no_hidden(after_pass)

    failed = client.post(
        "/api/session/observe",
        json={
            "session_id": started["session_id"],
            "pattern_id": after_pass["recommendation"]["pattern_id"],
            "result": "FAIL",
        },
    )
    assert failed.status_code == 200
    after_fail = failed.json()
    assert after_fail["observed_failures"] == 1
    assert after_fail["observed_passes"] == 1
    assert after_fail["recommendation"]["pattern_id"] == 3
    assert after_fail["static_ranking"][0]["pattern_id"] == 3
    assert [row["pattern_id"] for row in after_fail["adaptive_ranking"]] == [3, 4]
    assert after_fail["timeline"][0]["result"] == "FAIL"
    assert after_fail["timeline"][1]["result"] == "PASS"
    _assert_no_hidden(after_fail)

    state = client.get("/api/session/state", params={"session_id": started["session_id"]})
    assert state.status_code == 200
    assert state.json()["number_executed"] == 2
    recommendation = client.get("/api/session/recommendation", params={"session_id": started["session_id"]})
    assert recommendation.json()["recommendation"]["pattern_id"] == 3

    reset = client.post("/api/session/reset", json={"session_id": started["session_id"]})
    assert reset.status_code == 200
    fresh = reset.json()
    assert fresh["number_executed"] == 0
    assert fresh["number_remaining"] == 4
    assert fresh["observed_passes"] == 0
    assert fresh["observed_failures"] == 0
    assert fresh["timeline"] == []
    assert fresh["recommendation"]["pattern_id"] == first
    assert fresh["recommendation"]["source"] == "random_forest"
    assert fresh["patterns_moved"] == 0
    _assert_no_hidden(fresh)


def test_duplicate_invalid_and_missing_inputs_are_rejected() -> None:
    client = _toy_app()
    assert client.post("/api/session/start", json={"lot_id": "", "die_id": ""}).status_code == 400
    assert client.post("/api/session/start", json={"lot_id": "LOT_9", "die_id": "DIE_01"}).status_code == 404
    assert client.post(
        "/api/session/observe",
        json={"session_id": "missing", "pattern_id": 1, "result": "PASS"},
    ).status_code == 404
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    session_id = started["session_id"]
    assert client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": 1, "result": "MAYBE"},
    ).json()["detail"] == "Result must be PASS or FAIL."
    client.post("/api/session/observe", json={"session_id": session_id, "pattern_id": 1, "result": "PASS"})
    duplicate = client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": 1, "result": "FAIL"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Pattern P1 was already executed."
    assert client.get("/api/session/state", params={"session_id": session_id}).json()["number_executed"] == 1
    assert client.get("/api/session/state", params={"session_id": session_id}).json()["observed_passes"] == 1


def test_simulation_reveals_one_result_and_hidden_results_do_not_change_the_agent() -> None:
    client = _toy_app(["PASS", "FAIL", "FAIL", "FAIL"])
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    assert started["timeline"] == []
    assert "FAIL" not in json.dumps(started)
    simulated = client.post("/api/session/simulate", json={"session_id": started["session_id"]})
    assert simulated.status_code == 200
    body = simulated.json()
    assert len(body["timeline"]) == 1
    revealed = body["timeline"][0]
    assert revealed["pattern_id"] == 1
    assert revealed["result"] == "PASS"
    assert revealed["score_before"] == pytest.approx(0.5)
    assert revealed["new_rank"] is None
    assert body["recommendation"]["pattern_id"] == 2
    _assert_no_hidden(body)

    other = create_app(
        history_for_die=lambda _lot, _die: (_history(), ["FAIL", "PASS", "PASS", "PASS"]),
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
        evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
    )
    other_client = TestClient(other)
    other_started = other_client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    manual = other_client.post(
        "/api/session/observe",
        json={"session_id": other_started["session_id"], "pattern_id": 1, "result": "PASS"},
    ).json()
    current = client.get("/api/session/state", params={"session_id": started["session_id"]}).json()
    assert current["recommendation"]["pattern_id"] == 2
    assert manual["recommendation"]["pattern_id"] == 2
    assert [row["pattern_id"] for row in current["adaptive_ranking"]] == [2, 3, 4]
    assert [row["pattern_id"] for row in manual["adaptive_ranking"]] == [2, 3, 4]
    _assert_no_hidden(manual)


def test_evaluation_curve_is_labeled_and_separate_from_session_state() -> None:
    curve = load_evaluation_curve()
    assert curve["label"] == "Evaluation / Simulation"
    names = [series["name"] for series in curve["series"]]
    assert names == ["Sequential", "Static RF", "Adaptive RF + NB"]
    assert len(curve["series"][0]["points"]) == 200
    client = _toy_app()
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    state = client.get("/api/session/state", params={"session_id": started["session_id"]}).json()
    assert "series" not in state
    served = client.get("/api/evaluation/cumulative").json()
    assert served["label"] == "Evaluation / Simulation"


def test_catalog_die_demo_resets_to_the_frozen_prior_without_leaking_labels() -> None:
    with TestClient(create_app()) as client:
        catalog = client.get("/api/catalog")
        assert catalog.status_code == 200
        lots = catalog.json()["lots"]
        assert any(lot["lot_id"] == "LOT_1" and "DIE_04" in lot["dies"] for lot in lots)
        _assert_no_hidden(catalog.json())

        started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"})
        assert started.status_code == 200
        body = started.json()
        assert body["pattern_count"] == 200
        assert body["number_executed"] == 0
        assert body["number_remaining"] == 200
        assert body["recommendation"]["source"] == "random_forest"
        assert body["patterns_moved"] == 0
        assert body["static_ranking"][0]["pattern_id"] == body["recommendation"]["pattern_id"]
        assert body["hidden_future_results"] == "NOT AVAILABLE TO AGENT"
        first = body["recommendation"]["pattern_id"]
        _assert_no_hidden(body)

        passed = client.post(
            "/api/session/observe",
            json={"session_id": body["session_id"], "pattern_id": first, "result": "PASS"},
        )
        assert passed.status_code == 200
        after_pass = passed.json()
        assert after_pass["recommendation"]["source_label"] == "RANDOM FOREST"
        assert after_pass["patterns_moved"] == 0
        assert after_pass["number_remaining"] == 199
        _assert_no_hidden(after_pass)

        nxt = after_pass["recommendation"]["pattern_id"]
        failed = client.post(
            "/api/session/observe",
            json={"session_id": body["session_id"], "pattern_id": nxt, "result": "FAIL"},
        )
        assert failed.status_code == 200
        after_fail = failed.json()
        assert after_fail["observed_passes"] == 1
        assert after_fail["observed_failures"] == 1
        assert after_fail["number_executed"] == 2
        retained = [row["pattern_id"] for row in after_pass["adaptive_ranking"] if row["pattern_id"] != nxt]
        current_order = [row["pattern_id"] for row in after_fail["adaptive_ranking"]]
        assert current_order[: len(retained)] == retained
        _assert_no_hidden(after_fail)

        fresh = client.post("/api/session/reset", json={"session_id": body["session_id"]}).json()
        assert fresh["number_executed"] == 0
        assert fresh["number_remaining"] == 200
        assert fresh["observed_passes"] == 0
        assert fresh["observed_failures"] == 0
        assert fresh["recommendation"]["pattern_id"] == first
        assert fresh["recommendation"]["source"] == "random_forest"
        assert fresh["timeline"] == []
        _assert_no_hidden(fresh)

        simulated = client.post("/api/session/simulate", json={"session_id": body["session_id"]}).json()
        assert len(simulated["timeline"]) == 1
        assert simulated["timeline"][0]["result"] in {"PASS", "FAIL"}
        assert simulated["observations_available"] == 1
        _assert_no_hidden(simulated)


def test_finished_die_and_missing_simulator_are_rejected() -> None:
    client = _toy_app(["PASS", "PASS", "PASS", "PASS"])
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    for _ in range(4):
        assert client.post("/api/session/simulate", json={"session_id": started["session_id"]}).status_code == 200
    done = client.get("/api/session/state", params={"session_id": started["session_id"]}).json()
    assert done["complete"] is True
    assert done["number_remaining"] == 0
    assert done["recommendation"] is None
    blocked = client.post("/api/session/simulate", json={"session_id": started["session_id"]})
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "No patterns remain."

    bare = TestClient(
        create_app(
            history_for_die=lambda _lot, _die: (_history(), None),
            catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
            evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
        )
    )
    bare_started = bare.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"}).json()
    missing_simulator = bare.post("/api/session/simulate", json={"session_id": bare_started["session_id"]})
    assert missing_simulator.status_code == 409
    assert missing_simulator.json()["detail"] == "This session has no generated compare results to simulate."
