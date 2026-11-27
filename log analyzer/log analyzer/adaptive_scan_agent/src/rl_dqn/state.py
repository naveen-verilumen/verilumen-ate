"""Fixed-width state built only from a policy observation.

Structured labels are not a field of ``PolicyObservation`` and are not read
here. Unexecuted patterns keep a zero compare value and a zero observed bit.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from rl.environment import PolicyObservation

STATE_FEATURES = (
    "executed",
    "compare_fail",
    "observed",
    "rf_score_z",
    "historical_rate_z",
    "same_lot_rate_z",
    "pattern_id_unit",
    "step_fraction",
    "compare_fail_fraction",
)
STATIC_COLUMNS = ("rf_scores", "historical_rate", "same_lot_rate")


@dataclass(frozen=True)
class StateNorm:
    """Mean and scale of the three static columns, fit on training rows only."""

    mean: np.ndarray
    std: np.ndarray

    def __post_init__(self) -> None:
        mean = np.asarray(self.mean, dtype=np.float64)
        std = np.asarray(self.std, dtype=np.float64)
        if mean.shape != (3,) or std.shape != (3,):
            raise ValueError("state norm covers rf score, historical rate, and same-lot rate")
        if not np.isfinite(mean).all() or not np.isfinite(std).all() or np.any(std <= 0):
            raise ValueError("state norm must be finite and have positive scales")
        object.__setattr__(self, "mean", mean.copy())
        object.__setattr__(self, "std", std.copy())

    def apply(self, raw: np.ndarray) -> np.ndarray:
        return (np.asarray(raw, dtype=np.float64) - self.mean) / self.std


def static_matrix(observation: PolicyObservation) -> np.ndarray:
    """One row per pattern: RF score, historical rate, same-lot rate."""
    if not isinstance(observation, PolicyObservation):
        raise TypeError("static features are read only from a PolicyObservation")
    return np.column_stack(
        [
            np.asarray(observation.rf_scores, dtype=np.float64),
            np.asarray(observation.historical_rate, dtype=np.float64),
            np.asarray(observation.same_lot_rate, dtype=np.float64),
        ]
    )


def fit_state_norm(observations: list[PolicyObservation]) -> StateNorm:
    """Fit on the pre-execution rows of training dies. The holdout is not included."""
    if not observations:
        raise ValueError("state norm needs at least one training observation")
    rows = np.vstack([static_matrix(observation) for observation in observations])
    finite = np.where(np.isfinite(rows), rows, np.nan)
    mean = np.nanmean(finite, axis=0)
    if not np.isfinite(mean).all():
        mean = np.zeros(3, dtype=np.float64)
    filled = np.where(np.isfinite(rows), rows, mean)
    std = filled.std(axis=0)
    std = np.where(std > 0, std, 1.0)
    return StateNorm(mean=mean, std=std)


def encode_state(observation: PolicyObservation, norm: StateNorm) -> np.ndarray:
    """Return shape (pattern_count, 9). Executed actions stay visible; labels do not."""
    if not isinstance(observation, PolicyObservation):
        raise TypeError("DQN state is built only from a PolicyObservation")
    width = observation.pattern_count
    executed = np.asarray(observation.executed_mask, dtype=np.float64)
    observed = executed.copy()
    compare_fail = np.zeros(width, dtype=np.float64)
    for index, value in enumerate(observation.compare_results):
        if value == "FAIL":
            compare_fail[index] = 1.0
        elif value not in (None, "PASS"):
            raise ValueError("compare result is not PASS, FAIL, or unrevealed")
    standardized = norm.apply(static_matrix(observation))
    standardized = np.where(np.isfinite(standardized), standardized, 0.0)
    pattern_id = np.arange(1, width + 1, dtype=np.float64) / float(width)
    step_fraction = float(observation.steps_taken) / float(width)
    fail_fraction = float(observation.compare_fail_count) / float(width)
    return np.column_stack(
        [
            executed,
            compare_fail,
            observed,
            standardized[:, 0],
            standardized[:, 1],
            standardized[:, 2],
            pattern_id,
            np.full(width, step_fraction, dtype=np.float64),
            np.full(width, fail_fraction, dtype=np.float64),
        ]
    )
