"""Dashboard policy names. Each policy only chooses an existing prior.

The Naive Bayes update stays in AdaptivePatternAgent. These classes do not
score observations and do not fit a new model.
"""

from __future__ import annotations

from ml.phase3_data import Catalog
from recommendation.recommender import (
    AdaptiveHistory,
    forest_naive_bayes_history,
    frequency_naive_bayes_history,
)

ML_ADAPTIVE = "ml_adaptive"
FREQUENCY_ADAPTIVE = "frequency_adaptive"
DEFAULT_DASHBOARD_POLICY = ML_ADAPTIVE


class RecommendationPolicy:
    """Name, description, and the existing history builder for one prior."""

    name = ""
    display_name = ""
    description = ""

    def build_history(self, catalog: Catalog, *, holdout_index: int) -> AdaptiveHistory:
        raise NotImplementedError


class MLAdaptivePolicy(RecommendationPolicy):
    """Random-forest prior plus the existing Naive Bayes update."""

    name = ML_ADAPTIVE
    display_name = "ML Adaptive"
    description = "Random Forest historical model + adaptive Naive Bayes evidence"

    def build_history(self, catalog: Catalog, *, holdout_index: int) -> AdaptiveHistory:
        return forest_naive_bayes_history(catalog, holdout_index=holdout_index)


class FrequencyAdaptivePolicy(RecommendationPolicy):
    """Historical structured-failure frequency plus the existing Naive Bayes update."""

    name = FREQUENCY_ADAPTIVE
    display_name = "Frequency Adaptive"
    description = "Historical structured-failure frequency + adaptive Naive Bayes evidence"

    def build_history(self, catalog: Catalog, *, holdout_index: int) -> AdaptiveHistory:
        return frequency_naive_bayes_history(catalog, holdout_index=holdout_index)


DASHBOARD_POLICIES: dict[str, RecommendationPolicy] = {
    MLAdaptivePolicy.name: MLAdaptivePolicy(),
    FrequencyAdaptivePolicy.name: FrequencyAdaptivePolicy(),
}


def get_dashboard_policy(name: str) -> RecommendationPolicy:
    """Return a known dashboard policy. Unknown names raise ValueError."""
    policy = DASHBOARD_POLICIES.get(name)
    if policy is None:
        known = ", ".join(sorted(DASHBOARD_POLICIES))
        raise ValueError(f"unknown dashboard policy: {name}. Expected one of: {known}")
    return policy
