"""Phase 2 pattern descriptors. Not computed in Phase 1."""

from utils.errors import PhaseNotImplemented


class PatternFeatureBuilder:
    """Builds pre-execution descriptors for one pattern.

    The builder must not read that pattern's observed PASS/FAIL result.
    """

    def build(self, pattern_id: int) -> dict[str, float]:
        raise PhaseNotImplemented(2, "Pattern feature generation")
