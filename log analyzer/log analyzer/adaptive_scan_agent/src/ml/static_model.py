"""Initial static failure-probability model.

This model scores a pattern from historical features only. Current-die
execution state is accepted by a separate method so a later adaptive phase
can pass it through, but that method is not implemented here.
"""

from __future__ import annotations

from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from utils.errors import PhaseNotImplemented

RANDOM_SEED = 42
DECISION_THRESHOLD = 0.5


def logistic_pipeline() -> Pipeline:
    """Scaled logistic regression. Class weight matches the 8.75% positive rate."""
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
            (
                "clf",
                LogisticRegression(
                    class_weight="balanced",
                    max_iter=2000,
                    random_state=RANDOM_SEED,
                    solver="lbfgs",
                ),
            ),
        ]
    )


class InitialStaticModel:
    """Fold model that emits P(structured_pattern_failure)."""

    def __init__(self, pipeline: Pipeline, feature_columns: tuple[str, ...]) -> None:
        self.pipeline = pipeline
        self.feature_columns = feature_columns

    def predict_initial(self, features) -> list[float]:
        """Probability for each row. ``features`` is the approved historical matrix."""
        probabilities = self.pipeline.predict_proba(features)[:, 1]
        return [float(value) for value in probabilities]

    def predict_with_current_die_state(self, features, current_die_state) -> list[float]:
        """Obsolete guard. The static model does not read current-die state.

        Adaptive re-ranking is ``AdaptiveRecommendationEngine`` in
        ``recommendation.phase4_engine``. This method still raises so a static
        probability cannot silently consume current-die observations.
        """
        raise PhaseNotImplemented(
            4,
            "Adaptive re-ranking from current-die observations",
        )
