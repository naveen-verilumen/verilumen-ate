"""Dashboard policy selection. Scoring stays in the existing agent."""

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.dashboard import CatalogBackend
from ml.phase3_data import load_catalog
from recommendation.frequency_policy import (
    POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
    clip_frequency_prior,
    frequency_sort_order,
    structured_failure_count_and_rate,
)
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.recommender import AdaptiveHistory

ROOT = Path(__file__).resolve().parents[1]


def _relationship(width: int = 4) -> HistoryRelationship:
    labels = np.zeros((6, width), dtype=np.int8)
    labels[:3, 0] = 1
    compare = np.zeros_like(labels)
    return HistoryRelationship.from_history(labels, compare, np.zeros_like(labels, dtype=np.uint32))


def _toy_client() -> TestClient:
    def history_for_die(lot_id: str, die_id: str, policy: str):
        if (lot_id, die_id) != ("LOT_1", "DIE_04"):
            raise LookupError(f"Die {lot_id} / {die_id} is not in the catalog.")
        prior = np.array([0.9, 0.1, 0.2, 0.3] if policy == "frequency_adaptive" else [0.1, 0.2, 0.3, 0.8])
        return AdaptiveHistory(prior=prior, relationship=_relationship()), ["PASS", "FAIL", "PASS", "FAIL"]

    app = create_app(
        history_for_die=history_for_die,
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
        evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
        pattern_count=4,
    )
    return TestClient(app)


def _catalog_client() -> TestClient:
    backend = CatalogBackend()
    app = create_app(
        history_for_die=backend.history_for_die,
        catalog_lots=backend.lots(),
        pattern_count=backend.pattern_count(),
        evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
    )
    return TestClient(app)


def test_default_and_explicit_ml_adaptive_select_the_same_engine() -> None:
    client = _catalog_client()
    omitted = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"})
    explicit = client.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "ml_adaptive"},
    )
    assert omitted.status_code == 200
    assert explicit.status_code == 200
    first = omitted.json()
    second = explicit.json()
    assert first["policy"] == second["policy"] == "ml_adaptive"
    assert first["policy_name"] == "ML Adaptive"
    assert first["recommendation"]["pattern_id"] == second["recommendation"]["pattern_id"]
    labels = [field["label"] for field in first["explanation"]["fields"]]
    assert labels[0] == "Model Prior"
    assert "Historical failure rate" not in labels
    assert first["explanation"]["observations_applied"] is False


def test_frequency_adaptive_ranks_by_historical_rate_and_reports_the_count() -> None:
    client = _catalog_client()
    started = client.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "frequency_adaptive"},
    )
    assert started.status_code == 200
    body = started.json()
    catalog = load_catalog(ROOT)
    holdout = next(
        index
        for index, (lot, die) in enumerate(zip(catalog.lot_key, catalog.die_key))
        if lot == "LOT_1" and die == "DIE_04"
    )
    history = [index for index in range(catalog.n_dies) if index != holdout]
    count, rate = structured_failure_count_and_rate(catalog.label[np.asarray(history)])
    order = rank_patterns(clip_frequency_prior(rate), list(range(1, len(rate) + 1)))
    assert body["policy"] == "frequency_adaptive"
    assert body["policy_name"] == "Frequency Adaptive"
    assert body["recommendation"]["pattern_id"] == order[0]
    assert [row["pattern_id"] for row in body["static_ranking"]] == order[:10]
    slot = order[0] - 1
    explanation = body["explanation"]
    assert explanation["historical_structured_failure_count"] == int(count[slot])
    assert explanation["history_die_count"] == 53
    assert explanation["historical_structured_failure_rate"] == pytest.approx(float(count[slot]) / 53)
    assert explanation["frequency_display"] == f"{int(count[slot])} / 53 dies"
    assert explanation["fields"][0]["label"] == "Historical Frequency Prior"
    higher = order[0]
    lower = next(pattern_id for pattern_id in order if rate[pattern_id - 1] < rate[higher - 1])
    assert order.index(higher) < order.index(lower)


def test_invalid_policy_is_rejected_without_a_traceback() -> None:
    client = _toy_client()
    response = client.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "bandit"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Policy must be ml_adaptive or frequency_adaptive."
    assert "Traceback" not in response.text


def test_selected_policy_controls_the_recommendation_and_survives_observe_and_reset() -> None:
    client = _toy_client()
    frequency = client.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "frequency_adaptive"},
    ).json()
    machine = client.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "ml_adaptive"},
    ).json()
    assert frequency["recommendation"]["pattern_id"] == 1
    assert machine["recommendation"]["pattern_id"] == 4
    session_id = frequency["session_id"]
    observed = client.post(
        "/api/session/observe",
        json={"session_id": session_id, "pattern_id": 1, "result": "PASS"},
    ).json()
    assert observed["policy"] == "frequency_adaptive"
    assert observed["explanation"]["observations_applied"] is False
    assert observed["recommendation"]["source"] == "random_forest"
    failed = client.post(
        "/api/session/observe",
        json={
            "session_id": session_id,
            "pattern_id": observed["recommendation"]["pattern_id"],
            "result": "FAIL",
        },
    ).json()
    assert failed["policy"] == "frequency_adaptive"
    assert failed["executed_count"] == 2
    recommendation = client.get("/api/session/recommendation", params={"session_id": session_id}).json()
    assert recommendation["policy"] == "frequency_adaptive"
    assert recommendation["policy_name"] == "Frequency Adaptive"
    machine_id = machine["session_id"]
    machine_pass = client.post(
        "/api/session/observe",
        json={"session_id": machine_id, "pattern_id": 4, "result": "PASS"},
    ).json()
    machine_fail = client.post(
        "/api/session/observe",
        json={
            "session_id": machine_id,
            "pattern_id": machine_pass["recommendation"]["pattern_id"],
            "result": "FAIL",
        },
    ).json()
    assert machine_fail["policy"] == "ml_adaptive"
    machine_view = client.get("/api/session/recommendation", params={"session_id": machine_id}).json()
    assert machine_view["policy"] == "ml_adaptive"
    machine_reset = client.post("/api/session/reset", json={"session_id": machine_id}).json()
    assert machine_reset["policy"] == "ml_adaptive"
    assert machine_reset["recommendation"]["pattern_id"] == 4
    assert machine_reset["explanation"]["observations_applied"] is False
    hidden = client.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "frequency_adaptive", "ground_truth": [1]},
    )
    assert hidden.status_code == 400
    reset = client.post("/api/session/reset", json={"session_id": session_id}).json()
    assert reset["policy"] == "frequency_adaptive"
    assert reset["recommendation"]["pattern_id"] == 1
    assert reset["recommendation"]["source"] == "random_forest"
    assert reset["explanation"]["observations_applied"] is False


def test_frequency_observation_removes_the_pattern_without_reordering() -> None:
    labels = np.zeros((12, 4), dtype=np.float64)
    labels[:6, 0] = 1
    labels[:4, 1] = 1
    labels[4:6, 2] = 1
    labels[5, 3] = 1
    compare = np.zeros((12, 4), dtype=np.uint8)
    compare[[0, 1, 2, 3, 6, 7, 8, 9, 10, 11], 0] = 1
    count, rate = structured_failure_count_and_rate(labels)
    history = AdaptiveHistory(
        prior=clip_frequency_prior(rate),
        relationship=HistoryRelationship.from_history(labels, compare, np.zeros(labels.shape, dtype=np.uint32)),
        policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=12,
    )

    def history_for_die(lot_id: str, die_id: str, policy: str):
        return history, ["PASS", "PASS", "PASS", "PASS"]

    client = TestClient(
        create_app(
            history_for_die=history_for_die,
            catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
            evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
            pattern_count=4,
        )
    )
    started = client.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "frequency_adaptive"},
    ).json()
    order = frequency_sort_order(count, rate)
    assert started["recommendation"]["pattern_id"] == order[0]
    observed = client.post(
        "/api/session/observe",
        json={"session_id": started["session_id"], "pattern_id": order[0], "result": "PASS"},
    ).json()
    removal = [pattern_id for pattern_id in order if pattern_id != order[0]]
    adaptive = [row["pattern_id"] for row in observed["adaptive_ranking"]]
    assert adaptive == removal
    assert observed["policy"] == "frequency_adaptive"
    assert observed["explanation"]["historical_structured_failure_rate"] == pytest.approx(
        float(rate[observed["recommendation"]["pattern_id"] - 1])
    )


def test_unobserved_compare_results_do_not_change_the_frequency_recommendation() -> None:
    def history_for_die(lot_id: str, die_id: str, policy: str):
        prior = np.array([0.2, 0.9, 0.4, 0.1])
        return AdaptiveHistory(prior=prior, relationship=_relationship()), ["PASS", "FAIL", "PASS", "FAIL"]

    def other_history(lot_id: str, die_id: str, policy: str):
        prior = np.array([0.2, 0.9, 0.4, 0.1])
        return AdaptiveHistory(prior=prior, relationship=_relationship()), ["FAIL", "PASS", "FAIL", "PASS"]

    shared = {
        "catalog_lots": [{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
        "evaluation_curve": {"label": "Evaluation / Simulation", "note": "fixture", "series": []},
        "pattern_count": 4,
    }
    first = TestClient(create_app(history_for_die=history_for_die, **shared))
    second = TestClient(create_app(history_for_die=other_history, **shared))
    left = first.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "frequency_adaptive"},
    ).json()
    right = second.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "frequency_adaptive"},
    ).json()
    assert left["recommendation"]["pattern_id"] == right["recommendation"]["pattern_id"] == 2
    assert rank_patterns(np.array([0.2, 0.9, 0.4, 0.1]), [1, 2, 3, 4])[0] == 2


def test_two_frequency_sessions_recommend_the_same_first_pattern() -> None:
    client = _catalog_client()
    body = {"lot_id": "LOT_1", "die_id": "DIE_04", "policy": "frequency_adaptive"}
    first = client.post("/api/session/start", json=body).json()
    second = client.post("/api/session/start", json=body).json()
    assert first["recommendation"]["pattern_id"] == second["recommendation"]["pattern_id"]
    assert first["session_id"] != second["session_id"]
