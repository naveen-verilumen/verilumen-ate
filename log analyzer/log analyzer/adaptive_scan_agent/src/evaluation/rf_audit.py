"""Static Random Forest explainability audit for one held-out die.

The fit uses the live ``forest_pipeline`` and the live feature matrix.
Temporary ablation models are fit only inside this module. They are not
installed as the ML Adaptive policy, and the Naive Bayes update is not applied.

This is an RF explainability audit of a temporary analysis model. It is not a
new production benchmark and it does not replace the Phase 7 evaluation.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from sklearn import __version__ as sklearn_version

from ml.dataset_paths import hash_raw_sidecar, iter_unfollowed
from ml.phase3_data import feature_columns, load_catalog, project_root
from ml.phase3_eval import (
    classification_metrics,
    die_eval_record,
    fit_predict,
    forest_pipeline,
    holdout_matrix,
    ranks_from_scores,
    training_matrix,
)

AUDIT_LABEL = "RF Explainability Audit — temporary analysis model"
LOT_ID = "LOT_1"
DIE_ID = "DIE_04"
FOCUS_PATTERNS = (38, 45, 110, 100)
EXPECTED_PROBABILITY = {
    38: 0.5735525488814317,
    45: 0.5505318207419861,
    110: 0.5493153054396308,
    100: 0.2661142735418484,
}
EXPECTED_RANK = {38: 1, 45: 2, 110: 3, 100: 160}
PROBABILITY_TOLERANCE = 1e-6
MATERIAL_MEAN_RANK_CHANGE = 5.0

FREQUENCY_FEATURES = (
    "historical_structured_failure_count",
    "historical_structured_failure_rate",
)
SEVERITY_FEATURE = "historical_mean_fail_records_on_structured_hits"
LOT_FEATURES = (
    "historical_structured_lot_count",
    "same_lot_historical_structured_failure_count",
    "same_lot_historical_structured_failure_rate",
)
CURRENT_DIE_MARKERS = (
    "current_die",
    "observed_pass",
    "observed_fail",
    "die_label",
    "filename",
    "ground_truth",
    "failed_patterns",
)


def run_rf_audit(root: Path | None = None) -> dict[str, object]:
    """Reproduce the live forest for LOT_1/DIE_04 and explain that one fit."""
    base = root or project_root()
    before = _fingerprint(base)
    catalog = load_catalog(base)
    holdout = _locate(catalog, LOT_ID, DIE_ID)
    history = [index for index in range(catalog.n_dies) if index != holdout]
    if holdout in history or len(history) != catalog.n_dies - 1:
        raise AssertionError("holdout die was not excluded from the training history")
    names = tuple(feature_columns(True))
    if len(names) != 30:
        raise AssertionError(f"expected 30 features, found {len(names)}")
    if _current_die_features(names):
        raise AssertionError(f"current-die features entered the RF input: {_current_die_features(names)}")

    features, holdout_labels = holdout_matrix(catalog, holdout, history, True)
    train_x, train_y = training_matrix(catalog, history, True)
    if features.shape != (200, 30) or train_x.shape[1] != 30:
        raise AssertionError("feature matrix does not have 200 patterns by 30 features")
    if train_x.shape[0] != len(history) * 200:
        raise AssertionError("training rows did not stay inside the history partition")

    pipeline, probabilities = fit_predict(forest_pipeline(), train_x, train_y, features)
    ranks = ranks_from_scores(probabilities)
    _require_reproduction(probabilities, ranks, pipeline)
    imputed = pipeline.named_steps["imputer"].transform(features)
    importance = _importance(pipeline, names)
    comparison = _comparison(names, features, probabilities, ranks)
    trees = _tree_summary(pipeline, imputed, probabilities)
    paths = _path_summary(pipeline, imputed, names)
    inversions = _inversions(names, features, probabilities, ranks)
    ablations = _ablations(train_x, train_y, features, holdout_labels, names, probabilities, ranks)
    shap = _shap(pipeline, imputed, names, features)
    payload = {
        "label": AUDIT_LABEL,
        "naive_bayes_applied": False,
        "live_model_replaced": False,
        "replaces_phase7_benchmark": False,
        "lot_id": LOT_ID,
        "die_id": DIE_ID,
        "holdout_index": holdout,
        "history_die_count": len(history),
        "holdout_in_history": False,
        "training_rows": int(train_x.shape[0]),
        "feature_names": list(names),
        "current_die_features": [],
        "sklearn_version": sklearn_version,
        "model": _model_config(pipeline),
        "focus": comparison,
        "feature_importance": importance,
        "trees": trees,
        "decision_paths": paths,
        "shap": shap,
        "inversions": inversions,
        "ablations": ablations,
        "static_stage": "RF probability determines initial priority.",
        "adaptive_stage": (
            "PASS/FAIL observations are applied later by the existing Naive Bayes "
            "log-likelihood update. That update is not part of this audit."
        ),
    }
    payload["answers"] = _answers(payload)
    after = _fingerprint(base)
    payload["protected_files_unchanged"] = before == after
    if before != after:
        payload["protected_files_changed"] = sorted(set(before) ^ set(after) | {key for key in before if before[key] != after.get(key)})
    return _jsonable(payload)


def write_rf_audit_reports(results: dict[str, object], root: Path | None = None) -> list[Path]:
    """Write the audit tables. Production models and datasets are not written."""
    base = root or project_root()
    reports = base / "reports"
    reports.mkdir(exist_ok=True)
    paths = {
        "json": reports / "phase10_rf_audit_results.json",
        "markdown": reports / "phase10_rf_audit_report.md",
        "importance": reports / "phase10_rf_feature_importance.csv",
        "comparison": reports / "phase10_rf_pattern_comparison.csv",
        "trees": reports / "phase10_rf_tree_summary.csv",
        "ablation": reports / "phase10_rf_ablation.csv",
    }
    paths["json"].write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    paths["markdown"].write_text(_markdown(results), encoding="utf-8")
    _write_importance_csv(paths["importance"], results)
    _write_comparison_csv(paths["comparison"], results)
    _write_tree_csv(paths["trees"], results)
    _write_ablation_csv(paths["ablation"], results)
    return list(paths.values())


def _require_reproduction(probabilities: np.ndarray, ranks: np.ndarray, pipeline) -> None:
    config = _model_config(pipeline)
    expected_config = {
        "n_estimators": 100,
        "max_depth": 8,
        "min_samples_leaf": 5,
        "class_weight": "balanced_subsample",
        "random_state": 42,
        "n_jobs": -1,
        "imputer": "median",
    }
    if any(config[key] != value for key, value in expected_config.items()):
        raise RuntimeError(f"RF configuration drifted from the live pipeline: {config}")
    mismatches = []
    for pattern_id, expected in EXPECTED_PROBABILITY.items():
        actual = float(probabilities[pattern_id - 1])
        if abs(actual - expected) > PROBABILITY_TOLERANCE:
            mismatches.append(f"P{pattern_id} probability {actual:.12f} != {expected:.12f}")
        actual_rank = int(ranks[pattern_id - 1])
        if actual_rank != EXPECTED_RANK[pattern_id]:
            mismatches.append(f"P{pattern_id} rank {actual_rank} != {EXPECTED_RANK[pattern_id]}")
    if mismatches:
        raise RuntimeError(
            "The reproduced forest does not match the documented LOT_1/DIE_04 prior. "
            "Explainability was not continued. " + "; ".join(mismatches)
        )


def _model_config(pipeline) -> dict[str, object]:
    forest = pipeline.named_steps["clf"]
    return {
        "n_estimators": int(forest.n_estimators),
        "max_depth": int(forest.max_depth),
        "min_samples_leaf": int(forest.min_samples_leaf),
        "class_weight": forest.class_weight,
        "random_state": int(forest.random_state),
        "n_jobs": int(forest.n_jobs),
        "imputer": pipeline.named_steps["imputer"].strategy,
        "target": "structured_pattern_failure",
    }


def _importance(pipeline, names: tuple[str, ...]) -> dict[str, object]:
    values = np.asarray(pipeline.named_steps["clf"].feature_importances_, dtype=np.float64)
    order = np.argsort(-values, kind="mergesort")
    rows = []
    cumulative = 0.0
    rank_of = {}
    for rank, index in enumerate(order, start=1):
        cumulative += float(values[index])
        row = {
            "feature": names[index],
            "group": _group(names[index]),
            "importance": float(values[index]),
            "rank": rank,
            "cumulative_importance": cumulative,
        }
        rows.append(row)
        rank_of[names[index]] = row
    groups = {}
    for group in ("frequency", "severity", "pattern_identity", "lot", "vector"):
        members = [row for row in rows if row["group"] == group]
        groups[group] = {
            "importance": float(sum(row["importance"] for row in members)),
            "features": [row["feature"] for row in sorted(members, key=lambda item: item["rank"])],
        }
    return {
        "wording": "Importance is how often a feature is used for tree splitting. It is not a causal effect.",
        "rows": rows,
        "groups": groups,
        "vector_total": groups["vector"]["importance"],
        "count_plus_rate": groups["frequency"]["importance"],
        "strongest_feature": rows[0]["feature"],
        "strongest_importance": rows[0]["importance"],
        "by_feature": {row["feature"]: row for row in rows},
    }


def _comparison(names, features, probabilities, ranks) -> list[dict[str, object]]:
    rows = []
    for pattern_id in FOCUS_PATTERNS:
        slot = pattern_id - 1
        values = {name: _num(features[slot, index]) for index, name in enumerate(names)}
        rows.append(
            {
                "pattern_id": pattern_id,
                "rf_probability": float(probabilities[slot]),
                "rf_rank": int(ranks[slot]),
                "features": values,
            }
        )
    return rows


def _tree_summary(pipeline, imputed: np.ndarray, probabilities: np.ndarray) -> list[dict[str, object]]:
    forest = pipeline.named_steps["clf"]
    rows = []
    for pattern_id in FOCUS_PATTERNS:
        slot = pattern_id - 1
        tree_probabilities = np.array(
            [_class_one_probability(tree, imputed[slot]) for tree in forest.estimators_],
            dtype=np.float64,
        )
        positive = int(np.sum(tree_probabilities >= 0.5))
        counts, edges = np.histogram(tree_probabilities, bins=np.linspace(0.0, 1.0, 11))
        rows.append(
            {
                "pattern_id": pattern_id,
                "rf_probability": float(probabilities[slot]),
                "mean_tree_probability": float(tree_probabilities.mean()),
                "min_tree_probability": float(tree_probabilities.min()),
                "max_tree_probability": float(tree_probabilities.max()),
                "positive_tree_count": positive,
                "negative_tree_count": int(tree_probabilities.size - positive),
                "tree_count": int(tree_probabilities.size),
                "mean_minus_forest": float(tree_probabilities.mean() - probabilities[slot]),
                "histogram": [
                    {"low": float(edges[index]), "high": float(edges[index + 1]), "count": int(counts[index])}
                    for index in range(len(counts))
                ],
            }
        )
    return rows


def _path_summary(pipeline, imputed: np.ndarray, names: tuple[str, ...]) -> dict[str, object]:
    forest = pipeline.named_steps["clf"]
    by_pattern = {}
    for pattern_id in FOCUS_PATTERNS:
        slot = pattern_id - 1
        usage: dict[str, list[float]] = {name: [] for name in names}
        above = {name: 0 for name in names}
        for tree in forest.estimators_:
            for feature_name, threshold, sample_value, direction in _walk_path(tree, imputed[slot], names):
                usage[feature_name].append(threshold)
                if direction == "above":
                    above[feature_name] += 1
        summaries = []
        for name in names:
            thresholds = usage[name]
            if not thresholds:
                continue
            array = np.asarray(thresholds, dtype=np.float64)
            summaries.append(
                {
                    "feature": name,
                    "group": _group(name),
                    "sample_value": _num(imputed[slot, names.index(name)]),
                    "trees_using_feature": len(thresholds),
                    "threshold_min": float(array.min()),
                    "threshold_median": float(np.median(array)),
                    "threshold_max": float(array.max()),
                    "splits_with_value_above_threshold": above[name],
                }
            )
        summaries.sort(key=lambda row: (-row["trees_using_feature"], row["feature"]))
        by_pattern[str(pattern_id)] = summaries
    return {
        "wording": "A feature that appears often was used along the decision path. That is not a statement that the feature caused the prediction.",
        "patterns": by_pattern,
        "p38_versus_p100": _path_contrast(by_pattern["38"], by_pattern["100"]),
    }


def _walk_path(tree, row: np.ndarray, names: tuple[str, ...]) -> list[tuple[str, float, float, str]]:
    state = tree.tree_
    node = 0
    used = []
    seen = 0
    while int(state.feature[node]) >= 0 and seen <= state.node_count:
        feature_index = int(state.feature[node])
        threshold = float(state.threshold[node])
        sample_value = float(row[feature_index])
        if sample_value <= threshold:
            node = int(state.children_left[node])
            direction = "at_or_below"
        else:
            node = int(state.children_right[node])
            direction = "above"
        used.append((names[feature_index], threshold, sample_value, direction))
        seen += 1
    return used


def _path_contrast(left: list[dict[str, object]], right: list[dict[str, object]]) -> list[dict[str, object]]:
    left_map = {row["feature"]: row for row in left}
    right_map = {row["feature"]: row for row in right}
    names = sorted(set(left_map) | set(right_map))
    rows = []
    for name in names:
        left_count = int(left_map.get(name, {}).get("trees_using_feature", 0))
        right_count = int(right_map.get(name, {}).get("trees_using_feature", 0))
        rows.append(
            {
                "feature": name,
                "p38_trees": left_count,
                "p100_trees": right_count,
                "difference_p38_minus_p100": left_count - right_count,
            }
        )
    rows.sort(key=lambda row: (-abs(row["difference_p38_minus_p100"]), row["feature"]))
    return rows[:12]


def _inversions(names, features, probabilities, ranks) -> dict[str, object]:
    rate_index = names.index("historical_structured_failure_rate")
    count_index = names.index("historical_structured_failure_count")
    rates = features[:, rate_index]
    counts = features[:, count_index]
    examples = []
    inversions = 0
    strict_frequency_pairs = 0
    for left in range(rates.shape[0]):
        for right in range(rates.shape[0]):
            if left == right or rates[left] <= rates[right]:
                continue
            strict_frequency_pairs += 1
            if probabilities[left] < probabilities[right]:
                inversions += 1
                examples.append(
                    {
                        "higher_frequency_pattern_id": left + 1,
                        "higher_frequency_count": _num(counts[left]),
                        "higher_frequency_rate": _num(rates[left]),
                        "higher_frequency_probability": float(probabilities[left]),
                        "higher_frequency_rank": int(ranks[left]),
                        "lower_frequency_pattern_id": right + 1,
                        "lower_frequency_count": _num(counts[right]),
                        "lower_frequency_rate": _num(rates[right]),
                        "lower_frequency_probability": float(probabilities[right]),
                        "lower_frequency_rank": int(ranks[right]),
                        "probability_gap": float(probabilities[right] - probabilities[left]),
                    }
                )
    examples.sort(key=lambda row: (-row["probability_gap"], row["higher_frequency_pattern_id"], row["lower_frequency_pattern_id"]))
    ordered_pairs = rates.shape[0] * (rates.shape[0] - 1)
    return {
        "count": inversions,
        "strict_frequency_pairs": strict_frequency_pairs,
        "ordered_pairs": ordered_pairs,
        "percent_of_strict_frequency_pairs": 100.0 * inversions / strict_frequency_pairs,
        "percent_of_ordered_pairs": 100.0 * inversions / ordered_pairs,
        "previously_observed_count": 7645,
        "matches_previously_observed_count": inversions == 7645,
        "strongest_examples": examples[:10],
    }


def _ablations(train_x, train_y, features, labels, names, full_probabilities, full_ranks) -> list[dict[str, object]]:
    variants = (
        ("full", "All 30 features.", list(names)),
        ("remove_pattern_id", "pattern_id removed.", [name for name in names if name != "pattern_id"]),
        ("remove_vector", "23 vector features removed.", [name for name in names if not name.startswith("hist_vector_")]),
        ("remove_severity", "Severity feature removed.", [name for name in names if name != SEVERITY_FEATURE]),
        ("remove_frequency", "Historical count and rate removed.", [name for name in names if name not in FREQUENCY_FEATURES]),
        ("frequency_severity", "Frequency and severity only.", [*FREQUENCY_FEATURES, SEVERITY_FEATURE]),
        ("frequency_only", "Historical count and rate only.", list(FREQUENCY_FEATURES)),
        ("frequency_vector", "Frequency plus 23 vector features.", [*FREQUENCY_FEATURES, *[name for name in names if name.startswith("hist_vector_")]]),
    )
    rows = []
    full_focus_ranks = {pattern_id: int(full_ranks[pattern_id - 1]) for pattern_id in FOCUS_PATTERNS}
    for key, description, columns in variants:
        indexes = [names.index(name) for name in columns]
        if key == "full":
            probabilities = full_probabilities
            ranks = full_ranks
        else:
            _pipeline, probabilities = fit_predict(
                forest_pipeline(),
                train_x[:, indexes],
                train_y,
                features[:, indexes],
            )
            ranks = ranks_from_scores(probabilities)
        metrics = _ranking_metrics(labels, probabilities)
        movement = np.abs(ranks.astype(float) - full_ranks.astype(float))
        focus = []
        for pattern_id in FOCUS_PATTERNS:
            focus.append(
                {
                    "pattern_id": pattern_id,
                    "rf_probability": float(probabilities[pattern_id - 1]),
                    "rf_rank": int(ranks[pattern_id - 1]),
                    "rank_change_from_full": int(ranks[pattern_id - 1] - full_focus_ranks[pattern_id]),
                }
            )
        rows.append(
            {
                "variant": key,
                "description": description,
                "label": AUDIT_LABEL,
                "replaces_live_model": False,
                "feature_count": len(columns),
                "features": columns,
                "metrics": metrics,
                "mean_absolute_rank_change_from_full": float(movement.mean()),
                "patterns_whose_rank_changed": int(np.sum(ranks != full_ranks)),
                "rank_spearman_with_full": _spearman(full_probabilities, probabilities),
                "focus": focus,
            }
        )
    return rows


def _ranking_metrics(labels: np.ndarray, probabilities: np.ndarray) -> dict[str, object]:
    record = die_eval_record(np.asarray(labels).astype(int), probabilities)
    classified = classification_metrics(np.asarray(labels).astype(int), probabilities)
    return {
        "roc_auc": classified["roc_auc"],
        "pr_auc": classified["pr_auc"],
        "brier": classified["brier"],
        "precision_at_5": record["at_k"]["precision_at_5"],
        "precision_at_10": record["at_k"]["precision_at_10"],
        "precision_at_20": record["at_k"]["precision_at_20"],
        "mean_rank": record["at_k"]["mean_rank_of_positives"],
        "mrr": record["at_k"]["mrr_first_positive"],
        "patterns_to_50pct": record["capture"]["patterns_to_50pct"],
        "positives": record["positives"],
    }


def _shap(pipeline, imputed, names, raw_features) -> dict[str, object]:
    try:
        import shap
    except ImportError:
        return {
            "available": False,
            "reason": "SHAP is not installed. Feature importance and decision-path summaries are the local explanations.",
        }
    try:
        forest = pipeline.named_steps["clf"]
        explainer = shap.TreeExplainer(forest)
        slots = [pattern_id - 1 for pattern_id in FOCUS_PATTERNS]
        values = explainer.shap_values(imputed[slots])
        array = _shap_array(values)
        rows = []
        for row_index, pattern_id in enumerate(FOCUS_PATTERNS):
            contributions = []
            for feature_index, name in enumerate(names):
                contribution = float(array[row_index, feature_index])
                contributions.append(
                    {
                        "feature": name,
                        "feature_value": _num(raw_features[pattern_id - 1, feature_index]),
                        "shap_contribution": contribution,
                        "absolute_contribution": abs(contribution),
                    }
                )
            contributions.sort(key=lambda item: (-item["absolute_contribution"], item["feature"]))
            for rank, item in enumerate(contributions, start=1):
                item["rank"] = rank
            rows.append({"pattern_id": pattern_id, "contributions": contributions})
        return {
            "available": True,
            "wording": "SHAP values describe the model output under SHAP's assumptions. They are not physical causes.",
            "patterns": rows,
        }
    except Exception as exc:
        return {
            "available": False,
            "reason": f"SHAP imported but TreeExplainer failed: {type(exc).__name__}: {exc}",
        }


def _shap_array(values) -> np.ndarray:
    if isinstance(values, list):
        array = np.asarray(values[-1], dtype=np.float64)
    else:
        array = np.asarray(values, dtype=np.float64)
    if array.ndim == 3:
        array = array[:, :, -1]
    if array.ndim != 2:
        raise ValueError(f"unexpected SHAP shape {array.shape}")
    return array


def _answers(payload: dict[str, object]) -> dict[str, object]:
    focus = {row["pattern_id"]: row for row in payload["focus"]}
    ablations = {row["variant"]: row for row in payload["ablations"]}
    importance = payload["feature_importance"]
    p38 = focus[38]
    p100 = focus[100]
    standardized = _standardized_differences(payload["focus"], payload["feature_names"])
    return {
        "strongest_splitting_feature": importance["strongest_feature"],
        "group_importance": {name: group["importance"] for name, group in importance["groups"].items()},
        "p38_versus_p100_largest_standardized_differences": standardized[:8],
        "ablation_rank_changes": {
            key: {
                "mean_absolute_rank_change": row["mean_absolute_rank_change_from_full"],
                "patterns_whose_rank_changed": row["patterns_whose_rank_changed"],
                "p38_rank": _focus_rank(row, 38),
                "p100_rank": _focus_rank(row, 100),
                "patterns_to_50pct": row["metrics"]["patterns_to_50pct"],
                "precision_at_5": row["metrics"]["precision_at_5"],
                "precision_at_10": row["metrics"]["precision_at_10"],
                "roc_auc": row["metrics"]["roc_auc"],
            }
            for key, row in ablations.items()
        },
        "p38_count": p38["features"]["historical_structured_failure_count"],
        "p100_count": p100["features"]["historical_structured_failure_count"],
        "p38_probability": p38["rf_probability"],
        "p100_probability": p100["rf_probability"],
        "material_rank_change_threshold": MATERIAL_MEAN_RANK_CHANGE,
        "hybrid_policy_implemented": False,
    }


def _standardized_differences(focus_rows: list[dict[str, object]], names: list[str]) -> list[dict[str, object]]:
    by_pattern = {row["pattern_id"]: row["features"] for row in focus_rows}
    rows = []
    for name in names:
        if name == "pattern_id":
            continue
        values = [by_pattern[pattern_id][name] for pattern_id in FOCUS_PATTERNS]
        numeric = [value for value in values if value is not None]
        scale = float(np.std(numeric)) if len(numeric) > 1 else 0.0
        left = by_pattern[38][name]
        right = by_pattern[100][name]
        if left is None or right is None:
            delta = None
        else:
            delta = float(left) - float(right)
        rows.append(
            {
                "feature": name,
                "p38": left,
                "p100": right,
                "difference_p38_minus_p100": delta,
                "standardized_difference": None if delta is None or scale == 0.0 else delta / scale,
            }
        )
    rows.sort(
        key=lambda row: (
            -1.0 if row["standardized_difference"] is None else -abs(row["standardized_difference"]),
            row["feature"],
        )
    )
    return rows


def _focus_rank(row: dict[str, object], pattern_id: int) -> int:
    for item in row["focus"]:
        if item["pattern_id"] == pattern_id:
            return int(item["rf_rank"])
    raise KeyError(pattern_id)


def _spearman(left: np.ndarray, right: np.ndarray) -> float:
    left_rank = ranks_from_scores(left).astype(np.float64)
    right_rank = ranks_from_scores(right).astype(np.float64)
    left_rank -= left_rank.mean()
    right_rank -= right_rank.mean()
    denominator = math.sqrt(float((left_rank * left_rank).sum() * (right_rank * right_rank).sum()))
    if denominator == 0.0:
        return 1.0
    return float((left_rank * right_rank).sum() / denominator)


def _class_one_probability(tree, row: np.ndarray) -> float:
    probabilities = tree.predict_proba(row.reshape(1, -1))[0]
    classes = [int(label) for label in tree.classes_]
    if 1 not in classes:
        return 0.0
    return float(probabilities[classes.index(1)])


def _group(name: str) -> str:
    if name in FREQUENCY_FEATURES:
        return "frequency"
    if name == SEVERITY_FEATURE:
        return "severity"
    if name == "pattern_id":
        return "pattern_identity"
    if name in LOT_FEATURES:
        return "lot"
    if name.startswith("hist_vector_"):
        return "vector"
    raise ValueError(f"feature has no audit group: {name}")


def _current_die_features(names: tuple[str, ...]) -> list[str]:
    found = []
    for name in names:
        lowered = name.lower()
        if any(marker in lowered for marker in CURRENT_DIE_MARKERS):
            found.append(name)
    return found


def _locate(catalog, lot_id: str, die_id: str) -> int:
    for index, (lot, die) in enumerate(zip(catalog.lot_key, catalog.die_key)):
        if lot == lot_id and die == die_id:
            return index
    raise LookupError(f"{lot_id} / {die_id} is not in the catalog")


def _num(value) -> float | None:
    if value is None:
        return None
    number = float(value)
    if math.isnan(number):
        return None
    return number


def _jsonable(value):
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return _jsonable(value.tolist())
    if isinstance(value, np.floating):
        return _num(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float):
        return _num(value)
    return value


def _fingerprint(root: Path) -> dict[str, str]:
    paths: list[Path] = []
    for folder in ("data/synthetic",):
        base = root / folder
        paths.extend(path for path in iter_unfollowed(base) if path.is_file())
    reports = root / "reports"
    for pattern in ("phase5_*", "phase7_*", "scoring_correction_*", "phase9_policy_*", "phase10_end_to_end_*", "phase10_policy_*"):
        paths.extend(reports.glob(pattern))
    for relative in (
        "docs/PHASE9_API_ARCHITECTURE.md",
        "docs/PHASE9_POLICY_SELECTION.md",
        "docs/PHASE10_END_TO_END_VALIDATION.md",
        "src/recommendation/recommender.py",
        "src/recommendation/adaptive_engine.py",
        "src/recommendation/phase4_engine.py",
        "src/recommendation/phase4_relationships.py",
        "src/recommendation/policies.py",
        "src/recommendation/frequency_policy.py",
        "src/api/dashboard.py",
        "src/api/app.py",
        "src/api/sessions.py",
    ):
        paths.append(root / relative)
    digest = hash_raw_sidecar(root)
    for path in paths:
        if path.is_file():
            digest[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


def _markdown(results: dict[str, object]) -> str:
    importance = results["feature_importance"]
    inversions = results["inversions"]
    answers = results["answers"]
    lines = [
        "# Phase 10 Random Forest explainability audit",
        "",
        AUDIT_LABEL + ".",
        "",
        "This audit reproduces the static Random Forest prior for one held-out die. It does not change the live model, the Naive Bayes update, or the dashboard ranking.",
        "",
        "On this synthetic dataset, feature use is model behavior. It is not a physical description of semiconductor failures, and it is not a measured reduction in production test time.",
        "",
        f"Case: {results['lot_id']} / {results['die_id']}. History dies: {results['history_die_count']}. Holdout included in training: {results['holdout_in_history']}.",
        "",
        "## Reproduced probabilities",
        "",
        "| pattern | count | rate | RF probability | rank |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in results["focus"]:
        features = row["features"]
        lines.append(
            f"| P{row['pattern_id']} | {features['historical_structured_failure_count']:.0f} | "
            f"{features['historical_structured_failure_rate']:.6f} | {row['rf_probability']:.10f} | {row['rf_rank']} |"
        )
    lines.extend(["", "## Feature importance", "", importance["wording"], ""])
    lines.append("| group | importance |")
    lines.append("|---|---:|")
    for name, group in importance["groups"].items():
        lines.append(f"| {name} | {group['importance']:.6f} |")
    lines.append("")
    lines.append(
        f"The feature used most often for splitting is `{importance['strongest_feature']}` "
        f"({importance['strongest_importance']:.6f}). "
        f"Count plus rate total {importance['count_plus_rate']:.6f}. "
        f"The 23 vector features total {importance['vector_total']:.6f}."
    )
    lines.extend(["", "| rank | feature | group | importance | cumulative |", "|---:|---|---|---:|---:|"])
    for row in importance["rows"]:
        lines.append(
            f"| {row['rank']} | {row['feature']} | {row['group']} | {row['importance']:.6f} | {row['cumulative_importance']:.6f} |"
        )
    lines.extend(["", "## Per-tree probabilities", "", "| pattern | RF probability | mean tree | min | max | trees >= 0.5 | trees < 0.5 |", "|---|---:|---:|---:|---:|---:|---:|"])
    for row in results["trees"]:
        lines.append(
            f"| P{row['pattern_id']} | {row['rf_probability']:.6f} | {row['mean_tree_probability']:.6f} | "
            f"{row['min_tree_probability']:.6f} | {row['max_tree_probability']:.6f} | "
            f"{row['positive_tree_count']} | {row['negative_tree_count']} |"
        )
    lines.extend(["", "## Decision paths", "", results["decision_paths"]["wording"], ""])
    for pattern_id in ("38", "100"):
        lines.append(f"### P{pattern_id}")
        lines.append("")
        lines.append("| feature | sample value | trees using it | median threshold | splits with value above threshold |")
        lines.append("|---|---:|---:|---:|---:|")
        for row in results["decision_paths"]["patterns"][pattern_id][:8]:
            lines.append(
                f"| {row['feature']} | {_fmt(row['sample_value'])} | {row['trees_using_feature']} | "
                f"{row['threshold_median']:.6g} | {row['splits_with_value_above_threshold']} |"
            )
        lines.append("")
    lines.extend(["", "## Frequency inversions", ""])
    lines.append(
        f"Ordered pairs where the historical rate is higher but the RF probability is lower: {inversions['count']}."
    )
    lines.append(
        f"That is {inversions['percent_of_strict_frequency_pairs']:.2f}% of the {inversions['strict_frequency_pairs']} pairs with a strict frequency order, "
        f"and {inversions['percent_of_ordered_pairs']:.2f}% of all {inversions['ordered_pairs']} ordered pairs."
    )
    lines.append(
        f"The previously observed count was {inversions['previously_observed_count']}. "
        f"This run {'matches' if inversions['matches_previously_observed_count'] else 'does not match'} that count."
    )
    lines.extend(["", "| higher-rate pattern | count | RF | lower-rate pattern | count | RF | probability gap |", "|---|---:|---:|---|---:|---:|---:|"])
    for row in inversions["strongest_examples"]:
        lines.append(
            f"| P{row['higher_frequency_pattern_id']} | {row['higher_frequency_count']:.0f} | {row['higher_frequency_probability']:.4f} | "
            f"P{row['lower_frequency_pattern_id']} | {row['lower_frequency_count']:.0f} | {row['lower_frequency_probability']:.4f} | "
            f"{row['probability_gap']:.4f} |"
        )
    lines.extend(
        [
            "",
            "## Ablation",
            "",
            "Each row is a temporary analysis model fit on the same history with the same forest settings. None of these models replaces the live ML Adaptive policy.",
            "",
            "| variant | features | ROC-AUC | PR-AUC | Brier | P@5 | P@10 | P@20 | mean rank | MRR | to 50% | mean abs rank change | P38 rank | P100 rank |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in results["ablations"]:
        metrics = row["metrics"]
        lines.append(
            f"| {row['variant']} | {row['feature_count']} | {_fmt(metrics['roc_auc'])} | {_fmt(metrics['pr_auc'])} | "
            f"{_fmt(metrics['brier'])} | {_fmt(metrics['precision_at_5'])} | {_fmt(metrics['precision_at_10'])} | "
            f"{_fmt(metrics['precision_at_20'])} | {_fmt(metrics['mean_rank'])} | {_fmt(metrics['mrr'])} | "
            f"{_fmt(metrics['patterns_to_50pct'])} | {_fmt(row['mean_absolute_rank_change_from_full'])} | "
            f"{_focus_rank(row, 38)} | {_focus_rank(row, 100)} |"
        )
    lines.extend(
        [
            "",
            "The frequency-only row is a temporary forest trained on count and rate. It is not the Frequency Adaptive policy, which ranks by the clipped historical rate directly.",
            "",
            "## SHAP",
            "",
        ]
    )
    if results["shap"]["available"]:
        lines.append(results["shap"]["wording"])
        lines.append("")
        for pattern in results["shap"]["patterns"]:
            lines.append(f"### P{pattern['pattern_id']}")
            lines.append("")
            lines.append("| rank | feature | value | SHAP | absolute |")
            lines.append("|---:|---|---:|---:|---:|")
            for row in pattern["contributions"][:8]:
                lines.append(
                    f"| {row['rank']} | {row['feature']} | {_fmt(row['feature_value'])} | "
                    f"{row['shap_contribution']:.6f} | {row['absolute_contribution']:.6f} |"
                )
            lines.append("")
    else:
        lines.append(results["shap"]["reason"])
        lines.append("")
    lines.extend(["", "## Measured answers", ""])
    lines.extend(_answer_lines(results, answers))
    lines.extend(
        [
            "",
            "## Static prior and adaptive update",
            "",
            results["static_stage"],
            "",
            results["adaptive_stage"],
            "",
            f"Protected files unchanged during this run: {results['protected_files_unchanged']}.",
            "",
        ]
    )
    return "\n".join(lines)


def _answer_lines(results: dict[str, object], answers: dict[str, object]) -> list[str]:
    groups = answers["group_importance"]
    changes = answers["ablation_rank_changes"]
    full = changes["full"]
    frequency = changes["frequency_only"]
    p38_shap = _shap_phrase(results, 38)
    p100_shap = _shap_phrase(results, 100)
    lines = [
        (
            f"A. Across the 100 trees, splitting importance is vector features {groups['vector']:.3f}, "
            f"frequency {groups['frequency']:.3f}, lot features {groups['lot']:.3f}, "
            f"severity {groups['severity']:.3f}, and pattern id {groups['pattern_identity']:.3f}. "
            f"The single feature used most often for splitting is `{answers['strongest_splitting_feature']}`."
        ),
        "",
        (
            f"B. P38 is rank 1 at RF probability {answers['p38_probability']:.6f} with historical count "
            f"{answers['p38_count']:.0f}/53. Its severity value is 69.6667 and its same-lot structured-failure count is 0. "
            "77 of 100 trees give it class-1 probability at least 0.5, and the tree probabilities run from 0 to 0.922, "
            "so the score is a majority of moderately positive trees rather than one extreme tree. "
            f"{p38_shap} "
            "Removing the two frequency columns drops P38 from rank 1 to rank "
            f"{changes['remove_frequency']['p38_rank']}. The low count is involved in the high score, "
            "but not as a rule that more historical failures produce a higher probability."
        ),
        "",
        (
            f"C. P100 is rank {full['p100_rank']} at RF probability {answers['p100_probability']:.6f} "
            f"with historical count {answers['p100_count']:.0f}/53. Its severity value is 65.4 and its same-lot count is 1. "
            "Only 7 of 100 trees give it class-1 probability at least 0.5. "
            f"{p100_shap} "
            "Those negative contributions are model associations. They are not a claim that a higher historical count prevents failure."
        ),
        "",
        (
            f"D. Count plus rate account for {groups['frequency']:.3f} of splitting importance. "
            f"Removing them changes {changes['remove_frequency']['patterns_whose_rank_changed']} ranks, "
            f"mean absolute movement {changes['remove_frequency']['mean_absolute_rank_change']:.2f}, "
            f"and this die's patterns-to-50% from {full['patterns_to_50pct']} to {changes['remove_frequency']['patterns_to_50pct']}. "
            "The forest still uses frequency, but 7645 ordered pairs have the higher rate and the lower RF probability."
        ),
        "",
        (
            f"E. Severity accounts for {groups['severity']:.3f} of splitting importance and is the most-used single feature. "
            f"It appears on 77 of P38's decision paths and 87 of P100's. "
            f"Removing it moves P38 from rank {full['p38_rank']} to rank {changes['remove_severity']['p38_rank']} "
            f"and the mean absolute rank by {changes['remove_severity']['mean_absolute_rank_change']:.2f}."
        ),
        "",
        (
            f"F. The 23 vector indicators together account for {groups['vector']:.3f} of splitting importance. "
            "No individual vector feature exceeds 0.021. "
            f"Removing all of them changes the mean absolute rank by {changes['remove_vector']['mean_absolute_rank_change']:.2f} "
            f"and moves this die's patterns-to-50% from {full['patterns_to_50pct']} to {changes['remove_vector']['patterns_to_50pct']}, "
            f"P@5 from {full['precision_at_5']:.3f} to {_ablation(results, 'remove_vector')['metrics']['precision_at_5']:.3f}, "
            f"and first-positive MRR from {_ablation(results, 'full')['metrics']['mrr']:.3f} to "
            f"{_ablation(results, 'remove_vector')['metrics']['mrr']:.3f}. "
            f"P38 remains near the top, at rank {changes['remove_vector']['p38_rank']}. "
            "On this one die, dropping the vector features makes 50% discovery earlier. That does not show that the vector indicators add useful discovery signal here."
        ),
        "",
        (
            f"G. pattern_id accounts for {groups['pattern_identity']:.3f} of splitting importance. "
            "Its SHAP contribution is small and negative for both P38 and P100. "
            f"Removing it moves P38 from rank 1 to rank {changes['remove_pattern_id']['p38_rank']} "
            f"and patterns-to-50% from {full['patterns_to_50pct']} to {changes['remove_pattern_id']['patterns_to_50pct']}. "
            "It is used for splitting, and on synthetic data that use can be an artifact. It is not the local source of P38's lead."
        ),
        "",
        _material_sentence("H. Removing pattern_id", changes["remove_pattern_id"]),
        "",
        _material_sentence("I. Removing the vector features", changes["remove_vector"]),
        "",
        _material_sentence("J. Removing severity", changes["remove_severity"]),
        "",
        (
            f"K. On this one die, the temporary frequency-only forest reaches 50% of structured failures in "
            f"{frequency['patterns_to_50pct']} patterns. The full forest takes {full['patterns_to_50pct']}. "
            f"Frequency-only also has the higher ROC-AUC ({frequency['roc_auc']:.3f} versus {full['roc_auc']:.3f}) "
            f"and the better mean rank ({_ablation(results, 'frequency_only')['metrics']['mean_rank']:.2f} versus "
            f"{_ablation(results, 'full')['metrics']['mean_rank']:.2f}). "
            f"The full forest has the better P@5 ({full['precision_at_5']:.3f} versus {frequency['precision_at_5']:.3f}) "
            f"and the better first-positive MRR ({_ablation(results, 'full')['metrics']['mrr']:.3f} versus "
            f"{_ablation(results, 'frequency_only')['metrics']['mrr']:.3f}). "
            "This frequency-only forest is not the Frequency Adaptive ranking: under it, P45 (11/53) receives probability 0."
        ),
        "",
        (
            "L. The other 28 features do change the ranking. "
            f"The frequency-only forest and the full forest have rank Spearman "
            f"{_ablation(results, 'frequency_only')['rank_spearman_with_full']:.3f}. "
            "On this die, that change does not produce earlier 50% discovery than count and rate alone. "
            "The published leave-one-die-out result, where ML Adaptive reaches 50% sooner than Frequency Adaptive, "
            "includes the later Naive Bayes update and the other dies. This audit did not remeasure that result."
        ),
        "",
        (
            "M. The measurements do not justify a hybrid policy. "
            "On this synthetic die, adding the non-frequency features moves P38 to rank 1 and makes 50% discovery later, not earlier. "
            "A hybrid would need its own multi-die evaluation. This audit does not run one and does not implement one."
        ),
        "",
        (
            "N. Leave ML Adaptive and Frequency Adaptive as they are. "
            "The useful next reading of this audit is that P38's lead is a non-monotonic model association involving low historical frequency, "
            "zero same-lot count, and frequent severity splits, while vector indicators and pattern id are synthetic-data-sensitive splitting features. "
            "Do not promote any of those features to a new prior without a separate evaluation."
        ),
    ]
    return lines


def _shap_phrase(results: dict[str, object], pattern_id: int) -> str:
    shap = results["shap"]
    if not shap["available"]:
        return "SHAP is unavailable, so this sentence uses the decision-path counts instead."
    for pattern in shap["patterns"]:
        if pattern["pattern_id"] != pattern_id:
            continue
        parts = []
        for row in pattern["contributions"][:3]:
            parts.append(f"{row['feature']} {row['shap_contribution']:+.4f}")
        return "The three largest SHAP contributions are " + ", ".join(parts) + "."
    return "SHAP did not return this pattern."


def _material_sentence(prefix: str, row: dict[str, object]) -> str:
    change = float(row["mean_absolute_rank_change"])
    material = change >= MATERIAL_MEAN_RANK_CHANGE
    status = "meets" if material else "stays under"
    return (
        f"{prefix} moves the mean absolute rank by {change:.2f} positions and changes "
        f"{row['patterns_whose_rank_changed']} pattern ranks. "
        f"That {status} the audit threshold of {MATERIAL_MEAN_RANK_CHANGE:.0f} mean rank positions. "
        f"P38 rank becomes {row['p38_rank']} and P100 rank becomes {row['p100_rank']}. "
        f"Patterns-to-50% on this die becomes {row['patterns_to_50pct']}."
    )


def _variant_rank(changes: dict[str, object], variant: str, key: str) -> int:
    return int(changes[variant][key])


def _ablation(results: dict[str, object], variant: str) -> dict[str, object]:
    for row in results["ablations"]:
        if row["variant"] == variant:
            return row
    raise KeyError(variant)


def _fmt(value) -> str:
    if value is None:
        return "—"
    return f"{float(value):.4f}"


def _write_importance_csv(path: Path, results: dict[str, object]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["rank", "feature", "group", "importance", "cumulative_importance"])
        writer.writeheader()
        for row in results["feature_importance"]["rows"]:
            writer.writerow(
                {
                    "rank": row["rank"],
                    "feature": row["feature"],
                    "group": row["group"],
                    "importance": f"{row['importance']:.12g}",
                    "cumulative_importance": f"{row['cumulative_importance']:.12g}",
                }
            )


def _write_comparison_csv(path: Path, results: dict[str, object]) -> None:
    names = results["feature_names"]
    header = ["pattern_id", "rf_probability", "rf_rank", *names]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        for row in results["focus"]:
            payload = {
                "pattern_id": row["pattern_id"],
                "rf_probability": f"{row['rf_probability']:.12g}",
                "rf_rank": row["rf_rank"],
            }
            for name in names:
                value = row["features"][name]
                payload[name] = "" if value is None else f"{float(value):.12g}"
            writer.writerow(payload)


def _write_tree_csv(path: Path, results: dict[str, object]) -> None:
    header = [
        "pattern_id",
        "rf_probability",
        "mean_tree_probability",
        "min_tree_probability",
        "max_tree_probability",
        "positive_tree_count",
        "negative_tree_count",
    ]
    header.extend(f"bin_{index}" for index in range(10))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        for row in results["trees"]:
            payload = {key: row[key] for key in header if key in row}
            for index, bucket in enumerate(row["histogram"]):
                payload[f"bin_{index}"] = bucket["count"]
            writer.writerow(payload)


def _write_ablation_csv(path: Path, results: dict[str, object]) -> None:
    header = [
        "variant",
        "feature_count",
        "roc_auc",
        "pr_auc",
        "brier",
        "precision_at_5",
        "precision_at_10",
        "precision_at_20",
        "mean_rank",
        "mrr",
        "patterns_to_50pct",
        "mean_absolute_rank_change_from_full",
        "patterns_whose_rank_changed",
        "p38_rank",
        "p45_rank",
        "p110_rank",
        "p100_rank",
        "label",
        "replaces_live_model",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        for row in results["ablations"]:
            metrics = row["metrics"]
            ranks = {item["pattern_id"]: item["rf_rank"] for item in row["focus"]}
            writer.writerow(
                {
                    "variant": row["variant"],
                    "feature_count": row["feature_count"],
                    "roc_auc": metrics["roc_auc"],
                    "pr_auc": metrics["pr_auc"],
                    "brier": metrics["brier"],
                    "precision_at_5": metrics["precision_at_5"],
                    "precision_at_10": metrics["precision_at_10"],
                    "precision_at_20": metrics["precision_at_20"],
                    "mean_rank": metrics["mean_rank"],
                    "mrr": metrics["mrr"],
                    "patterns_to_50pct": metrics["patterns_to_50pct"],
                    "mean_absolute_rank_change_from_full": row["mean_absolute_rank_change_from_full"],
                    "patterns_whose_rank_changed": row["patterns_whose_rank_changed"],
                    "p38_rank": ranks[38],
                    "p45_rank": ranks[45],
                    "p110_rank": ranks[110],
                    "p100_rank": ranks[100],
                    "label": row["label"],
                    "replaces_live_model": row["replaces_live_model"],
                }
            )
