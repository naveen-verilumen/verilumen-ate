"""Phase 6 policy comparison. Not implemented in Phase 1."""

from utils.errors import PhaseNotImplemented


class PolicyEvaluation:
    """Compares sequential, random, static ML, and adaptive ML orderings.

    The product metric is how many patterns must be executed to discover a
    given share of the observed failures.
    """

    def compare(self) -> dict[str, float]:
        raise PhaseNotImplemented(6, "Policy evaluation")
