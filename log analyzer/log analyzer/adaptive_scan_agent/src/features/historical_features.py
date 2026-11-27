"""Phase 2 historical knowledge. Not computed in Phase 1."""

from utils.errors import PhaseNotImplemented


class HistoricalKnowledge:
    """Statistics learned only from dies that are already finished.

    A feature for pattern P on die D may use other dies. It must not use the
    observed result of pattern P on die D.
    """

    def failure_frequency(self, pattern_id: int) -> float:
        raise PhaseNotImplemented(2, "Historical pattern features")
