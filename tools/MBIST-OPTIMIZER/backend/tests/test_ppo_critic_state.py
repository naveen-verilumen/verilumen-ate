"""Critic-only schedule features. These tests do not train or write a checkpoint."""

from __future__ import annotations

import hashlib
import inspect
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import torch
from torch import nn

from app.core.config import PROJECT_ROOT, settings
from app.data.loader import load_bundle
from app.techniques.scheduling.constraints import default_constraints
from app.techniques.scheduling.environment import SchedulingEnv, critic_schedule_features, state_tensors
from app.techniques.scheduling.inventory import Inventory, session_duration
from app.techniques.scheduling.models import ModelSpec, SchedulingPolicy
from app.techniques.scheduling.ppo import (
    CriticCheckpointError,
    PPOConfig,
    _critic_value,
    _ppo_update,
    _rollout,
    apply_saved_critic_width,
    architecture_dict,
    describe_critic_input,
    load_ppo_config,
    policy_spec,
)
from app.techniques.scheduling.scenarios import resolve_scenario

V1_CONFIG_SHA256 = "A4CBB15BAA4E512C85CABA0FD253CCB3BBD0A5E46E01190044279CD0B36FBA1E"
V2_CONFIG_SHA256 = "835a290074a4ac852c2a2b365c368c9bb363f4061ae31f16a6e7ee5576c3c272"
CONSTRAINTS_SHA256 = "3259DC92807A781A21296411B3067B035297E999E869C94DAAE94CF2BD494348"
REGISTRY_SHA256 = "59DE1EF39F06123870F9FE47757C2CDE8B0A1E36C618C49A462D46B975E98F2A"
SEED7_SHA256 = "678dec013a2ad62266122accb9dcfc180808c7f28b597d4b4c3a259e60de5b29"
SEED7_CHECKPOINT = (
    PROJECT_ROOT
    / "reports"
    / "technique1"
    / "ppo_v2"
    / "ppo_experimental_power_and_controller_seed7.pt"
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def _small_inventory():
    return _inventory(
        [
            _row("M1", 10, 2, "C0", "Z0", 0, 0),
            _row("M2", 8, 2, "C1", "Z0", 1, 0),
            _row("M3", 6, 2, "C2", "Z1", 0, 1),
            _row("M4", 4, 2, "C3", "Z1", 1, 1),
        ]
    )


def _rules():
    return resolve_scenario(default_constraints(), "configured")


def _augmented_spec() -> ModelSpec:
    spec = ModelSpec()
    spec.critic_extra_features = 3
    spec.critic_state_version = "augmented_71_input"
    return spec


def _count(module) -> int:
    return sum(parameter.numel() for parameter in module.parameters())


def test_augmented_critic_has_71_inputs_and_the_counted_parameter_total():
    original = SchedulingPolicy([4, 3, 8, 16, 64], ModelSpec())
    augmented = SchedulingPolicy([4, 3, 8, 16, 64], _augmented_spec())
    assert original.critic.net[0].in_features == 68
    assert augmented.critic.net[0].in_features == 71
    assert augmented.critic.net[0].out_features == 64
    assert isinstance(augmented.critic.net[1], nn.Tanh)
    assert augmented.critic.net[2].in_features == 64
    assert augmented.critic.net[2].out_features == 1
    assert _count(original.critic) == 4481
    assert _count(augmented.critic) == 4673
    assert _count(original.pointer) == _count(augmented.pointer) == 1216
    assert _count(original.encoder) == _count(augmented.encoder)
    assert original.pointer.context.in_features == augmented.pointer.context.in_features == 36
    assert original.pointer.context.out_features == 32


def test_v1_architecture_record_stays_on_the_original_critic():
    recorded = architecture_dict(policy_spec(load_ppo_config(settings.training_config_path)), [4, 3, 8, 16, 64])
    assert recorded["critic"] == "MLP on remaining-memory mean, session mean, and four scalars"
    assert "critic_input_dim" not in recorded
    assert "critic_state_version" not in recorded
    augmented = architecture_dict(policy_spec(PPOConfig(checkpoint_output_directory="ppo_v2")), [4])
    assert augmented["critic_input_dim"] == 71
    assert augmented["critic_state_version"] == "augmented_71_input"


def test_feature_order_and_normalized_values_on_an_empty_open_session():
    inventory = _small_inventory()
    scheduled = np.zeros(inventory.n, dtype=bool)
    features = critic_schedule_features(scheduled, [], inventory)
    assert features.shape == (3,)
    assert features[0].item() == pytest.approx(0.0)
    assert features[1].item() == pytest.approx(1.0)
    assert features[2].item() == pytest.approx(1.0)
    assert inventory.serial_us == pytest.approx(28.0)


def test_features_append_after_the_original_68_inputs():
    inventory = _small_inventory()
    rules = _rules()
    embeddings = torch.arange(inventory.n * 32, dtype=torch.float32).reshape(inventory.n, 32)
    scheduled = np.zeros(inventory.n, dtype=bool)
    context, remaining_mean, scalars = state_tensors(embeddings, scheduled, [], inventory, rules)
    features = critic_schedule_features(scheduled, [], inventory)
    vector = torch.cat([remaining_mean, context[:32], scalars, features], dim=0)
    assert vector.shape == (71,)
    assert torch.equal(vector[:32], remaining_mean)
    assert torch.equal(vector[32:64], torch.zeros(32))
    assert scalars.shape == (4,)
    assert torch.equal(vector[64:68], scalars)
    assert torch.equal(vector[68:], features)
    assert context.shape == (36,)
    policy = SchedulingPolicy([2, 2, 2, 2, 2], _augmented_spec())
    direct = policy.critic(remaining_mean, context[:32], scalars, features)
    expected = policy.critic.net(vector).squeeze(-1)
    assert torch.equal(direct, expected)


def test_empty_open_session_uses_zero_maximum_march_time():
    inventory = _small_inventory()
    scheduled = np.array([True, False, False, False])
    features = critic_schedule_features(scheduled, [], inventory)
    assert features[0].item() == pytest.approx(0.0)
    assert features[1].item() == pytest.approx(3 / 4)
    assert features[2].item() == pytest.approx(18 / 28)


def test_no_remaining_memories_and_terminal_open_session():
    inventory = _small_inventory()
    scheduled = np.ones(inventory.n, dtype=bool)
    empty = critic_schedule_features(scheduled, [], inventory)
    assert empty.tolist() == pytest.approx([0.0, 0.0, 0.0])
    still_open = critic_schedule_features(scheduled, [0], inventory)
    assert still_open[0].item() == pytest.approx(10 / 28)
    assert still_open[1].item() == pytest.approx(0.0)
    assert still_open[2].item() == pytest.approx(0.0)


def test_workload_after_placement_and_after_session_close():
    inventory = _small_inventory()
    env = SchedulingEnv(inventory, _rules())
    env.reset()
    before = critic_schedule_features(env.scheduled.copy(), list(env.session), inventory)
    _observation, reward, done, info = env.step(0)
    assert info["action"] == "schedule_memory"
    assert reward == 0.0
    assert done is False
    placed = critic_schedule_features(env.scheduled, env.session, inventory)
    assert before[0].item() == pytest.approx(0.0)
    assert placed[0].item() == pytest.approx(10 / 28)
    assert placed[1].item() == pytest.approx(3 / 4)
    assert placed[2].item() == pytest.approx((8 + 6 + 4) / 28)
    assert not torch.equal(before, placed)
    _observation, reward, done, info = env.step(inventory.n)
    assert info["action"] == "close_session"
    assert done is False
    closed = critic_schedule_features(env.scheduled, env.session, inventory)
    assert closed[0].item() == pytest.approx(0.0)
    assert closed[1].item() == placed[1].item()
    assert closed[2].item() == placed[2].item()
    assert session_duration(env.sessions[0], inventory) == pytest.approx(10.0)
    assert closed[0].item() == pytest.approx(0.0)
    assert session_duration(env.sessions[0], inventory) / inventory.serial_us == pytest.approx(10 / 28)


def test_schedule_features_do_not_read_future_information():
    inventory = _small_inventory()
    env = SchedulingEnv(inventory, _rules())
    env.reset()
    signature = inspect.signature(critic_schedule_features)
    assert list(signature.parameters) == ["scheduled", "session", "inventory"]
    scheduled = env.scheduled.copy()
    session = list(env.session)
    before = critic_schedule_features(scheduled, session, inventory)
    env.step(0)
    assert torch.equal(before, critic_schedule_features(scheduled, session, inventory))
    after = critic_schedule_features(env.scheduled, env.session, inventory)
    assert not torch.equal(before, after)
    assert "sessions" not in signature.parameters
    assert "makespan" not in signature.parameters


def test_training_rollout_and_update_use_the_same_critic_inputs():
    inventory = _small_inventory()
    rules = _rules()
    embeddings = torch.ones(inventory.n, 32)
    scheduled = np.array([True, False, False, False])
    session = [0]
    context, remaining_mean, scalars = state_tensors(embeddings, scheduled, session, inventory, rules)
    features = critic_schedule_features(scheduled, session, inventory)
    policy = SchedulingPolicy([2, 2, 2, 2, 2], _augmented_spec())
    rollout_value = _critic_value(policy, embeddings, context, remaining_mean, scalars, scheduled, session, inventory)
    update_value = _critic_value(policy, embeddings, context, remaining_mean, scalars, scheduled, session, inventory)
    direct = policy.critic(remaining_mean, context[:32], scalars, features)
    assert torch.equal(rollout_value, update_value)
    assert torch.equal(rollout_value, direct)
    original = SchedulingPolicy([2, 2, 2, 2, 2], ModelSpec())
    original_value = _critic_value(policy=original, embeddings=embeddings, context=context, remaining_mean=remaining_mean, scalars=scalars, scheduled=scheduled, session=session, inventory=inventory)
    assert torch.equal(original_value, original.critic(remaining_mean, context[:32], scalars))
    with pytest.raises(ValueError, match="does not accept schedule features"):
        original.critic(remaining_mean, context[:32], scalars, features)
    assert "_critic_value(" in inspect.getsource(_rollout)
    assert "policy.critic(" not in inspect.getsource(_rollout)
    assert "_critic_value(" in inspect.getsource(_ppo_update)
    assert "policy.critic(" not in inspect.getsource(_ppo_update)


def test_zero_serial_sum_does_not_divide():
    inventory = _small_inventory()
    inventory.duration_us[:] = 0.0
    features = critic_schedule_features(np.zeros(inventory.n, dtype=bool), [0], inventory)
    assert features[0].item() == 0.0
    assert features[1].item() == pytest.approx(1.0)
    assert features[2].item() == 0.0


def test_real_inventory_remaining_count_uses_1200():
    inventory = Inventory(load_bundle(settings.data_dir).memories)
    assert inventory.n == 1200
    assert inventory.serial_us > 0
    features = critic_schedule_features(np.zeros(inventory.n, dtype=bool), [], inventory)
    assert features[0].item() == pytest.approx(0.0)
    assert features[1].item() == pytest.approx(1200 / 1200)
    assert features[2].item() == pytest.approx(1.0)
    half = np.zeros(inventory.n, dtype=bool)
    half[:600] = True
    partial = critic_schedule_features(half, [], inventory)
    assert partial[1].item() == pytest.approx(600 / 1200)


def test_saved_seed7_checkpoint_stays_on_the_68_input_critic():
    assert SEED7_CHECKPOINT.is_file()
    digest_before = _sha256(SEED7_CHECKPOINT)
    modified_before = SEED7_CHECKPOINT.stat().st_mtime_ns
    assert digest_before == SEED7_SHA256
    payload = torch.load(SEED7_CHECKPOINT, map_location="cpu", weights_only=False)
    width = int(payload["state_dict"]["critic.net.0.weight"].shape[1])
    assert width == 68
    assert describe_critic_input(width) == "original_68_input"
    refused = ModelSpec()
    refused.critic_extra_features = 3
    refused.critic_state_version = "augmented_71_input"
    with pytest.raises(CriticCheckpointError, match="Refusing to load a 68-input critic"):
        apply_saved_critic_width(refused, payload["state_dict"])
    assert refused.critic_extra_features == 3
    accepted = ModelSpec()
    assert apply_saved_critic_width(accepted, payload["state_dict"]) == 68
    assert accepted.critic_state_version == "original_68_input"
    policy = SchedulingPolicy(payload["category_cardinalities"], accepted)
    policy.load_state_dict(payload["state_dict"])
    assert policy.critic.net[0].in_features == 68
    assert _count(policy.critic) == 4481
    assert _sha256(SEED7_CHECKPOINT) == digest_before
    assert SEED7_CHECKPOINT.stat().st_mtime_ns == modified_before


def test_v1_v2_config_constraints_and_registry_are_unchanged():
    assert _sha256(PROJECT_ROOT / "config" / "technique1_training.json").upper() == V1_CONFIG_SHA256
    assert _sha256(PROJECT_ROOT / "config" / "technique1_training_v2.json") == V2_CONFIG_SHA256
    assert _sha256(PROJECT_ROOT / "config" / "scheduling_constraints.json").upper() == CONSTRAINTS_SHA256
    assert _sha256(PROJECT_ROOT / "backend" / "models" / "registry.json").upper() == REGISTRY_SHA256
    v2_text = (PROJECT_ROOT / "config" / "technique1_training_v2.json").read_text(encoding="utf-8")
    assert "critic_extra_features" not in v2_text
    assert policy_spec(load_ppo_config(settings.training_config_path)).critic_extra_features == 0
    assert policy_spec(load_ppo_config(PROJECT_ROOT / "config" / "technique1_training_v2.json")).critic_extra_features == 3
