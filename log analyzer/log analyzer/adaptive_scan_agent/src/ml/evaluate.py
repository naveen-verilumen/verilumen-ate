"""Phase 3 and Phase 6 evaluation metrics. Not implemented in Phase 1."""

from utils.errors import PhaseNotImplemented


def evaluate_model() -> dict[str, float]:
    raise PhaseNotImplemented(3, "Model evaluation")
