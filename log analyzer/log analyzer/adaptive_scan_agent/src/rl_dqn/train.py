"""Train a DQN on caller-built episodes, then freeze it before any holdout pass."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from rl.environment import PolicyObservation, ScanEpisode
from rl_dqn.agent import DQNAgent


def train_episode(agent: DQNAgent, episode: ScanEpisode, rng: np.random.Generator) -> float:
    """One pass. The reward is read after ``step``. The action is chosen before it."""
    if agent.frozen:
        raise RuntimeError("training does not continue after freeze")
    rewards: list[float] = []
    while not episode.done:
        before = episode.observation()
        if not isinstance(before, PolicyObservation):
            raise TypeError("training observes a PolicyObservation")
        action = agent.act(before, episode.legal_actions(), rng)
        result = episode.step(action)
        agent.remember(before, action, result.reward, result.observation, result.done)
        agent.learn(rng)
        rewards.append(result.reward)
    if len(rewards) != episode.pattern_count:
        raise AssertionError("training episode did not execute every pattern")
    return float(np.mean(rewards))


def train_agent(
    agent: DQNAgent,
    episode_factory: Callable[[], ScanEpisode],
    norm_observations: list[PolicyObservation],
    rng: np.random.Generator,
    episodes: int,
) -> list[float]:
    """Fit normalization, run ``episodes`` fresh episodes, and freeze the agent."""
    agent.fit_norm(norm_observations)
    means = [train_episode(agent, episode_factory(), rng) for _episode in range(episodes)]
    agent.freeze()
    return means


def rollout(agent: DQNAgent, episode: ScanEpisode) -> list[int]:
    """Greedy evaluation. Rewards are discarded and weights are not updated."""
    if not agent.frozen:
        raise RuntimeError("holdout rollout requires a frozen DQN")
    learned = agent.learn_steps
    stored = agent.env_steps
    weights = agent.online.w1.copy()
    rng = np.random.default_rng(0)
    order: list[int] = []
    while not episode.done:
        action = agent.act(episode.observation(), episode.legal_actions(), rng, epsilon=1.0)
        episode.step(action)
        order.append(action)
    if agent.learn_steps != learned or agent.env_steps != stored:
        raise AssertionError("holdout rollout updated the DQN")
    if not np.array_equal(agent.online.w1, weights):
        raise AssertionError("holdout rollout changed network weights")
    if len(order) != episode.pattern_count or len(set(order)) != len(order):
        raise AssertionError("holdout order is not a complete permutation")
    return order
