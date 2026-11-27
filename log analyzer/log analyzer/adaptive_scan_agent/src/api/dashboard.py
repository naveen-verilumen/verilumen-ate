"""Dashboard view assembly for the review API.

Scores, ranks, and the evidence string come from AdaptivePatternAgent.
This module formats those values for the React dashboard. It does not
implement a second scoring formula, and it does not build a second FastAPI app.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from recommendation.phase4_engine import rank_patterns
from recommendation.policies import (
    DEFAULT_DASHBOARD_POLICY,
    FREQUENCY_ADAPTIVE,
    ML_ADAPTIVE,
    get_dashboard_policy,
)
from recommendation.recommender import AdaptiveHistory
from recommendation.rf_live import (
    RandomForestLiveAgent,
    RandomForestLiveHistory,
    build_model_justification,
    forest_static_ranking,
    frequency_static_ranking,
)

SOURCE_LABELS = {
    "static_prior": "STATIC PRIOR",
    "naive_bayes_update": "ADAPTIVE UPDATE",
    "random_forest": "RANDOM FOREST",
}
HIDDEN_FUTURE_RESULTS = "NOT AVAILABLE TO AGENT"
COMPARISON_LIMIT = 10


def assemble_view(
    *,
    session_id: str,
    lot_id: str,
    die_id: str,
    created_at: str,
    status: str,
    agent: RandomForestLiveAgent,
    simulator_available: bool,
    timeline: list[dict[str, object]],
    policy: str = DEFAULT_DASHBOARD_POLICY,
) -> dict[str, object]:
    """Build the session payload from the agent. Future compare results are not read here."""
    state = agent.state
    if state is None:
        raise RuntimeError("Start a die before requesting a recommendation.")
    recommendation = None
    explanation = None
    top_patterns: list[dict[str, object]] = []
    static_ranking: list[dict[str, object]] = []
    adaptive_ranking: list[dict[str, object]] = []
    rank_chart: list[dict[str, object]] = []
    ranking_changes = 0
    patterns_moved = 0
    average_rank_movement = 0.0
    if state.number_remaining > 0:
        current = agent.recommend_next(top_n=state.number_remaining)
        prior = np.asarray(agent.history.prior, dtype=np.float64)
        static_order = rank_patterns(prior, state.unexecuted_patterns)
        adaptive_order = [pattern_id for pattern_id, _score, _rank in current.top_patterns]
        movement = _movement(static_order, adaptive_order)
        ranking_changes = int(movement["ranking_changes"])
        patterns_moved = int(movement["patterns_moved"])
        average_rank_movement = float(movement["average_rank_movement"])
        llr = np.zeros(int(agent.history.prior.shape[0]), dtype=np.float64)
        scores = {pattern_id: score for pattern_id, score, _rank in current.top_patterns}
        recommendation = _recommendation_payload(
            current,
            state.number_executed,
            float(prior[current.pattern_id - 1]),
            agent.history,
            policy,
        )
        explanation = _explanation_payload(
            pattern_id=current.pattern_id,
            static_probability=float(prior[current.pattern_id - 1]),
            likelihood_ratio=float(llr[current.pattern_id - 1]),
            adaptive_probability=float(current.score),
            evidence=current.evidence,
            history=agent.history,
            policy=policy,
            observations=state.number_executed,
        )
        top_patterns = [
            _top_row(
                pattern_id,
                rank,
                scores[pattern_id],
                float(prior[pattern_id - 1]),
                float(llr[pattern_id - 1]),
                movement,
                agent.history,
            )
            for rank, pattern_id in enumerate(adaptive_order[:COMPARISON_LIMIT], start=1)
        ]
        static_ranking = [
            _rank_row(pattern_id, rank, movement) for rank, pattern_id in enumerate(static_order[:COMPARISON_LIMIT], start=1)
        ]
        adaptive_ranking = [
            _rank_row(pattern_id, rank, movement)
            for rank, pattern_id in enumerate(adaptive_order[:COMPARISON_LIMIT], start=1)
        ]
        rank_chart = [
            {
                "pattern_id": pattern_id,
                "label": _label(pattern_id),
                "static_rank": movement["by_pattern"][pattern_id]["static_rank"],
                "adaptive_rank": movement["by_pattern"][pattern_id]["adaptive_rank"],
                "changed": movement["by_pattern"][pattern_id]["delta"] != 0,
            }
            for pattern_id in adaptive_order[:COMPARISON_LIMIT]
        ]
    observations = list(timeline)
    rf_ranking = _rf_ranking(agent.history, observations)
    return {
        "session_id": session_id,
        "lot_id": lot_id,
        "die_id": die_id,
        "policy": policy,
        "policy_name": get_dashboard_policy(policy).display_name,
        "status": status,
        "created_at": created_at,
        "recommendation": recommendation,
        "score": None if recommendation is None else recommendation["adaptive_score"],
        "rank": None if recommendation is None else recommendation["rank"],
        "source": None if recommendation is None else recommendation["source"],
        "executed_count": state.number_executed,
        "remaining_count": state.number_remaining,
        "pass_count": state.number_observed_passes,
        "fail_count": state.number_observed_failures,
        "executed_patterns": list(state.executed_patterns),
        "observed_pass_count": state.number_observed_passes,
        "observed_fail_count": state.number_observed_failures,
        "observations": observations,
        "current_recommendation": recommendation,
        "recommendation_source": None if recommendation is None else recommendation["source"],
        "session_active": True,
        "pattern_count": state.pattern_count,
        "number_executed": state.number_executed,
        "number_remaining": state.number_remaining,
        "observed_passes": state.number_observed_passes,
        "observed_failures": state.number_observed_failures,
        "observations_available": state.number_executed,
        "hidden_future_results": HIDDEN_FUTURE_RESULTS,
        "simulation_available": simulator_available,
        "complete": state.number_remaining == 0,
        "explanation": explanation,
        "top_patterns": top_patterns,
        "static_ranking": static_ranking,
        "adaptive_ranking": adaptive_ranking,
        "ranking_changes": ranking_changes,
        "patterns_moved": patterns_moved,
        "average_rank_movement": average_rank_movement,
        "rank_chart": rank_chart,
        "timeline": list(reversed(observations)),
        "rf_ranking": rf_ranking,
        "model_justification": (
            build_model_justification(agent.history, int(recommendation["pattern_id"]))
            if recommendation is not None
            else None
        ),
    }


def _rf_ranking(history: RandomForestLiveHistory, observations: list[dict[str, object]]) -> list[dict[str, object]]:
    """Every pattern in the session's frozen RF order, with any recorded result."""
    prior = np.asarray(history.prior, dtype=np.float64)
    results = {int(row["pattern_id"]): str(row["result"]) for row in observations}
    order = rank_patterns(prior, list(range(1, prior.shape[0] + 1)))
    historical_ranks = _historical_support_ranks(history, prior)
    rows: list[dict[str, object]] = []
    for rank, pattern_id in enumerate(order, start=1):
        count, rate, size, frequency_display, rate_display = _frequency_facts(history, pattern_id)
        score = float(prior[pattern_id - 1])
        historical_rank = None if historical_ranks is None else historical_ranks[pattern_id]
        rows.append(
            {
                "rank": rank,
                "rank_display": f"#{rank}",
                "historical_rank": historical_rank,
                "historical_rank_display": "" if historical_rank is None else f"#{historical_rank}",
                "pattern_id": pattern_id,
                "label": _label(pattern_id),
                "rf_score": score,
                "rf_score_display": _fmt_prob(score),
                "historical_structured_failure_count": count,
                "historical_structured_failure_rate": rate,
                "history_die_count": size,
                "frequency_display": frequency_display,
                "rate_display": rate_display,
                "result": results.get(pattern_id),
                "lot_breakdown": _lot_breakdown(history, pattern_id),
            }
        )
    return rows


def _historical_support_ranks(history: RandomForestLiveHistory, prior: np.ndarray) -> dict[int, int] | None:
    """Rank by structured-failure count, then rate, then RF score (all descending), then pattern id.

    A display order only. The live recommendation still follows the RF order.
    """
    counts = history.structured_failure_count
    rates = history.structured_failure_rate
    if counts is None or rates is None:
        return None
    counts = np.asarray(counts, dtype=np.float64)
    rates = np.asarray(rates, dtype=np.float64)
    ids = np.arange(1, prior.shape[0] + 1)
    order = np.lexsort((ids, -prior, -rates, -counts))
    return {int(ids[index]): rank for rank, index in enumerate(order, start=1)}


class CatalogBackend:
    """Lot and die names from the catalog. Compare results stay inside the loader."""

    def __init__(self) -> None:
        self._catalog = None
        self._cache: dict[tuple[str, str, str], tuple[AdaptiveHistory, list[str]]] = {}
        self._new_die_cache: dict[str, AdaptiveHistory] = {}

    def pattern_count(self) -> int:
        catalog = self._load()
        return int(catalog.fail_records.shape[1])

    def lots(self) -> list[dict[str, object]]:
        catalog = self._load()
        grouped: dict[str, list[str]] = {}
        for lot_id, die_id in zip(catalog.lot_key, catalog.die_key):
            dies = grouped.setdefault(lot_id, [])
            if die_id not in dies:
                dies.append(die_id)
        return [{"lot_id": lot_id, "dies": dies} for lot_id, dies in grouped.items()]

    def history_for_die(
        self,
        lot_id: str,
        die_id: str,
        policy: str = DEFAULT_DASHBOARD_POLICY,
    ) -> tuple[AdaptiveHistory, list[str]]:
        selected = get_dashboard_policy(policy)
        key = (lot_id, die_id, selected.name)
        if key not in self._cache:
            catalog = self._load()
            index = next(
                (
                    position
                    for position, (lot, die) in enumerate(zip(catalog.lot_key, catalog.die_key))
                    if lot == lot_id and die == die_id
                ),
                None,
            )
            if index is None:
                raise LookupError(f"Die {lot_id} / {die_id} is not in the catalog.")
            if selected.name == FREQUENCY_ADAPTIVE:
                history = frequency_static_ranking(catalog, holdout_index=index)
            else:
                history = forest_static_ranking(catalog, holdout_index=index)
            compare = [
                "FAIL" if catalog.fail_records[index, slot] > 0 else "PASS"
                for slot in range(catalog.fail_records.shape[1])
            ]
            self._cache[key] = (history, compare)
        history, compare = self._cache[key]
        return history, list(compare)

    def history_for_new_die(self, lot_id: str) -> tuple[RandomForestLiveHistory, None]:
        """Fit the production prior for an unseen die in ``lot_id``.

        Every catalog die stays in the history. The new die is not a catalog
        row, so this method does not take a die id and does not pass a holdout
        index. It also does not build a compare vector.
        """
        if lot_id not in self._new_die_cache:
            catalog = self._load()
            history_indices = list(range(catalog.n_dies))
            lot_directory = _lot_directory(catalog, lot_id)
            self._new_die_cache[lot_id] = forest_static_ranking(
                catalog,
                holdout_index=None,
                history_indices=history_indices,
                lot_directory=lot_directory,
                include_same_lot=True,
            )
        return self._new_die_cache[lot_id], None

    def _load(self):
        if self._catalog is None:
            from ml.phase3_data import load_catalog

            self._catalog = load_catalog()
        return self._catalog


def _lot_directory(catalog, lot_id: str) -> str:
    matches = [
        catalog.lot_directory[index]
        for index, key in enumerate(catalog.lot_key)
        if key == lot_id
    ]
    if not matches:
        raise LookupError(f"Lot {lot_id} is not in the catalog.")
    directories = set(matches)
    if len(directories) != 1:
        raise LookupError(f"Lot {lot_id} does not have one lot directory.")
    return matches[0]


def load_evaluation_curve(path: Path | None = None) -> dict[str, object]:
    """Saved Phase 7 aggregate curve. It is not passed to the live agent."""
    curve_path = path or Path(__file__).resolve().parents[2] / "reports" / "phase7_cumulative_failures.csv"
    columns = {
        "Sequential": "sequential_cumulative_failures",
        "Static RF": "static_rf_cumulative_failures",
        "Adaptive RF + NB": "adaptive_cumulative_failures",
    }
    series = {name: [] for name in columns}
    if curve_path.is_file():
        with curve_path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                step = int(row["step"])
                for name, column in columns.items():
                    series[name].append({"step": step, "value": float(row[column])})
    return {
        "label": "Evaluation / Simulation",
        "note": (
            "Saved Phase 7 mean structured-failure counts on positive dies. "
            "This curve is evaluation data and is not an input to the live agent."
        ),
        "series": [{"name": name, "points": points} for name, points in series.items()],
    }


def _likelihood_ratios(agent: AdaptivePatternAgent, observations: int) -> np.ndarray:
    width = int(agent.history.prior.shape[0])
    if observations == 0 or agent.state is None:
        return np.zeros(width, dtype=np.float64)
    obs_fail, obs_pass, _bits = agent.state.scoring_state().observation_counts()
    llr, _bma = agent.history.relationship.evidence(obs_fail, obs_pass)
    return np.asarray(llr, dtype=np.float64)


def _movement(static_order: list[int], adaptive_order: list[int]) -> dict[str, object]:
    old_rank = {pattern_id: rank for rank, pattern_id in enumerate(static_order, start=1)}
    by_pattern: dict[int, dict[str, int]] = {}
    moved = 0
    total = 0
    for new_rank, pattern_id in enumerate(adaptive_order, start=1):
        previous = old_rank[pattern_id]
        delta = new_rank - previous
        by_pattern[pattern_id] = {"static_rank": previous, "adaptive_rank": new_rank, "delta": delta}
        total += abs(delta)
        if delta != 0:
            moved += 1
    count = len(adaptive_order)
    return {
        "by_pattern": by_pattern,
        "ranking_changes": moved,
        "patterns_moved": moved,
        "average_rank_movement": (total / count) if count else 0.0,
    }


def _recommendation_payload(
    current,
    executed: int,
    static_score: float,
    history: AdaptiveHistory,
    policy: str,
) -> dict[str, object]:
    count, _rate, size, frequency_display, rate_display = _frequency_facts(history, current.pattern_id)
    return {
        "pattern_id": current.pattern_id,
        "label": _label(current.pattern_id),
        "adaptive_score": float(current.score),
        "adaptive_score_display": _fmt_prob(current.score),
        "static_score": static_score,
        "static_score_display": _fmt_prob(static_score),
        "rank": current.rank,
        "rank_display": f"#{current.rank}",
        "execution_step": executed + 1,
        "source": current.source,
        "source_label": SOURCE_LABELS[current.source],
        "historical_structured_failure_count": count,
        "history_die_count": size,
        "frequency_display": frequency_display,
        "rate_display": rate_display,
        "observations_applied": False,
        "rf_score": float(current.score),
        "rf_score_display": _fmt_prob(current.score),
        "lot_breakdown": _lot_breakdown(history, current.pattern_id),
    }


def _explanation_payload(
    pattern_id: int,
    static_probability: float,
    likelihood_ratio: float,
    adaptive_probability: float,
    evidence: str,
    history: AdaptiveHistory,
    policy: str,
    observations: int,
) -> dict[str, object]:
    """Separate the model or frequency prior from the historical rate and the adaptive score."""
    count, rate, size, frequency_display, rate_display = _frequency_facts(history, pattern_id)
    applied = False
    prior_label = "Historical Frequency Prior" if policy == FREQUENCY_ADAPTIVE else "Model Prior"
    rate_value = rate_display if rate_display else "—"
    if frequency_display:
        rate_value = f"{frequency_display} ({rate_display})"
    return {
        "pattern_id": pattern_id,
        "label": _label(pattern_id),
        "static_probability": static_probability,
        "likelihood_ratio_log_odds": likelihood_ratio,
        "adaptive_probability": adaptive_probability,
        "evidence": evidence,
        "summary": _summary(policy, count, size, applied),
        "historical_structured_failure_count": count,
        "historical_structured_failure_rate": rate,
        "history_die_count": size,
        "frequency_display": frequency_display,
        "rate_display": rate_display,
        "observations_applied": applied,
        "fields": [
            {"label": prior_label, "value": _fmt_prob(static_probability)},
            {"label": "Adaptive Score", "value": _fmt_prob(adaptive_probability)},
            {"label": "Historical Structured-Failure Count", "value": "—" if count is None else str(count)},
            {"label": "Historical Structured-Failure Rate", "value": rate_value},
            {"label": "Observations applied", "value": "No"},
        ],
    }


def _summary(policy: str, count: int | None, size: int | None, applied: bool) -> str:
    if policy == FREQUENCY_ADAPTIVE and count is not None and size is not None:
        opening = (
            f"Historical structured-failure frequency ({count}/{size} dies) "
            "gives this pattern its initial priority."
        )
    elif policy == ML_ADAPTIVE:
        return "This pattern received the highest RF priority score among the remaining patterns."
    else:
        opening = "The selected policy gives this pattern its initial priority."
    if applied:
        return opening + " Observed compare evidence from the current die has updated the adaptive score."
    return opening + " No current-die observation has been applied yet."


def _lot_breakdown(history: object, pattern_id: int) -> list[dict[str, object]]:
    table = getattr(history, "lot_breakdown", None)
    if not table:
        return []
    return [dict(row) for row in table[pattern_id - 1]]


def _frequency_facts(
    history: AdaptiveHistory,
    pattern_id: int,
) -> tuple[int | None, float | None, int | None, str, str]:
    counts = history.structured_failure_count
    rates = history.structured_failure_rate
    size = history.history_size
    if counts is None or rates is None or size is None or int(size) < 1:
        return None, None, None, "", ""
    slot = pattern_id - 1
    count = int(counts[slot])
    rate = float(rates[slot])
    return count, rate, int(size), f"{count} / {int(size)} dies", f"{rate * 100:.2f}%"


def _top_row(
    pattern_id: int,
    rank: int,
    adaptive_score: float,
    static_score: float,
    likelihood_ratio: float,
    movement: dict[str, object],
    history: AdaptiveHistory,
) -> dict[str, object]:
    by_pattern = movement["by_pattern"]
    info = by_pattern[pattern_id]
    count, _rate, size, frequency_display, rate_display = _frequency_facts(history, pattern_id)
    return {
        "rank": rank,
        "rank_display": f"#{rank}",
        "pattern_id": pattern_id,
        "label": _label(pattern_id),
        "adaptive_score": adaptive_score,
        "adaptive_score_display": _fmt_prob(adaptive_score),
        "static_score": static_score,
        "static_score_display": _fmt_prob(static_score),
        "score_change": adaptive_score - static_score,
        "score_change_display": _fmt_signed(adaptive_score - static_score),
        "likelihood_ratio_log_odds": likelihood_ratio,
        "evidence": _fmt_signed(likelihood_ratio),
        "changed": info["delta"] != 0,
        "historical_structured_failure_count": count,
        "history_die_count": size,
        "frequency_display": frequency_display,
        "rate_display": rate_display,
        "rf_score": static_score,
        "rf_score_display": _fmt_prob(static_score),
        "lot_breakdown": _lot_breakdown(history, pattern_id),
    }


def _rank_row(pattern_id: int, rank: int, movement: dict[str, object]) -> dict[str, object]:
    info = movement["by_pattern"][pattern_id]
    return {
        "rank": rank,
        "rank_display": f"#{rank}",
        "pattern_id": pattern_id,
        "label": _label(pattern_id),
        "changed": info["delta"] != 0,
    }


def _label(pattern_id: int) -> str:
    return f"P{pattern_id}"


def _fmt_prob(value: float) -> str:
    return f"{float(value):.3f}"


def _fmt_signed(value: float) -> str:
    return f"{float(value):+.3f}"
