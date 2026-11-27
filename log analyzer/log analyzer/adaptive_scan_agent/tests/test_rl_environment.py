import dataclasses

import numpy as np
import pytest

from rl.environment import ALLOWED_OBSERVATION_FIELDS, PolicyObservation, ScanEpisode
from rl.reward import PRIMARY_REWARD, RewardConfig


def episode(compare, labels, reward=PRIMARY_REWARD, scores=None):
    width = len(labels)
    zeros = np.zeros(width, dtype=np.float64)
    rf = zeros if scores is None else np.asarray(scores, dtype=np.float64)
    return ScanEpisode(
        np.asarray(compare, dtype=bool),
        np.asarray(labels, dtype=int),
        rf,
        zeros,
        zeros,
        zeros,
        zeros,
        reward,
    )


def test_structured_hit_and_compare_mismatch_use_different_rewards() -> None:
    env = episode([True, True, False], [0, 1, 1])
    mismatch = env.step(1)
    hit_on_fail = env.step(2)
    hit_on_pass = env.step(3)
    assert mismatch.compare_result == "FAIL"
    assert mismatch.reward == pytest.approx(-0.01)
    assert hit_on_fail.reward == pytest.approx(0.99)
    assert hit_on_pass.compare_result == "PASS"
    assert hit_on_pass.reward == pytest.approx(0.99)


def test_reward_is_applied_only_after_the_selected_action() -> None:
    labels = np.array([1, 0, 0])
    env = episode([False, False, False], labels)
    before = env.observation()
    assert "reward" not in dataclasses.asdict(before)
    labels[0] = 0
    result = env.step(1)
    assert result.reward == pytest.approx(0.99)
    assert result.observation.compare_results[0] == "PASS"
    assert result.observation.compare_results[1] is None


def test_repeated_pattern_is_rejected_and_does_not_reveal_another() -> None:
    env = episode([True, False, False], [1, 0, 0])
    env.step(1)
    with pytest.raises(ValueError, match="already executed"):
        env.step(1)
    observation = env.observation()
    assert observation.compare_results == ("FAIL", None, None)
    assert observation.remaining_pattern_ids == (2, 3)
    with pytest.raises(ValueError, match="outside"):
        env.step(0)


def test_episode_executes_each_pattern_once_and_then_stops() -> None:
    env = episode([False] * 200, [0] * 200)
    seen = []
    for _ in range(200):
        action = env.legal_actions()[0]
        seen.append(env.step(action).pattern_id)
    assert seen == list(range(1, 201))
    assert env.done
    with pytest.raises(ValueError, match="already executed"):
        env.step(1)


def test_observation_exposes_only_the_allow_list_and_copies_values() -> None:
    source = np.array([0.4, 0.1, 0.2])
    env = episode([False, True, False], [1, 0, 0], scores=source)
    observation = env.observation()
    assert tuple(field.name for field in dataclasses.fields(observation)) == ALLOWED_OBSERVATION_FIELDS
    payload = dataclasses.asdict(observation)
    forbidden = {"label", "structured_labels", "ground_truth", "failed_patterns", "reward", "fail_records", "catalog"}
    assert forbidden.isdisjoint(payload)
    assert all(not isinstance(value, np.ndarray) for value in payload.values())
    assert all(value is not env._structured for value in payload.values())
    source[0] = 9
    assert env.observation().rf_scores[0] == pytest.approx(0.4)
    assert isinstance(observation, PolicyObservation)


def test_summary_uses_only_compare_fails_already_revealed() -> None:
    env = episode([True, False, True], [0, 1, 1], scores=[0.2, 0.6, 0.8])
    assert env.observation().compare_fail_count == 0
    assert env.observation().mean_rf_score_of_compare_fails == 0
    env.step(1)
    revealed = env.observation()
    assert revealed.steps_taken == 1
    assert revealed.compare_fail_count == 1
    assert revealed.mean_rf_score_of_compare_fails == pytest.approx(0.2)
    assert revealed.compare_results[2] is None


def test_custom_weights_stay_out_of_the_primary_default() -> None:
    assert PRIMARY_REWARD.immediate(1) == pytest.approx(0.99)
    assert PRIMARY_REWARD.immediate(0) == pytest.approx(-0.01)
    assert RewardConfig(1.0, 0.0).immediate(0) == 0
    with pytest.raises(ValueError):
        RewardConfig(-1, 0.01)
