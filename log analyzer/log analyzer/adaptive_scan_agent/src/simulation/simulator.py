"""Phase 6 simulator. Not implemented in Phase 1.

The simulator is the only component allowed to reveal a hidden pattern
result. Prediction and recommendation code must not receive the oracle.
"""

from features.current_die_features import PatternObservation
from utils.errors import PhaseNotImplemented


class ResultOracle:
    """Evaluation-only view of known pattern results."""

    def reveal(self, pattern_id: int) -> PatternObservation:
        raise PhaseNotImplemented(6, "Result oracle")


class ScanSimulator:
    def execute(self, pattern_id: int) -> PatternObservation:
        raise PhaseNotImplemented(6, "Scan simulation")
