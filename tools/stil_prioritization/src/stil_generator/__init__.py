"""Synthetic STIL Pattern Generator package (M1).

Generates synthetic STIL files for die-level prioritization benchmarking.
Explicitly synthetic; does not claim ATE/tester compatibility.
"""

from .config import PatternTypeSpec, StilGeneratorConfig
from .generator import GeneratedPattern, GeneratedStilFile, SyntheticStilGenerator
from .validator import ValidationResult, validate_die_stil_directory

__all__ = [
    "PatternTypeSpec",
    "StilGeneratorConfig",
    "GeneratedPattern",
    "GeneratedStilFile",
    "SyntheticStilGenerator",
    "ValidationResult",
    "validate_die_stil_directory",
]
