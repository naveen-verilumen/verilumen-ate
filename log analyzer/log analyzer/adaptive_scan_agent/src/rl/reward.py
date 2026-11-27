"""Immediate reward for one executed pattern.

The episode return of a full pass does not depend on order: every pattern is
executed once, so the sum is ``hit_weight * (structured failures on the die)
- step_cost * pattern_count``. The learner uses the per-step reward, which
does depend on which pattern was chosen. Compare PASS/FAIL is not the target.
"""

from __future__ import annotations

from dataclasses import dataclass


PRIMARY_HIT_WEIGHT = 1.0
PRIMARY_STEP_COST = 0.01
SENSITIVITY_STEP_COSTS = (0.0, 0.01, 0.05)


@dataclass(frozen=True)
class RewardConfig:
    """Preregistered weights. Sensitivity may change ``step_cost`` only."""

    hit_weight: float = PRIMARY_HIT_WEIGHT
    step_cost: float = PRIMARY_STEP_COST

    def __post_init__(self) -> None:
        if self.hit_weight < 0 or self.step_cost < 0:
            raise ValueError("reward weights must be non-negative")

    def immediate(self, structured_label: int) -> float:
        label = int(structured_label)
        if label not in (0, 1):
            raise ValueError("structured label must be 0 or 1")
        return float(self.hit_weight) * label - float(self.step_cost)


PRIMARY_REWARD = RewardConfig()
