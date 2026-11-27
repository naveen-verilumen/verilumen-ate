"""Leakage checks for a frozen DQN rollout."""

import numpy as np

from rl.environment import ScanEpisode
from rl.reward import RewardConfig
from rl_dqn.agent import DQNAgent, DQNConfig
from rl_dqn.train import rollout


def _episode(labels) -> ScanEpisode:
    labels = np.asarray(labels, dtype=np.int8)
    width = int(labels.shape[0])
    return ScanEpisode(
        compare_fail=np.array([index % 2 == 0 for index in range(width)]),
        structured_labels=labels,
        rf_scores=np.linspace(0.9, 0.1, width),
        historical_count=np.full(width, 3.0),
        historical_rate=np.linspace(0.0, 1.0, width),
        same_lot_count=np.full(width, 1.0),
        same_lot_rate=np.linspace(1.0, 0.0, width),
        reward=RewardConfig(1.0, 0.01),
    )


def test_changing_only_hidden_labels_keeps_the_action_sequence() -> None:
    agent = DQNAgent(DQNConfig(seed=11, hidden=8, batch_size=4, replay_capacity=16))
    start = _episode(np.zeros(6, dtype=np.int8))
    agent.fit_norm([start.observation()])
    agent.freeze()
    first = rollout(agent, start)
    second = rollout(agent, _episode(np.ones(6, dtype=np.int8)))
    assert first == second
    assert agent.learn_steps == 0


def test_frozen_agent_refuses_holdout_updates() -> None:
    agent = DQNAgent(DQNConfig(seed=1, hidden=4, batch_size=2, replay_capacity=8))
    episode = _episode([1, 0, 0, 0])
    agent.fit_norm([episode.observation()])
    agent.freeze()
    try:
        agent.learn(np.random.default_rng(0))
    except RuntimeError as exc:
        assert "frozen" in str(exc)
    else:
        raise AssertionError("frozen learn should fail")
    try:
        agent.remember(episode.observation(), 1, 1.0, episode.observation(), False)
    except RuntimeError as exc:
        assert "frozen" in str(exc)
    else:
        raise AssertionError("frozen remember should fail")
