"""Historical structured-failure frequency as a probability prior.

The rate is the share of eligible history dies on which the pattern's
structured label is 1. The held-out die is not an input. Within one history
set the count is that rate times a constant, so count and rate order patterns
the same way. The count key is kept so the contract is explicit.

The probability passed to logit is the rate clipped to the existing
``PROBABILITY_CLIP`` bounds. No other smoothing is applied.
"""

from __future__ import annotations

import numpy as np

from recommendation.phase4_relationships import PROBABILITY_CLIP

POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES = "historical_frequency_naive_bayes"
POLICY_RANDOM_FOREST_NAIVE_BAYES = "random_forest_naive_bayes"
DEFAULT_POLICY = POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES
POLICIES = frozenset(
    {
        POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
        POLICY_RANDOM_FOREST_NAIVE_BAYES,
    }
)


def structured_failure_count_and_rate(structured_labels: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Count and rate of structured failures across history dies.

    ``structured_labels`` has shape ``(n_history_dies, n_patterns)``.
    The rate denominator is ``n_history_dies``.
    """
    labels = np.asarray(structured_labels)
    if labels.ndim != 2 or labels.shape[0] == 0:
        raise ValueError("frequency prior requires at least one history die")
    count = labels.sum(axis=0).astype(np.float64)
    rate = count / float(labels.shape[0])
    return count, rate


def clip_frequency_prior(rate: np.ndarray) -> np.ndarray:
    """Clip a historical rate into the open interval used by ``logit``."""
    return np.clip(
        np.asarray(rate, dtype=np.float64),
        PROBABILITY_CLIP,
        1.0 - PROBABILITY_CLIP,
    )


def frequency_sort_order(count: np.ndarray, rate: np.ndarray) -> list[int]:
    """Pattern ids, highest historical frequency first.

    Order is historical structured-failure rate descending, then count
    descending, then pattern id ascending.
    """
    counts = np.asarray(count, dtype=np.float64)
    rates = np.asarray(rate, dtype=np.float64)
    if counts.shape != rates.shape or counts.ndim != 1:
        raise ValueError("count and rate must be one value per pattern")
    pattern_ids = np.arange(1, counts.shape[0] + 1)
    order = np.lexsort((pattern_ids, -counts, -rates))
    return [int(pattern_ids[index]) for index in order]
