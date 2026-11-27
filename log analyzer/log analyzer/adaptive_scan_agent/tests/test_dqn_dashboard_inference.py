"""Live DQN ranking for the dashboard. These tests do not train on the catalog."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from ml.phase3_data import feature_columns
from recommendation.rf_live import RandomForestLiveHistory
from rl.environment import PolicyObservation
from rl_dqn.agent import DQNAgent, DQNConfig
from rl_dqn.inference import (
    MODEL_VERSION,
    dqn_section,
    holdout_indices,
    load_dashboard_agent,
    observation_from_live_history,
    observation_from_revealed,
    rank_unexecuted,
)
from rl_dqn.state import STATE_FEATURES, StateNorm


def _history(prior: np.ndarray) -> RandomForestLiveHistory:
    width = int(prior.shape[0])
    names = feature_columns(True)
    return RandomForestLiveHistory(
        prior=np.asarray(prior, dtype=np.float64),
        structured_failure_count=np.zeros(width),
        structured_failure_rate=np.zeros(width),
        history_size=4,
        lot_breakdown=tuple(tuple() for _ in range(width)),
        history_indices=(0, 1, 2, 3),
        features=np.zeros((width, len(names))),
        feature_names=names,
    )


def _agent() -> DQNAgent:
    agent = DQNAgent(DQNConfig(seed=1, hidden=4))
    agent.norm = StateNorm(mean=np.zeros(3), std=np.ones(3))
    agent.online.w1[:] = 0.0
    agent.online.b1[:] = 0.0
    agent.online.w2[:] = 0.0
    agent.target.copy_from(agent.online)
    agent.frozen = True
    return agent


def _blank(width: int) -> PolicyObservation:
    zeros = np.zeros(width)
    return observation_from_revealed(zeros, zeros, zeros, zeros, zeros, [])


def test_save_and_load_preserve_q_values(tmp_path) -> None:
    agent = _agent()
    agent.online.w1[3, 0] = 0.5
    agent.online.w2[0] = 1.0
    agent.target.copy_from(agent.online)
    observation = _blank(8)
    before = agent.q_values(observation).copy()
    agent.save(str(tmp_path / "model.npz"))
    metadata = {
        "model_version": MODEL_VERSION,
        "state_features": list(STATE_FEATURES),
        "hidden": 4,
        "seed": 1,
        "gamma": 0.99,
    }
    (tmp_path / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    loaded = load_dashboard_agent(tmp_path)
    assert loaded is not None
    restored, restored_meta = loaded
    assert restored.frozen
    assert restored_meta["model_version"] == MODEL_VERSION
    np.testing.assert_allclose(restored.q_values(observation), before)


def test_missing_artifact_is_not_loaded(tmp_path) -> None:
    assert load_dashboard_agent(tmp_path) is None


def test_incompatible_artifact_is_rejected(tmp_path) -> None:
    agent = _agent()
    agent.save(str(tmp_path / "model.npz"))
    (tmp_path / "metadata.json").write_text(
        json.dumps(
            {
                "model_version": "not-this-dashboard",
                "state_features": list(STATE_FEATURES),
                "hidden": 4,
                "seed": 1,
                "gamma": 0.99,
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="model version"):
        load_dashboard_agent(tmp_path)


def test_ranking_for_a_new_die_lists_200_unique_patterns() -> None:
    ranked = rank_unexecuted(_agent(), _blank(200))
    assert [row["pattern_id"] for row in ranked] == list(range(1, 201))
    assert [row["rank"] for row in ranked] == list(range(1, 201))
    assert all(np.isfinite(row["q_value"]) for row in ranked)


def test_executed_patterns_are_excluded() -> None:
    observation = observation_from_revealed(
        np.zeros(6),
        np.zeros(6),
        np.zeros(6),
        np.zeros(6),
        np.zeros(6),
        [(2, "PASS"), (5, "FAIL")],
    )
    ranked = rank_unexecuted(_agent(), observation)
    assert [row["pattern_id"] for row in ranked] == [1, 3, 4, 6]
    assert observation.compare_results[1] == "PASS"
    assert observation.compare_results[4] == "FAIL"


def test_a_revealed_fail_can_change_the_next_pattern() -> None:
    agent = _agent()
    agent.online.w1[3, 0] = 1.0
    agent.online.w1[8, 0] = 2.0
    agent.online.w2[0] = 1.0
    agent.target.copy_from(agent.online)
    scores = np.array([-1.0, -0.2, 0.0, 0.0])
    zeros = np.zeros(4)
    before = rank_unexecuted(agent, observation_from_revealed(scores, zeros, zeros, zeros, zeros, []))
    passed = rank_unexecuted(agent, observation_from_revealed(scores, zeros, zeros, zeros, zeros, [(1, "PASS")]))
    failed = rank_unexecuted(agent, observation_from_revealed(scores, zeros, zeros, zeros, zeros, [(1, "FAIL")]))
    assert before[0]["pattern_id"] == 1
    assert passed[0]["pattern_id"] == 2
    assert failed[0]["pattern_id"] == 3
    assert failed[0]["q_value"] != passed[0]["q_value"]


def test_hidden_future_fields_are_not_read() -> None:
    history = _history(np.array([0.2, 0.9, 0.1, 0.4]))
    observation = observation_from_live_history(
        history,
        [
            {"pattern_id": 1, "result": "PASS", "structured_label": 1},
            {"pattern_id": 2, "structured_label": 1, "future_result": "FAIL"},
        ],
    )
    assert observation.compare_results == ("PASS", None, None, None)
    assert observation.executed_mask == (1, 0, 0, 0)
    assert 2 in observation.remaining_pattern_ids


def test_holdout_die_key_is_excluded_from_training() -> None:
    keys = [f"DIE_{index % 6 + 1:02d}" for index in range(54)]
    train, holdout = holdout_indices(keys)
    assert len(holdout) == 9
    assert len(train) == 45
    assert set(train).isdisjoint(holdout)
    assert {keys[index] for index in holdout} == {"DIE_06"}
    assert "DIE_06" not in {keys[index] for index in train}


def test_dashboard_ranks_dqn_independently_and_ignores_hidden_compare() -> None:
    prior = np.array([0.1, 0.2, 0.9, 0.3])
    history = _history(prior)
    agent = _agent()
    agent.online.w1[6, 0] = -1.0
    agent.online.w2[0] = 1.0
    agent.online.w1[8, 0] = 10.0
    agent.target.copy_from(agent.online)
    app = create_app(
        history_for_die=lambda _lot, _die: (history, ["FAIL", "FAIL", "FAIL", "FAIL"]),
        history_for_new_die=lambda _lot: (history, None),
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_04"]}],
        evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
        pattern_count=4,
        dqn_agent=agent,
        dqn_metadata={"model_version": MODEL_VERSION},
    )
    client = TestClient(app)
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_04"})
    assert started.status_code == 200
    body = started.json()
    assert body["recommendation"]["pattern_id"] == 3
    assert body["recommendation"]["source"] == "random_forest"
    ranked = client.get("/api/session/rl-output", params={"session_id": body["session_id"]})
    assert ranked.status_code == 200
    dqn = ranked.json()["dqn"]
    assert dqn["status"] == "ready"
    assert dqn["model_version"] == MODEL_VERSION
    assert [row["pattern_id"] for row in dqn["patterns"]] == [1, 2, 3, 4]
    assert dqn["patterns"][0]["pattern_id"] != body["recommendation"]["pattern_id"]
    before = dqn["patterns"][1]["q_value"]
    observed = client.post(
        "/api/session/observe",
        json={"session_id": body["session_id"], "pattern_id": 1, "result": "FAIL"},
    )
    assert observed.status_code == 200
    assert observed.json()["recommendation"]["source"] == "random_forest"
    again = client.get("/api/session/rl-output", params={"session_id": body["session_id"]})
    after = again.json()["dqn"]
    assert [row["pattern_id"] for row in after["patterns"]] == [2, 3, 4]
    assert after["patterns"][0]["q_value"] != before


def test_dqn_failure_does_not_break_the_session() -> None:
    history = _history(np.array([0.4, 0.2, 0.1, 0.3]))

    def broken(_session, _payload):
        raise RuntimeError("dqn broke")

    app = create_app(
        history_for_die=lambda _lot, _die: (history, None),
        catalog_lots=[{"lot_id": "LOT_1", "dies": ["DIE_01"]}],
        evaluation_curve={"label": "Evaluation / Simulation", "note": "fixture", "series": []},
        pattern_count=4,
        dqn_ranker=broken,
    )
    client = TestClient(app)
    started = client.post("/api/session/start", json={"lot_id": "LOT_1", "die_id": "DIE_01"})
    session_id = started.json()["session_id"]
    ranked = client.get("/api/session/rl-output", params={"session_id": session_id})
    assert ranked.status_code == 200
    assert ranked.json()["dqn"]["status"] == "unavailable"
    assert "dqn broke" in ranked.json()["dqn"]["message"]
    state = client.get("/api/session/state", params={"session_id": session_id})
    assert state.status_code == 200
    assert state.json()["recommendation"]["source"] == "random_forest"


def test_featureless_history_stays_unavailable_without_replacing_rf() -> None:
    history = _history(np.linspace(0.1, 0.4, 4))
    section = dqn_section(history, [], [1, 2, 3, 4], _agent(), {"model_version": MODEL_VERSION})
    assert section["status"] == "ready"
    bare = RandomForestLiveHistory(
        prior=np.array([0.4, 0.3, 0.2, 0.1]),
        structured_failure_count=np.zeros(4),
        structured_failure_rate=np.zeros(4),
        history_size=1,
        lot_breakdown=tuple(tuple() for _ in range(4)),
        history_indices=(0,),
    )
    with pytest.raises(RuntimeError, match="feature matrix"):
        observation_from_live_history(bare, [])
