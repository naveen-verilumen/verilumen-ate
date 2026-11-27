"""Environment encoding and the boundary around hidden labels."""

import numpy as np
import pytest

from ml.phase3_data import N_PATTERNS, Catalog, features_for_patterns
from rl.environment import ScanEpisode
from rl.reward import RewardConfig
from rl_dqn.state import STATE_FEATURES, encode_state, fit_state_norm


def _catalog() -> Catalog:
    labels = np.zeros((6, N_PATTERNS), dtype=np.int8)
    labels[0, :8] = 1
    labels[5, 10:18] = 1
    return Catalog(
        lot_directory=["LOT_1_A"] * 6,
        lot_key=["LOT_1"] * 6,
        die_key=[f"DIE_{index + 1:02d}" for index in range(6)],
        die_filename=[f"die_{index}" for index in range(6)],
        die_label=["FAIL"] * 6,
        label=labels,
        fail_records=np.zeros((6, N_PATTERNS)),
        vector_mask=np.zeros((6, N_PATTERNS), dtype=np.uint32),
    )


def test_unobserved_compare_bits_stay_zero_until_execution() -> None:
    width = 3
    episode = ScanEpisode(
        compare_fail=np.array([True, False, True]),
        structured_labels=np.array([1, 0, 0]),
        rf_scores=np.ones(width),
        historical_count=np.ones(width),
        historical_rate=np.full(width, 0.25),
        same_lot_count=np.ones(width),
        same_lot_rate=np.full(width, 0.5),
        reward=RewardConfig(),
    )
    encoded = encode_state(episode.observation(), fit_state_norm([episode.observation()]))
    assert encoded.shape == (width, len(STATE_FEATURES))
    assert np.all(encoded[:, 1] == 0)
    episode.step(1)
    revealed = encode_state(episode.observation(), fit_state_norm([episode.observation()]))
    assert revealed[0, 1] == 1
    assert revealed[1, 1] == 0
    assert revealed[2, 2] == 0


def test_held_out_labels_do_not_change_historical_features() -> None:
    catalog = _catalog()
    history = [1, 2, 3, 4]
    before = features_for_patterns(catalog, 0, history, True)
    catalog.label[0] = 1 - catalog.label[0]
    after = features_for_patterns(catalog, 0, history, True)
    assert np.array_equal(before, after, equal_nan=True)
    with pytest.raises(ValueError, match="target die"):
        features_for_patterns(catalog, 0, [0, 1, 2, 3], True)


def test_state_rows_do_not_copy_a_structured_label_vector() -> None:
    labels = np.array([1, 0, 1, 0], dtype=np.float64)
    episode = ScanEpisode(
        compare_fail=np.zeros(4, dtype=bool),
        structured_labels=labels.astype(np.int8),
        rf_scores=np.array([0.1, 0.2, 0.3, 0.4]),
        historical_count=np.zeros(4),
        historical_rate=np.zeros(4),
        same_lot_count=np.zeros(4),
        same_lot_rate=np.zeros(4),
        reward=RewardConfig(),
    )
    encoded = encode_state(episode.observation(), fit_state_norm([episode.observation()]))
    assert not any(np.array_equal(encoded[:, column], labels) for column in range(encoded.shape[1]))
    assert pytest.approx(labels.sum()) != 0
