"""PPO V2 preflight. These tests train a four-memory policy. They do not train the 1,200-memory model."""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict
from pathlib import Path

import pandas as pd
import pytest
import torch

from app.core.config import PROJECT_ROOT, Settings, settings
from app.core.errors import SchedulingError
from app.data.loader import DatasetBundle
from app.techniques.scheduling.constraints import default_constraints
from app.techniques.scheduling.environment import SchedulingEnv
from app.techniques.scheduling.graph import build_memory_graph
from app.techniques.scheduling.inventory import Inventory, session_duration
from app.techniques.scheduling.models import SchedulingPolicy
from app.techniques.scheduling.ppo import (
    IMPLEMENTED_REWARD_VERSION,
    PPOConfig,
    _graph_tensors,
    load_ppo_config,
    resolve_training_configuration,
    train_policies,
)
from app.techniques.scheduling.scenarios import resolve_scenario
from app.techniques.scheduling.v2 import evaluate_inference_methods, proposed_phi, shaping_remainder

V1_CONFIG_SHA256 = "A4CBB15BAA4E512C85CABA0FD253CCB3BBD0A5E46E01190044279CD0B36FBA1E"
CONSTRAINTS_SHA256 = "3259DC92807A781A21296411B3067B035297E999E869C94DAAE94CF2BD494348"
UPDATE_KEYS = (
    "policy_loss",
    "value_loss",
    "entropy",
    "approximate_kl",
    "clip_fraction",
    "advantage_mean",
    "advantage_std",
    "return_mean",
    "return_std",
    "gradient_norm",
    "explained_variance",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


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


def _inventory(rows):
    return Inventory(pd.DataFrame(rows))


def _rules(cap=None, controller=False):
    stored = default_constraints()
    if cap is not None:
        stored.global_power_cap_mw = cap
        stored.global_power_cap_status = "experimental_assumption"
        stored.global_power_cap_origin = "Test overlay. Not a silicon limit."
    stored.controller_constraint_enabled = controller
    return resolve_scenario(stored, "configured")


def _small_inventory():
    return _inventory(
        [
            _row("M1", 10, 2, "C0", "Z0", 0, 0),
            _row("M2", 8, 2, "C1", "Z0", 1, 0),
            _row("M3", 6, 2, "C2", "Z1", 0, 1),
            _row("M4", 4, 2, "C3", "Z1", 1, 1),
        ]
    )


def test_v1_files_and_registry_stay_in_place():
    assert settings.training_config_path.name == "technique1_training.json"
    assert _sha256(PROJECT_ROOT / "config" / "technique1_training.json") == V1_CONFIG_SHA256
    assert _sha256(PROJECT_ROOT / "config" / "scheduling_constraints.json") == CONSTRAINTS_SHA256
    registry = json.loads((PROJECT_ROOT / "backend" / "models" / "registry.json").read_text(encoding="utf-8"))
    assert registry["active_version"] is None
    experimental = next(item for item in registry["models"] if item["version"] == "mbist_scheduler_v1")
    assert experimental["status"] == "experimental"
    v1 = load_ppo_config(settings.training_config_path)
    assert v1.updates == 1
    assert v1.episodes_per_update == 1
    assert v1.seeds == [7, 11, 19]
    assert v1.reward_version == IMPLEMENTED_REWARD_VERSION
    assert v1.checkpoint_output_directory is None
    assert v1.evaluate_during_training is False


def test_v2_config_keeps_reward_a_and_a_separate_directory():
    path = PROJECT_ROOT / "config" / "technique1_training_v2.json"
    config = load_ppo_config(path)
    assert config.reward_version == "A_close_duration"
    assert config.seeds == [7, 11, 19, 42, 123]
    assert config.updates == 4
    assert config.episodes_per_update == 2
    assert config.evaluation_rollouts == 100
    assert config.evaluation_methods == [
        "greedy",
        "sampled",
        "best_of_10",
        "best_of_50",
        "best_of_100",
        "first_fit_decreasing",
        "longest_processing_time",
    ]
    assert config.checkpoint_output_directory == "ppo_v2"
    assert config.evaluate_during_training is False
    assert config.hidden_dim == 64
    assert config.embed_dim == 32
    assert config.gamma == 0.99
    assert config.gae_lambda == 0.95
    assert load_ppo_config(settings.training_config_path).gamma == 0.99
    assert load_ppo_config(settings.training_config_path).gae_lambda == 0.95
    rejected = PPOConfig(seeds=[3], updates=1, episodes_per_update=1, reward_version="C_potential")
    with pytest.raises(RuntimeError, match="terminal potential"):
        train_policies(_small_inventory(), _rules(cap=5, controller=True), rejected, Path("unused"))


def test_terminal_potential_of_the_proposal_is_not_zero():
    inventory = _inventory([_row("M1", 10, 1, "C0", "Z0"), _row("M2", 1, 1, "C1", "Z1")])
    env = SchedulingEnv(inventory, _rules(cap=10))
    env.reset()
    env.step(0)
    env.step(1)
    _observation, _reward, done, info = env.step(inventory.n)
    assert info["action"] == "close_session"
    assert done is True
    assert env.session == []
    makespan = session_duration(env.sessions[0], inventory)
    phi = proposed_phi(makespan, 0.0, inventory.serial_us)
    assert phi == pytest.approx(-makespan / inventory.serial_us)
    assert phi != 0
    assert shaping_remainder(0.99, 3, phi, 0.0) != 0


def test_close_diagnostics_distinguish_premature_and_necessary_closes():
    from app.techniques.scheduling.close_diagnostics import session_close_diagnostics

    inventory = _inventory([_row("M1", 10, 1, "C0", "Z0"), _row("M2", 4, 1, "C1", "Z1")])
    premature = session_close_diagnostics([[0], [1]], inventory, _rules(cap=10))
    assert premature["replay_completed"] is True
    assert premature["premature_close_count"] == 1
    assert premature["closes"][0]["remaining_legal_memories"] == 1
    assert premature["closes"][0]["session_duration_us"] == 10
    assert premature["closes"][0]["session_power_mw"] == 1
    assert premature["closes"][0]["remaining_memories"] == 1
    assert premature["session_duration_us"]["count"] == 2
    tight = _inventory([_row("M1", 10, 3, "C0", "Z0"), _row("M2", 4, 3, "C1", "Z1")])
    necessary = session_close_diagnostics([[0], [1]], tight, _rules(cap=3))
    assert necessary["necessary_close_count"] == 2
    assert necessary["premature_close_count"] == 0
    assert necessary["closes"][0]["remaining_legal_memories"] == 0


def test_update_metrics_stay_out_of_the_episode_history(tmp_path):
    inventory = _small_inventory()
    rules = _rules(cap=5, controller=True)
    config = PPOConfig(seeds=[3], updates=1, episodes_per_update=1, ppo_epochs=1, knn_k=2)
    record = train_policies(inventory, rules, config, tmp_path)
    assert record["reward_version"] == IMPLEMENTED_REWARD_VERSION
    assert record["inference_evaluations"] == []
    assert record["checkpoint_directory"] == str(tmp_path)
    assert [row["metric_kind"] for row in record["history"]] == ["sampled_training_episode"]
    episode = record["history"][0]
    assert episode["episode_reward"] == episode["reward"]
    assert episode["session_count"] == episode["sessions"]
    assert isinstance(episode["rejected_actions"], int)
    assert episode["close_diagnostics"]["replay_completed"] is True
    update = record["update_metrics"][0]
    assert update["metric_kind"] == "ppo_update"
    assert update["seed"] == 3
    assert update["update"] == 0
    assert update["source"] == "sampled_training_episodes_in_this_update"
    for key in UPDATE_KEYS:
        assert key in update
    for key in ("policy_loss", "value_loss", "entropy", "approximate_kl", "clip_fraction", "gradient_norm"):
        assert isinstance(update[key], float)
    assert update["epochs"][0]["epoch"] == 0
    saved = json.loads((tmp_path / "ppo_configured_history.json").read_text(encoding="utf-8"))
    assert saved["history"][0]["metric_kind"] == "sampled_training_episode"
    assert saved["update_metrics"][0]["metric_kind"] == "ppo_update"
    assert saved["inference_evaluations"] == []


def test_inference_evaluation_is_separate_from_training_episodes(tmp_path):
    inventory = _small_inventory()
    rules = _rules(cap=5, controller=True)
    config = PPOConfig(
        seeds=[3],
        updates=1,
        episodes_per_update=1,
        ppo_epochs=1,
        knn_k=2,
        evaluation_rollouts=3,
        evaluation_rollout_seed_start=40000,
        evaluate_during_training=True,
    )
    record = train_policies(inventory, rules, config, tmp_path)
    assert len(record["history"]) == 1
    assert record["history"][0]["metric_kind"] == "sampled_training_episode"
    evaluation = record["inference_evaluations"][0]
    assert evaluation["metric_kind"] == "inference_evaluation"
    assert evaluation["training_episodes_included"] is False
    assert set(evaluation["methods"]) == {
        "greedy",
        "sampled",
        "best_of_10",
        "best_of_50",
        "best_of_100",
        "first_fit_decreasing",
        "longest_processing_time",
    }
    assert evaluation["sampled_distribution"]["candidate_count"] == 3
    assert evaluation["methods"]["sampled"]["rollout_seed"] == 40000
    assert evaluation["methods"]["best_of_100"]["used_rollouts"] == 3
    assert evaluation["methods"]["best_of_100"]["shortfall"] == 97
    assert evaluation["methods"]["greedy"]["inference_time_s"] >= 0
    assert evaluation["methods"]["first_fit_decreasing"]["makespan_ms"] is not None
    history_text = (tmp_path / "ppo_configured_history.json").read_text(encoding="utf-8")
    payload = json.loads(history_text)
    assert len(payload["history"]) == 1
    assert payload["history"][0]["metric_kind"] == "sampled_training_episode"
    graph = build_memory_graph(inventory, knn_k=2)
    checkpoint = torch.load(tmp_path / "ppo_configured_seed3.pt", map_location="cpu", weights_only=False)
    policy = SchedulingPolicy(checkpoint["category_cardinalities"], PPOConfig(knn_k=2).spec())
    policy.load_state_dict(checkpoint["state_dict"])
    direct = evaluate_inference_methods(
        policy,
        inventory,
        rules,
        _graph_tensors(graph),
        policy_seed=3,
        rollout_count=3,
        rollout_seed_start=40000,
        methods=["greedy", "sampled", "best_of_10"],
    )
    assert direct["training_episodes_included"] is False
    assert "history" not in direct
    assert (tmp_path / "ppo_configured_history.json").read_text(encoding="utf-8") == history_text


def test_api_training_refuses_the_v2_config(tmp_path):
    from app.data.loader import DatasetBundle
    from app.techniques.scheduling.engine import ScheduleEngine

    class Repo:
        def get(self):
            return DatasetBundle(memories=pd.DataFrame(), dies=pd.DataFrame(), events=pd.DataFrame())

    engine = ScheduleEngine(
        Settings(
            reports_dir=tmp_path / "reports",
            constraints_path=tmp_path / "missing.json",
            training_config_path=PROJECT_ROOT / "config" / "technique1_training_v2.json",
            models_dir=tmp_path / "models",
            data_dir=tmp_path / "data",
        ),
        repository=Repo(),
    )
    with pytest.raises(SchedulingError, match="was not started"):
        engine.start_training("configured", None, None, None, "automatic")
    assert engine.training_status().state == "idle"


def test_unknown_configuration_version_does_not_load_v1(tmp_path):
    with pytest.raises(ValueError, match="V1 was not used"):
        resolve_training_configuration("v9", v1_path=settings.training_config_path, v2_path=tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps({"reward_version": "C_potential", "checkpoint_output_directory": "ppo_v2", "seeds": [7]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="not implemented"):
        resolve_training_configuration("v2", v1_path=settings.training_config_path, v2_path=bad)
    omitted = resolve_training_configuration(
        None,
        v1_path=settings.training_config_path,
        v2_path=PROJECT_ROOT / "config" / "technique1_training_v2.json",
    )
    explicit = resolve_training_configuration(
        "v2",
        v1_path=tmp_path / "unused.json",
        v2_path=PROJECT_ROOT / "config" / "technique1_training_v2.json",
    )
    assert omitted["configuration_version"] == "v1"
    assert explicit["configuration_version"] == "v2"
    assert explicit["config"].checkpoint_output_directory == "ppo_v2"
    assert explicit["configuration_path"].endswith("technique1_training_v2.json")
    assert omitted["configuration_sha256"] == _sha256(settings.training_config_path).lower()


def test_v1_and_v2_checkpoints_stay_isolated(tmp_path, monkeypatch):
    from app.techniques.scheduling.engine import ScheduleEngine

    registry_path = PROJECT_ROOT / "backend" / "models" / "registry.json"
    registry_before = registry_path.read_bytes()
    constraints_before = (PROJECT_ROOT / "config" / "scheduling_constraints.json").read_bytes()
    v1_config_before = (PROJECT_ROOT / "config" / "technique1_training.json").read_bytes()

    class Repo:
        def get(self):
            return DatasetBundle(
                memories=pd.DataFrame(
                    [
                        _row("M1", 10, 2, "C0", "Z0", 0, 0),
                        _row("M2", 8, 2, "C1", "Z0", 1, 0),
                        _row("M3", 6, 2, "C2", "Z1", 0, 1),
                        _row("M4", 4, 2, "C3", "Z1", 1, 1),
                    ]
                ),
                dies=pd.DataFrame({"t_march_ms": [1.0], "t_total_baseline_ms": [2.0]}),
                events=pd.DataFrame(),
            )

    engine = ScheduleEngine(
        Settings(
            reports_dir=tmp_path / "reports",
            constraints_path=PROJECT_ROOT / "config" / "scheduling_constraints.json",
            training_config_path=PROJECT_ROOT / "config" / "technique1_training.json",
            models_dir=tmp_path / "models",
            data_dir=tmp_path / "data",
        ),
        repository=Repo(),
    )
    sentinel = engine.reports_dir / "ppo_configured_seed7.pt"
    sentinel.parent.mkdir(parents=True, exist_ok=True)
    sentinel.write_bytes(b"v1-sentinel")
    published: list[str] = []
    threads: list[threading.Thread] = []
    original_thread = threading.Thread

    def fake_train(inventory, rules, config, reports_dir, on_progress=None):
        output = reports_dir if not config.checkpoint_output_directory else reports_dir / config.checkpoint_output_directory
        output.mkdir(parents=True, exist_ok=True)
        return {
            "message": "mocked training. no weights were optimized.",
            "config": asdict(config),
            "history": [],
            "checkpoints": [],
            "status": "completed",
            "checkpoint_directory": str(output),
            "update_metrics": [],
            "inference_evaluations": [],
        }

    def fake_publish(*_args, **_kwargs):
        published.append("published")
        return {"version": "not_a_real_version", "status": "experimental", "verdict": "worse"}

    def capture_thread(*args, **kwargs):
        thread = original_thread(*args, **kwargs)
        threads.append(thread)
        return thread

    monkeypatch.setattr("app.techniques.scheduling.engine.train_policies", fake_train)
    monkeypatch.setattr(engine.models, "publish_trained_run", fake_publish)
    monkeypatch.setattr("app.techniques.scheduling.engine.threading.Thread", capture_thread)

    v1_status = engine.start_training("configured", [3], 1, 1, "manual")
    threads[-1].join(timeout=30)
    assert v1_status.configuration_version == "v1"
    finished = engine.training_status()
    assert finished.state == "completed"
    assert finished.configuration_version == "v1"
    assert finished.configuration_sha256 == _sha256(PROJECT_ROOT / "config" / "technique1_training.json").lower()
    assert finished.experiment is not None
    assert finished.experiment.seeds == [3]
    assert finished.experiment.scenario_id == "configured"
    assert finished.experiment.hyperparameters["gamma"] == 0.99
    assert published == ["published"]
    assert sentinel.read_bytes() == b"v1-sentinel"
    assert (engine.reports_dir / "ppo_configured_history.json").is_file()
    assert not (engine.reports_dir / "ppo_v2" / "ppo_configured_history.json").exists()

    v2_status = engine.start_training("configured", [3], 1, 1, "manual", "v2")
    threads[-1].join(timeout=30)
    assert v2_status.configuration_version == "v2"
    finished = engine.training_status()
    assert finished.state == "completed"
    assert finished.configuration_version == "v2"
    assert finished.configuration_sha256 == _sha256(PROJECT_ROOT / "config" / "technique1_training_v2.json").lower()
    assert finished.experiment is not None
    assert finished.experiment.reward_version == "A_close_duration"
    assert finished.experiment.hyperparameters["checkpoint_output_directory"] == "ppo_v2"
    assert published == ["published"]
    assert sentinel.read_bytes() == b"v1-sentinel"
    v2_history = json.loads((engine.reports_dir / "ppo_v2" / "ppo_configured_history.json").read_text(encoding="utf-8"))
    assert v2_history["configuration_version"] == "v2"
    assert v2_history["published_to_registry"] is False
    assert v2_history["scenario_id"] == "configured"
    assert v2_history["seeds"] == [3]
    assert v2_history["hyperparameters"]["gamma"] == 0.99
    v1_history = json.loads((engine.reports_dir / "ppo_configured_history.json").read_text(encoding="utf-8"))
    assert v1_history["configuration_version"] == "v1"
    assert registry_path.read_bytes() == registry_before
    assert (PROJECT_ROOT / "config" / "scheduling_constraints.json").read_bytes() == constraints_before
    assert (PROJECT_ROOT / "config" / "technique1_training.json").read_bytes() == v1_config_before


def test_configuration_catalog_reads_files_and_does_not_train(tmp_path):
    from app.techniques.scheduling.engine import ScheduleEngine

    registry_path = PROJECT_ROOT / "backend" / "models" / "registry.json"
    constraints_path = PROJECT_ROOT / "config" / "scheduling_constraints.json"
    v1_path = PROJECT_ROOT / "config" / "technique1_training.json"
    v2_path = PROJECT_ROOT / "config" / "technique1_training_v2.json"
    before = (
        registry_path.read_bytes(),
        constraints_path.read_bytes(),
        v1_path.read_bytes(),
        v2_path.read_bytes(),
    )

    class Repo:
        def get(self):
            return DatasetBundle(memories=pd.DataFrame(), dies=pd.DataFrame(), events=pd.DataFrame())

    engine = ScheduleEngine(
        Settings(
            reports_dir=tmp_path / "reports",
            constraints_path=constraints_path,
            training_config_path=v1_path,
            models_dir=tmp_path / "models",
            data_dir=tmp_path / "data",
        ),
        repository=Repo(),
    )
    catalog = engine.training_configurations()
    assert engine.training_status().state == "idle"
    assert catalog["default_configuration_version"] == "v1"
    by_version = {item["configuration_version"]: item for item in catalog["configurations"]}
    assert set(by_version) == {"v1", "v2"}
    assert by_version["v1"]["label"] == "PPO V1 — Existing training configuration"
    assert by_version["v2"]["label"] == "PPO V2 — Instrumented experimental configuration"
    assert by_version["v2"]["checkpoint_output_directory"].replace("\\", "/").endswith("technique1/ppo_v2")
    assert by_version["v1"]["publishes_to_registry"] is True
    assert by_version["v2"]["publishes_to_registry"] is False
    assert by_version["v1"]["activates_checkpoint"] is False
    assert by_version["v2"]["activates_checkpoint"] is False
    assert by_version["v2"]["experimental"] is True
    v2_file = json.loads(v2_path.read_text(encoding="utf-8"))
    assert by_version["v2"]["reward_version"] == v2_file["reward_version"]
    assert by_version["v2"]["seeds"] == v2_file["seeds"]
    assert by_version["v2"]["updates"] == v2_file["updates"]
    assert by_version["v2"]["episodes_per_update"] == v2_file["episodes_per_update"]
    assert by_version["v2"]["evaluation_rollouts"] == v2_file["evaluation_rollouts"]
    assert by_version["v2"]["gamma"] == v2_file["gamma"]
    assert by_version["v2"]["gae_lambda"] == v2_file["gae_lambda"]
    assert by_version["v2"]["configuration_path"].endswith("config/technique1_training_v2.json")
    saved = engine.saved_training()
    assert "v2_records" in saved
    assert engine.training_status().state == "idle"
    with pytest.raises(SchedulingError, match="V1 was not used"):
        engine.start_training("configured", None, None, None, "automatic", "v3")
    assert engine.training_status().state == "idle"
    assert (
        registry_path.read_bytes(),
        constraints_path.read_bytes(),
        v1_path.read_bytes(),
        v2_path.read_bytes(),
    ) == before


def test_configuration_catalog_http_rejects_unknown_version_without_training():
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    before = client.get("/api/scheduling/train/status").json()
    catalog = client.get("/api/scheduling/train/configurations")
    assert catalog.status_code == 200
    body = catalog.json()
    assert body["default_configuration_version"] == "v1"
    versions = {item["configuration_version"]: item for item in body["configurations"]}
    assert versions["v1"]["label"] == "PPO V1 — Existing training configuration"
    assert versions["v2"]["label"] == "PPO V2 — Instrumented experimental configuration"
    assert versions["v2"]["checkpoint_output_directory"].replace("\\", "/").endswith("reports/technique1/ppo_v2")
    assert versions["v2"]["publishes_to_registry"] is False
    assert versions["v2"]["activates_checkpoint"] is False
    assert versions["v2"]["gamma"] == 0.99
    assert versions["v2"]["gae_lambda"] == 0.95
    rejected = client.post("/api/scheduling/train", json={"scenario_id": "configured", "configuration_version": "v3"})
    assert rejected.status_code == 422
    assert "V1 was not used" in rejected.json()["detail"]
    after = client.get("/api/scheduling/train/status").json()
    assert after["state"] == before["state"] == "idle"
