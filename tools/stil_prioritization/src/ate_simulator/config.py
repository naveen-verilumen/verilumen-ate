"""Configuration for M3 Synthetic ATE Execution Simulator."""

from dataclasses import dataclass, field
from typing import Dict


DEFAULT_PIN_CHANNELS: Dict[str, str] = {
    "VDD_CORE": "101.0",
    "SCAN_IN_0": "104.0",
    "SCAN_OUT_0": "105.0",
    "SCAN_OUT_2": "107.0",
}


@dataclass(frozen=True)
class AteSimulatorConfig:
    """Configuration for synthetic ATE pattern execution."""

    seed: int = 42
    execution_mode: str = "CHARACTERIZATION"  # "CHARACTERIZATION" | "PRODUCTION"
    pin_channels: Dict[str, str] = field(default_factory=lambda: dict(DEFAULT_PIN_CHANNELS))
    default_repeat: int = 1
    time_per_pattern_s: float = 0.00017
    dataset_root: str = "dataset"

    def validate(self) -> None:
        if self.execution_mode not in ("CHARACTERIZATION", "PRODUCTION"):
            raise ValueError(f"Invalid execution_mode: {self.execution_mode}")
        if self.default_repeat < 1:
            raise ValueError("default_repeat must be >= 1")
        if self.time_per_pattern_s <= 0:
            raise ValueError("time_per_pattern_s must be positive")
