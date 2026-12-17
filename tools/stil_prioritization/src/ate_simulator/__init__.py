"""Synthetic ATE Execution Simulator package (M3)."""

from .config import AteSimulatorConfig
from .simulator import (
    DieExecutionResult,
    FailureEvidence,
    PatternExecutionResult,
    SyntheticAteSimulator,
)
from .validator import ExecutionValidationResult, validate_execution_results

__all__ = [
    "AteSimulatorConfig",
    "FailureEvidence",
    "PatternExecutionResult",
    "DieExecutionResult",
    "SyntheticAteSimulator",
    "ExecutionValidationResult",
    "validate_execution_results",
]
