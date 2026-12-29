"""Persistent scheduler checkpoints. Training uses a four-memory inventory, not the full CSV."""

from __future__ import annotations

import json

import pandas as pd
import pytest
import torch
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.errors import SchedulingError
from app.main import app
from app.techniques.scheduling.constraints import default_constraints
from app.techniques.scheduling.inventory import Inventory
from app.techniques.scheduling.model_store import NO_MODEL_MESSAGE, ModelRegistry
from app.techniques.scheduling.ppo import PPOConfig, train_policies
from app.techniques.scheduling.scenarios import resolve_scenario


def _row(mem_id, duration, power, controller, zone, x=0.0, y=0.0):
    return {
        "mem_id": mem_id,
        "mem_type": "SRAM_SP",
        "bitcell": "HC",
        "words": 128,
        "width_bits": 32,
        "total_bits": 4096,
        "ports": 1,
        "test_clock_mhz": 100.0,
        "test_power_mw": power,
        "march_ss_time_us": duration,
        "x_mm": x,
        "y_mm": y,
        "spare_rows": 1,
        "spare_cols": 1,
        "has_repair": 1,
        "power_domain": "PD0",
        "irdrop_zone": zone,
        "controller_id": controller,
    }


def _inventory():
    frame = pd.DataFrame(
        [
            _row("M1", 10, 2, "C0", "Z0", 0, 0),
            _row("M2", 8, 2, "C1", "Z0", 1, 0),
            _row("M3", 6, 2, "C2", "Z1", 0, 1),
            _row("M4", 4, 2, "C3", "Z1", 1, 1),
        ]
    )
    stored = default_constraints()
    stored.global_power_cap_mw = 5
    stored.global_power_cap_status = "experimental_assumption"
    stored.global_power_cap_origin = "Test overlay. Not a silicon limit."
    stored.controller_constraint_enabled = True
    return frame, Inventory(frame), resolve_scenario(stored, "configured")


def _publish(tmp_path, seeds=(11, 7)):
    frame, inventory, rules = _inventory()
    reports = tmp_path / "reports"
    config = PPOConfig(seeds=list(seeds), updates=1, episodes_per_update=1, ppo_epochs=1, knn_k=2)
    record = train_policies(inventory, rules, config, reports)
    registry = ModelRegistry(tmp_path / "models")
    published = registry.publish_trained_run(inventory, frame, rules, config, reports, record["history"], 0.1)
    return frame, inventory, rules, registry, published, reports


def test_checkpoint_is_saved_loaded_and_not_activated_automatically(tmp_path):
    frame, inventory, rules, registry, published, _reports = _publish(tmp_path)
    version = published["version"]
    directory = tmp_path / "models" / "checkpoints" / version
    for name in ("gnn_weights.pt", "pointer_weights.pt", "ppo_policy.pt", "preprocessing.json", "metadata.json", "evaluation.json"):
        assert (directory / name).is_file()
    state = torch.load(directory / "gnn_weights.pt", map_location="cpu", weights_only=True)
    assert isinstance(state, dict)
    assert registry.report()["active_version"] is None
    with pytest.raises(SchedulingError, match="No compatible trained AI model"):
        registry.infer(inventory, frame, rules)
    if published["verdict"] == "worse":
        with pytest.raises(SchedulingError, match="was not promoted"):
            registry.promote(version, False)
        registry.promote(version, True)
    else:
        registry.promote(version, False)
    assert registry.report()["active_version"] == version
    weights = (directory / "gnn_weights.pt").read_bytes()
    first = registry.infer(inventory, frame, rules)
    second = registry.infer(inventory, frame, rules)
    assert first["sessions"] == second["sessions"]
    assert first["model_inference"]["model_version"] == version
    assert first["model_inference"]["training_started"] is False
    assert (directory / "gnn_weights.pt").read_bytes() == weights
    assigned = [inventory.mem_id[index] for session in first["sessions"] for index in session]
    assert sorted(assigned) == ["M1", "M2", "M3", "M4"]
    evaluation = registry.detail(version)["evaluation"]
    assert {row["seed"] for row in evaluation["seeds"]} == {11, 7}
    assert {row["algorithm"] for row in evaluation["baselines"]} == {
        "memory_id_first_fit",
        "first_fit_decreasing",
        "longest_processing_time",
    }
    assert evaluation["seed_variation"]["seed_count"] == 2
    again = registry.publish_trained_run(inventory, frame, rules, PPOConfig(seeds=[11, 7], updates=1, episodes_per_update=1, ppo_epochs=1, knn_k=2), _reports, [], 0.2)
    assert again["version"] == "mbist_scheduler_v2"
    assert (tmp_path / "models" / "checkpoints" / version).is_dir()
    registry.rollback(version)
    assert registry.report()["active_version"] == version
    assert registry.detail(again["version"])["active"] is False
    registry.deprecate(again["version"])
    with pytest.raises(SchedulingError, match="deprecated"):
        registry.promote(again["version"], True)


def test_missing_corrupt_and_mismatched_checkpoints_stop_inference(tmp_path):
    frame, inventory, rules, registry, published, _reports = _publish(tmp_path)
    version = published["version"]
    registry.promote(version, True)
    directory = tmp_path / "models" / "checkpoints" / version
    pointer = (directory / "pointer_weights.pt").read_bytes()
    gnn = (directory / "gnn_weights.pt").read_bytes()
    (directory / "pointer_weights.pt").unlink()
    with pytest.raises(SchedulingError, match="missing"):
        registry.infer(inventory, frame, rules)
    (directory / "pointer_weights.pt").write_bytes(pointer)
    (directory / "gnn_weights.pt").write_bytes(b"not a checkpoint")
    with pytest.raises(SchedulingError, match="corrupt"):
        registry.infer(inventory, frame, rules)
    (directory / "gnn_weights.pt").write_bytes(gnn)
    changed = frame.copy()
    changed.loc[0, "march_ss_time_us"] = 99
    report = registry.validate_version(version, changed)
    assert report["compatible"] is False
    assert any("fingerprint" in problem for problem in report["problems"])
    with pytest.raises(SchedulingError, match="fingerprint"):
        registry.infer(inventory, changed, rules)
    preprocessing = json.loads((directory / "preprocessing.json").read_text(encoding="utf-8"))
    preprocessing["categorical_mappings"]["mem_type"] = {"OTHER": 0}
    (directory / "preprocessing.json").write_text(json.dumps(preprocessing), encoding="utf-8")
    with pytest.raises(SchedulingError, match="Unknown|stopped"):
        registry.infer(inventory, frame, rules)
    assert registry.report()["active_version"] == version


def test_failed_republish_preserves_the_existing_checkpoint(tmp_path):
    frame, inventory, rules, registry, published, reports = _publish(tmp_path)
    version = published["version"]
    before = (tmp_path / "models" / "checkpoints" / version / "metadata.json").read_bytes()
    (reports / "ppo_configured_seed7.pt").unlink()
    config = PPOConfig(seeds=[11, 7], updates=1, episodes_per_update=1, ppo_epochs=1, knn_k=2)
    with pytest.raises(SchedulingError, match="without a checkpoint"):
        registry.publish_trained_run(inventory, frame, rules, config, reports, [], 0.2)
    assert (tmp_path / "models" / "checkpoints" / version / "metadata.json").read_bytes() == before
    assert registry.report()["active_version"] is None


def test_model_api_does_not_train_or_invent_a_schedule():
    client = TestClient(app)
    before = settings.constraints_path.read_text(encoding="utf-8")
    catalog = client.get("/api/scheduling/models").json()
    assert catalog["active_version"] is None
    assert catalog["production_generalization_claimed"] is False
    status = client.get("/api/scheduling/models/inference-status").json()
    assert status["ready"] is False
    assert status["message"] == NO_MODEL_MESSAGE
    assert status["training_during_inference"] is False
    refused = client.post("/api/scheduling/models/infer", json={"scenario_id": "shipped_default"})
    assert refused.status_code == 422
    assert refused.json()["detail"] == NO_MODEL_MESSAGE
    assert client.get("/api/scheduling/train/status").json()["state"] == "idle"
    assert settings.constraints_path.read_text(encoding="utf-8") == before
