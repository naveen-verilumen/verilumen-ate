"""Phase 4 ranking. Not implemented in Phase 1."""

from utils.errors import PhaseNotImplemented


class PatternRanker:
    """Orders unexecuted patterns by predicted failure probability."""

    def rank(self, pattern_ids: list[int]) -> list[tuple[int, float, int]]:
        raise PhaseNotImplemented(4, "Pattern ranking")
