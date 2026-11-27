"""Phase 4 recommendation. Not implemented in Phase 1."""

from utils.errors import PhaseNotImplemented


class RecommendationEngine:
    """Recommends the next scan patterns from predicted failure probabilities.

    A recommendation is an ordered list of patterns to run first. It is not
    a claim that those patterns are guaranteed to fail.
    """

    def recommend(self, remaining_pattern_ids: list[int]) -> list[int]:
        raise PhaseNotImplemented(4, "Pattern recommendation")
