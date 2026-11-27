"""Phase 3 probability prediction. Not implemented in Phase 1."""

from utils.errors import PhaseNotImplemented


class FailureProbabilityModel:
    """Estimates P(pattern fails). It must not read that pattern's result."""

    def predict_proba(self, pattern_id: int) -> float:
        raise PhaseNotImplemented(3, "Failure-probability prediction")
