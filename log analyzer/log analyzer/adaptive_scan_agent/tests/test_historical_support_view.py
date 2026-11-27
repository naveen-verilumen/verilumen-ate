"""Historical support is an alternate display order. The live recommendation stays RF."""

import numpy as np
from fastapi.testclient import TestClient

from api.app import create_app
from recommendation.rf_live import RandomForestLiveHistory

PATTERN_COUNT = 200
HISTORY_SIZE = 54

# pattern id: (RF score, structured-failure count, structured-failure rate)
FIXTURE = {
    110: (0.571, 4, 4 / HISTORY_SIZE),
    173: (0.565, 6, 6 / HISTORY_SIZE),
    79: (0.558, 4, 4 / HISTORY_SIZE),
    18: (0.541, 10, 10 / HISTORY_SIZE),
    141: (0.510, 11, 0.2037),
    45: (0.509, 11, 0.2037),
    60: (0.020, 8, 0.1600),
    61: (0.030, 8, 0.1500),
    90: (0.010, 7, 0.1300),
    91: (0.010, 7, 0.1300),
}

EXPECTED_HISTORICAL = [141, 45, 18, 60, 61, 90, 91, 173, 110, 79]


def _history() -> RandomForestLiveHistory:
    prior = np.full(PATTERN_COUNT, 0.005, dtype=np.float64)
    count = np.zeros(PATTERN_COUNT, dtype=np.float64)
    rate = np.zeros(PATTERN_COUNT, dtype=np.float64)
    for pattern_id, (score, failures, failure_rate) in FIXTURE.items():
        prior[pattern_id - 1] = score
        count[pattern_id - 1] = failures
        rate[pattern_id - 1] = failure_rate
    return RandomForestLiveHistory(
        prior=prior,
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=HISTORY_SIZE,
        lot_breakdown=tuple(tuple() for _ in range(PATTERN_COUNT)),
        history_indices=tuple(range(HISTORY_SIZE)),
    )


def _client(history: RandomForestLiveHistory) -> TestClient:
    app = create_app(
        history_for_die=lambda lot_id, die_id: (history, ["PASS"] * PATTERN_COUNT),
        history_for_new_die=lambda lot_id: (history, None),
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_01"]}],
        evaluation_curve={"label": "fixture", "note": "fixture", "series": []},
        pattern_count=PATTERN_COUNT,
    )
    return TestClient(app)


def _historical_order(view: dict) -> list[int]:
    rows = sorted(view["rf_ranking"], key=lambda row: row["historical_rank"])
    return [row["pattern_id"] for row in rows]


def _facts(view: dict) -> dict[int, tuple]:
    return {
        row["pattern_id"]: (
            row["rank"],
            row["rf_score"],
            row["historical_rank"],
            row["historical_structured_failure_count"],
            row["historical_structured_failure_rate"],
            row["frequency_display"],
        )
        for row in view["rf_ranking"]
    }


def test_every_row_has_both_ranks_covering_all_patterns() -> None:
    view = _client(_history()).post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    rows = view["rf_ranking"]
    assert len(rows) == PATTERN_COUNT
    assert sorted(row["rank"] for row in rows) == list(range(1, PATTERN_COUNT + 1))
    assert sorted(row["historical_rank"] for row in rows) == list(range(1, PATTERN_COUNT + 1))
    assert all(row["historical_rank_display"] == f"#{row['historical_rank']}" for row in rows)
    assert [row["pattern_id"] for row in rows[:4]] == [110, 173, 79, 18]


def test_historical_order_uses_count_then_rate_then_rf_score_then_pattern_id() -> None:
    view = _client(_history()).post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    order = _historical_order(view)
    assert order[: len(EXPECTED_HISTORICAL)] == EXPECTED_HISTORICAL
    # Count decides 141/45 over 18, rate decides 60 over 61,
    # RF score decides 141 over 45 and 110 over 79, and pattern id decides 90 over 91.
    remaining = order[len(EXPECTED_HISTORICAL) :]
    assert remaining == sorted(remaining)


def test_historical_view_keeps_rf_scores_and_the_rf_recommendation() -> None:
    history = _history()
    prior_before = history.prior.copy()
    view = _client(history).post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    by_id = {row["pattern_id"]: row for row in view["rf_ranking"]}
    assert by_id[18]["rf_score"] == 0.541
    assert by_id[18]["frequency_display"] == "10 / 54 dies"
    assert by_id[18]["rate_display"] == "18.52%"
    assert by_id[141]["historical_rank"] == 1
    assert view["recommendation"]["pattern_id"] == 110
    assert view["recommendation"]["source"] == "random_forest"
    np.testing.assert_array_equal(history.prior, prior_before)


def test_pass_and_fail_leave_scores_support_and_both_orders_unchanged() -> None:
    client = _client(_history())
    first = client.post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    second = client.post("/api/session/start-new-die", json={"lot_id": "LOT_1"}).json()
    facts = _facts(first)

    passed = client.post(
        "/api/session/observe",
        json={"session_id": first["session_id"], "pattern_id": 110, "result": "PASS"},
    ).json()
    failed = client.post(
        "/api/session/observe",
        json={"session_id": second["session_id"], "pattern_id": 110, "result": "FAIL"},
    ).json()

    assert _facts(passed) == facts
    assert _facts(failed) == facts
    assert passed["recommendation"]["pattern_id"] == 173
    assert failed["recommendation"]["pattern_id"] == 173
    assert {row["pattern_id"]: row["result"] for row in passed["rf_ranking"] if row["result"]} == {110: "PASS"}
    assert {row["pattern_id"]: row["result"] for row in failed["rf_ranking"] if row["result"]} == {110: "FAIL"}

    reset = client.post("/api/session/reset", json={"session_id": first["session_id"]}).json()
    assert _facts(reset) == facts
    assert all(row["result"] is None for row in reset["rf_ranking"])
    assert reset["recommendation"]["pattern_id"] == 110


def test_synthetic_replay_reports_the_same_historical_order() -> None:
    client = _client(_history())
    replay = client.post(
        "/api/session/start",
        json={"lot_id": "LOT_1", "die_id": "DIE_01", "policy": "ml_adaptive"},
    ).json()
    assert len(replay["rf_ranking"]) == PATTERN_COUNT
    assert _historical_order(replay)[: len(EXPECTED_HISTORICAL)] == EXPECTED_HISTORICAL
    assert replay["recommendation"]["pattern_id"] == 110
