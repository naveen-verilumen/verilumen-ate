"""Adaptive scores for patterns that have not been executed.

Empty current-die state returns the static prior, so the first ranking is the
static ML ranking. After a reveal, scores are recomputed. Removing an executed
id from a frozen list is a separate, non-adaptive baseline.
"""

from __future__ import annotations

import numpy as np

from recommendation.phase4_relationships import HistoryRelationship, logit, sigmoid
from recommendation.phase4_state import AdaptiveDieState

METHOD_STATIC = "static"
METHOD_NAIVE_BAYES = "naive_bayes"
METHOD_SECOND_STAGE = "second_stage"

# Single adaptive path. Older stubs remain unimplemented on purpose.
CANONICAL_ADAPTIVE_ENGINE = "recommendation.phase4_engine.AdaptiveRecommendationEngine"


def rank_patterns(scores: np.ndarray, pattern_ids: list[int]) -> list[int]:
    """Highest score is rank 1. Ties break toward the smaller pattern id."""
    if not pattern_ids:
        return []
    ids = np.asarray(pattern_ids, dtype=int)
    values = np.asarray(scores, dtype=np.float64)[ids - 1]
    order = np.lexsort((ids, -values))
    return [int(ids[index]) for index in order]


class AdaptiveRecommendationEngine:
    """Scores unexecuted patterns from a static prior plus current-die evidence."""

    def __init__(
        self,
        prior: np.ndarray,
        relationship: HistoryRelationship,
        method: str,
        second_stage=None,
    ) -> None:
        if method not in {METHOD_STATIC, METHOD_NAIVE_BAYES, METHOD_SECOND_STAGE}:
            raise ValueError(method)
        if method == METHOD_SECOND_STAGE and second_stage is None:
            raise ValueError("second-stage scoring needs a fitted model")
        self.prior = np.asarray(prior, dtype=np.float64)
        self.relationship = relationship
        self.method = method
        self.second_stage = second_stage

    def ranking_values(self, state: AdaptiveDieState) -> np.ndarray:
        """Values used to order patterns. Higher is recommended sooner.

        Naive Bayes uses the log-odds. A sigmoid would turn large evidence
        totals into identical probabilities and hide the order.
        """
        if self.prior.shape != (state.pattern_count,):
            raise ValueError("prior length does not match the die pattern count")
        if state.number_executed == 0 or self.method == METHOD_STATIC:
            return self.prior.copy()
        obs_fail, obs_pass, vector_bits = state.observation_counts()
        if self.method == METHOD_NAIVE_BAYES:
            llr, _bma = self.relationship.evidence(obs_fail, obs_pass)
            return logit(self.prior) + llr
        features = self._features(state, obs_fail, obs_pass, vector_bits)
        decision = self.second_stage.decision_function(features)
        return np.asarray(decision, dtype=np.float64)

    def scores(self, state: AdaptiveDieState) -> np.ndarray:
        """Posterior or prior probabilities in ``[0, 1]``."""
        if state.number_executed == 0 or self.method == METHOD_STATIC:
            probabilities = np.clip(self.prior, 0.0, 1.0)
            return np.asarray(probabilities, dtype=np.float64)
        if self.method == METHOD_NAIVE_BAYES:
            return sigmoid(self.ranking_values(state))
        obs_fail, obs_pass, vector_bits = state.observation_counts()
        features = self._features(state, obs_fail, obs_pass, vector_bits)
        probabilities = self.second_stage.predict_proba(features)
        classes = [int(label) for label in self.second_stage.named_steps["clf"].classes_]
        if 1 not in classes:
            return np.zeros(state.pattern_count, dtype=np.float64)
        return np.asarray(probabilities[:, classes.index(1)], dtype=np.float64)

    def _features(self, state, obs_fail, obs_pass, vector_bits):
        return self.relationship.feature_matrix(
            self.prior,
            obs_fail,
            obs_pass,
            vector_bits,
            state.observed_compare_failure_rate,
        )

    def recommend(self, state: AdaptiveDieState) -> list[int]:
        return rank_patterns(self.ranking_values(state), state.unexecuted_patterns)

    def evidence_summary(self, state: AdaptiveDieState, pattern_id: int) -> str:
        if state.number_executed == 0:
            return "no current-die observations; score is the static prior"
        obs_fail, obs_pass, vector_bits = state.observation_counts()
        llr, bma = self.relationship.evidence(obs_fail, obs_pass)
        slot = pattern_id - 1
        overlap = self.relationship.feature_matrix(
            self.prior,
            obs_fail,
            obs_pass,
            vector_bits,
            state.observed_compare_failure_rate,
        )[slot, 3]
        return (
            f"naive_bayes_llr={llr[slot]:.4f}; "
            f"history_bma={bma[slot]:.4f}; "
            f"vector_overlap={overlap:.4f}; "
            f"executed={state.number_executed}; "
            f"compare_fail_patterns={state.number_observed_failures}; "
            f"compare_pass_patterns={state.number_observed_passes}"
        )


def remaining_rank_changes(
    ranking_before: list[int],
    ranking_after: list[int],
    executed_pattern: int,
) -> list[tuple[int, int, int, int]]:
    """Rank movement among patterns that are still unexecuted.

    Ranks are recomputed after the executed pattern is removed from both
    orders. A shift caused only by that removal has delta 0.
    """
    before = [pattern_id for pattern_id in ranking_before if pattern_id != executed_pattern]
    if before != [pattern_id for pattern_id in ranking_after]:
        # Order may differ; membership must still match.
        if set(before) != set(ranking_after):
            raise AssertionError("rank comparison mixed executed and unexecuted patterns")
    old_rank = {pattern_id: rank for rank, pattern_id in enumerate(before, start=1)}
    changes = []
    for new_rank, pattern_id in enumerate(ranking_after, start=1):
        previous = old_rank[pattern_id]
        changes.append((pattern_id, previous, new_rank, new_rank - previous))
    return changes
