"""Lot-only production sessions. Catalog replay stays on the existing start route."""

import numpy as np
from fastapi.testclient import TestClient

from api.app import create_app
from api.dashboard import CatalogBackend
from ml.phase3_data import Catalog
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.recommender import AdaptiveHistory
from recommendation.rf_live import RandomForestLiveHistory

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


def _assert_no_hidden(payload: object) -> None:
    if isinstance(payload, dict):
        for key, value in payload.items():
            assert key not in FORBIDDEN_KEYS
            _assert_no_hidden(value)
    elif isinstance(payload, list):
        for item in payload:
            _assert_no_hidden(item)


def _history() -> AdaptiveHistory:
    labels = np.array([[1, 0, 1, 0]] * 3 + [[0, 1, 0, 1]] * 3, dtype=np.int8)
    relationship = HistoryRelationship.from_history(labels, labels.copy(), np.zeros_like(labels, dtype=np.uint32))
    return AdaptiveHistory(prior=np.array([0.1, 0.2, 0.9, 0.3], dtype=np.float64), relationship=relationship)


def _catalog() -> Catalog:
    return Catalog(
        lot_directory=["LOT_1_A", "LOT_1_A", "LOT_2_B"],
        lot_key=["LOT_1", "LOT_1", "LOT_2"],
        die_key=["DIE_01", "DIE_02", "DIE_03"],
        die_filename=["DIE_01_FAIL.log", "DIE_02_GOOD.log", "DIE_03_FAIL.log"],
        die_label=["a", "b", "c"],
        label=np.zeros((3, 4), dtype=np.int8),
        fail_records=np.ones((3, 4)),
        vector_mask=np.zeros((3, 4), dtype=np.uint32),
    )


def _client():
    new_calls: list[str] = []
    replay_calls: list[tuple[str, str]] = []

    def history_for_new_die(lot_id: str):
        new_calls.append(lot_id)
        if lot_id != "LOT_1":
            raise LookupError(f"Lot {lot_id} is not in the catalog.")
        return _history(), None

    def history_for_die(lot_id: str, die_id: str):
        replay_calls.append((lot_id, die_id))
        if (lot_id, die_id) != ("LOT_1", "DIE_04"):
            raise LookupError(f"Die {lot_id} / {die_id} is not in the catalog.")
        return _history(), ["PASS", "FAIL", "PASS", "FAIL"]

    app = create_app(
        history_for_die=history_for_die,
        history_for_new_die=history_for_new_die,
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_01", "DIE_04"]}],
        evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
        pattern_count=4,
    )
    return TestClient(app), new_calls, replay_calls


def test_new_die_history_does_not_hold_out_a_catalog_die(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_forest(catalog, **kwargs):
        captured["kwargs"] = kwargs
        captured["die_keys"] = list(catalog.die_key)
        indices = tuple(kwargs["history_indices"])
        width = int(catalog.label.shape[1])
        return RandomForestLiveHistory(
            prior=np.array([0.1, 0.2, 0.9, 0.3], dtype=np.float64),
            structured_failure_count=np.zeros(width),
            structured_failure_rate=np.zeros(width),
            history_size=len(indices),
            lot_breakdown=tuple(tuple() for _ in range(width)),
            history_indices=indices,
        )

    monkeypatch.setattr("api.dashboard.forest_static_ranking", fake_forest)
    backend = CatalogBackend()
    backend._catalog = _catalog()
    history, compare = backend.history_for_new_die("LOT_1")
    kwargs = captured["kwargs"]
    assert compare is None
    assert kwargs["holdout_index"] is None
    assert kwargs["history_indices"] == [0, 1, 2]
    assert kwargs["lot_directory"] == "LOT_1_A"
    assert kwargs["include_same_lot"] is True
    assert captured["die_keys"] == ["DIE_01", "DIE_02", "DIE_03"]
    assert history.history_indices == (0, 1, 2)
    assert "DIE_01" in captured["die_keys"]


def test_default_app_wires_the_new_die_loader(monkeypatch) -> None:
    """create_app() with no injected loaders must serve the production route.

    A bound-method identity check used to leave the loader unset, so the
    registered route answered 404.
    """
    calls: list[str] = []

    def lots(self):
        return [{"lot_id": "LOT_1", "dies": ["DIE_01"]}]

    def pattern_count(self):
        return 4

    def history_for_new_die(self, lot_id: str):
        calls.append(lot_id)
        return _history(), None

    monkeypatch.setattr(CatalogBackend, "lots", lots)
    monkeypatch.setattr(CatalogBackend, "pattern_count", pattern_count)
    monkeypatch.setattr(CatalogBackend, "history_for_new_die", history_for_new_die)
    monkeypatch.setattr(
        "api.app.load_evaluation_curve",
        lambda: {"label": "fixture", "note": "fixture", "series": []},
    )
    client = TestClient(create_app())
    started = client.post("/api/session/start-new-die", json={"lot_id": "LOT_1"})
    assert started.status_code == 200
    assert calls == ["LOT_1"]
    body = started.json()
    assert body["die_id"].startswith("TEST_")
    assert body["number_executed"] == 0
    assert body["recommendation"]["source"] == "random_forest"
    assert body["recommendation"]["pattern_id"] == 3


def test_start_new_die_with_lot_only_gets_an_identity_and_no_simulator() -> None:
    client, new_calls, replay_calls = _client()
    started = client.post("/api/session/start-new-die", json={"lot_id": "LOT_1"})
    assert started.status_code == 200
    body = started.json()
    assert body["lot_id"] == "LOT_1"
    assert body["die_id"].startswith("TEST_")
    assert body["number_executed"] == 0
    assert body["observations_available"] == 0
    assert body["recommendation"]["source"] == "random_forest"
    assert body["recommendation"]["pattern_id"] == 3
    assert body["simulation_available"] is False
    assert new_calls == ["LOT_1"]
    assert replay_calls == []
    _assert_no_hidden(body)
    for key in FORBIDDEN_KEYS:
        assert key not in body
    simulated = client.post("/api/session/simulate", json={"session_id": body["session_id"]})
    assert simulated.status_code == 409


def test_supplied_catalog_id_is_not_used_as_a_holdout() -> None:
    client, new_calls, replay_calls = _client()
    started = client.post(
        "/api/session/start-new-die",
        json={"lot_id": "LOT_1", "die_id": "DIE_01", "policy": "ml_adaptive"},
    )
    assert started.status_code == 200
    body = started.json()
    assert body["die_id"] == "DIE_01"
    assert body["simulation_available"] is False
    assert new_calls == ["LOT_1"]
    assert replay_calls == []
    missing = client.post("/api/session/start", json={"lot_id": "LOT_1"})
    assert missing.status_code == 422


def test_pass_and_fail_update_independent_new_dies_and_reset_clears_one() -> None:
    client, _new_calls, _replay_calls = _client()
    first = client.post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    second = client.post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    assert first["session_id"] != second["session_id"]
    assert first["die_id"] != second["die_id"]
    assert first["recommendation"]["pattern_id"] == second["recommendation"]["pattern_id"]
    assert first["recommendation"]["adaptive_score"] == second["recommendation"]["adaptive_score"]

    passed = client.post(
        "/api/session/observe",
        json={"session_id": first["session_id"], "pattern_id": first["recommendation"]["pattern_id"], "result": "PASS"},
    ).json()
    failed = client.post(
        "/api/session/observe",
        json={
            "session_id": second["session_id"],
            "pattern_id": second["recommendation"]["pattern_id"],
            "result": "FAIL",
        },
    ).json()
    assert passed["number_executed"] == 1
    assert passed["observed_passes"] == 1
    assert passed["observed_failures"] == 0
    assert passed["recommendation"]["source"] == "random_forest"
    assert passed["recommendation"]["adaptive_score"] == first["recommendation"]["adaptive_score"] or passed["recommendation"]["pattern_id"] != first["recommendation"]["pattern_id"]
    assert failed["number_executed"] == 1
    assert failed["observed_failures"] == 1
    assert failed["observed_passes"] == 0
    assert failed["recommendation"]["source"] == "random_forest"
    assert passed["recommendation"]["pattern_id"] == failed["recommendation"]["pattern_id"]
    assert passed["recommendation"]["adaptive_score"] == failed["recommendation"]["adaptive_score"]
    assert passed["observations"][0]["result"] == "PASS"
    assert failed["observations"][0]["result"] == "FAIL"
    _assert_no_hidden(passed)
    _assert_no_hidden(failed)

    untouched = client.get("/api/session/state", params={"session_id": first["session_id"]}).json()
    assert untouched["observed_passes"] == 1
    assert untouched["observed_failures"] == 0
    assert untouched["observations"][0]["result"] == "PASS"

    reset = client.post("/api/session/reset", json={"session_id": first["session_id"]}).json()
    assert reset["session_id"] == first["session_id"]
    assert reset["die_id"] == first["die_id"]
    assert reset["number_executed"] == 0
    assert reset["observations"] == []
    assert reset["recommendation"]["source"] == "random_forest"
    assert reset["recommendation"]["pattern_id"] == first["recommendation"]["pattern_id"]
    still_failed = client.get("/api/session/state", params={"session_id": second["session_id"]}).json()
    assert still_failed["observed_failures"] == 1


def test_catalog_replay_still_loads_a_named_die() -> None:
    client, new_calls, replay_calls = _client()
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"})
    assert started.status_code == 200
    body = started.json()
    assert body["die_id"] == "DIE_04"
    assert body["simulation_available"] is True
    assert replay_calls == [("LOT_1", "DIE_04")]
    assert new_calls == []
    simulated = client.post("/api/session/simulate", json={"session_id": body["session_id"]})
    assert simulated.status_code == 200
    assert simulated.json()["number_executed"] == 1
