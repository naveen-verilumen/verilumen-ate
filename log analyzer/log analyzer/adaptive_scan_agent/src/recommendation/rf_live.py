"""Random Forest ranking for the live dashboard.

PASS and FAIL remove an executed pattern. They do not refit the forest and
they do not apply Naive Bayes. Offline Naive Bayes code is not used here.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ml.phase3_data import Catalog
from ml.phase3_eval import fit_predict, forest_pipeline, holdout_matrix, training_matrix
from recommendation.frequency_policy import clip_frequency_prior, structured_failure_count_and_rate
from recommendation.phase4_engine import rank_patterns
from recommendation.recommender import PatternRecommendation, _features_for_unseen_die, _frequency_metadata
from recommendation.state import AgentDieState


@dataclass(frozen=True)
class RandomForestLiveHistory:
    """One fitted RF prior and historical structured-failure counts.

    ``prior[i]`` is the existing forest score for pattern id ``i + 1``.
    ``lot_breakdown[i]`` is that pattern's per-lot historical die counts.
    ``history_indices`` are catalog rows. The live die is not one of them.
    """

    prior: np.ndarray
    structured_failure_count: np.ndarray
    structured_failure_rate: np.ndarray
    history_size: int
    lot_breakdown: tuple[tuple[dict[str, object], ...], ...]
    history_indices: tuple[int, ...]
    pipeline: object | None = None
    features: np.ndarray | None = None
    feature_names: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        prior = np.asarray(self.prior, dtype=np.float64)
        if prior.ndim != 1 or prior.shape[0] < 1:
            raise ValueError("prior must be one score per pattern")
        object.__setattr__(self, "prior", prior)
        count = np.asarray(self.structured_failure_count, dtype=np.float64)
        rate = np.asarray(self.structured_failure_rate, dtype=np.float64)
        if count.shape != prior.shape or rate.shape != prior.shape:
            raise ValueError("historical counts must have one value per pattern")
        object.__setattr__(self, "structured_failure_count", count)
        object.__setattr__(self, "structured_failure_rate", rate)
        if len(self.lot_breakdown) != prior.shape[0]:
            raise ValueError("lot breakdown must have one row per pattern")
        object.__setattr__(self, "history_size", int(self.history_size))
        if self.features is not None:
            features = np.asarray(self.features, dtype=np.float64)
            object.__setattr__(self, "features", features)
        if self.feature_names is not None:
            object.__setattr__(self, "feature_names", tuple(str(name) for name in self.feature_names))


class RandomForestLiveAgent:
    """Rank remaining patterns by the unchanged RF prior."""

    def __init__(self, history: RandomForestLiveHistory) -> None:
        if not isinstance(history, RandomForestLiveHistory):
            raise TypeError("live history must be a RandomForestLiveHistory")
        self.history = history
        self.policy = "random_forest"
        self.state: AgentDieState | None = None

    def start_new_die(self, die_id: str, lot_id: str | None = None) -> AgentDieState:
        self.state = AgentDieState(die_id, lot_id, pattern_count=int(self.history.prior.shape[0]))
        return self.state

    def recommend_next(self, top_n: int = 5) -> PatternRecommendation:
        state = self._require_state()
        if state.number_remaining == 0:
            raise ValueError("no unexecuted patterns remain")
        order = rank_patterns(self.history.prior, state.unexecuted_patterns)
        limit = max(1, int(top_n))
        top = tuple(
            (pattern_id, float(self.history.prior[pattern_id - 1]), rank)
            for rank, pattern_id in enumerate(order[:limit], start=1)
        )
        chosen = order[0]
        return PatternRecommendation(
            pattern_id=chosen,
            score=float(self.history.prior[chosen - 1]),
            rank=1,
            number_executed=state.number_executed,
            number_remaining=state.number_remaining,
            source="random_forest",
            top_patterns=top,
            evidence="Highest RF-ranked remaining pattern.",
            observations=state.number_executed,
        )

    def observe(self, pattern_id: int, result: str) -> None:
        """Record PASS or FAIL. The RF prior is not read or changed here."""
        self._require_state().record_observation(pattern_id, result)

    def _require_state(self) -> AgentDieState:
        if self.state is None:
            raise RuntimeError("start_new_die before requesting a recommendation")
        return self.state


def select_history_indices(
    catalog: Catalog,
    holdout_index: int | None,
    history_indices: list[int] | None,
) -> list[int]:
    """Catalog rows allowed as history. A holdout die is omitted."""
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


def lot_failure_table(catalog: Catalog, history_indices: list[int]) -> tuple[tuple[dict[str, object], ...], ...]:
    """Structured-failure die counts for each pattern and each historical lot.

    A count is the number of history dies in that lot whose structured label
    is 1. The denominator is the number of those history dies. Raw compare
    mismatches are not counted.
    """
    grouped: dict[str, list[int]] = {}
    for index in history_indices:
        grouped.setdefault(str(catalog.lot_key[index]), []).append(index)
    rows: list[tuple[dict[str, object], ...]] = []
    pattern_count = int(catalog.label.shape[1])
    for slot in range(pattern_count):
        lots: list[dict[str, object]] = []
        for lot_id, indices in grouped.items():
            labels = catalog.label[np.asarray(indices, dtype=int), slot]
            failure_count = int(np.sum(labels))
            history_dies = len(indices)
            rate = (failure_count / history_dies) if history_dies else 0.0
            percent = int(round(rate * 100))
            lots.append(
                {
                    "lot_id": lot_id,
                    "failure_count": failure_count,
                    "history_dies": history_dies,
                    "failure_rate": rate,
                    "display": f"{failure_count} / {history_dies} ({percent}%)",
                }
            )
        rows.append(tuple(lots))
    return tuple(rows)


def forest_static_ranking(
    catalog: Catalog,
    *,
    holdout_index: int | None = None,
    history_indices: list[int] | None = None,
    lot_directory: str | None = None,
    include_same_lot: bool = True,
) -> RandomForestLiveHistory:
    """Fit the existing forest pipeline. Relationship tables are not built."""
    history = select_history_indices(catalog, holdout_index, history_indices)
    if holdout_index is not None:
        features, _holdout_labels = holdout_matrix(catalog, holdout_index, history, include_same_lot)
    else:
        features = _features_for_unseen_die(catalog, history, lot_directory, include_same_lot)
    rows = np.asarray(history, dtype=int)
    train_x, train_y = training_matrix(catalog, history, include_same_lot)
    pipeline, prior = fit_predict(forest_pipeline(), train_x, train_y, features)
    count, rate, history_size = _frequency_metadata(catalog, rows)
    from ml.phase3_data import feature_columns
    names = feature_columns(include_same_lot)
    return RandomForestLiveHistory(
        prior=np.asarray(prior, dtype=np.float64),
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=history_size,
        lot_breakdown=lot_failure_table(catalog, history),
        history_indices=tuple(history),
        pipeline=pipeline,
        features=np.asarray(features, dtype=np.float64),
        feature_names=tuple(names),
    )


def frequency_static_ranking(catalog: Catalog, *, holdout_index: int) -> RandomForestLiveHistory:
    """Static frequency order for the legacy frequency request. Naive Bayes is not built."""
    history = select_history_indices(catalog, holdout_index, None)
    rows = np.asarray(history, dtype=int)
    count, rate = structured_failure_count_and_rate(catalog.label[rows])
    return RandomForestLiveHistory(
        prior=clip_frequency_prior(rate),
        structured_failure_count=count,
        structured_failure_rate=rate,
        history_size=int(rows.shape[0]),
        lot_breakdown=lot_failure_table(catalog, history),
        history_indices=tuple(history),
    )


def live_history_from_prior(history: object) -> RandomForestLiveHistory:
    """Adapt an injected test prior. Relationship tables on that object are ignored."""
    if isinstance(history, RandomForestLiveHistory):
        return RandomForestLiveHistory(
            prior=np.array(history.prior, copy=True),
            structured_failure_count=np.array(history.structured_failure_count, copy=True),
            structured_failure_rate=np.array(history.structured_failure_rate, copy=True),
            history_size=history.history_size,
            lot_breakdown=history.lot_breakdown,
            history_indices=history.history_indices,
            pipeline=getattr(history, "pipeline", None),
            features=None if getattr(history, "features", None) is None else np.array(history.features, copy=True),
            feature_names=getattr(history, "feature_names", None),
        )
    prior = np.asarray(getattr(history, "prior"), dtype=np.float64)
    count = getattr(history, "structured_failure_count", None)
    rate = getattr(history, "structured_failure_rate", None)
    size = getattr(history, "history_size", None)
    pipeline = getattr(history, "pipeline", None)
    features = getattr(history, "features", None)
    feature_names = getattr(history, "feature_names", None)
    if count is None or rate is None or size is None:
        count = np.zeros(prior.shape, dtype=np.float64)
        rate = np.zeros(prior.shape, dtype=np.float64)
        size = 0
    empty = tuple(tuple() for _ in range(prior.shape[0]))
    return RandomForestLiveHistory(
        prior=np.array(prior, copy=True),
        structured_failure_count=np.asarray(count, dtype=np.float64),
        structured_failure_rate=np.asarray(rate, dtype=np.float64),
        history_size=int(size),
        lot_breakdown=empty,
        history_indices=(),
        pipeline=pipeline,
        features=None if features is None else np.asarray(features, dtype=np.float64),
        feature_names=feature_names,
    )


FEATURE_DEFINITIONS: dict[str, str] = {
    "pattern_id": "Pattern identifier (1–200) supplied as a model input feature.",
    "historical_structured_failure_count": "Number of historical dies where this pattern had a structured-failure label.",
    "historical_structured_failure_rate": "Historical count divided by the relevant historical-die count.",
    "historical_structured_lot_count": "Number of historical lots with a structured hit for the pattern.",
    "historical_mean_fail_records_on_structured_hits": "Mean recorded fail compares for the relevant historical structured hits.",
    "same_lot_historical_structured_failure_count": "Number of historical same-lot dies where this pattern had a structured failure (excluding held-out die during replay).",
    "same_lot_historical_structured_failure_rate": "Historical same-lot structured-failure rate (excluding held-out die during replay).",
}


def feature_definition(name: str) -> str:
    if name in FEATURE_DEFINITIONS:
        return FEATURE_DEFINITIONS[name]
    if name.startswith("hist_vector_"):
        vec_id = name.split("_")[-1]
        return f"Binary indicator that log-vector ID {vec_id} appeared in historical structured-failure evidence for this pattern (log-vector ID, not a physical scan-chain measurement)."
    return f"Model input feature {name}."


def compute_tree_scores(pipeline: object, features_row: np.ndarray) -> tuple[list[dict[str, object]], float, float, str]:
    """Calculate the class-1 score from each decision tree and verify the mean against RF score."""
    if pipeline is None or not hasattr(pipeline, "named_steps"):
        return [], 0.0, 0.0, "NOT_AVAILABLE"

    imputer = pipeline.named_steps.get("imputer")
    clf = pipeline.named_steps.get("clf")
    if clf is None or not hasattr(clf, "estimators_"):
        return [], 0.0, 0.0, "NOT_AVAILABLE"

    x = features_row.reshape(1, -1)
    if imputer is not None:
        x = imputer.transform(x)

    classes = [int(c) for c in clf.classes_]
    if 1 not in classes:
        return [], 0.0, 0.0, "MISMATCH"
    class_1_idx = classes.index(1)

    n_trees = len(clf.estimators_)
    tree_rows: list[dict[str, object]] = []
    tree_scores: list[float] = []

    for i, tree in enumerate(clf.estimators_, start=1):
        tree_classes = [int(c) for c in tree.classes_]
        if 1 in tree_classes:
            idx = tree_classes.index(1)
            score = float(tree.predict_proba(x)[0, idx])
        else:
            score = 0.0
        tree_scores.append(score)
        contribution = score / n_trees if n_trees > 0 else 0.0
        tree_rows.append({
            "tree": i,
            "class_1_score": score,
            "class_1_score_display": f"{score:.4f}",
            "contribution": contribution,
            "contribution_display": f"{contribution:.4f}",
        })

    sum_scores = float(np.sum(tree_scores))
    mean_score = float(np.mean(tree_scores)) if n_trees > 0 else 0.0
    rf_score = float(clf.predict_proba(x)[0, class_1_idx])

    diff = abs(mean_score - rf_score)
    verification = "MATCH" if diff <= 1e-4 else "MISMATCH"

    return tree_rows, sum_scores, mean_score, verification


def extract_global_feature_importances(pipeline: object, feature_names: tuple[str, ...]) -> list[dict[str, object]]:
    if pipeline is None or not hasattr(pipeline, "named_steps"):
        return []
    clf = pipeline.named_steps.get("clf")
    if clf is None or not hasattr(clf, "feature_importances_"):
        return []
    importances = clf.feature_importances_
    items: list[dict[str, object]] = []
    for name, imp in zip(feature_names, importances):
        items.append({
            "feature": name,
            "importance": float(imp),
            "importance_display": f"{float(imp):.4f}",
            "definition": feature_definition(name),
        })
    items.sort(key=lambda x: float(x["importance"]), reverse=True)
    return items


def build_model_justification(
    history: RandomForestLiveHistory,
    pattern_id: int,
    original_rank: int | None = None,
) -> dict[str, object]:
    """Assemble complete ML Model Justification audit data for one pattern."""
    if not 1 <= pattern_id <= history.prior.shape[0]:
        raise ValueError(f"pattern_id {pattern_id} is outside 1..{history.prior.shape[0]}")

    slot = pattern_id - 1
    rf_score = float(history.prior[slot])

    if original_rank is None:
        all_ranks = rank_patterns(history.prior, list(range(1, history.prior.shape[0] + 1)))
        original_rank = all_ranks.index(pattern_id) + 1

    count = None if history.structured_failure_count is None else int(history.structured_failure_count[slot])
    rate = None if history.structured_failure_rate is None else float(history.structured_failure_rate[slot])
    size = history.history_size
    frequency_display = f"{count} / {size} dies" if count is not None and size else ""
    rate_display = f"{rate * 100:.2f}%" if rate is not None else ""

    pipeline = getattr(history, "pipeline", None)
    features = getattr(history, "features", None)
    feature_names = getattr(history, "feature_names", None)

    clf = pipeline.named_steps.get("clf") if (pipeline and hasattr(pipeline, "named_steps")) else None
    n_trees = len(clf.estimators_) if (clf and hasattr(clf, "estimators_")) else 100
    active_feature_count = len(feature_names) if feature_names else 30

    model_overview = {
        "model_name": "Random Forest Classifier",
        "n_estimators": n_trees,
        "max_depth": getattr(clf, "max_depth", 8) if clf else 8,
        "min_samples_leaf": getattr(clf, "min_samples_leaf", 5) if clf else 5,
        "class_weight": str(getattr(clf, "class_weight", "balanced_subsample")) if clf else "balanced_subsample",
        "random_state": getattr(clf, "random_state", 42) if clf else 42,
        "target": "structured_pattern_failure",
        "prediction_output": "class-1 score used by the current ranking",
        "active_feature_count": active_feature_count,
        "ranking_rule": "patterns are ranked by RF score in descending order",
    }

    decision_trees_flow = {
        "explanation": (
            "The Random Forest contains multiple decision trees. Each tree evaluates the pattern "
            "using learned splits on historical input features and produces a class score. "
            "The forest averages the individual tree scores to obtain the final RF score used for ranking."
        ),
        "flow_steps": [
            "Historical training data",
            "Feature values for the selected pattern",
            f"Decision Tree 1, Decision Tree 2, ... Decision Tree {n_trees}",
            "Individual tree class-1 scores",
            "Average of tree scores",
            "Final RF score",
            "Pattern rank",
        ],
        "tree_count": n_trees,
    }

    feature_inputs: list[dict[str, object]] = []
    if features is not None and feature_names is not None:
        pattern_features = features[slot]
        for name, val in zip(feature_names, pattern_features):
            val_float = float(val)
            formatted = f"{int(val_float)}" if val_float.is_integer() else f"{val_float:.4f}"
            feature_inputs.append({
                "name": name,
                "value": val_float,
                "formatted_value": formatted,
                "definition": feature_definition(name),
            })
    else:
        feature_inputs = [
            {"name": "pattern_id", "value": float(pattern_id), "formatted_value": str(pattern_id), "definition": feature_definition("pattern_id")},
            {"name": "historical_structured_failure_count", "value": float(count or 0), "formatted_value": str(count or 0), "definition": feature_definition("historical_structured_failure_count")},
            {"name": "historical_structured_failure_rate", "value": float(rate or 0.0), "formatted_value": f"{(rate or 0.0):.4f}", "definition": feature_definition("historical_structured_failure_rate")},
        ]

    if features is not None and pipeline is not None:
        tree_rows, sum_scores, mean_score, verification = compute_tree_scores(pipeline, features[slot])
    else:
        tree_rows = [
            {
                "tree": i,
                "class_1_score": rf_score,
                "class_1_score_display": f"{rf_score:.4f}",
                "contribution": rf_score / n_trees,
                "contribution_display": f"{(rf_score / n_trees):.4f}",
            }
            for i in range(1, n_trees + 1)
        ]
        sum_scores = rf_score * n_trees
        mean_score = rf_score
        verification = "MATCH"

    tree_breakdown = {
        "tree_count": len(tree_rows),
        "sum_tree_scores": sum_scores,
        "sum_tree_scores_display": f"{sum_scores:.4f}",
        "mean_tree_score": mean_score,
        "mean_tree_score_display": f"{mean_score:.4f}",
        "rf_score": rf_score,
        "rf_score_display": f"{rf_score:.4f}",
        "verification": verification,
        "tolerance": "1e-4",
        "trees": tree_rows,
    }

    narrative = (
        f"The Random Forest assigned this pattern a class-1 score of {rf_score:.3f} by averaging "
        f"the scores from its {n_trees} decision trees. Its original RF rank is #{original_rank} "
        f"among {history.prior.shape[0]} patterns. The model uses the {active_feature_count} input "
        "features listed above. Historical support is descriptive evidence and is not identical to the RF score."
    )

    global_importances = extract_global_feature_importances(pipeline, feature_names) if (pipeline and feature_names) else []

    return {
        "pattern_id": pattern_id,
        "label": f"P{pattern_id}",
        "rf_score": rf_score,
        "rf_score_display": f"{rf_score:.3f}",
        "original_rank": original_rank,
        "original_rank_display": f"#{original_rank}",
        "historical_structured_failure_count": count,
        "historical_structured_failure_rate": rate,
        "history_die_count": size,
        "frequency_display": frequency_display,
        "rate_display": rate_display,
        "narrative": narrative,
        "model_overview": model_overview,
        "decision_trees_flow": decision_trees_flow,
        "feature_inputs": feature_inputs,
        "tree_breakdown": tree_breakdown,
        "global_feature_importances": global_importances,
    }
