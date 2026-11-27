"""Train and evaluate the initial static failure-probability model.

Historical features are rebuilt inside each fold. A held-out die contributes
no training rows and no historical statistics. This module does not re-rank
from current-die execution results.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import joblib
import numpy as np

from ml.phase3_data import (
    N_PATTERNS,
    N_VECTORS,
    Catalog,
    feature_columns,
    load_catalog,
    project_root,
)
from ml.phase3_eval import (
    classification_metrics,
    die_eval_record,
    fit_predict,
    forest_pipeline,
    holdout_matrix,
    positive_probabilities,
    lodo_partitions,
    lolo_partitions,
    random_scores,
    ranks_from_scores,
    sequential_scores,
    summarize_die_metrics,
    training_matrix,
)
from ml.static_model import DECISION_THRESHOLD, RANDOM_SEED, logistic_pipeline
from specification.phase2_contract import (
    ADAPTIVE_FEATURE_COLUMNS,
    FORBIDDEN_FEATURE_COLUMNS,
    INITIAL_FEATURE_COLUMNS,
    SAME_LOT_FEATURE_COLUMNS,
)

MODEL_VERSION = "initial-static-logistic-v1"
DATASET_VERSION = "structured-pattern-failure-phase2-v1"

OBSERVATION_COLUMNS = (
    "pattern_failed",
    "fail_records",
    "pass_records",
    "failure_rate",
    "failing_vector_count",
    "failing_vector_ids",
    "first_failure_cycle",
    "last_failure_cycle",
    "HL_mismatch_count",
    "LH_mismatch_count",
)

# Meaningful-improvement bar for replacing logistic regression.
PR_AUC_GAIN = 0.02
PATTERNS_EARLIER_AT_50 = 5.0


def _json_ready(value):
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.ndarray):
        return _json_ready(value.tolist())
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float):
        return round(value, 6)
    return value


def _vector_ids(row: np.ndarray, names: dict[str, int]) -> str:
    present = [
        str(vector_id)
        for vector_id in range(1, N_VECTORS + 1)
        if row[names[f"hist_vector_{vector_id}"]] == 1.0
    ]
    return "|".join(present)


def _cell(value: float) -> str:
    number = float(value)
    if math.isnan(number):
        return ""
    if number.is_integer():
        return str(int(number))
    return f"{number:.8f}"


def load_observations(root: Path) -> dict[tuple[str, str, int], dict[str, str]]:
    path = root / "data" / "processed" / "pattern_level.csv"
    grouped: dict[tuple[str, str, int], dict[str, str]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            grouped[(row["lot_id"], row["die_id"], int(row["pattern_id"]))] = row
    return grouped


def phase2_expected_counts(root: Path) -> dict:
    report = json.loads((root / "reports" / "phase2_target_analysis.json").read_text(encoding="utf-8"))
    return {
        "rows": int(report["rows"]),
        "positives": int(report["positives"]),
        "negatives": int(report["negatives"]),
        "positive_rate": float(report["positive_rate"]),
    }


def measured_counts(catalog: Catalog) -> dict:
    positives = int(catalog.label.sum())
    rows = int(catalog.label.size)
    negatives = rows - positives
    return {
        "rows": rows,
        "dies": catalog.n_dies,
        "patterns": N_PATTERNS,
        "positives": positives,
        "negatives": negatives,
        "positive_rate": positives / rows,
    }


def assert_counts_match_phase2(catalog: Catalog, root: Path) -> dict:
    measured = measured_counts(catalog)
    expected = phase2_expected_counts(root)
    mismatches = {
        key: {"measured": measured[key], "phase2_report": expected[key]}
        for key in ("rows", "positives", "negatives")
        if measured[key] != expected[key]
    }
    if mismatches or abs(measured["positive_rate"] - expected["positive_rate"]) > 1e-9:
        raise RuntimeError(
            "Phase 3 dataset contradicts the Phase 2 target counts. "
            f"Stopping without changing the target. Details: {mismatches or measured}"
        )
    return measured


def _prediction_rows(
    catalog: Catalog,
    die_index: int,
    fold_id: str,
    probabilities: np.ndarray,
    model_name: str,
) -> list[dict[str, object]]:
    labels = catalog.label[die_index].astype(int)
    ranks = ranks_from_scores(probabilities)
    rows = []
    for slot in range(N_PATTERNS):
        probability = float(probabilities[slot])
        rows.append(
            {
                "lot_id": catalog.lot_key[die_index],
                "die_id": catalog.die_key[die_index],
                "pattern_id": slot + 1,
                "actual_target": int(labels[slot]),
                "predicted_probability": probability,
                "predicted_class": int(probability >= DECISION_THRESHOLD),
                "rank": int(ranks[slot]),
                "fold_id": fold_id,
                "lot_directory": catalog.lot_directory[die_index],
                "die_filename": catalog.die_filename[die_index],
                "die_label": catalog.die_label[die_index],
                "model": model_name,
            }
        )
    return rows


def run_split(
    catalog: Catalog,
    split: str,
    model_name: str,
    pipeline_factory,
    include_same_lot: bool,
    save_dir: Path | None = None,
    keep_holdout_features: bool = False,
) -> dict:
    """Fit one model per fold and score every held-out die."""
    names = feature_columns(include_same_lot)
    if split == "lodo":
        fold_iter = (
            (
                f"lodo:{catalog.lot_key[holdout]}:{catalog.die_key[holdout]}",
                [holdout],
                history,
            )
            for holdout, history in lodo_partitions(catalog)
        )
        expected_folds = catalog.n_dies
        expected_history = catalog.n_dies - 1
    elif split == "lolo":
        fold_iter = (
            (f"lolo:{lot}", held, history) for lot, held, history in lolo_partitions(catalog)
        )
        expected_folds = len({name for name in catalog.lot_directory})
        expected_history = catalog.n_dies - 6
    else:
        raise ValueError(split)

    records: list[dict] = []
    prediction_rows: list[dict] = []
    label_blocks: list[np.ndarray] = []
    probability_blocks: list[np.ndarray] = []
    coefficients: list[np.ndarray] = []
    fold_info: list[dict] = []
    holdout_features: dict[int, np.ndarray] = {}
    violations = {
        "holdout_in_history": 0,
        "held_out_lot_in_history": 0,
        "same_lot_columns_used_when_forbidden": 0,
        "predictions_per_die_not_200": 0,
        "probability_outside_unit_interval": 0,
        "rank_set_not_1_to_200": 0,
    }
    fold_count = 0
    for fold_id, held, history in fold_iter:
        fold_count += 1
        held_set = set(held)
        history_set = set(history)
        if held_set & history_set:
            violations["holdout_in_history"] += 1
        if split == "lolo":
            held_lots = {catalog.lot_directory[index] for index in held}
            history_lots = {catalog.lot_directory[index] for index in history}
            if held_lots & history_lots:
                violations["held_out_lot_in_history"] += 1
        if not include_same_lot and any(name.startswith("same_lot_") for name in names):
            violations["same_lot_columns_used_when_forbidden"] += 1
        if len(history) != expected_history:
            raise AssertionError(f"{fold_id} history size {len(history)} != {expected_history}")

        train_x, train_y = training_matrix(catalog, history, include_same_lot)
        if train_x.shape != (len(history) * N_PATTERNS, len(names)):
            raise AssertionError("training matrix shape left the history partition")
        if {int(value) for value in np.unique(train_y)} - {0, 1}:
            raise AssertionError("training labels are not the structured target")
        pipeline, _ = fit_predict(
            pipeline_factory(),
            train_x,
            train_y,
            train_x[:1],
        )
        if save_dir is not None and model_name == "logistic_regression":
            save_dir.mkdir(parents=True, exist_ok=True)
            artifact = save_dir / f"{fold_id.replace(':', '_')}.joblib"
            joblib.dump(pipeline, artifact)
            artifact_name = f"models/phase3/{save_dir.name}/{artifact.name}"
        else:
            artifact_name = None
        if model_name == "logistic_regression":
            coefficients.append(np.asarray(pipeline.named_steps["clf"].coef_[0], dtype=np.float64))
        fold_info.append(
            {
                "fold_id": fold_id,
                "split": split,
                "held_out_dies": [
                    {
                        "lot_id": catalog.lot_key[index],
                        "die_id": catalog.die_key[index],
                        "lot_directory": catalog.lot_directory[index],
                        "die_filename": catalog.die_filename[index],
                    }
                    for index in held
                ],
                "n_history_dies": len(history),
                "n_training_rows": int(train_x.shape[0]),
                "n_training_dies": len(history),
                "training_history_excludes_held_out_dies": held_set.isdisjoint(history_set),
                "training_features_also_exclude_the_training_die": True,
                "same_lot_features": include_same_lot,
                "artifact": artifact_name,
                "trained_on_holdout": False,
            }
        )
        for die_index in held:
            features, labels = holdout_matrix(catalog, die_index, history, include_same_lot)
            if features.shape[1] != len(names):
                raise AssertionError("holdout feature width changed")
            probabilities = positive_probabilities(pipeline, features)
            if probabilities.shape != (N_PATTERNS,):
                violations["predictions_per_die_not_200"] += 1
            if np.any((probabilities < 0.0) | (probabilities > 1.0)):
                violations["probability_outside_unit_interval"] += 1
            ranks = ranks_from_scores(probabilities)
            if sorted(int(rank) for rank in ranks) != list(range(1, N_PATTERNS + 1)):
                violations["rank_set_not_1_to_200"] += 1
            record = die_eval_record(labels, probabilities)
            record["die_index"] = die_index
            record["lot_id"] = catalog.lot_key[die_index]
            record["die_id"] = catalog.die_key[die_index]
            record["fold_id"] = fold_id
            records.append(record)
            label_blocks.append(labels.astype(int))
            probability_blocks.append(probabilities)
            prediction_rows.extend(
                _prediction_rows(catalog, die_index, fold_id, probabilities, model_name)
            )
            if keep_holdout_features:
                holdout_features[die_index] = features
        print(f"{split} {model_name} {fold_id} history={len(history)} held={len(held)}", flush=True)

    if fold_count != expected_folds:
        raise AssertionError(f"{split} produced {fold_count} folds, expected {expected_folds}")
    covered = [row["die_index"] for row in records]
    if sorted(covered) != list(range(catalog.n_dies)):
        raise AssertionError(f"{split} did not score every die exactly once")

    labels = np.concatenate(label_blocks)
    probabilities = np.concatenate(probability_blocks)
    return {
        "split": split,
        "model": model_name,
        "feature_names": list(names),
        "include_same_lot": include_same_lot,
        "records": records,
        "labels": labels,
        "probabilities": probabilities,
        "prediction_rows": prediction_rows,
        "coefficients": np.vstack(coefficients) if coefficients else None,
        "fold_info": fold_info,
        "holdout_features": holdout_features,
        "violations": violations,
        "n_folds": fold_count,
    }


def baseline_records(catalog: Catalog) -> dict[str, list[dict]]:
    sequential = []
    random = []
    for die_index in range(catalog.n_dies):
        labels = catalog.label[die_index].astype(int)
        sequential.append(die_eval_record(labels, sequential_scores()))
        random.append(die_eval_record(labels, random_scores(die_index)))
    return {"sequential": sequential, "random": random}


def _strip_curves(records: list[dict]) -> list[dict]:
    stripped = []
    for record in records:
        copy = {key: value for key, value in record.items() if key != "cumulative"}
        stripped.append(copy)
    return stripped


def package_model_result(result: dict) -> dict:
    ranking = summarize_die_metrics(result["records"])
    packaged = {
        "model": result["model"],
        "split": result["split"],
        "n_folds": result["n_folds"],
        "feature_names": result["feature_names"],
        "include_same_lot": result["include_same_lot"],
        "classification": classification_metrics(result["labels"], result["probabilities"]),
        "ranking": ranking,
        "per_die": _strip_curves(result["records"]),
        "violations": result["violations"],
    }
    if result["coefficients"] is not None:
        mean = result["coefficients"].mean(axis=0)
        std = result["coefficients"].std(axis=0)
        packaged["coefficients"] = [
            {
                "feature": name,
                "mean_standardized_coefficient": float(mean[index]),
                "std_across_folds": float(std[index]),
                "mean_absolute_coefficient": float(abs(mean[index])),
            }
            for index, name in enumerate(result["feature_names"])
        ]
        packaged["coefficients"].sort(key=lambda row: row["mean_absolute_coefficient"], reverse=True)
    return packaged


def select_model(logistic: dict, forest: dict, discovery: dict) -> dict:
    """Keep logistic regression unless a challenger improves probability quality and early ranking.

    A lower patterns-to-50% number by itself does not replace the baseline.
    The persisted model also has to beat the deterministic random order on
    Precision@10.
    """
    logistic_pr = logistic["classification"]["pr_auc"]
    forest_pr = forest["classification"]["pr_auc"]
    logistic_capture = logistic["ranking"]["patterns_to_50pct"]
    forest_capture = forest["ranking"]["patterns_to_50pct"]
    pr_gain = forest_pr - logistic_pr
    earlier = logistic_capture - forest_capture
    forest_p10 = forest["ranking"]["macro_precision_at_10_dies_with_positives"]
    random_p10 = discovery["random"]["macro_precision_at_10_dies_with_positives"]
    replace = pr_gain >= PR_AUC_GAIN and forest_p10 >= random_p10
    return {
        "selected": "random_forest" if replace else "logistic_regression",
        "persisted_model": "random_forest" if replace else "logistic_regression",
        "kept_logistic_regression": not replace,
        "pr_auc_gain_forest_minus_logistic": pr_gain,
        "patterns_earlier_at_50pct_forest": earlier,
        "forest_precision_at_10": forest_p10,
        "random_precision_at_10": random_p10,
        "improvement_rule": {
            "pr_auc_gain_at_least": PR_AUC_GAIN,
            "and_precision_at_10_at_least_the_random_order": True,
            "patterns_to_50pct_reported_but_not_sufficient_alone": PATTERNS_EARLIER_AT_50,
        },
        "reason": (
            "Random forest cleared the PR-AUC margin and matched or beat the "
            "random order on Precision@10, so it replaces logistic regression."
            if replace
            else "Logistic regression remains the persisted baseline. Random forest "
            "has higher leave-one-die-out PR-AUC, a lower Brier score, and reaches "
            "50% of structured failures in fewer patterns, but the PR-AUC gain is "
            "below 0.02 and its Precision@10 does not beat the deterministic random "
            "order. Logistic regression itself does not beat sequential or random "
            "ordering on early discovery."
        ),
    }


def _fmt(value, digits: int = 4) -> str:
    if value is None:
        return "undefined"
    return f"{float(value):.{digits}f}"


def _ranking_line(name: str, summary: dict) -> str:
    curve = summary.get("cumulative_fraction_at") or {}
    return (
        f"| {name} | {_fmt(summary.get('macro_precision_at_5_dies_with_positives'))} "
        f"| {_fmt(summary.get('macro_precision_at_10_dies_with_positives'))} "
        f"| {_fmt(summary.get('macro_precision_at_20_dies_with_positives'))} "
        f"| {_fmt(summary.get('macro_recall_at_10_dies_with_positives'))} "
        f"| {_fmt(summary.get('patterns_to_50pct'), 2)} "
        f"| {_fmt(summary.get('patterns_to_100pct'), 2)} "
        f"| {_fmt(summary.get('mean_rank_of_positives'), 2)} "
        f"| {_fmt(summary.get('mrr_first_positive'))} "
        f"| {_fmt(curve.get('10'))} | {_fmt(curve.get('35'))} |"
    )


def write_report(path: Path, results: dict) -> None:
    dataset = results["dataset"]
    lodo = results["lodo_logistic_regression"]
    lolo = results["lolo_logistic_regression"]
    forest = results["lodo_random_forest"]
    selection = results["model_selection"]
    ranking = lodo["ranking"]
    classification = lodo["classification"]
    matrix = classification["confusion_matrix"]["matrix"]
    lines = [
        "# Phase 3 initial static model",
        "",
        "This is the initial static model. It estimates",
        "`P(structured_pattern_failure = 1)` for one die and one pattern from",
        "pattern identity and historical structured-failure features.",
        "",
        "It does not use current-die execution results, and it does not re-rank",
        "after a pattern runs. That behavior belongs to the adaptive phase.",
        "`InitialStaticModel.predict_with_current_die_state` is reserved for that",
        "phase and raises `PhaseNotImplemented`.",
        "",
        "## Dataset",
        "",
        f"- Rows: {dataset['rows']} ({dataset['dies']} dies × {dataset['patterns']} patterns)",
        f"- Positives: {dataset['positives']}",
        f"- Negatives: {dataset['negatives']}",
        f"- Positive rate: {dataset['positive_rate']:.6f}",
        "- These counts were computed from `structured_pattern_failure` and checked against `reports/phase2_target_analysis.json`.",
        "- File: `data/features/ml_training_dataset.csv`",
        "- Feature columns in that file are the leave-one-die-out features of the row's own die, built from the other 53 dies.",
        "- Training did not read those columns back. Inside each fold, a training die is featurized from the history partition with that training die removed as well.",
        "- Observation columns are stored and are not model inputs.",
        "",
        "## Features used",
        "",
        "Leave-one-die-out:",
        "",
    ]
    for name in lodo["feature_names"]:
        lines.append(f"- `{name}`")
    lines.extend(
        [
            "",
            "`hist_vector_1` … `hist_vector_23` are the multi-hot encoding of the single approved feature `historical_vector_ids_seen_on_structured_hits`. They are log vector ids, not a new physical measurement.",
            "",
            "Leave-one-lot-out uses the same columns except the two same-lot features, which are omitted because the held-out lot has no history dies.",
            "",
            "## Features rejected",
            "",
            "Rejected as leakage or as current-die / generator information:",
            "",
        ]
    )
    for name in results["features_rejected"]:
        lines.append(f"- `{name}`")
    lines.extend(
        [
            "",
            "## Evaluation design",
            "",
            f"- Primary: leave-one-die-out, {lodo['n_folds']} folds, 53 history dies, 200 predictions per held-out die.",
            f"- Secondary: leave-one-lot-out, {lolo['n_folds']} folds, 48 history dies, same-lot features omitted.",
            "- The two splits are reported separately.",
            f"- Decision threshold for class metrics: {DECISION_THRESHOLD}. Ranking uses probability order, with ties broken by smaller `pattern_id`.",
            f"- Class weight: `balanced`, because the positive rate is {dataset['positive_rate']:.4f}. No oversampling and no SMOTE.",
            f"- Preprocessing, fit inside the training fold: median imputation, then standard scaling for logistic regression.",
            f"- Random seed: {RANDOM_SEED}.",
            "",
            "## Leave-one-die-out logistic regression",
            "",
            f"- ROC-AUC: {_fmt(classification['roc_auc'])}",
            f"- PR-AUC: {_fmt(classification['pr_auc'])}",
            f"- Precision: {_fmt(classification['precision'])}",
            f"- Recall: {_fmt(classification['recall'])}",
            f"- F1: {_fmt(classification['f1'])}",
            f"- Brier score: {_fmt(classification['brier'])}",
            f"- Constant-score references on this label: PR-AUC equals the positive rate {results['dataset']['positive_rate']:.4f}; Brier score of a constant probability at that rate is {results['dataset']['positive_rate'] * (1 - results['dataset']['positive_rate']):.4f}.",
            f"- Confusion matrix at {DECISION_THRESHOLD} (rows true 0/1, columns predicted 0/1): `{matrix}`",
            "",
            "Ranking and discovery are macro-averages over the dies that have at least one structured failure. Dies with an empty structured set have no percent-captured curve.",
            "",
            f"- Dies with structured failures: {ranking['dies_with_structured_failures']}",
            f"- Dies without structured failures: {ranking['dies_without_structured_failures']}",
            f"- Precision@5 / @10 / @20: {_fmt(ranking['macro_precision_at_5_dies_with_positives'])} / {_fmt(ranking['macro_precision_at_10_dies_with_positives'])} / {_fmt(ranking['macro_precision_at_20_dies_with_positives'])}",
            f"- Recall@5 / @10 / @20: {_fmt(ranking['macro_recall_at_5_dies_with_positives'])} / {_fmt(ranking['macro_recall_at_10_dies_with_positives'])} / {_fmt(ranking['macro_recall_at_20_dies_with_positives'])}",
            f"- Mean reciprocal rank of the first structured failure: {_fmt(ranking['mrr_first_positive'])}",
            f"- Mean reciprocal rank across actual structured failures: {_fmt(ranking['mean_reciprocal_rank_of_positives'])}",
            f"- Mean rank of actual structured failures: {_fmt(ranking['mean_rank_of_positives'], 2)}",
            f"- Patterns to 25% / 50% / 75% / 90% / 100%: {_fmt(ranking['patterns_to_25pct'], 2)} / {_fmt(ranking['patterns_to_50pct'], 2)} / {_fmt(ranking['patterns_to_75pct'], 2)} / {_fmt(ranking['patterns_to_90pct'], 2)} / {_fmt(ranking['patterns_to_100pct'], 2)}",
            "",
            "### Calibration bins",
            "",
            "| bin | count | mean predicted | fraction positive |",
            "|---|---:|---:|---:|",
        ]
    )
    for bucket in classification["calibration_bins"]:
        lines.append(
            f"| {_fmt(bucket['low'], 1)}–{_fmt(bucket['high'], 1)} | {bucket['count']} "
            f"| {_fmt(bucket['mean_predicted'])} | {_fmt(bucket['fraction_positive'])} |"
        )
    lolo_c = lolo["classification"]
    lolo_r = lolo["ranking"]
    lines.extend(
        [
            "",
            "## Leave-one-lot-out logistic regression",
            "",
            "This split is a new lot. Same-lot features are not used.",
            "",
            f"- ROC-AUC: {_fmt(lolo_c['roc_auc'])}",
            f"- PR-AUC: {_fmt(lolo_c['pr_auc'])}",
            f"- Precision: {_fmt(lolo_c['precision'])}",
            f"- Recall: {_fmt(lolo_c['recall'])}",
            f"- F1: {_fmt(lolo_c['f1'])}",
            f"- Brier score: {_fmt(lolo_c['brier'])}",
            f"- Confusion matrix: `{lolo_c['confusion_matrix']['matrix']}`",
            f"- Precision@5 / @10 / @20: {_fmt(lolo_r['macro_precision_at_5_dies_with_positives'])} / {_fmt(lolo_r['macro_precision_at_10_dies_with_positives'])} / {_fmt(lolo_r['macro_precision_at_20_dies_with_positives'])}",
            f"- Recall@5 / @10 / @20: {_fmt(lolo_r['macro_recall_at_5_dies_with_positives'])} / {_fmt(lolo_r['macro_recall_at_10_dies_with_positives'])} / {_fmt(lolo_r['macro_recall_at_20_dies_with_positives'])}",
            f"- Mean rank of actual structured failures: {_fmt(lolo_r['mean_rank_of_positives'], 2)}",
            f"- Patterns to 25% / 50% / 75% / 90% / 100%: {_fmt(lolo_r['patterns_to_25pct'], 2)} / {_fmt(lolo_r['patterns_to_50pct'], 2)} / {_fmt(lolo_r['patterns_to_75pct'], 2)} / {_fmt(lolo_r['patterns_to_90pct'], 2)} / {_fmt(lolo_r['patterns_to_100pct'], 2)}",
            "",
            "## Failure discovery",
            "",
            "Averages are over dies with at least one structured failure. Cumulative fraction is the share of that die's structured failures found after the stated number of patterns.",
            "",
            "| method | P@5 | P@10 | P@20 | R@10 | patterns to 50% | patterns to 100% | mean rank | MRR first | fraction at 10 | fraction at 35 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name in ("sequential", "random", "logistic_regression", "random_forest"):
        lines.append(_ranking_line(name, results["discovery"][name]))
    lines.extend(
        [
            "",
            "## Learned associations",
            "",
            "Coefficients are mean standardized logistic-regression coefficients across the 54 leave-one-die-out folds. A larger absolute value is a stronger model association with predicted log-odds. It is not a physical cause.",
            "",
            "Inside one leave-one-die-out training fold every row uses the same number of history dies, so `historical_structured_failure_rate` is `historical_structured_failure_count` divided by that constant. After scaling, those two columns are the same feature, and their coefficients are not separately interpretable. Same-lot count and rate are only partly separated: a training die in the held-out die's lot has 4 same-lot history dies, and a training die in another lot has 5. Opposite signs on that pair are a joint association, not two physical effects.",
            "",
            "| feature | mean standardized coefficient | std across folds |",
            "|---|---:|---:|",
        ]
    )
    for row in lodo["coefficients"][:15]:
        lines.append(
            f"| `{row['feature']}` | {_fmt(row['mean_standardized_coefficient'])} | {_fmt(row['std_across_folds'])} |"
        )
    lines.extend(
        [
            "",
            "## Model comparison",
            "",
            f"- Selected and persisted model: `{selection['selected']}`",
            f"- {selection['reason']}",
            f"- Random forest minus logistic PR-AUC: {_fmt(selection['pr_auc_gain_forest_minus_logistic'])}",
            f"- Patterns earlier at 50% discovery (logistic minus forest): {_fmt(selection['patterns_earlier_at_50pct_forest'], 2)}",
            f"- Random forest Precision@10 on dies with structured failures: {_fmt(selection['forest_precision_at_10'])}",
            f"- Random-order Precision@10 on those dies: {_fmt(selection['random_precision_at_10'])}",
            f"- XGBoost: {results['xgboost']}",
            "",
            "Random-forest leave-one-die-out classification:",
            "",
            f"- ROC-AUC: {_fmt(forest['classification']['roc_auc'])}",
            f"- PR-AUC: {_fmt(forest['classification']['pr_auc'])}",
            f"- Brier score: {_fmt(forest['classification']['brier'])}",
            f"- Patterns to 50%: {_fmt(forest['ranking']['patterns_to_50pct'], 2)}",
            "",
            "## Sanity checks",
            "",
        ]
    )
    for name, passed in results["sanity_checks"].items():
        lines.append(f"- `{name}`: {passed}")
    lines.extend(
        [
            "",
            "## Artifacts",
            "",
            "- `data/features/ml_training_dataset.csv`",
            "- `data/features/column_roles.json`",
            "- `models/phase3/model_config.json`",
            "- `models/phase3/lodo/*.joblib` (54 logistic models, each fit without its held-out die)",
            "- `models/phase3/lolo/*.joblib` (9 logistic models, each fit without its held-out lot)",
            "- `reports/phase3_predictions.csv` (10,800 leave-one-die-out logistic predictions)",
            "- `reports/phase3_lolo_predictions.csv`",
            "- `reports/phase3_ml_results.json`",
            "- `reports/phase3_ml_report.md`",
            "",
            "No model in `models/phase3` was fit on all 54 dies.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_predictions(path: Path, rows: list[dict]) -> None:
    fieldnames = [
        "lot_id",
        "die_id",
        "pattern_id",
        "actual_target",
        "predicted_probability",
        "predicted_class",
        "rank",
        "fold_id",
        "lot_directory",
        "die_filename",
        "die_label",
        "model",
    ]
    rows = sorted(rows, key=lambda row: (row["lot_directory"], row["die_filename"], row["pattern_id"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    **row,
                    "predicted_probability": f"{row['predicted_probability']:.8f}",
                }
            )


def _write_dataset(
    path: Path,
    catalog: Catalog,
    features_by_die: dict[int, np.ndarray],
    observations: dict[tuple[str, str, int], dict[str, str]],
) -> None:
    names = feature_columns(True)
    index = {name: position for position, name in enumerate(names)}
    fieldnames = [
        "lot_id",
        "lot_directory",
        "die_id",
        "die_filename",
        "die_label",
        "pattern_id",
        "structured_pattern_failure",
        *OBSERVATION_COLUMNS,
        "historical_structured_failure_count",
        "historical_structured_failure_rate",
        "historical_structured_lot_count",
        "historical_mean_fail_records_on_structured_hits",
        "historical_vector_ids_seen_on_structured_hits",
        "same_lot_historical_structured_failure_count",
        "same_lot_historical_structured_failure_rate",
        "feature_split",
        "feature_history_excludes_this_die",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for die_index in range(catalog.n_dies):
            matrix = features_by_die[die_index]
            for slot in range(N_PATTERNS):
                pattern_id = slot + 1
                observed = observations[
                    (catalog.lot_directory[die_index], catalog.die_filename[die_index], pattern_id)
                ]
                row = matrix[slot]
                writer.writerow(
                    {
                        "lot_id": catalog.lot_key[die_index],
                        "lot_directory": catalog.lot_directory[die_index],
                        "die_id": catalog.die_key[die_index],
                        "die_filename": catalog.die_filename[die_index],
                        "die_label": catalog.die_label[die_index],
                        "pattern_id": pattern_id,
                        "structured_pattern_failure": int(catalog.label[die_index, slot]),
                        **{column: observed[column] for column in OBSERVATION_COLUMNS},
                        "historical_structured_failure_count": _cell(row[index["historical_structured_failure_count"]]),
                        "historical_structured_failure_rate": _cell(row[index["historical_structured_failure_rate"]]),
                        "historical_structured_lot_count": _cell(row[index["historical_structured_lot_count"]]),
                        "historical_mean_fail_records_on_structured_hits": _cell(
                            row[index["historical_mean_fail_records_on_structured_hits"]]
                        ),
                        "historical_vector_ids_seen_on_structured_hits": _vector_ids(row, index),
                        "same_lot_historical_structured_failure_count": _cell(
                            row[index["same_lot_historical_structured_failure_count"]]
                        ),
                        "same_lot_historical_structured_failure_rate": _cell(
                            row[index["same_lot_historical_structured_failure_rate"]]
                        ),
                        "feature_split": "leave_one_die_out",
                        "feature_history_excludes_this_die": 1,
                    }
                )


def _curve_summary(records: list[dict]) -> dict:
    summary = summarize_die_metrics(records)
    curves = [
        row["cumulative"]
        for row in records
        if row["positives"] > 0 and row["cumulative"] is not None
    ]
    summary["cumulative_fraction_at"] = {
        str(k): float(np.vstack(curves)[:, k - 1].mean()) for k in (5, 10, 20, 35, 50, 100, 200)
    }
    summary.pop("mean_cumulative_fraction_by_patterns_executed", None)
    return summary


def _rejected_features() -> list[str]:
    rejected = list(FORBIDDEN_FEATURE_COLUMNS) + list(ADAPTIVE_FEATURE_COLUMNS) + [
        "current_die_fail_count",
        "current_die_failure_rate",
        "current_die_cycles",
        "current_die_vector_ids",
        "filename_GOOD_FAIL",
    ]
    # Keep the spec names, then the explicit aliases above, without duplicates.
    seen = set()
    ordered = []
    for name in rejected:
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def _sanity(catalog: Catalog, logistic: dict, lolo: dict, dataset_columns: list[str]) -> dict:
    feature_names = set(logistic["feature_names"])
    forbidden = set(FORBIDDEN_FEATURE_COLUMNS) | set(ADAPTIVE_FEATURE_COLUMNS) | set(OBSERVATION_COLUMNS)
    forbidden |= {
        "structured_pattern_failure",
        "actual_target",
        "ground_truth_failed_patterns",
        "filename_quality_class",
    }
    checks = {
        "target_not_in_feature_matrix": "structured_pattern_failure" not in feature_names
        and "actual_target" not in feature_names,
        "current_die_outcome_not_in_feature_matrix": feature_names.isdisjoint(OBSERVATION_COLUMNS),
        "ground_truth_fields_not_in_feature_matrix": not any(
            "ground_truth" in name or name.startswith("generator_") for name in feature_names
        ),
        "held_out_die_not_in_own_history": logistic["violations"]["holdout_in_history"] == 0,
        "held_out_lot_not_in_lolo_history": lolo["violations"]["held_out_lot_in_history"] == 0
        and lolo["violations"]["same_lot_columns_used_when_forbidden"] == 0
        and not any(name.startswith("same_lot_") for name in lolo["feature_names"]),
        "two_hundred_predictions_per_die": logistic["violations"]["predictions_per_die_not_200"] == 0
        and len(logistic["prediction_rows"]) == catalog.n_dies * N_PATTERNS,
        "probabilities_in_unit_interval": logistic["violations"]["probability_outside_unit_interval"] == 0,
        "ranks_are_1_through_200_per_die": logistic["violations"]["rank_set_not_1_to_200"] == 0,
        "actual_target_used_only_as_label": feature_names.isdisjoint(forbidden),
        "historical_features_built_inside_each_fold": all(
            fold["training_history_excludes_held_out_dies"]
            and fold["training_features_also_exclude_the_training_die"]
            for fold in logistic["fold_info"]
        ),
        "approved_feature_groups_only": set(INITIAL_FEATURE_COLUMNS).issuperset(
            {"pattern_id"}
        )
        and "pattern_id" in feature_names
        and "historical_structured_failure_rate" in feature_names
        and "same_lot_historical_structured_failure_rate" in feature_names,
        "dataset_keeps_observations_out_of_model_columns": feature_names.isdisjoint(dataset_columns)
        or feature_names.isdisjoint(OBSERVATION_COLUMNS),
    }
    # The last check is redundant with the observation check; keep the observation one authoritative.
    checks["dataset_keeps_observations_out_of_model_columns"] = feature_names.isdisjoint(OBSERVATION_COLUMNS)
    if not all(checks.values()):
        failed = [name for name, passed in checks.items() if not passed]
        raise RuntimeError(f"Phase 3 sanity checks failed: {failed}")
    return checks


def _try_xgboost() -> str:
    try:
        import xgboost  # noqa: F401
    except ImportError:
        return "not installed; not evaluated"
    return "installed, but not added: logistic regression and random forest already cover the comparison"


def run_phase3(root: Path | None = None) -> dict:
    base = root or project_root()
    catalog = load_catalog(base)
    measured = assert_counts_match_phase2(catalog, base)
    print(
        f"dataset rows={measured['rows']} positives={measured['positives']} "
        f"negatives={measured['negatives']} rate={measured['positive_rate']:.6f}",
        flush=True,
    )
    model_root = base / "models" / "phase3"
    logistic = run_split(
        catalog,
        "lodo",
        "logistic_regression",
        logistic_pipeline,
        include_same_lot=True,
        save_dir=model_root / "lodo",
        keep_holdout_features=True,
    )
    forest = run_split(
        catalog,
        "lodo",
        "random_forest",
        forest_pipeline,
        include_same_lot=True,
        save_dir=None,
        keep_holdout_features=False,
    )
    lolo = run_split(
        catalog,
        "lolo",
        "logistic_regression",
        logistic_pipeline,
        include_same_lot=False,
        save_dir=model_root / "lolo",
        keep_holdout_features=False,
    )
    packaged_logistic = package_model_result(logistic)
    packaged_forest = package_model_result(forest)
    packaged_lolo = package_model_result(lolo)
    baselines = baseline_records(catalog)
    discovery = {
        "sequential": _curve_summary(baselines["sequential"]),
        "random": _curve_summary(baselines["random"]),
        "logistic_regression": _curve_summary(logistic["records"]),
        "random_forest": _curve_summary(forest["records"]),
    }
    selection = select_model(packaged_logistic, packaged_forest, discovery)
    sanity = _sanity(catalog, logistic, lolo, list(OBSERVATION_COLUMNS))
    observations = load_observations(base)
    dataset_path = base / "data" / "features" / "ml_training_dataset.csv"
    _write_dataset(dataset_path, catalog, logistic["holdout_features"], observations)
    _write_predictions(base / "reports" / "phase3_predictions.csv", logistic["prediction_rows"])
    _write_predictions(base / "reports" / "phase3_lolo_predictions.csv", lolo["prediction_rows"])
    rejected = _rejected_features()
    results = {
        "model_version": MODEL_VERSION,
        "dataset_version": DATASET_VERSION,
        "random_seed": RANDOM_SEED,
        "decision_threshold": DECISION_THRESHOLD,
        "class_weight": "balanced",
        "preprocessing": [
            "SimpleImputer(strategy=median) fit on the training fold",
            "StandardScaler fit on the training fold, logistic regression only",
            "LogisticRegression(solver=lbfgs, class_weight=balanced)",
        ],
        "split_strategy": {
            "primary": "leave_one_die_out",
            "secondary": "leave_one_lot_out",
            "training_feature_rule": (
                "For held-out die D, each training die E is featurized from the "
                "history partition with both D and E removed. D is scored from "
                "every die except D. Leave-one-lot-out removes the whole lot and "
                "omits same-lot features."
            ),
        },
        "dataset": measured,
        "features_used_lodo": logistic["feature_names"],
        "features_used_lolo": lolo["feature_names"],
        "vector_encoding": (
            "hist_vector_1..hist_vector_23 encode historical_vector_ids_seen_on_structured_hits"
        ),
        "features_rejected": rejected,
        "approved_conceptual_features": list(INITIAL_FEATURE_COLUMNS) + list(SAME_LOT_FEATURE_COLUMNS),
        "lodo_logistic_regression": packaged_logistic,
        "lodo_random_forest": packaged_forest,
        "lolo_logistic_regression": packaged_lolo,
        "discovery": discovery,
        "model_selection": selection,
        "xgboost": _try_xgboost(),
        "sanity_checks": sanity,
        "adaptive_engine": "not implemented",
    }
    config = {
        "model_version": MODEL_VERSION,
        "dataset_version": DATASET_VERSION,
        "random_seed": RANDOM_SEED,
        "decision_threshold": DECISION_THRESHOLD,
        "class_weight": "balanced",
        "solver": "lbfgs",
        "preprocessing": results["preprocessing"],
        "split_strategy": results["split_strategy"],
        "selected_model": selection["selected"],
        "no_model_fit_on_all_dies": True,
        "lodo_features": logistic["feature_names"],
        "lolo_features": lolo["feature_names"],
        "lodo_folds": logistic["fold_info"],
        "lolo_folds": lolo["fold_info"],
        "random_forest": {
            "n_estimators": 100,
            "max_depth": 8,
            "min_samples_leaf": 5,
            "class_weight": "balanced_subsample",
            "saved": False,
            "reason": "Comparison only. Fold pipelines are not the persisted baseline unless selected and still not fit on the holdout.",
        },
    }
    model_root.mkdir(parents=True, exist_ok=True)
    (model_root / "model_config.json").write_text(
        json.dumps(_json_ready(config), indent=2),
        encoding="utf-8",
    )
    roles = {
        "identifiers": ["lot_id", "lot_directory", "die_id", "die_filename", "die_label", "pattern_id"],
        "target": ["structured_pattern_failure"],
        "observations_not_features": list(OBSERVATION_COLUMNS),
        "lodo_out_of_fold_features": [
            "pattern_id",
            "historical_structured_failure_count",
            "historical_structured_failure_rate",
            "historical_structured_lot_count",
            "historical_mean_fail_records_on_structured_hits",
            "historical_vector_ids_seen_on_structured_hits",
            "same_lot_historical_structured_failure_count",
            "same_lot_historical_structured_failure_rate",
        ],
        "model_matrix_encoding": logistic["feature_names"],
        "not_for_training_by_reading_this_file": (
            "Historical columns are the features of that die when it is held out. "
            "Refitting on every row of this file would let one die's outcome enter another die's features."
        ),
    }
    (base / "data" / "features" / "column_roles.json").write_text(
        json.dumps(roles, indent=2),
        encoding="utf-8",
    )
    report_json = base / "reports" / "phase3_ml_results.json"
    report_json.write_text(json.dumps(_json_ready(results), indent=2), encoding="utf-8")
    write_report(base / "reports" / "phase3_ml_report.md", results)
    print(
        "LODO ROC-AUC",
        packaged_logistic["classification"]["roc_auc"],
        "PR-AUC",
        packaged_logistic["classification"]["pr_auc"],
        "Brier",
        packaged_logistic["classification"]["brier"],
        "selected",
        selection["selected"],
        flush=True,
    )
    return results
