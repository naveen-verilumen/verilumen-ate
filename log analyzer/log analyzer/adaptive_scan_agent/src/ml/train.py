"""Phase 3 training. Not implemented in Phase 1."""

from utils.errors import PhaseNotImplemented


def train_baseline() -> None:
    """Train the initial logistic-regression probability model.

    Later phases may compare random forest or gradient boosting. The model
    must emit predicted failure probabilities, not guaranteed failures.
    """

    raise PhaseNotImplemented(3, "Model training")
