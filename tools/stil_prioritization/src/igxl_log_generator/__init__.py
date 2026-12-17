"""Synthetic IG-XL Datalog Generator package (M4)."""

from .config import IgxlLogConfig
from .renderer import SyntheticIgxlLogRenderer
from .validator import LogValidationResult, validate_log_directory

__all__ = [
    "IgxlLogConfig",
    "SyntheticIgxlLogRenderer",
    "LogValidationResult",
    "validate_log_directory",
]
