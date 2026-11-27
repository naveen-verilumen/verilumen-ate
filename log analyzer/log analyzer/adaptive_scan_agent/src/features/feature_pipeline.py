"""Phase 2 feature assembly. Not implemented in Phase 1."""

from utils.errors import PhaseNotImplemented


class FeaturePipeline:
    """Joins historical knowledge with current-die evidence.

    The pipeline must keep three groups separate: raw observed results,
    features available before a pattern executes, and results already
    observed on the current die.
    """

    def build_row(self, pattern_id: int) -> dict[str, float]:
        raise PhaseNotImplemented(2, "Feature pipeline")
