"""Leave-one-die-out and leave-one-lot-out evaluation for the static model."""

from __future__ import annotations

import math

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline

from ml.phase3_data import Catalog, N_PATTERNS, features_for_patterns
from ml.static_model import DECISION_THRESHOLD, RANDOM_SEED, logistic_pipeline

CAPTURE_FRACTIONS = (0.25, 0.50, 0.75, 0.90, 1.0)
AT_K = (5, 10, 20)


def lodo_partitions(catalog: Catalog) -> list[tuple[int, list[int]]]:
    folds = []
    for holdout in range(catalog.n_dies):
        history = [index for index in range(catalog.n_dies) if index != holdout]
        folds.append((holdout, history))
    return folds


def lolo_partitions(catalog: Catalog) -> list[tuple[str, list[int], list[int]]]:
    lots: list[str] = []
    for name in catalog.lot_directory:
        if name not in lots:
            lots.append(name)
    folds = []
    for lot in lots:
        held = catalog.die_indices_in_lot(lot)
        history = [index for index in range(catalog.n_dies) if index not in held]
        folds.append((lot, held, history))
    return folds


def training_matrix(
    catalog: Catalog,
    partition: list[int],
    include_same_lot: bool,
) -> tuple[np.ndarray, np.ndarray]:
    """Rows for every die in ``partition``, each excluding that die from history."""
    blocks_x = []
    blocks_y = []
    allowed = set(partition)
    for die_index in partition:
        history = [index for index in partition if index != die_index]
        if set(history) - allowed or die_index in history:
            raise AssertionError("training history left the partition")
        blocks_x.append(
            features_for_patterns(catalog, die_index, history, include_same_lot)
        )
        blocks_y.append(catalog.label[die_index])
    return np.vstack(blocks_x), np.concatenate(blocks_y)


def holdout_matrix(
    catalog: Catalog,
    holdout: int,
    history: list[int],
    include_same_lot: bool,
) -> tuple[np.ndarray, np.ndarray]:
    if holdout in history:
        raise AssertionError("holdout die is in the feature history")
    features = features_for_patterns(catalog, holdout, history, include_same_lot)
    return features, catalog.label[holdout].astype(int)


def ranks_from_scores(scores: np.ndarray) -> np.ndarray:
    """Rank 1 is the highest score. Ties break toward the smaller pattern id."""
    pattern_ids = np.arange(1, len(scores) + 1)
    order = np.lexsort((pattern_ids, -np.asarray(scores, dtype=np.float64)))
    ranks = np.empty(len(scores), dtype=int)
    ranks[order] = np.arange(1, len(scores) + 1)
    return ranks


def sequential_scores() -> np.ndarray:
    """P1 is best. Higher score means earlier in the sequential order."""
    return np.arange(N_PATTERNS, 0, -1, dtype=np.float64)


def random_scores(die_index: int) -> np.ndarray:
    generator = np.random.RandomState(RANDOM_SEED + die_index)
    return generator.random(N_PATTERNS)


def capture_curve(order: np.ndarray, labels: np.ndarray) -> dict:
    """Patterns required to reach each fraction of this die's structured failures."""
    positives = int(labels.sum())
    result: dict[str, int | None] = {}
    if positives == 0:
        for fraction in CAPTURE_FRACTIONS:
            result[_fraction_key(fraction)] = None
        result["positives"] = 0
        return result
    found = 0
    needed = {_fraction_key(fraction): math.ceil(fraction * positives) for fraction in CAPTURE_FRACTIONS}
    filled: dict[str, int | None] = {key: None for key in needed}
    for step, index in enumerate(order, start=1):
        found += int(labels[index])
        for key, target in needed.items():
            if filled[key] is None and found >= target:
                filled[key] = step
    filled["positives"] = positives
    return filled


def cumulative_fraction(order: np.ndarray, labels: np.ndarray) -> np.ndarray | None:
    positives = int(labels.sum())
    if positives == 0:
        return None
    found = np.cumsum(labels[order]) / positives
    return found.astype(float)


def _fraction_key(fraction: float) -> str:
    return f"patterns_to_{int(fraction * 100)}pct"


def ranking_at_k(order: np.ndarray, labels: np.ndarray) -> dict:
    positives = int(labels.sum())
    metrics = {}
    for k in AT_K:
        hits = int(labels[order[:k]].sum())
        metrics[f"precision_at_{k}"] = hits / k
        metrics[f"recall_at_{k}"] = (hits / positives) if positives else None
    if positives:
        positive_ranks = []
        for step, index in enumerate(order, start=1):
            if labels[index]:
                positive_ranks.append(step)
        metrics["mean_rank_of_positives"] = float(np.mean(positive_ranks))
        metrics["mrr_first_positive"] = 1.0 / positive_ranks[0]
        metrics["mean_reciprocal_rank_of_positives"] = float(
            np.mean([1.0 / rank for rank in positive_ranks])
        )
    else:
        metrics["mean_rank_of_positives"] = None
        metrics["mrr_first_positive"] = None
        metrics["mean_reciprocal_rank_of_positives"] = None
    return metrics


def evaluate_ranking(labels: np.ndarray, scores: np.ndarray) -> dict:
    order = np.lexsort((np.arange(len(scores)), -np.asarray(scores, dtype=np.float64)))
    return {
        "at_k": ranking_at_k(order, labels),
        "capture": capture_curve(order, labels),
        "cumulative": cumulative_fraction(order, labels),
        "order": order,
    }


def classification_metrics(labels: np.ndarray, probabilities: np.ndarray) -> dict:
    predicted = (probabilities >= DECISION_THRESHOLD).astype(int)
    matrix = confusion_matrix(labels, predicted, labels=[0, 1])
    bins = []
    edges = np.linspace(0.0, 1.0, 11)
    for low, high in zip(edges[:-1], edges[1:]):
        if high == 1.0:
            mask = (probabilities >= low) & (probabilities <= high)
        else:
            mask = (probabilities >= low) & (probabilities < high)
        count = int(mask.sum())
        bins.append(
            {
                "low": float(low),
                "high": float(high),
                "count": count,
                "mean_predicted": float(probabilities[mask].mean()) if count else None,
                "fraction_positive": float(labels[mask].mean()) if count else None,
            }
        )
    return {
        "roc_auc": float(roc_auc_score(labels, probabilities)),
        "pr_auc": float(average_precision_score(labels, probabilities)),
        "precision": float(precision_score(labels, predicted, zero_division=0)),
        "recall": float(recall_score(labels, predicted, zero_division=0)),
        "f1": float(f1_score(labels, predicted, zero_division=0)),
        "brier": float(brier_score_loss(labels, probabilities)),
        "confusion_matrix": {
            "labels": [0, 1],
            "matrix": matrix.astype(int).tolist(),
        },
        "decision_threshold": DECISION_THRESHOLD,
        "calibration_bins": bins,
    }


def forest_pipeline() -> Pipeline:
    return Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            (
                "clf",
                RandomForestClassifier(
                    n_estimators=100,
                    max_depth=8,
                    min_samples_leaf=5,
                    class_weight="balanced_subsample",
                    random_state=RANDOM_SEED,
                    n_jobs=-1,
                ),
            ),
        ]
    )


def mean_numbers(rows: list[dict], key: str) -> float | None:
    values = [row[key] for row in rows if row.get(key) is not None]
    if not values:
        return None
    return float(np.mean(values))


def summarize_die_metrics(per_die: list[dict]) -> dict:
    with_positives = [row for row in per_die if row["positives"] > 0]
    summary = {
        "dies": len(per_die),
        "dies_with_structured_failures": len(with_positives),
        "dies_without_structured_failures": len(per_die) - len(with_positives),
    }
    for k in AT_K:
        summary[f"macro_precision_at_{k}_all_dies"] = mean_numbers(
            [row["at_k"] for row in per_die], f"precision_at_{k}"
        )
        summary[f"macro_recall_at_{k}_dies_with_positives"] = mean_numbers(
            [row["at_k"] for row in with_positives], f"recall_at_{k}"
        )
        summary[f"macro_precision_at_{k}_dies_with_positives"] = mean_numbers(
            [row["at_k"] for row in with_positives], f"precision_at_{k}"
        )
    summary["mean_rank_of_positives"] = mean_numbers(
        [row["at_k"] for row in with_positives], "mean_rank_of_positives"
    )
    summary["mrr_first_positive"] = mean_numbers(
        [row["at_k"] for row in with_positives], "mrr_first_positive"
    )
    summary["mean_reciprocal_rank_of_positives"] = mean_numbers(
        [row["at_k"] for row in with_positives], "mean_reciprocal_rank_of_positives"
    )
    for fraction in CAPTURE_FRACTIONS:
        key = _fraction_key(fraction)
        summary[key] = mean_numbers([row["capture"] for row in with_positives], key)
    curves = [row["cumulative"] for row in with_positives if row["cumulative"] is not None]
    if curves:
        summary["mean_cumulative_fraction_by_patterns_executed"] = (
            np.vstack(curves).mean(axis=0).round(6).tolist()
        )
    else:
        summary["mean_cumulative_fraction_by_patterns_executed"] = []
    return summary


def die_eval_record(labels: np.ndarray, scores: np.ndarray) -> dict:
    evaluated = evaluate_ranking(labels, scores)
    cumulative = evaluated["cumulative"]
    return {
        "positives": int(labels.sum()),
        "at_k": evaluated["at_k"],
        "capture": {key: value for key, value in evaluated["capture"].items()},
        "cumulative": None if cumulative is None else cumulative,
    }


def average_curves(method_records: dict[str, list[dict]]) -> dict:
    """Mean discovery curves on dies that have structured failures."""
    compared = {}
    for name, records in method_records.items():
        compared[name] = summarize_die_metrics(records)
        compared[name].pop("mean_cumulative_fraction_by_patterns_executed", None)
        # Keep a short curve at selected pattern counts for the report.
        curves = [
            row["cumulative"]
            for row in records
            if row["positives"] > 0 and row["cumulative"] is not None
        ]
        if curves:
            stacked = np.vstack(curves)
            compared[name]["cumulative_fraction_at"] = {
                str(k): float(stacked[:, k - 1].mean()) for k in (5, 10, 20, 35, 50, 100, 200)
            }
        else:
            compared[name]["cumulative_fraction_at"] = {}
    return compared


def positive_probabilities(pipeline, features) -> np.ndarray:
    classes = [int(label) for label in pipeline.named_steps["clf"].classes_]
    if 1 not in classes:
        raise AssertionError("model was fit without the positive class")
    probabilities = pipeline.predict_proba(features)[:, classes.index(1)]
    return np.asarray(probabilities, dtype=np.float64)


def fit_predict(pipeline, train_x, train_y, test_x) -> tuple[object, np.ndarray]:
    pipeline.fit(train_x, np.asarray(train_y).astype(int))
    return pipeline, positive_probabilities(pipeline, test_x)
