"""Configuration for M2 Synthetic Die and Defect Generator."""

from dataclasses import dataclass, field
from typing import Dict, Tuple


@dataclass(frozen=True)
class DefectTypeSpec:
    """Defines a synthetic defect type and its pattern sensitivities."""

    name: str
    weight: float
    sensitive_pattern_types: Tuple[str, ...]
    detection_probability: float
    target_pins: Tuple[str, ...]


DEFAULT_DEFECT_SPECS: Dict[str, DefectTypeSpec] = {
    "STUCK_AT": DefectTypeSpec(
        name="STUCK_AT",
        weight=0.40,
        sensitive_pattern_types=("STUCK_AT",),
        detection_probability=0.12,
        target_pins=("SCAN_OUT_0", "SCAN_OUT_2"),
    ),
    "TRANSITION": DefectTypeSpec(
        name="TRANSITION",
        weight=0.40,
        sensitive_pattern_types=("TRANSITION",),
        detection_probability=0.12,
        target_pins=("SCAN_OUT_0", "SCAN_OUT_2"),
    ),
    "MULTIPLE": DefectTypeSpec(
        name="MULTIPLE",
        weight=0.20,
        sensitive_pattern_types=("STUCK_AT", "TRANSITION"),
        detection_probability=0.18,
        target_pins=("SCAN_OUT_0", "SCAN_OUT_2"),
    ),
}


@dataclass(frozen=True)
class DefectGeneratorConfig:
    """Top-level configuration for die and defect generation."""

    seed: int = 42
    pass_dies: int = 20
    fail_dies: int = 30
    affected_stil_count_range: Tuple[int, int] = (2, 5)
    defect_specs: Dict[str, DefectTypeSpec] = field(
        default_factory=lambda: dict(DEFAULT_DEFECT_SPECS)
    )
    dataset_root: str = "dataset"
    ground_truth_filename: str = "defect_ground_truth.json"

    @property
    def total_dies(self) -> int:
        return self.pass_dies + self.fail_dies

    def validate(self) -> None:
        if self.pass_dies < 0 or self.fail_dies < 0:
            raise ValueError("pass_dies and fail_dies must be non-negative")
        if self.total_dies == 0:
            raise ValueError("total_dies must be positive")
        if not self.defect_specs:
            raise ValueError("defect_specs must not be empty")
        total_weight = sum(spec.weight for spec in self.defect_specs.values())
        if total_weight <= 0:
            raise ValueError("Sum of defect_specs weights must be positive")
