"""Configuration definitions for the Synthetic STIL Pattern Generator."""

from dataclasses import dataclass, field
from typing import Dict, Tuple


@dataclass(frozen=True)
class PatternTypeSpec:
    """Configuration for a synthetic pattern type."""

    name: str
    prefix: str
    vector_range: Tuple[int, int]
    cycle_per_vector_range: Tuple[float, float]
    target_pins: Tuple[str, ...]


DEFAULT_PATTERN_TYPES: Tuple[PatternTypeSpec, ...] = (
    PatternTypeSpec(
        name="STUCK_AT",
        prefix="pat_synth_sa",
        vector_range=(1000, 25000),
        cycle_per_vector_range=(4.0, 6.0),
        target_pins=("SCAN_OUT_0", "SCAN_OUT_2"),
    ),
    PatternTypeSpec(
        name="TRANSITION",
        prefix="pat_synth_tr",
        vector_range=(5000, 80000),
        cycle_per_vector_range=(5.0, 6.5),
        target_pins=("SCAN_OUT_0", "SCAN_OUT_2"),
    ),
)


@dataclass(frozen=True)
class StilGeneratorConfig:
    """Top-level configuration for synthetic STIL generation per die."""

    seed: int = 42
    files_per_die: int = 10
    patterns_per_file: int = 200
    pattern_types: Tuple[PatternTypeSpec, ...] = DEFAULT_PATTERN_TYPES
    observed_pins: Tuple[str, ...] = ("VDD_CORE", "SCAN_IN_0", "SCAN_OUT_0", "SCAN_OUT_2")
    dataset_root: str = "dataset"

    @property
    def patterns_per_die(self) -> int:
        return self.files_per_die * self.patterns_per_file

    def validate(self) -> None:
        if self.files_per_die <= 0:
            raise ValueError("files_per_die must be positive")
        if self.patterns_per_file <= 0:
            raise ValueError("patterns_per_file must be positive")
        if not self.pattern_types:
            raise ValueError("pattern_types must not be empty")
        if self.patterns_per_file % len(self.pattern_types) != 0:
            raise ValueError(
                f"patterns_per_file ({self.patterns_per_file}) must be divisible by "
                f"number of pattern_types ({len(self.pattern_types)}) for balanced distribution"
            )
