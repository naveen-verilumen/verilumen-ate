"""Inference agent for one new die.

The default policy ranks by historical structured-failure frequency and then
applies the Phase 4 Naive Bayes update. The random-forest prior remains
available as a separate policy. Callers pass a revealed PASS/FAIL result.
They do not pass structured labels or future results.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ml.phase3_data import N_PATTERNS, Catalog, feature_columns, _write_history_block
from ml.phase3_eval import fit_predict, forest_pipeline, holdout_matrix, training_matrix
from recommendation.adaptive_engine import ForestNaiveBayesEngine
from recommendation.frequency_policy import (
    DEFAULT_POLICY,
    POLICIES,
    POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
    POLICY_RANDOM_FOREST_NAIVE_BAYES,
    clip_frequency_prior,
    frequency_sort_order,
    structured_failure_count_and_rate,
)
from recommendation.phase4_engine import rank_patterns
from recommendation.phase4_relationships import HistoryRelationship
from recommendation.state import AgentDieState


@dataclass(frozen=True)
class AdaptiveHistory:
    """Static prior and historical evidence prepared before the new die is tested.

    ``prior[i]`` is the probability for pattern id ``i + 1``. For
    ``historical_frequency_naive_bayes`` that probability is the clipped
    historical structured-failure rate. For ``random_forest_naive_bayes`` it
    is the random-forest probability. ``relationship`` is estimated from
    history dies only.
    """

    prior: np.ndarray
    relationship: HistoryRelationship
    policy: str = POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES
    structured_failure_count: np.ndarray | None = None
    structured_failure_rate: np.ndarray | None = None
    history_size: int | None = None

    def __post_init__(self) -> None:
        prior = np.asarray(self.prior, dtype=np.float64)
        if prior.ndim != 1 or prior.shape[0] < 1:
            raise ValueError("prior must be one probability per pattern")
        if self.policy not in POLICIES:
            raise ValueError(f"unknown scoring policy: {self.policy}")
        object.__setattr__(self, "prior", prior)
        for name in ("structured_failure_count", "structured_failure_rate"):
            value = getattr(self, name)
            if value is None:
                continue
            array = np.asarray(value, dtype=np.float64)
            if array.shape != prior.shape:
                raise ValueError(f"{name} must have one value per pattern")
            object.__setattr__(self, name, array)
        if self.history_size is not None and int(self.history_size) < 1:
            raise ValueError("history_size must be at least one die")
        if self.history_size is not None:
            object.__setattr__(self, "history_size", int(self.history_size))


@dataclass(frozen=True)
class PatternRecommendation:
    """One next-pattern recommendation. Rank 1 is the pattern to execute next."""

    pattern_id: int
    score: float
    rank: int
    number_executed: int
    number_remaining: int
    source: str
    top_patterns: tuple[tuple[int, float, int], ...]
    evidence: str
    observations: int


class AdaptivePatternAgent:
    """Recommend, observe PASS/FAIL, and re-rank the remaining patterns.

    ``ForestNaiveBayesEngine`` applies ``logit(prior) + likelihood ratio``.
    It does not choose the prior. ``policy`` names which prior is in
    ``history``. The default project policy is historical frequency plus
    Naive Bayes. Pass ``policy="random_forest_naive_bayes"`` only with a
    history built by ``forest_naive_bayes_history``.
    """

    def __init__(self, history: AdaptiveHistory, policy: str | None = None) -> None:
        if not isinstance(history, AdaptiveHistory):
            raise TypeError("history must be an AdaptiveHistory of a static prior and relationship tables")
        selected = history.policy if policy is None else policy
        if selected not in POLICIES:
            raise ValueError(f"unknown scoring policy: {selected}")
        if selected != history.policy:
            raise ValueError(f"history was prepared for {history.policy}, not {selected}")
        self.policy = selected
        self.history = history
        self._engine = ForestNaiveBayesEngine(history.prior, history.relationship)
        self.state: AgentDieState | None = None

    def start_new_die(self, die_id: str, lot_id: str | None = None) -> AgentDieState:
        self.state = AgentDieState(die_id, lot_id, pattern_count=int(self.history.prior.shape[0]))
        return self.state

    def recommend_next(self, top_n: int = 5) -> PatternRecommendation:
        state = self._require_state()
        if state.number_remaining == 0:
            raise ValueError("no unexecuted patterns remain")
        scoring = state.scoring_state()
        order = self._engine.rank(scoring)
        probabilities = self._engine.probabilities(scoring)
        chosen = order[0]
        source = "static_prior" if state.number_executed == 0 else "naive_bayes_update"
        limit = max(1, int(top_n))
        top = tuple(
            (pattern_id, float(probabilities[pattern_id - 1]), rank)
            for rank, pattern_id in enumerate(order[:limit], start=1)
        )
        return PatternRecommendation(
            pattern_id=chosen,
            score=float(probabilities[chosen - 1]),
            rank=1,
            number_executed=state.number_executed,
            number_remaining=state.number_remaining,
            source=source,
            top_patterns=top,
            evidence=self._engine.evidence(scoring, chosen),
            observations=state.number_executed,
        )

    def observe(self, pattern_id: int, result: str) -> None:
        """Record one external PASS/FAIL result and leave the next rank for recommend_next."""
        state = self._require_state()
        state.record_observation(pattern_id, result)
        # Recompute now so an invalid scoring state fails at the observation boundary.
        self._engine.probabilities(state.scoring_state())

    def _require_state(self) -> AgentDieState:
        if self.state is None:
            raise RuntimeError("start_new_die before requesting a recommendation")
        return self.state


def forest_naive_bayes_history(
    catalog: Catalog,
    *,
    holdout_index: int | None = None,
    history_indices: list[int] | None = None,
    lot_directory: str | None = None,
    include_same_lot: bool = True,
) -> AdaptiveHistory:
    """Fit the existing random-forest pipeline and build Phase 4 relationship tables.

    ``holdout_index`` is a catalog die excluded from both the forest training
    rows' target and the relationship tables. For a die that is not in the
    catalog, pass ``history_indices`` and, when the new die belongs to a known
    lot directory, ``lot_directory`` so same-lot features use only that history.
    The held-out die's structured labels are not training targets and are not
    written into the relationship tables.
    """
    if holdout_index is not None:
        if not 0 <= holdout_index < catalog.n_dies:
            raise ValueError("holdout_index is outside the catalog")
        history = [index for index in range(catalog.n_dies) if index != holdout_index]
        features, _holdout_labels = holdout_matrix(catalog, holdout_index, history, include_same_lot)
    else:
        history = list(range(catalog.n_dies) if history_indices is None else history_indices)
        if not history:
            raise ValueError("historical knowledge requires at least one history die")
        features = _features_for_unseen_die(catalog, history, lot_directory, include_same_lot)
    rows = np.asarray(history, dtype=int)
    relationship = _relationship_from_history(catalog, rows)
    train_x, train_y = training_matrix(catalog, history, include_same_lot)
    _pipeline, prior = fit_predict(forest_pipeline(), train_x, train_y, features)
    count, rate, history_size = _frequency_metadata(catalog, rows)
    return AdaptiveHistory(
        prior=prior,
        relationship=relationship,
        policy=POLICY_RANDOM_FOREST_NAIVE_BAYES,
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=history_size,
    )


def frequency_naive_bayes_history(
    catalog: Catalog,
    *,
    holdout_index: int | None = None,
    history_indices: list[int] | None = None,
) -> AdaptiveHistory:
    """Build a frequency prior and Phase 4 relationship tables from history dies.

    The prior probability is the historical structured-failure rate clipped
    to ``[PROBABILITY_CLIP, 1 - PROBABILITY_CLIP]``. The denominator is the
    number of dies in the history index. A held-out catalog die is omitted
    when ``holdout_index`` is set. Leave-one-lot-out passes ``history_indices``
    containing only the allowed lots.
    """
    history = _history_indices(catalog, holdout_index, history_indices)
    rows = np.asarray(history, dtype=int)
    count, rate = structured_failure_count_and_rate(catalog.label[rows])
    prior = clip_frequency_prior(rate)
    relationship = _relationship_from_history(catalog, rows)
    expected = frequency_sort_order(count, rate)
    ranked = rank_patterns(prior, list(range(1, prior.shape[0] + 1)))
    if expected != ranked:
        raise AssertionError("clipped frequency prior does not preserve historical frequency order")
    return AdaptiveHistory(
        prior=prior,
        relationship=relationship,
        policy=POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES,
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=len(history),
    )


def prepare_adaptive_history(
    catalog: Catalog,
    *,
    policy: str = DEFAULT_POLICY,
    holdout_index: int | None = None,
    history_indices: list[int] | None = None,
    lot_directory: str | None = None,
    include_same_lot: bool = True,
) -> AdaptiveHistory:
    """Prepare history for one scoring policy. The default is frequency plus Naive Bayes."""
    if policy == POLICY_HISTORICAL_FREQUENCY_NAIVE_BAYES:
        return frequency_naive_bayes_history(
            catalog,
            holdout_index=holdout_index,
            history_indices=history_indices,
        )
    if policy == POLICY_RANDOM_FOREST_NAIVE_BAYES:
        return forest_naive_bayes_history(
            catalog,
            holdout_index=holdout_index,
            history_indices=history_indices,
            lot_directory=lot_directory,
            include_same_lot=include_same_lot,
        )
    raise ValueError(f"unknown scoring policy: {policy}")


def _history_indices(
    catalog: Catalog,
    holdout_index: int | None,
    history_indices: list[int] | None,
) -> list[int]:
    if holdout_index is not None:
        if not 0 <= holdout_index < catalog.n_dies:
            raise ValueError("holdout_index is outside the catalog")
        return [index for index in range(catalog.n_dies) if index != holdout_index]
    history = list(range(catalog.n_dies) if history_indices is None else history_indices)
    if not history:
        raise ValueError("historical knowledge requires at least one history die")
    if any(index < 0 or index >= catalog.n_dies for index in history):
        raise ValueError("history index is outside the catalog")
    return history


def _frequency_metadata(catalog: Catalog, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    count, rate = structured_failure_count_and_rate(catalog.label[rows])
    return count, rate, int(rows.shape[0])


def _relationship_from_history(catalog: Catalog, rows: np.ndarray) -> HistoryRelationship:
    return HistoryRelationship.from_history(
        catalog.label[rows],
        (catalog.fail_records[rows] > 0).astype(np.uint8),
        catalog.vector_mask[rows],
    )


def static_top_pattern(prior: np.ndarray) -> int:
    """Highest static probability. Ties break toward the smaller pattern id."""
    return rank_patterns(np.asarray(prior, dtype=np.float64), list(range(1, len(prior) + 1)))[0]


def _features_for_unseen_die(
    catalog: Catalog,
    history: list[int],
    lot_directory: str | None,
    include_same_lot: bool = True,
) -> np.ndarray:
    """Same feature columns as Phase 3, for a die that is not a catalog row."""
    if any(index < 0 or index >= catalog.n_dies for index in history):
        raise ValueError("history index is outside the catalog")
    columns = feature_columns(include_same_lot)
    matrix = np.zeros((N_PATTERNS, len(columns)), dtype=np.float64)
    names = {name: position for position, name in enumerate(columns)}
    matrix[:, names["pattern_id"]] = np.arange(1, N_PATTERNS + 1)
    _write_history_block(
        catalog,
        matrix,
        names,
        history,
        count_name="historical_structured_failure_count",
        rate_name="historical_structured_failure_rate",
        lot_name="historical_structured_lot_count",
        mean_name="historical_mean_fail_records_on_structured_hits",
        write_vectors=True,
    )
    if not include_same_lot:
        return matrix
    same_lot = [index for index in history if catalog.lot_directory[index] == lot_directory] if lot_directory else []
    if same_lot:
        _write_history_block(
            catalog,
            matrix,
            names,
            same_lot,
            count_name="same_lot_historical_structured_failure_count",
            rate_name="same_lot_historical_structured_failure_rate",
            lot_name=None,
            mean_name=None,
            write_vectors=False,
        )
    else:
        matrix[:, names["same_lot_historical_structured_failure_count"]] = 0.0
        matrix[:, names["same_lot_historical_structured_failure_rate"]] = np.nan
    return matrix
