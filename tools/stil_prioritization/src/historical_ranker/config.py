"""Configuration for M6 Historical Failure Analysis and Ranking."""

from dataclasses import dataclass


@dataclass(frozen=True)
class HistoricalRankerConfig:
    """Configurable Beta/Laplace smoothing parameters."""

    alpha: float = 1.0
    beta: float = 1.0

    def validate(self) -> None:
        if self.alpha <= 0 or self.beta <= 0:
            raise ValueError("alpha and beta must be positive")
