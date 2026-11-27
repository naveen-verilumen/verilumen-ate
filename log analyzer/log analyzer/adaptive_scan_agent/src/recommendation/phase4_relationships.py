"""Historical pattern relationships used by the adaptive update.

Two statistics are estimated from history dies only:

1. Naive Bayes likelihood ratio. For candidate pattern i and observed pattern j,
   Laplace-smoothed P(compare outcome of j | structured label of i).
2. Bayesian model average. Each history die is a hypothesis. Its weight is the
   likelihood of the revealed compare outcomes, and the prediction for pattern i
   is the posterior-weighted structured label of i on those dies.

Neither statistic is a physical cause. Both exclude the die being scored.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

LAPLACE_ALPHA = 1.0
BMA_MISMATCH_PROBABILITY = 0.1
PROBABILITY_CLIP = 1e-4

SECOND_STAGE_FEATURES = (
    "logit_pre_execution_score",
    "naive_bayes_llr",
    "logit_history_bma",
    "historical_vector_overlap",
    "patterns_already_executed",
    "current_die_observed_compare_failure_rate",
)


def logit(probabilities: np.ndarray) -> np.ndarray:
    clipped = np.clip(np.asarray(probabilities, dtype=np.float64), PROBABILITY_CLIP, 1.0 - PROBABILITY_CLIP)
    return np.log(clipped / (1.0 - clipped))


def sigmoid(values: np.ndarray) -> np.ndarray:
    clipped = np.clip(np.asarray(values, dtype=np.float64), -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-clipped))


def build_likelihood_ratios(
    structured_labels: np.ndarray,
    compare_fail: np.ndarray,
    alpha: float = LAPLACE_ALPHA,
) -> tuple[np.ndarray, np.ndarray]:
    """Return LLR tables indexed ``[observed pattern, candidate pattern]``.

    ``compare_fail`` is 1 when that history pattern had at least one FAIL compare.
    """
    labels = np.asarray(structured_labels, dtype=np.float64)
    observed = np.asarray(compare_fail, dtype=np.float64)
    if labels.shape != observed.shape:
        raise ValueError("labels and compare outcomes must have the same shape")
    if labels.ndim != 2 or labels.shape[0] == 0:
        raise ValueError("relationship tables need at least one history die")
    positives = labels.sum(axis=0)
    negatives = labels.shape[0] - positives
    joint_fail_and_positive = observed.T @ labels
    fail_and_negative = observed.sum(axis=0)[:, None] - joint_fail_and_positive
    probability_fail_given_positive = (joint_fail_and_positive + alpha) / (positives + 2.0 * alpha)
    probability_fail_given_negative = (fail_and_negative + alpha) / (negatives + 2.0 * alpha)
    probability_fail_given_positive = np.clip(probability_fail_given_positive, 1e-6, 1.0 - 1e-6)
    probability_fail_given_negative = np.clip(probability_fail_given_negative, 1e-6, 1.0 - 1e-6)
    llr_fail = np.log(probability_fail_given_positive / probability_fail_given_negative)
    llr_pass = np.log((1.0 - probability_fail_given_positive) / (1.0 - probability_fail_given_negative))
    return llr_fail, llr_pass


def structured_vector_union(structured_labels: np.ndarray, vector_masks: np.ndarray) -> np.ndarray:
    """OR of log-vector bits on history dies where that pattern is a structured failure."""
    labels = np.asarray(structured_labels)
    masks = np.asarray(vector_masks)
    union = np.zeros(labels.shape[1], dtype=np.uint32)
    for row in range(labels.shape[0]):
        hit = labels[row].astype(bool)
        union[hit] |= masks[row, hit]
    return union


def vector_overlap(union: np.ndarray, observed_bits: int) -> np.ndarray:
    """Share of a pattern's historical structured-hit vector bits seen on this die."""
    if int(observed_bits) == 0:
        return np.zeros(union.shape[0], dtype=np.float64)
    intersection = np.bitwise_count(np.bitwise_and(union, np.uint32(observed_bits)))
    base = np.bitwise_count(union)
    overlap = np.zeros(union.shape[0], dtype=np.float64)
    present = base > 0
    overlap[present] = intersection[present] / base[present]
    return overlap


@dataclass
class HistoryRelationship:
    """Relationship tables for one allowed history set."""

    llr_fail: np.ndarray
    llr_pass: np.ndarray
    structured_labels: np.ndarray
    compare_fail: np.ndarray
    vector_union: np.ndarray
    base_rate: np.ndarray
    mismatch_probability: float = BMA_MISMATCH_PROBABILITY

    @classmethod
    def from_history(
        cls,
        structured_labels: np.ndarray,
        compare_fail: np.ndarray,
        vector_masks: np.ndarray,
    ) -> "HistoryRelationship":
        labels = np.asarray(structured_labels)
        observed = np.asarray(compare_fail).astype(np.uint8)
        llr_fail, llr_pass = build_likelihood_ratios(labels, observed)
        return cls(
            llr_fail=llr_fail,
            llr_pass=llr_pass,
            structured_labels=labels.astype(np.float64),
            compare_fail=observed.astype(np.float64),
            vector_union=structured_vector_union(labels, vector_masks),
            base_rate=labels.mean(axis=0).astype(np.float64),
        )

    def evidence(self, obs_fail: np.ndarray, obs_pass: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Naive Bayes LLR and Bayesian model-average P(structured failure)."""
        fail = np.asarray(obs_fail, dtype=np.float64)
        passed = np.asarray(obs_pass, dtype=np.float64)
        llr = self.llr_fail.T @ fail + self.llr_pass.T @ passed
        if not np.any(fail) and not np.any(passed):
            return llr, self.base_rate.copy()
        log_match = np.log(1.0 - self.mismatch_probability)
        log_miss = np.log(self.mismatch_probability)
        log_fail = np.where(self.compare_fail > 0, log_match, log_miss)
        log_pass = np.where(self.compare_fail > 0, log_miss, log_match)
        loglik = log_fail @ fail + log_pass @ passed
        loglik -= loglik.max()
        weight = np.exp(loglik)
        weight /= weight.sum()
        bma = weight @ self.structured_labels
        return llr, bma

    def feature_matrix(
        self,
        pre_execution_score: np.ndarray,
        obs_fail: np.ndarray,
        obs_pass: np.ndarray,
        observed_vector_bits: int,
        compare_failure_rate: float,
    ) -> np.ndarray:
        llr, bma = self.evidence(obs_fail, obs_pass)
        executed = float(np.asarray(obs_fail).sum() + np.asarray(obs_pass).sum())
        overlap = vector_overlap(self.vector_union, observed_vector_bits)
        columns = [
            logit(np.asarray(pre_execution_score, dtype=np.float64)),
            llr,
            logit(bma),
            overlap,
            np.full(llr.shape[0], executed, dtype=np.float64),
            np.full(llr.shape[0], float(compare_failure_rate), dtype=np.float64),
        ]
        return np.column_stack(columns)

    def naive_bayes_probability(self, prior: np.ndarray, obs_fail: np.ndarray, obs_pass: np.ndarray) -> np.ndarray:
        llr, _bma = self.evidence(obs_fail, obs_pass)
        return sigmoid(logit(prior) + llr)
