"""Leave-one-die-out ablation of random-forest prior features.

Each variant refits the existing forest pipeline on an allowed column subset.
The Naive Bayes relationship tables are built once per fold from history dies
and are shared by every variant. Structured labels score the finished order.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from evaluation.first_structured_failure import patterns_to_first_structured_failure
from evaluation.paired_policy_comparison import BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED, compare_differences
from evaluation.phase7_online import _flatten, _packaged
from ml.phase3_data import (
    N_PATTERNS,
    SAME_LOT_COLUMNS,
    VECTOR_FEATURE_COLUMNS,
    Catalog,
    feature_columns,
    load_catalog,
    project_root,
)
from ml.phase3_eval import fit_predict, forest_pipeline, holdout_matrix, lodo_partitions, training_matrix
from recommendation.phase4_eval import record_from_slots
from recommendation.recommender import (
    POLICY_RANDOM_FOREST_NAIVE_BAYES,
    AdaptiveHistory,
    AdaptivePatternAgent,
    _relationship_from_history,
)

ARCHIVED_FULL_PATTERNS_TO_50 = 53.89
FREQUENCY_COLUMNS = (
    "historical_structured_failure_count",
    "historical_structured_failure_rate",
)
LOT_COLUMNS = FREQUENCY_COLUMNS + ("historical_structured_lot_count",)
SEVERITY_COLUMN = "historical_mean_fail_records_on_structured_hits"
VARIANTS = (
    "FULL",
    "NO_PATTERN_ID",
    "NO_VECTOR",
    "NO_SAME_LOT",
    "NO_SEVERITY",
    "FREQUENCY_ONLY",
    "COUNT_RATE_LOT",
    "NO_PATTERN_ID_NO_VECTOR",
    "NO_PATTERN_ID_NO_VECTOR_NO_SAME_LOT",
)
METRIC_KEYS = (
    "precision_at_5",
    "precision_at_10",
    "precision_at_20",
    "mean_rank",
    "mrr",
    "patterns_to_25pct",
    "patterns_to_50pct",
    "patterns_to_75pct",
    "patterns_to_90pct",
    "patterns_to_first_structured_failure",
)


def ablation_columns(variant: str) -> tuple[str, ...]:
    """Return the existing feature names kept by one ablation, in model order."""
    names = feature_columns(True)
    if variant not in VARIANTS:
        raise ValueError(f"unknown ablation: {variant}")
    if variant == "FULL":
        kept = names
    elif variant == "NO_PATTERN_ID":
        kept = tuple(name for name in names if name != "pattern_id")
    elif variant == "NO_VECTOR":
        kept = tuple(name for name in names if name not in VECTOR_FEATURE_COLUMNS)
    elif variant == "NO_SAME_LOT":
        kept = tuple(name for name in names if name not in SAME_LOT_COLUMNS)
    elif variant == "NO_SEVERITY":
        kept = tuple(name for name in names if name != SEVERITY_COLUMN)
    elif variant == "FREQUENCY_ONLY":
        kept = tuple(name for name in names if name in FREQUENCY_COLUMNS)
    elif variant == "COUNT_RATE_LOT":
        kept = tuple(name for name in names if name in LOT_COLUMNS)
    elif variant == "NO_PATTERN_ID_NO_VECTOR":
        kept = tuple(name for name in names if name != "pattern_id" and name not in VECTOR_FEATURE_COLUMNS)
    else:
        removed = {"pattern_id", *VECTOR_FEATURE_COLUMNS, *SAME_LOT_COLUMNS}
        kept = tuple(name for name in names if name not in removed)
    if not kept:
        raise AssertionError(f"{variant} removed every feature")
    if list(kept) != [name for name in names if name in set(kept)]:
        raise AssertionError(f"{variant} reordered the existing feature columns")
    return kept


def column_indexes(variant: str) -> tuple[int, ...]:
    names = feature_columns(True)
    kept = set(ablation_columns(variant))
    return tuple(index for index, name in enumerate(names) if name in kept)


def same_lot_history(catalog: Catalog, die: int, history: list[int]) -> list[int]:
    """History dies in the held-out die's lot. The held-out die is not eligible."""
    if die in history:
        raise AssertionError("held-out die is inside the history index")
    lot = catalog.lot_directory[die]
    same = [index for index in history if catalog.lot_directory[index] == lot]
    if die in same:
        raise AssertionError("held-out die entered same-lot history")
    return same


def execute_compare_order(prior: np.ndarray, relationship, compare: list[str]) -> list[int]:
    """Walk the public agent. The compare list reveals one selected PASS/FAIL at a time."""
    history = AdaptiveHistory(
        prior=np.asarray(prior, dtype=np.float64),
        relationship=relationship,
        policy=POLICY_RANDOM_FOREST_NAIVE_BAYES,
    )
    agent = AdaptivePatternAgent(history)
    agent.start_new_die("ABLATION", "LOT")
    order: list[int] = []
    for _step in range(len(compare)):
        pattern_id = agent.recommend_next(top_n=1).pattern_id
        agent.observe(pattern_id, compare[pattern_id - 1])
        order.append(pattern_id)
    if len(order) != N_PATTERNS or set(order) != set(range(1, N_PATTERNS + 1)):
        raise AssertionError("the adaptive order is not a permutation of patterns 1..200")
    return order


def run_rf_feature_ablation(root: Path | None = None) -> dict:
    """Refit every ablation on the existing LODO folds and write a new report."""
    base = root or project_root()
    catalog = load_catalog(base)
    names = feature_columns(True)
    slots = {variant: [None] * catalog.n_dies for variant in VARIANTS}
    per_die: list[dict] = []
    for fold, (holdout, history) in enumerate(lodo_partitions(catalog)):
        if fold != holdout:
            raise AssertionError("LODO fold index left the held-out die")
        _assert_fold(catalog, holdout, history)
        features, _holdout_labels = holdout_matrix(catalog, holdout, history, True)
        train_x, train_y = training_matrix(catalog, history, True)
        if features.shape[1] != len(names) or train_x.shape[1] != len(names):
            raise AssertionError("feature matrix left the current random-forest column set")
        if train_x.shape[0] != len(history) * N_PATTERNS:
            raise AssertionError("training rows do not match the history dies")
        relationship = _relationship_from_history(catalog, np.asarray(history, dtype=int))
        _assert_relationship(catalog, holdout, history, relationship)
        compare = ["FAIL" if catalog.fail_records[holdout, slot] > 0 else "PASS" for slot in range(N_PATTERNS)]
        labels = catalog.label[holdout].astype(int)
        row = {
            "fold": holdout,
            "lot_id": catalog.lot_key[holdout],
            "die_id": catalog.die_key[holdout],
            "positives": int(labels.sum()),
        }
        for variant in VARIANTS:
            indexes = column_indexes(variant)
            _pipeline, prior = fit_predict(
                forest_pipeline(),
                train_x[:, indexes],
                train_y,
                features[:, indexes],
            )
            if prior.shape != (N_PATTERNS,):
                raise AssertionError(f"{variant} prior does not cover every pattern")
            order = execute_compare_order(prior, relationship, compare)
            pattern_slots = [pattern_id - 1 for pattern_id in order]
            slots[variant][holdout] = pattern_slots
            metrics = _flatten(record_from_slots(labels, pattern_slots))
            first = patterns_to_first_structured_failure(order, labels)
            if int(labels.sum()) == 0:
                if first is not None:
                    raise AssertionError("a die with no structured failure received a first-failure step")
            elif first is None:
                raise AssertionError("a positive die was not assigned a first-failure step")
            row[f"{variant}_patterns_to_first_structured_failure"] = first
            for key in (
                "precision_at_5",
                "precision_at_10",
                "precision_at_20",
                "mean_rank",
                "mrr",
                "patterns_to_25pct",
                "patterns_to_50pct",
                "patterns_to_75pct",
                "patterns_to_90pct",
            ):
                row[f"{variant}_{key}"] = metrics[key]
        per_die.append(row)
        print(
            f"rf ablation fold {holdout} {catalog.lot_key[holdout]} {catalog.die_key[holdout]} "
            f"full_to_50 {row['FULL_patterns_to_50pct']}",
            flush=True,
        )
    if any(item is None for variant in VARIANTS for item in slots[variant]):
        raise AssertionError("a die has no execution order")
    summaries = {variant: _summary(catalog, slots[variant], per_die, variant) for variant in VARIANTS}
    paired = {
        variant: _paired_against_full(per_die, variant)
        for variant in VARIANTS
        if variant != "FULL"
    }
    reproduction = _reproduction(per_die, summaries["FULL"]["patterns_to_50pct"])
    payload = {
        "dataset": "synthetic",
        "split": "leave_one_die_out",
        "production_policy_unchanged": "ml_adaptive",
        "naive_bayes_unchanged": True,
        "forest_configuration_unchanged": True,
        "positive_dies": summaries["FULL"]["positive_dies"],
        "archived_full_patterns_to_50pct": ARCHIVED_FULL_PATTERNS_TO_50,
        "reproduction": reproduction,
        "variants": summaries,
        "paired_vs_full_patterns_to_50pct": paired,
        "per_die": per_die,
    }
    payload["answers"] = _answers(payload)
    _write_outputs(base, payload)
    return payload


def _assert_fold(catalog: Catalog, holdout: int, history: list[int]) -> None:
    if holdout in history:
        raise AssertionError("held-out die entered RF history")
    if set(history) | {holdout} != set(range(catalog.n_dies)):
        raise AssertionError("LODO fold does not cover the catalog")
    same_lot_history(catalog, holdout, history)


def _assert_relationship(catalog: Catalog, holdout: int, history: list[int], relationship) -> None:
    rows = np.asarray(history, dtype=int)
    expected = catalog.label[rows]
    if relationship.structured_labels.shape[0] != len(history):
        raise AssertionError("Naive Bayes tables do not have one row per history die")
    if not np.array_equal(relationship.structured_labels, expected):
        raise AssertionError("Naive Bayes labels are not the history labels")
    if holdout in rows:
        raise AssertionError("held-out die entered the Naive Bayes tables")


def _summary(catalog: Catalog, slots_by_die: list[list[int]], per_die: list[dict], variant: str) -> dict:
    packaged = _packaged(catalog, slots_by_die)
    first_values = [
        row[f"{variant}_patterns_to_first_structured_failure"]
        for row in per_die
        if row["positives"] > 0
    ]
    if any(value is None for value in first_values):
        raise AssertionError(f"{variant} is missing a first-failure value on a positive die")
    packaged["patterns_to_first_structured_failure"] = float(np.mean(np.asarray(first_values, dtype=np.float64)))
    packaged["positive_dies"] = len(first_values)
    return packaged


def _paired_against_full(per_die: list[dict], variant: str) -> dict:
    differences = []
    for row in per_die:
        if row["positives"] <= 0:
            continue
        full = row["FULL_patterns_to_50pct"]
        other = row[f"{variant}_patterns_to_50pct"]
        if full is None or other is None:
            raise AssertionError("a positive die is missing patterns-to-50%")
        differences.append(float(other) - float(full))
    compared = compare_differences(differences, seed=BOOTSTRAP_SEED, replicates=BOOTSTRAP_REPLICATES)
    return {
        "dies": compared["dies"],
        "mean_difference": compared["mean_difference"],
        "median_difference": compared["median_difference"],
        "ablation_wins": compared["frequency_nb_wins"],
        "ties": compared["ties"],
        "full_wins": compared["rf_nb_wins"],
        "bootstrap_seed": compared["bootstrap_seed"],
        "bootstrap_replicates": compared["bootstrap_replicates"],
        "bootstrap_ci_low": compared["bootstrap_ci_low"],
        "bootstrap_ci_high": compared["bootstrap_ci_high"],
        "bootstrap_ci_includes_zero": compared["bootstrap_ci_includes_zero"],
        "wilcoxon_pvalue": compared["wilcoxon_pvalue"],
        "cohen_d_paired": compared["cohen_d_paired"],
        "cohen_d_label": compared["cohen_d_label"],
    }


def _reproduction(per_die: list[dict], full_mean: float) -> dict:
    positive = [row["FULL_patterns_to_50pct"] for row in per_die if row["positives"] > 0]
    return {
        "positive_dies": len(positive),
        "patterns_to_50pct": full_mean,
        "matches_archived_within_rounding": abs(full_mean - ARCHIVED_FULL_PATTERNS_TO_50) < 0.01,
    }


def _answers(payload: dict) -> dict:
    paired = payload["paired_vs_full_patterns_to_50pct"]
    variants = payload["variants"]
    return {
        "removing_pattern_id_materially_hurts": _materially_hurts(paired["NO_PATTERN_ID"]),
        "removing_vector_features_materially_hurts": _materially_hurts(paired["NO_VECTOR"]),
        "removing_same_lot_features_materially_hurts": _materially_hurts(paired["NO_SAME_LOT"]),
        "removing_severity_materially_hurts": _materially_hurts(paired["NO_SEVERITY"]),
        "frequency_only_approaches_full": _approaches(variants["FREQUENCY_ONLY"], variants["FULL"]),
        "useful_groups": _useful_groups(paired),
        "likely_dependent_on_synthetic_artifacts": _artifact_statement(paired),
        "rf_nb_should_remain_active_policy": True,
        "policy_reason": (
            "Yes. This ablation does not replace RF + Naive Bayes. The active policy remains ML Adaptive."
        ),
        "pattern_id_statement": _hurt_statement("pattern_id", paired["NO_PATTERN_ID"]),
        "vector_statement": _hurt_statement("the historical vector indicators", paired["NO_VECTOR"]),
        "same_lot_statement": _hurt_statement("same-lot history", paired["NO_SAME_LOT"]),
        "severity_statement": _hurt_statement("the severity feature", paired["NO_SEVERITY"]),
        "frequency_statement": _frequency_statement(variants["FREQUENCY_ONLY"], variants["FULL"]),
        "useful_statement": _useful_groups(paired)["statement"],
        "artifact_statement": _artifact_statement(paired)["statement"],
    }


def _materially_hurts(summary: dict) -> bool:
    """A worse mean of at least one pattern whose interval excludes zero."""
    return (
        summary["mean_difference"] >= 1.0
        and summary["bootstrap_ci_includes_zero"] is False
        and summary["bootstrap_ci_low"] > 0
    )


def _hurt_statement(name: str, summary: dict) -> str:
    mean = summary["mean_difference"]
    interval = f"[{_fmt(summary['bootstrap_ci_low'])}, {_fmt(summary['bootstrap_ci_high'])}]"
    if _materially_hurts(summary):
        return (
            f"Yes. Removing {name} increases patterns-to-50% by {_fmt(mean)} on average. "
            f"The 95% interval is {interval} and excludes zero. "
            f"Ablation wins {summary['ablation_wins']}, ties {summary['ties']}, "
            f"FULL wins {summary['full_wins']}."
        )
    if summary["bootstrap_ci_includes_zero"]:
        return (
            f"No clear material hurt. Removing {name} changes the mean by {_fmt(mean)}. "
            f"The 95% interval is {interval} and includes zero. "
            f"Ablation wins {summary['ablation_wins']}, ties {summary['ties']}, "
            f"FULL wins {summary['full_wins']}."
        )
    if mean < 0 and summary["bootstrap_ci_high"] < 0:
        return (
            f"No. Removing {name} needs {_fmt(abs(mean))} fewer patterns to reach 50% on average. "
            f"The 95% interval is {interval} and lies entirely below zero."
        )
    return (
        f"No. Removing {name} changes the mean by {_fmt(mean)}. The 95% interval is {interval}."
    )


def _approaches(candidate: dict, full: dict) -> bool:
    return abs(candidate["patterns_to_50pct"] - full["patterns_to_50pct"]) <= 2.0


def _frequency_statement(candidate: dict, full: dict) -> str:
    gap = candidate["patterns_to_50pct"] - full["patterns_to_50pct"]
    if _approaches(candidate, full):
        return (
            f"Yes. Frequency-only RF + NB reaches 50% in {_fmt(candidate['patterns_to_50pct'])} patterns "
            f"versus {_fmt(full['patterns_to_50pct'])} for the full prior, a gap of {_fmt(gap)}."
        )
    return (
        f"No. Frequency-only RF + NB reaches 50% in {_fmt(candidate['patterns_to_50pct'])} patterns "
        f"versus {_fmt(full['patterns_to_50pct'])} for the full prior, a gap of {_fmt(gap)}."
    )


def _useful_groups(paired: dict) -> dict:
    groups = {
        "pattern_id": paired["NO_PATTERN_ID"],
        "historical vector indicators": paired["NO_VECTOR"],
        "same-lot history": paired["NO_SAME_LOT"],
        "severity": paired["NO_SEVERITY"],
    }
    useful = [name for name, summary in groups.items() if _materially_hurts(summary)]
    if useful:
        statement = "The groups whose removal materially increases patterns-to-50% are: " + ", ".join(useful) + "."
    else:
        statement = (
            "No single removed group has a mean patterns-to-50% increase of at least one pattern "
            "with a confidence interval entirely above zero."
        )
    return {"groups": useful, "statement": statement}


def _artifact_statement(paired: dict) -> dict:
    pattern = _materially_hurts(paired["NO_PATTERN_ID"])
    vector = _materially_hurts(paired["NO_VECTOR"])
    if pattern:
        statement = (
            "Removing pattern_id materially changes patterns-to-50%. pattern_id is an allowed model feature, "
            "not held-out-label leakage. Dependence on it can be pattern-index memorization or a synthetic "
            "sequence artifact, and that is a generalization risk."
        )
    elif vector:
        statement = (
            "pattern_id does not show a material patterns-to-50% change. The historical vector indicators do. "
            "Those indicators are history-only categorical bits, not held-out labels and not evidence of "
            "physical scan-chain semantics. The result is not identified here as a synthetic sequence artifact."
        )
    else:
        statement = (
            "Neither removing pattern_id nor removing the vector indicators shows a material patterns-to-50% "
            "increase under the interval rule. The current result is not shown to depend on pattern_id as a "
            "synthetic sequence artifact. pattern_id remains an allowed identifier feature, not label leakage."
        )
    return {"pattern_id": pattern, "vector_indicators": vector, "statement": statement}


def _write_outputs(root: Path, payload: dict) -> None:
    reports = root / "reports"
    docs = root / "docs"
    reports.mkdir(parents=True, exist_ok=True)
    docs.mkdir(parents=True, exist_ok=True)
    text = _render(payload)
    (reports / "rf_feature_ablation_report.md").write_text(text, encoding="utf-8")
    (docs / "RF_FEATURE_ABLATION.md").write_text(text, encoding="utf-8")
    public = {key: value for key, value in payload.items() if key != "per_die"}
    (reports / "rf_feature_ablation_results.json").write_text(
        json.dumps(_json_ready(public), indent=2),
        encoding="utf-8",
    )
    _write_csv(reports / "rf_feature_ablation_per_die.csv", payload["per_die"])


def _render(payload: dict) -> str:
    answers = payload["answers"]
    lines = [
        "# RF feature ablation",
        "",
        "Offline leave-one-die-out experiment on the synthetic dataset. The active policy remains ML Adaptive (RF + Naive Bayes). The forest configuration and the Naive Bayes relationship tables are unchanged. Only the columns supplied to the forest prior change.",
        "",
        "A paired difference is the ablation's patterns-to-50% minus the full RF + NB value on the same positive die. A positive difference means the ablation needed more patterns. Bootstrap seed "
        f"{BOOTSTRAP_SEED}, {BOOTSTRAP_REPLICATES} resamples. A removal materially hurts when that mean is at least one pattern and the 95% interval lies entirely above zero.",
        "",
        f"FULL patterns-to-50% is {_fmt(payload['variants']['FULL']['patterns_to_50pct'])}. "
        f"The archived RF + NB figure is {ARCHIVED_FULL_PATTERNS_TO_50:.2f}. "
        f"Reproduction within rounding: {_yes_no(payload['reproduction']['matches_archived_within_rounding'])}",
        "",
        "## Comparison",
        "",
        "| RF Variant | P@5 | P@10 | P@20 | Mean Rank | MRR | 25% | 50% Discovery | 75% | 90% | First Failure |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for variant in VARIANTS:
        row = payload["variants"][variant]
        lines.append(
            "| "
            + " | ".join(
                [
                    variant,
                    _fmt(row["precision_at_5"], 3),
                    _fmt(row["precision_at_10"], 3),
                    _fmt(row["precision_at_20"], 3),
                    _fmt(row["mean_rank"], 2),
                    _fmt(row["mrr"], 3),
                    _fmt(row["patterns_to_25pct"], 2),
                    _fmt(row["patterns_to_50pct"], 2),
                    _fmt(row["patterns_to_75pct"], 2),
                    _fmt(row["patterns_to_90pct"], 2),
                    _fmt(row["patterns_to_first_structured_failure"], 2),
                ]
            )
            + " |"
        )
    lines.extend(["", "## Paired differences versus FULL at 50% discovery", ""])
    for variant in VARIANTS:
        if variant == "FULL":
            continue
        row = payload["paired_vs_full_patterns_to_50pct"][variant]
        lines.append(
            f"- {variant}: mean {_fmt(row['mean_difference'])}, median {_fmt(row['median_difference'])}, "
            f"ablation wins {row['ablation_wins']}, ties {row['ties']}, FULL wins {row['full_wins']}, "
            f"95% CI [{_fmt(row['bootstrap_ci_low'])}, {_fmt(row['bootstrap_ci_high'])}], "
            f"Wilcoxon p={_fmt(row['wilcoxon_pvalue'], 4)}, Cohen's d {_fmt(row['cohen_d_paired'])} ({row['cohen_d_label']})"
        )
    lines.extend(
        [
            "",
            "## Answers",
            "",
            f"1. Does removing pattern_id materially hurt RF + NB? {answers['pattern_id_statement']}",
            "",
            f"2. Does removing vector features materially hurt RF + NB? {answers['vector_statement']}",
            "",
            f"3. Does removing same-lot features materially hurt RF + NB? {answers['same_lot_statement']}",
            "",
            f"4. Does removing severity materially hurt RF + NB? {answers['severity_statement']}",
            "",
            f"5. Does frequency-only RF approach RF + NB? {answers['frequency_statement']}",
            "",
            f"6. Which feature groups appear genuinely useful? {answers['useful_statement']}",
            "",
            f"7. Is the current RF performance likely dependent on synthetic artifacts? {answers['artifact_statement']}",
            "",
            f"8. Should RF + NB remain the active policy? {answers['policy_reason']}",
            "",
            "## Artifacts",
            "",
            "- `reports/rf_feature_ablation_report.md`",
            "- `reports/rf_feature_ablation_results.json`",
            "- `reports/rf_feature_ablation_per_die.csv`",
            "- `docs/RF_FEATURE_ABLATION.md`",
            "",
            "Existing Phase 5, 7, 9, 10, 11, and 12 reports were not overwritten.",
            "",
        ]
    )
    return "\n".join(lines)


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def _fmt(value, digits: int = 3) -> str:
    if value is None:
        return ""
    return f"{float(value):.{digits}f}"


def _json_ready(value):
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float):
        return round(value, 6)
    return value


def _write_csv(path: Path, rows: list[dict]) -> None:
    fieldnames = ["fold", "lot_id", "die_id", "positives"]
    metric_names = (
        "precision_at_5",
        "precision_at_10",
        "precision_at_20",
        "mean_rank",
        "mrr",
        "patterns_to_25pct",
        "patterns_to_50pct",
        "patterns_to_75pct",
        "patterns_to_90pct",
        "patterns_to_first_structured_failure",
    )
    for variant in VARIANTS:
        for name in metric_names:
            fieldnames.append(f"{variant}_{name}")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: "" if row.get(field) is None else row.get(field) for field in fieldnames})
