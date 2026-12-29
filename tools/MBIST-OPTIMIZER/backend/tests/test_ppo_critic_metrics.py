"""Critic metric checks. These do not train the 1,200-memory model."""

from __future__ import annotations

import numpy as np
import torch

from app.techniques.scheduling.ppo import _explained_variance, _gae


def test_explained_variance_matches_known_predictions():
    returns = np.array([0.0, 1.0, 2.0], dtype=np.float64)
    perfect = np.array([0.0, 1.0, 2.0], dtype=np.float64)
    mean_prediction = np.array([1.0, 1.0, 1.0], dtype=np.float64)
    reversed_prediction = np.array([2.0, 1.0, 0.0], dtype=np.float64)

    assert _explained_variance(returns, perfect) == 1.0
    assert _explained_variance(returns, mean_prediction) == 0.0
    assert _explained_variance(returns, reversed_prediction) == -3.0
    assert _explained_variance(np.array([1.0, 1.0, 1.0]), perfect) is None


def test_explained_variance_flattens_a_column_and_ignores_autograd():
    returns = np.array([0.0, 1.0, 2.0], dtype=np.float64)
    column = torch.tensor([[2.0], [1.0], [0.0]], dtype=torch.float32, requires_grad=True)
    detached = column.detach().cpu().numpy()
    assert detached.shape == (3, 1)
    assert _explained_variance(returns, detached) == -3.0
    assert column.grad is None


def test_gae_terminal_bootstrap_and_episode_boundary():
    rewards = np.array([0.0, -0.1, 0.05], dtype=np.float64)
    values = np.array([0.2, 0.1, 0.0], dtype=np.float64)
    dones = np.array([False, False, True])
    advantages, returns = _gae(rewards, values, dones, 0.99, 0.95)

    np.testing.assert_allclose(advantages[2], 0.05, atol=1e-12)
    np.testing.assert_allclose(returns[2], 0.05, atol=1e-12)
    np.testing.assert_allclose(advantages[1], -0.152975, atol=1e-12)
    np.testing.assert_allclose(returns[1], -0.052975, atol=1e-12)
    np.testing.assert_allclose(advantages[0], -0.2448729875, atol=1e-12)
    np.testing.assert_allclose(returns, advantages + values)

    second = _gae(
        np.array([0.0, -0.1, 0.05, 1.0]),
        np.array([0.2, 0.1, 0.0, 4.0]),
        np.array([False, False, True, True]),
        0.99,
        0.95,
    )
    np.testing.assert_allclose(second[0][:3], advantages)
    assert second[0][3] == 1.0 - 4.0

    leaked = _gae(
        np.array([0.0, -0.1, 0.05, 1.0]),
        np.array([0.2, 0.1, 0.0, 4.0]),
        np.array([False, False, False, True]),
        0.99,
        0.95,
    )
    assert leaked[0][2] != advantages[2]


def test_advantage_normalization_does_not_change_critic_returns():
    rewards = np.array([0.0, -0.1, 0.05], dtype=np.float64)
    values = np.array([0.2, 0.1, 0.0], dtype=np.float64)
    dones = np.array([False, False, True])
    advantages, returns = _gae(rewards, values, dones, 0.99, 0.95)
    raw = advantages.copy()
    normalized = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
    assert abs(float(normalized.mean())) < 1e-6
    np.testing.assert_allclose(returns, raw + values)
    assert not np.allclose(normalized, raw)
