"""Adaptive scoring entry points.

The only Naive Bayes update is
``recommendation.phase4_engine.AdaptiveRecommendationEngine`` with method
``naive_bayes``. ``ForestNaiveBayesEngine`` delegates to that class.
``AdaptiveEngine`` remains an obsolete guard and still raises.
"""

from __future__ import annotations

import numpy as np

from features.current_die_features import CurrentDieState, PatternObservation
from features.historical_features import HistoricalKnowledge
from recommendation.phase4_engine import (
    METHOD_NAIVE_BAYES,
    AdaptiveRecommendationEngine,
)
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.phase4_state import AdaptiveDieState
from utils.errors import PhaseNotImplemented

# Scoring formula used by the Phase 6 agent. This is the Phase 4 engine.
CANONICAL_SCORING_ENGINE = "recommendation.phase4_engine.AdaptiveRecommendationEngine"


class ForestNaiveBayesEngine:
    """Naive Bayes likelihood-ratio update for a caller-supplied probability prior.

    The prior may be a clipped historical structured-failure rate or a
    random-forest probability. This class does not fit either one. Empty
    current-die state returns that prior. After a PASS or FAIL observation,
    the score is ``logit(prior) + likelihood ratio``. The ratio is the
    Laplace-smoothed table already built in Phase 4. This class does not
    implement a second formula.
    """

    def __init__(self, prior: np.ndarray, relationship: HistoryRelationship) -> None:
        self._engine = AdaptiveRecommendationEngine(
            np.asarray(prior, dtype=np.float64),
            relationship,
            METHOD_NAIVE_BAYES,
        )

    @property
    def prior(self) -> np.ndarray:
        return self._engine.prior

    @property
    def method(self) -> str:
        return METHOD_NAIVE_BAYES

    def rank(self, state: AdaptiveDieState) -> list[int]:
        return self._engine.recommend(state)

    def probabilities(self, state: AdaptiveDieState) -> np.ndarray:
        return self._engine.scores(state)

    def evidence(self, state: AdaptiveDieState, pattern_id: int) -> str:
        return self._engine.evidence_summary(state, pattern_id)


class AdaptiveEngine:
    """Obsolete guard. Not the adaptive path.

    The canonical adaptive implementation is
    ``recommendation.phase4_engine.AdaptiveRecommendationEngine``.
    Phase 6 calls it through ``ForestNaiveBayesEngine``.
    This class still raises ``PhaseNotImplemented`` so older callers do not
    silently receive a second scoring implementation.
    """

    def score(
        self,
        historical: HistoricalKnowledge,
        current: CurrentDieState,
        pattern_id: int,
    ) -> float:
        raise PhaseNotImplemented(5, "Adaptive pattern scoring")

    def update_and_rerank(
        self,
        historical: HistoricalKnowledge,
        current: CurrentDieState,
        observation: PatternObservation,
        remaining_pattern_ids: list[int],
    ) -> list[tuple[int, float]]:
        raise PhaseNotImplemented(5, "Adaptive re-ranking")
