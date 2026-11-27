"""Ridge regression contextual bandit with epsilon-greedy exploration.

The action value is the predicted immediate reward of one remaining pattern.
Ties break toward the smaller pattern id. Evaluation calls ``act`` with
epsilon 0 after ``freeze``; ``update`` then refuses further rewards.
"""

from __future__ import annotations

import inspect

import numpy as np

from rl.environment import PolicyObservation

FEATURE_NAMES = (
    "rf_score",
    "historical_structured_failure_count",
    "historical_structured_failure_rate",
    "same_lot_historical_structured_failure_count",
    "same_lot_historical_structured_failure_rate",
    "pattern_id",
    "step_fraction",
    "compare_fail_fraction",
    "mean_rf_score_of_observed_compare_fails",
    "mean_historical_rate_of_observed_compare_fails",
)
STATIC_FEATURES = 6
RIDGE_ALPHA = 1.0
TRAIN_EPSILON = 0.1


class RidgeBandit:
    """Linear reward model. ``act`` sees an observation and legal ids only."""

    def __init__(self, alpha: float = RIDGE_ALPHA) -> None:
        if alpha <= 0:
            raise ValueError("ridge alpha must be positive")
        width = len(FEATURE_NAMES)
        self._alpha = float(alpha)
        self._gram = np.eye(width, dtype=np.float64) * self._alpha
        self._target = np.zeros(width, dtype=np.float64)
        self._median: np.ndarray | None = None
        self._mean: np.ndarray | None = None
        self._std: np.ndarray | None = None
        self._coef_cache: np.ndarray | None = None
        self._frozen = False
        self.updates = 0

    def set_training_norm(self, median, mean, std) -> None:
        """Freeze standardization fitted on training contexts. Refusing a second fit."""
        if self._frozen or self.updates:
            raise RuntimeError("normalization is fitted before training and is not updated")
        if self._median is not None:
            raise RuntimeError("training normalization is already set")
        median_array = np.asarray(median, dtype=np.float64)
        mean_array = np.asarray(mean, dtype=np.float64)
        std_array = np.asarray(std, dtype=np.float64)
        if median_array.shape != (STATIC_FEATURES,) or mean_array.shape != median_array.shape:
            raise ValueError("normalization covers the static features only")
        if std_array.shape != median_array.shape or np.any(std_array <= 0) or not np.isfinite(std_array).all():
            raise ValueError("feature scales must be positive and finite")
        if not np.isfinite(median_array).all() or not np.isfinite(mean_array).all():
            raise ValueError("normalization statistics must be finite")
        self._median = median_array.copy()
        self._mean = mean_array.copy()
        self._std = std_array.copy()

    def freeze(self) -> None:
        self._frozen = True

    @property
    def frozen(self) -> bool:
        return self._frozen

    def act(
        self,
        observation: PolicyObservation,
        legal_pattern_ids: tuple[int, ...],
        rng: np.random.Generator,
        epsilon: float,
    ) -> int:
        if not isinstance(observation, PolicyObservation):
            raise TypeError("act accepts a PolicyObservation, not an environment or catalog")
        if not 0.0 <= float(epsilon) <= 1.0:
            raise ValueError("epsilon must be between 0 and 1")
        legal = self._legal(observation, legal_pattern_ids)
        if float(epsilon) > 0.0 and float(rng.random()) < float(epsilon):
            return int(rng.choice(np.asarray(legal, dtype=int)))
        matrix = self.feature_matrix(observation)
        chosen_rows = matrix[np.asarray(legal, dtype=int) - 1]
        scores = chosen_rows @ self._solved()
        best = float(scores.max())
        return min(pattern_id for pattern_id, score in zip(legal, scores) if float(score) == best)

    def feature_matrix(self, observation: PolicyObservation) -> np.ndarray:
        """One row per pattern. Dynamic columns repeat the pre-action summary."""
        if self._mean is None or self._median is None or self._std is None:
            raise RuntimeError("set training normalization before building a context")
        width = observation.pattern_count
        raw = np.column_stack(
            [
                np.asarray(observation.rf_scores, dtype=np.float64),
                np.asarray(observation.historical_count, dtype=np.float64),
                np.asarray(observation.historical_rate, dtype=np.float64),
                np.asarray(observation.same_lot_count, dtype=np.float64),
                np.asarray(observation.same_lot_rate, dtype=np.float64),
                np.arange(1, width + 1, dtype=np.float64),
            ]
        )
        raw = np.where(np.isfinite(raw), raw, self._median)
        scaled = (raw - self._mean) / self._std
        no_fails = observation.compare_fail_count == 0
        mean_rf = 0.0 if no_fails else observation.mean_rf_score_of_compare_fails
        mean_rate = 0.0 if no_fails else observation.mean_historical_rate_of_compare_fails
        mean_rf = float(self._median[0]) if not np.isfinite(mean_rf) else float(mean_rf)
        mean_rate = float(self._median[2]) if not np.isfinite(mean_rate) else float(mean_rate)
        dynamic = np.array(
            [
                observation.steps_taken / float(width),
                observation.compare_fail_count / float(width),
                (mean_rf - float(self._mean[0])) / float(self._std[0]),
                (mean_rate - float(self._mean[2])) / float(self._std[2]),
            ],
            dtype=np.float64,
        )
        tiled = np.broadcast_to(dynamic, (width, dynamic.shape[0]))
        return np.concatenate((scaled, np.array(tiled, copy=True)), axis=1)

    def context_for(self, observation: PolicyObservation, pattern_id: int) -> np.ndarray:
        """Feature row from the pre-action observation. The chosen result is not in it."""
        slot = int(pattern_id) - 1
        if slot < 0 or slot >= observation.pattern_count:
            raise ValueError(f"pattern {pattern_id} is outside this observation")
        if observation.compare_results[slot] is not None:
            raise RuntimeError("context includes the chosen pattern's compare result")
        return self.feature_matrix(observation)[slot].copy()

    def update(self, context: np.ndarray, reward: float) -> None:
        if self._frozen:
            raise RuntimeError("frozen policy cannot learn from a holdout reward")
        row = np.array(context, dtype=np.float64, copy=True)
        if row.shape != (len(FEATURE_NAMES),) or not np.isfinite(row).all():
            raise ValueError("context must be one finite feature row")
        if not np.isfinite(reward):
            raise ValueError("reward must be finite")
        self._gram += np.outer(row, row)
        self._target += row * float(reward)
        self._coef_cache = None
        self.updates += 1

    def coefficients(self) -> np.ndarray:
        return self._solved().copy()

    def _solved(self) -> np.ndarray:
        if self._coef_cache is None:
            self._coef_cache = np.linalg.solve(self._gram, self._target)
        return self._coef_cache

    @staticmethod
    def _legal(observation: PolicyObservation, legal_pattern_ids: tuple[int, ...]) -> tuple[int, ...]:
        legal = tuple(sorted({int(pattern_id) for pattern_id in legal_pattern_ids}))
        if not legal:
            raise ValueError("at least one legal pattern is required")
        remaining = set(observation.remaining_pattern_ids)
        if any(pattern_id not in remaining for pattern_id in legal):
            raise ValueError("legal actions must be remaining patterns")
        return legal


def act_parameters() -> tuple[str, ...]:
    """Public action signature, so a test can lock the call boundary."""
    names = tuple(inspect.signature(RidgeBandit.act).parameters)
    return names
