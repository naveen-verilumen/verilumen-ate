"""Unit and integration tests for ML Model Justification and Pattern Search."""

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from recommendation.rf_live import (
    build_model_justification,
    compute_tree_scores,
    extract_global_feature_importances,
    feature_definition,
)


def test_feature_definition_provides_clear_meanings() -> None:
    assert "structured-failure label" in feature_definition("historical_structured_failure_count")
    assert "log-vector ID 5" in feature_definition("hist_vector_5")
    assert "same-lot" in feature_definition("same_lot_historical_structured_failure_count")


def test_model_justification_api_and_audit() -> None:
    app = create_app()
    client = TestClient(app)

    # Start a real session
    start_resp = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"})
    assert start_resp.status_code == 200
    session_data = start_resp.json()
    session_id = session_data["session_id"]
    rec_pattern_id = session_data["recommendation"]["pattern_id"]

    # Session view should already include initial model_justification
    assert session_data.get("model_justification") is not None
    justification = session_data["model_justification"]
    assert justification["pattern_id"] == rec_pattern_id
    assert justification["label"] == f"P{rec_pattern_id}"
    assert justification["model_overview"]["model_name"] == "Random Forest Classifier"
    assert justification["model_overview"]["target"] == "structured_pattern_failure"
    assert justification["model_overview"]["n_estimators"] == 100
    assert justification["model_overview"]["active_feature_count"] == 30
    assert len(justification["decision_trees_flow"]["flow_steps"]) == 7
    assert len(justification["feature_inputs"]) == 30
    assert len(justification["tree_breakdown"]["trees"]) == 100
    assert justification["tree_breakdown"]["verification"] == "MATCH"
    assert len(justification["global_feature_importances"]) > 0

    # Query justification for another pattern (e.g. 110)
    audit_resp = client.get(
        "/api/session/model-justification",
        params={"session_id": session_id, "pattern_id": 110},
    )
    assert audit_resp.status_code == 200
    audit_data = audit_resp.json()
    assert audit_data["pattern_id"] == 110
    assert audit_data["label"] == "P110"
    assert audit_data["tree_breakdown"]["verification"] == "MATCH"
    assert len(audit_data["tree_breakdown"]["trees"]) == 100

    # Verify session state was not mutated by auditing/justification
    state_resp = client.get("/api/session/state", params={"session_id": session_id})
    assert state_resp.status_code == 200
    current_state = state_resp.json()
    assert current_state["recommendation"]["pattern_id"] == rec_pattern_id
    assert current_state["number_executed"] == 0
    assert current_state["number_remaining"] == 200


def test_model_justification_invalid_pattern_or_session() -> None:
    app = create_app()
    client = TestClient(app)

    start_resp = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"})
    session_id = start_resp.json()["session_id"]

    # Invalid pattern
    bad_pat = client.get(
        "/api/session/model-justification",
        params={"session_id": session_id, "pattern_id": 999},
    )
    assert bad_pat.status_code == 400

    # Invalid session
    bad_sess = client.get(
        "/api/session/model-justification",
        params={"session_id": "non_existent_session", "pattern_id": 18},
    )
    assert bad_sess.status_code == 404
