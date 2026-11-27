from pathlib import Path

import numpy as np
import pytest

from rl.bandit import FEATURE_NAMES, TRAIN_EPSILON, RidgeBandit, act_parameters
from rl.environment import ScanEpisode
from rl.reward import RewardConfig


def policy() -> RidgeBandit:
    model = RidgeBandit()
    model.set_training_norm(np.zeros(6), np.zeros(6), np.ones(6))
    return model


def episode(n: int = 5) -> ScanEpisode:
    zeros = np.zeros(n)
    return ScanEpisode(
        np.zeros(n, dtype=bool),
        np.zeros(n, dtype=int),
        zeros,
        zeros,
        zeros,
        zeros,
        zeros,
        RewardConfig(),
    )


def test_act_accepts_only_an_observation_and_legal_ids() -> None:
    assert act_parameters() == ("self", "observation", "legal_pattern_ids", "rng", "epsilon")
    model = policy()
    with pytest.raises(TypeError):
        model.act(episode(), (1,), np.random.default_rng(0), 0.0)  # type: ignore[arg-type]


def test_zero_weights_break_ties_toward_the_smaller_pattern_id() -> None:
    model = policy()
    observation = episode(9).observation()
    chosen = model.act(observation, (9, 2, 5), np.random.default_rng(0), 0.0)
    assert chosen == 2


def test_one_update_raises_the_score_of_that_context() -> None:
    model = policy()
    context = np.zeros(len(FEATURE_NAMES))
    context[0] = 1.0
    model.update(context, 1.0)
    weights = model.coefficients()
    assert weights[0] == pytest.approx(0.5)
    assert np.all(weights[1:] == 0)
    scored = episode(3)
    # Pattern 1 has rf score 0. Give pattern 2 the updated direction through its rf feature.
    scored = ScanEpisode(
        np.zeros(3, dtype=bool),
        np.zeros(3, dtype=int),
        np.array([0.0, 1.0, 0.0]),
        np.zeros(3),
        np.zeros(3),
        np.zeros(3),
        np.zeros(3),
        RewardConfig(),
    )
    # This episode's context scale is identity, so pattern 2 matches the updated feature.
    assert model.act(scored.observation(), scored.legal_actions(), np.random.default_rng(0), 0.0) == 2


def test_context_is_built_before_the_chosen_compare_result_exists() -> None:
    model = policy()
    env = episode(3)
    before = env.observation()
    context = model.context_for(before, 1)
    env.step(1)
    with pytest.raises(RuntimeError, match="compare result"):
        model.context_for(env.observation(), 1)
    assert context.shape == (len(FEATURE_NAMES),)
    assert np.isfinite(context).all()


def test_exploration_stays_inside_the_remaining_patterns_and_is_seeded() -> None:
    assert TRAIN_EPSILON == 0.1

    def draw(seed: int) -> list[int]:
        model = policy()
        env = episode(8)
        rng = np.random.default_rng(seed)
        order = []
        while not env.done:
            observation = env.observation()
            action = model.act(observation, observation.remaining_pattern_ids, rng, 1.0)
            assert action in observation.remaining_pattern_ids
            env.step(action)
            order.append(action)
        return order

    assert draw(7) == draw(7)
    model = policy()
    greedy = model.act(episode(8).observation(), tuple(range(1, 9)), np.random.default_rng(0), 0.0)
    assert greedy == 1
    model.freeze()
    with pytest.raises(RuntimeError, match="frozen"):
        model.update(np.zeros(len(FEATURE_NAMES)), 1.0)
    assert model.updates == 0


def test_the_same_seed_reproduces_a_training_pass() -> None:
    def run(seed: int) -> list[int]:
        model = policy()
        env = episode(12)
        rng = np.random.default_rng(seed)
        order = []
        while not env.done:
            observation = env.observation()
            action = model.act(observation, env.legal_actions(), rng, TRAIN_EPSILON)
            context = model.context_for(observation, action)
            result = env.step(action)
            model.update(context, result.reward)
            order.append(action)
        return order

    assert run(11) == run(11)
    assert run(11) != run(12)


def test_bandit_source_does_not_name_private_label_fields() -> None:
    source = (Path(__file__).resolve().parents[1] / "src" / "rl" / "bandit.py").read_text(encoding="utf-8")
    for forbidden in ("structured_labels", "failed_patterns", "ground_truth", "catalog.label", "ScanEpisode"):
        assert forbidden not in source
