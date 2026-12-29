"""Frozen PPO V2 dashboard inference. The checkpoint file must stay byte-for-byte unchanged."""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd
import pytest
import torch
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.errors import SchedulingError
from app.main import app
from app.techniques.scheduling.engine import ScheduleEngine
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.ppo_v2_inference import (
    EXPECTED_CHECKPOINT_SHA256,
    INFERENCE_MARCH_COEFFICIENT,
    ExplicitMarchPointer,
    checkpoint_path,
    checkpoint_sha256,
    load_frozen_policy,
    placement_first_action,
    verify_checkpoint,
)

torch.set_num_threads(1)


def _inventory() -> Inventory:
    return Inventory(pd.read_csv(settings.data_dir / "memories.csv"))


def test_checkpoint_hash_is_verified_before_use():
    digest = verify_checkpoint()
    assert digest == EXPECTED_CHECKPOINT_SHA256
    assert checkpoint_sha256() == EXPECTED_CHECKPOINT_SHA256


def test_missing_or_unexpected_checkpoint_is_rejected(tmp_path):
    missing = tmp_path / "missing.pt"
    with pytest.raises(SchedulingError, match="missing"):
        verify_checkpoint(missing)
    wrong = tmp_path / "wrong.pt"
    wrong.write_bytes(b"not the frozen checkpoint")
    with pytest.raises(SchedulingError, match="hash"):
        verify_checkpoint(wrong)


def test_architecture_coefficient_and_checkpoint_are_unchanged():
    path = checkpoint_path()
    before = path.read_bytes()
    assert hashlib.sha256(before).hexdigest() == EXPECTED_CHECKPOINT_SHA256
    policy, _graph, model = load_frozen_policy(_inventory())
    assert isinstance(policy.pointer, ExplicitMarchPointer)
    assert int(policy.critic.net[0].in_features) == 71
    assert model["critic_input_width"] == 71
    assert INFERENCE_MARCH_COEFFICIENT == 0.100238
    assert model["march_coefficient"] == 0.100238
    applied = float(policy.pointer.march_logit_weight.detach())
    assert applied == float(torch.tensor(INFERENCE_MARCH_COEFFICIENT))
    assert path.read_bytes() == before
    saved = torch.load(path, map_location="cpu", weights_only=False)
    assert abs(float(saved["state_dict"]["pointer.march_logit_weight"]) - 0.0006000020075589418) < 1e-12
    assert saved["published"] is False
    assert saved["active"] is False
    assert checkpoint_sha256(path) == EXPECTED_CHECKPOINT_SHA256


def test_placement_first_never_closes_while_a_placement_is_legal():
    scores = torch.tensor([0.1, 4.0, 0.2, 9.0])
    mask = np.array([False, True, True, True])
    assert placement_first_action(scores, mask, close_index=3) == 1
    none_legal = np.array([False, False, False, True])
    assert placement_first_action(scores, none_legal, close_index=3) == 3
    with pytest.raises(SchedulingError, match="legal placement"):
        placement_first_action(torch.tensor([5.0, 1.0]), np.array([True, True]), close_index=0)


def test_ppo_inference_failure_is_explicit_and_does_not_substitute_a_baseline(monkeypatch):
    def fail(*_args, **_kwargs):
        raise SchedulingError("PPO V2 checkpoint is missing at test. No substitute checkpoint was loaded.")

    monkeypatch.setattr("app.techniques.scheduling.engine.run_ppo_v2_inference", fail)
    before = checkpoint_sha256()
    client = TestClient(app)
    failed = client.get(
        "/api/scheduling/schedules/ppo_v2_placement_first",
        params={"scenario_id": "experimental_power_and_controller"},
    )
    assert failed.status_code == 422
    assert "No substitute checkpoint was loaded." in failed.json()["detail"]
    assert "inventory_makespan_ms" not in failed.text
    baseline = client.get(
        "/api/scheduling/schedules/first_fit_decreasing",
        params={"scenario_id": "experimental_power_and_controller"},
    )
    assert baseline.status_code == 200
    assert baseline.json()["metrics"]["algorithm"] == "first_fit_decreasing"
    assert checkpoint_sha256() == before == EXPECTED_CHECKPOINT_SHA256


def test_dashboard_schedules_use_the_same_inventory_and_constraints():
    client = TestClient(app)
    scenario = "experimental_power_and_controller"
    responses = {
        name: client.get(f"/api/scheduling/schedules/{name}", params={"scenario_id": scenario})
        for name in ("ppo_v2_placement_first", "first_fit_decreasing", "longest_processing_time")
    }
    payloads = {}
    for name, response in responses.items():
        assert response.status_code == 200, response.text
        payloads[name] = response.json()
    ppo = payloads["ppo_v2_placement_first"]
    ffd = payloads["first_fit_decreasing"]
    lpt = payloads["longest_processing_time"]
    assert ppo["metrics"]["algorithm"] == "ppo_v2_placement_first"
    assert ffd["metrics"]["algorithm"] == "first_fit_decreasing"
    assert lpt["metrics"]["algorithm"] == "longest_processing_time"
    memory_sets = []
    for payload in (ppo, ffd, lpt):
        assert payload["scenario"]["scenario_id"] == scenario
        assert payload["scenario"]["power_cap_mw"] == ppo["scenario"]["power_cap_mw"]
        assert payload["scenario"]["controller_enabled"] is True
        assert payload["metrics"]["feasible"] is True
        assert payload["metrics"]["controller_conflicts"] == 0
        assert payload["metrics"]["power_validation"] == "enforced"
        assert payload["metrics"]["duplicate_memory_count"] == 0
        assert payload["metrics"]["unscheduled_memory_count"] == 0
        assert payload["metrics"]["maximum_session_power_mw"] <= payload["scenario"]["power_cap_mw"] + 1e-6
        assigned = [row["mem_id"] for row in payload["assignments"]]
        assert len(assigned) == 1200
        assert len(set(assigned)) == 1200
        session_members = [memory for session in payload["metrics"]["sessions"] for memory in session["memory_ids"]]
        assert session_members == assigned
        for session in payload["metrics"]["sessions"]:
            assert session["memory_count"] == len(session["memory_ids"])
            assert len(session["controller_ids"]) == session["memory_count"]
            assert session["controller_conflicts"] == 0
            assert session["constraint_violations"] == []
        memory_sets.append(set(assigned))
    assert memory_sets[0] == memory_sets[1] == memory_sets[2]
    model = ppo["model_inference"]
    assert model["model_name"] == "PPO V2"
    assert model["checkpoint_sha256"] == EXPECTED_CHECKPOINT_SHA256
    assert model["march_coefficient"] == 0.100238
    assert "not a fully learned" in model["march_coefficient_role"]
    assert model["decoder"] == "placement_first"
    assert model["model_status"] == "Frozen experimental checkpoint"
    assert model["training_status"] == "No training performed"
    assert model["checkpoint_unchanged"] is True
    assert model["published"] is False
    assert model["registry_active"] is False
    assert model["placement_first_audit"]["premature_session_closures"] == 0
    assert model["placement_first_audit"]["placement_actions_while_legal"] == 1200
    assert model["placement_first_audit"]["scheduled_exactly_once"] is True
    assert model["inference_runtime_s"] == ppo["metrics"]["execution_time_s"]
    assert model["simulated_march_makespan_ms"] == ppo["metrics"]["inventory_makespan_ms"]
    assert model["inference_runtime_s"] != model["simulated_march_makespan_ms"]
    assert ppo["metrics"]["inventory_makespan_ms"] > ffd["metrics"]["inventory_makespan_ms"]
    engine = ScheduleEngine(settings)
    direct = engine.ppo_v2_schedule(scenario, "placement_first")
    assert direct.metrics.inventory_makespan_ms == ppo["metrics"]["inventory_makespan_ms"]
    assert [row.mem_id for row in direct.assignments] == [row["mem_id"] for row in ppo["assignments"]]
    assert checkpoint_sha256() == EXPECTED_CHECKPOINT_SHA256
    assert ppo["metrics"]["inventory_makespan_ms"] == 4.074
    assert ffd["metrics"]["inventory_makespan_ms"] == 3.175
    assert lpt["metrics"]["inventory_makespan_ms"] == 3.175
    assert ppo["metrics"]["total_sessions"] == ffd["metrics"]["total_sessions"] == lpt["metrics"]["total_sessions"] == 29
