"""One die, one episode. Private labels stay off the policy observation.

Python name privacy is not a sandbox. The boundary is the type passed to the
policy: ``PolicyObservation`` is a frozen value object, and ``RidgeBandit.act``
does not accept this environment.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from rl.reward import RewardConfig

ALLOWED_OBSERVATION_FIELDS = (
    "executed_mask",
    "compare_results",
    "remaining_pattern_ids",
    "rf_scores",
    "historical_count",
    "historical_rate",
    "same_lot_count",
    "same_lot_rate",
    "steps_taken",
    "compare_fail_count",
    "mean_rf_score_of_compare_fails",
    "mean_historical_rate_of_compare_fails",
)


@dataclass(frozen=True)
class PolicyObservation:
    """Everything the policy may read at a decision. There is no reward field."""

    executed_mask: tuple[int, ...]
    compare_results: tuple[str | None, ...]
    remaining_pattern_ids: tuple[int, ...]
    rf_scores: tuple[float, ...]
    historical_count: tuple[float, ...]
    historical_rate: tuple[float, ...]
    same_lot_count: tuple[float, ...]
    same_lot_rate: tuple[float, ...]
    steps_taken: int
    compare_fail_count: int
    mean_rf_score_of_compare_fails: float
    mean_historical_rate_of_compare_fails: float

    def __post_init__(self) -> None:
        width = len(self.executed_mask)
        rows = (
            self.compare_results,
            self.rf_scores,
            self.historical_count,
            self.historical_rate,
            self.same_lot_count,
            self.same_lot_rate,
        )
        if width < 1 or any(len(row) != width for row in rows):
            raise ValueError("observation rows must share one pattern width")
        if any(bit not in (0, 1) for bit in self.executed_mask):
            raise ValueError("executed mask must be 0 or 1")
        if any(value not in (None, "PASS", "FAIL") for value in self.compare_results):
            raise ValueError("compare results must be PASS, FAIL, or unrevealed")
        remaining = tuple(index + 1 for index, bit in enumerate(self.executed_mask) if bit == 0)
        if self.remaining_pattern_ids != remaining:
            raise ValueError("remaining ids must be the unexecuted pattern ids")
        revealed = [value is not None for value in self.compare_results]
        if revealed != [bit == 1 for bit in self.executed_mask]:
            raise ValueError("a compare result is visible only after that pattern is executed")
        fails = [index for index, value in enumerate(self.compare_results) if value == "FAIL"]
        if self.steps_taken != sum(self.executed_mask) or self.compare_fail_count != len(fails):
            raise ValueError("step and compare-FAIL counts do not match the revealed results")

    @property
    def pattern_count(self) -> int:
        return len(self.executed_mask)


@dataclass(frozen=True)
class StepResult:
    """Trainer-facing result. ``act`` does not take this object."""

    observation: PolicyObservation
    pattern_id: int
    compare_result: str
    reward: float
    done: bool


def _copy_vector(values, width: int, name: str) -> np.ndarray:
    array = np.array(values, dtype=np.float64, copy=True)
    if array.shape != (width,):
        raise ValueError(f"{name} must have one value per pattern")
    return array


class ScanEpisode:
    """Sequential execution of one die.

    ``structured_labels`` is copied into a private array and is read only
    inside ``step``, after the action is checked. Compare outcomes for
    patterns that have not been selected stay off the observation.
    """

    def __init__(
        self,
        compare_fail,
        structured_labels,
        rf_scores,
        historical_count,
        historical_rate,
        same_lot_count,
        same_lot_rate,
        reward: RewardConfig,
    ) -> None:
        labels = np.array(structured_labels, dtype=np.int8, copy=True)
        if labels.ndim != 1 or labels.shape[0] < 1:
            raise ValueError("structured labels must be one value per pattern")
        if not np.isin(labels, (0, 1)).all():
            raise ValueError("structured labels must be 0 or 1")
        width = int(labels.shape[0])
        fails = np.array(compare_fail, dtype=bool, copy=True)
        if fails.shape != (width,):
            raise ValueError("compare outcomes must be one value per pattern")
        self._structured = labels
        self._compare_fail = fails
        self._rf_scores = _copy_vector(rf_scores, width, "rf_scores")
        self._historical_count = _copy_vector(historical_count, width, "historical_count")
        self._historical_rate = _copy_vector(historical_rate, width, "historical_rate")
        self._same_lot_count = _copy_vector(same_lot_count, width, "same_lot_count")
        self._same_lot_rate = _copy_vector(same_lot_rate, width, "same_lot_rate")
        self._reward = reward
        self._executed = np.zeros(width, dtype=bool)
        self._revealed: list[str | None] = [None] * width
        self._static_rows = (
            tuple(float(value) for value in self._rf_scores),
            tuple(float(value) for value in self._historical_count),
            tuple(float(value) for value in self._historical_rate),
            tuple(float(value) for value in self._same_lot_count),
            tuple(float(value) for value in self._same_lot_rate),
        )

    @property
    def pattern_count(self) -> int:
        return int(self._executed.shape[0])

    @property
    def done(self) -> bool:
        return bool(self._executed.all())

    def legal_actions(self) -> tuple[int, ...]:
        return tuple(int(index) + 1 for index in np.flatnonzero(~self._executed))

    def observation(self) -> PolicyObservation:
        fails = [index for index, value in enumerate(self._revealed) if value == "FAIL"]
        if fails:
            mean_rf = float(np.mean(self._rf_scores[fails]))
            rates = self._historical_rate[fails]
            finite = rates[np.isfinite(rates)]
            mean_rate = float(np.mean(finite)) if finite.size else 0.0
        else:
            mean_rf = 0.0
            mean_rate = 0.0
        mask = tuple(int(bit) for bit in self._executed)
        rf_scores, historical_count, historical_rate, same_lot_count, same_lot_rate = self._static_rows
        return PolicyObservation(
            executed_mask=mask,
            compare_results=tuple(self._revealed),
            remaining_pattern_ids=self.legal_actions(),
            rf_scores=rf_scores,
            historical_count=historical_count,
            historical_rate=historical_rate,
            same_lot_count=same_lot_count,
            same_lot_rate=same_lot_rate,
            steps_taken=int(self._executed.sum()),
            compare_fail_count=len(fails),
            mean_rf_score_of_compare_fails=mean_rf,
            mean_historical_rate_of_compare_fails=mean_rate,
        )

    def step(self, pattern_id: int) -> StepResult:
        slot = self._slot(pattern_id)
        if self._executed[slot]:
            raise ValueError(f"pattern {pattern_id} was already executed")
        self._executed[slot] = True
        compare = "FAIL" if bool(self._compare_fail[slot]) else "PASS"
        self._revealed[slot] = compare
        reward = self._reward.immediate(int(self._structured[slot]))
        return StepResult(
            observation=self.observation(),
            pattern_id=int(pattern_id),
            compare_result=compare,
            reward=reward,
            done=self.done,
        )

    def _slot(self, pattern_id: int) -> int:
        slot = int(pattern_id) - 1
        if slot < 0 or slot >= self.pattern_count:
            raise ValueError(f"pattern {pattern_id} is outside 1..{self.pattern_count}")
        return slot
