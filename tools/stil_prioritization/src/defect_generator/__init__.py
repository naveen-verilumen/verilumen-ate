"""Synthetic Die and Defect Generator package (M2)."""

from .config import DefectGeneratorConfig, DefectTypeSpec
from .generator import DieDefectProfile, SyntheticDefectGenerator
from .validator import DefectValidationResult, validate_defect_ground_truth

__all__ = [
    "DefectGeneratorConfig",
    "DefectTypeSpec",
    "DieDefectProfile",
    "SyntheticDefectGenerator",
    "DefectValidationResult",
    "validate_defect_ground_truth",
]
