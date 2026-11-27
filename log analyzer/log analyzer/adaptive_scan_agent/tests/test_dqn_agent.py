"""DQN action selection, Bellman targets, replay, and checkpoints."""

import numpy as np
import pytest

from rl.environment import ScanEpisode
from rl.reward import RewardConfig
from rl_dqn.agent import DQNAgent, DQNConfig, bellman_targets, greedy_action
from rl_dqn.network import QNetwork, loss_and_grad_scale
from rl_dqn.replay_buffer import ReplayBuffer
from rl_dqn.state import encode_state, fit_state_norm
from rl_dqn.train import rollout, train_episode


def _episode(labels, compare=None) -> ScanEpisode:
    labels = np.asarray(labels, dtype=np.int8)
    width = int(labels.shape[0])
    compare_fail = np.zeros(width, dtype=bool) if compare is None else np.asarray(compare, dtype=bool)
    return ScanEpisode(
        compare_fail=compare_fail,
        structured_labels=labels,
        rf_scores=np.linspace(0.2, 0.8, width),
        historical_count=np.arange(width, dtype=np.float64),
        historical_rate=np.linspace(0.1, 0.9, width),
        same_lot_count=np.arange(width, dtype=np.float64),
        same_lot_rate=np.linspace(0.05, 0.5, width),
        reward=RewardConfig(1.0, 0.01),
    )


def _ready(labels, **overrides) -> tuple[DQNAgent, ScanEpisode]:
    episode = _episode(labels)
    settings = {
        "seed": 3,
        "hidden": 4,
        "batch_size": 4,
        "replay_capacity": 64,
        "target_update_interval": 2,
        "epsilon_decay_steps": 20,
        "learning_rate": 1e-2,
    }
    settings.update(overrides)
    agent = DQNAgent(DQNConfig(**settings))
    agent.fit_norm([episode.observation()])
    return agent, episode


def test_greedy_tie_breaks_toward_the_smaller_pattern_id() -> None:
    assert greedy_action(np.array([0.2, 0.2, 0.2, 0.1]), (4, 2, 3)) == 2


def test_executed_pattern_is_rejected_and_rollout_has_no_duplicates() -> None:
    agent, episode = _ready([1, 0, 0, 1])
    agent.freeze()
    order = rollout(agent, episode)
    assert len(order) == 4
    assert len(set(order)) == 4
    with pytest.raises(ValueError, match="executed"):
        agent.act(episode.observation(), (1,), np.random.default_rng(0), epsilon=0.0)


def test_reward_matches_the_structured_label_minus_step_cost() -> None:
    episode = _episode([1, 0])
    hit = episode.step(1)
    miss = episode.step(2)
    assert hit.reward == pytest.approx(1.0 - 0.01)
    assert miss.reward == pytest.approx(-0.01)
    assert hit.compare_result == "PASS"


def test_bellman_target_bootstraps_only_when_the_episode_continues() -> None:
    rewards = np.array([0.5, 0.25])
    next_q = np.array([[0.0, 3.0, 1.0], [9.0, 9.0, 9.0]])
    legal = np.array([[True, False, True], [False, False, False]])
    targets = bellman_targets(rewards, np.array([False, True]), 0.5, next_q, legal)
    assert targets[0] == pytest.approx(0.5 + 0.5 * 1.0)
    assert targets[1] == pytest.approx(0.25)


def test_bellman_rejects_a_nonterminal_state_with_no_legal_action() -> None:
    with pytest.raises(ValueError, match="legal"):
        bellman_targets(
            np.array([0.0]),
            np.array([False]),
            0.5,
            np.array([[1.0, 2.0]]),
            np.array([[False, False]]),
        )


def test_replay_overwrites_the_oldest_transition_and_samples_a_batch() -> None:
    buffer = ReplayBuffer(2, pattern_count=2, feature_count=3)
    state = np.zeros((2, 3))
    legal = np.array([True, False])
    buffer.add(state, 0, 0.1, state + 1, legal, False)
    buffer.add(state, 1, 0.2, state + 2, legal, False)
    buffer.add(state, 0, 0.3, state + 3, legal, True)
    assert buffer.size == 2
    assert buffer.rewards.tolist() == [0.3, 0.2]
    sample = buffer.sample(2, np.random.default_rng(0))
    assert sample["states"].shape == (2, 2, 3)
    assert set(sample["rewards"].tolist()) == {0.3, 0.2}


def test_target_network_tracks_online_weights_on_the_update_interval() -> None:
    agent, episode = _ready([1, 0, 1, 0], target_update_interval=1)
    rng = np.random.default_rng(0)
    before = agent.target.w1.copy()
    train_episode(agent, episode, rng)
    assert agent.learn_steps >= agent.config.target_update_interval
    assert not np.array_equal(agent.target.w1, before)
    assert np.array_equal(agent.target.w1, agent.online.w1)


def test_training_loss_and_gradient_stay_finite() -> None:
    agent, episode = _ready([1, 0, 1, 0, 0, 1])
    train_episode(agent, episode, np.random.default_rng(1))
    assert agent.last_loss is not None
    assert np.isfinite(agent.last_loss)
    assert agent.last_grad_norm is not None
    assert np.isfinite(agent.last_grad_norm)


def test_frozen_rollout_is_deterministic_and_ignores_epsilon() -> None:
    agent, episode = _ready([0, 1, 0, 1])
    agent.freeze()
    first = rollout(agent, episode)
    second = rollout(agent, _episode([0, 1, 0, 1]))
    assert first == second
    assert agent.epsilon() == 0.0
    forced = agent.act(_episode([0, 1, 0, 1]).observation(), (1, 2, 3, 4), np.random.default_rng(0), epsilon=1.0)
    assert forced == first[0]


def test_checkpoint_reloads_the_same_q_values(tmp_path) -> None:
    agent, episode = _ready([1, 0, 0, 0])
    train_episode(agent, episode, np.random.default_rng(2))
    agent.freeze()
    path = tmp_path / "dqn.npz"
    agent.save(str(path))
    restored, _fresh = _ready([1, 0, 0, 0])
    restored.load(str(path))
    observation = _episode([1, 0, 0, 0]).observation()
    assert restored.q_values(observation) == pytest.approx(agent.q_values(observation))
    assert restored.frozen is True


def test_action_gradient_matches_a_finite_difference() -> None:
    network = QNetwork(hidden=4, seed=1, in_dim=3)
    features = np.array(
        [[[0.2, -0.4, 0.1], [0.5, 0.0, -0.2], [0.1, 0.3, 0.7]]],
        dtype=np.float64,
    )
    q_values, cache = network.forward(features)
    slot = np.array([1])
    target = np.array([0.25])
    prediction = np.array([q_values[0, 1]])
    _loss, scale = loss_and_grad_scale(prediction, target)
    grads = network.action_grads(cache, slot, scale)
    epsilon = 1e-6
    original = float(network.w1[0, 0])
    network.w1[0, 0] = original + epsilon
    plus, _cache = network.forward(features)
    network.w1[0, 0] = original - epsilon
    minus, _cache = network.forward(features)
    network.w1[0, 0] = original
    numeric = ((plus[0, 1] - target[0]) ** 2 - (minus[0, 1] - target[0]) ** 2) / (2.0 * epsilon)
    assert grads["w1"][0, 0] == pytest.approx(numeric, rel=1e-4, abs=1e-6)


def test_hidden_label_flip_does_not_change_a_frozen_order() -> None:
    agent, episode = _ready([1, 0, 1, 0])
    agent.freeze()
    original = rollout(agent, episode)
    flipped = rollout(agent, _episode([0, 1, 0, 1]))
    assert flipped == original
    with pytest.raises(TypeError):
        agent.act(ScanEpisode, (1,), np.random.default_rng(0))  # type: ignore[arg-type]
