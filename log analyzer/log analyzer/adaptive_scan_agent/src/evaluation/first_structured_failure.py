"""Offline metric: patterns executed before the first structured failure.

The execution order is an input. Structured labels are applied only after that
order exists, and only to score it. Compare PASS/FAIL counts, filename class,
and unexecuted results are not inputs.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from evaluation.scoring_correction import METHODS
from ml.phase3_data import N_PATTERNS, Catalog, load_catalog, project_root
from ml.phase3_eval import lodo_partitions

POLICY_LABELS = {
    "sequential": "Sequential",
    "random": "Random",
    "historical_frequency_static": "Historical Frequency Static",
    "random_forest_static": "RF Static",
    "historical_frequency_naive_bayes": "Historical Frequency + NB",
    "random_forest_naive_bayes": "RF + NB",
}
EXISTING_METRIC_FIELDS = (
    "precision_at_5",
    "precision_at_10",
    "precision_at_20",
    "recall_at_5",
    "recall_at_10",
    "recall_at_20",
    "mean_rank",
    "mrr",
    "patterns_to_25pct",
    "patterns_to_50pct",
    "patterns_to_75pct",
    "patterns_to_90pct",
    "patterns_to_100pct",
)


def patterns_to_first_structured_failure(order: list[int] | tuple[int, ...], structured_labels) -> int | None:
    """Return the 1-based step of the first structured failure in ``order``.

    ``structured_labels`` is indexed by pattern slot: index 0 is pattern 1.
    A value of 1 is a structured failure. Any other value is not. When the
    walked order contains no structured failure, the result is None. It is
    never zero.
    """
    labels = [int(value) for value in structured_labels]
    for step, pattern_id in enumerate(order, start=1):
        slot = int(pattern_id) - 1
        if slot < 0 or slot >= len(labels):
            raise ValueError(f"pattern_id {pattern_id} is outside the structured-label vector")
        if labels[slot] == 1:
            return step
    return None


def first_failure_outcome(order: list[int] | tuple[int, ...], structured_labels) -> dict:
    """Score one order. Absence of a structured failure stays a status, not zero."""
    step = patterns_to_first_structured_failure(order, structured_labels)
    examined = len(list(order))
    if step is None:
        return {
            "patterns_to_first_structured_failure": None,
            "outcome": f"no structured failure found within {examined} patterns",
        }
    return {
        "patterns_to_first_structured_failure": step,
        "outcome": "structured failure found",
    }


def evaluate_after_policy(policy, structured_labels) -> dict:
    """Call ``policy`` with no arguments, then score the order it returns.

    ``policy`` must not receive the structured labels. The labels are used
    only after the order has been produced.
    """
    order = policy()
    return first_failure_outcome(order, structured_labels)


def summarize_first_failure(steps: list[int]) -> dict:
    """Mean, median, population standard deviation, min, and max of discovered steps."""
    if any(step is None or int(step) <= 0 for step in steps):
        raise ValueError("summary values must be positive execution steps")
    array = np.asarray(steps, dtype=np.float64)
    if array.size == 0:
        raise ValueError("summary requires at least one positive die")
    return {
        "dies_evaluated": int(array.size),
        "mean": float(array.mean()),
        "median": float(np.median(array)),
        "std": float(array.std(ddof=0)),
        "min": int(array.min()),
        "max": int(array.max()),
    }


def assert_lodo_boundaries(catalog: Catalog) -> None:
    """The existing leave-one-die-out split still excludes each held-out die."""
    seen = []
    for holdout, history in lodo_partitions(catalog):
        if holdout in history:
            raise AssertionError("held-out die is inside its LODO history")
        if set(history) | {holdout} != set(range(catalog.n_dies)):
            raise AssertionError("LODO fold does not cover the catalog")
        seen.append(holdout)
    if seen != list(range(catalog.n_dies)):
        raise AssertionError("LODO folds are not one held-out die per catalog row")


def load_lodo_execution_orders(path: Path, catalog: Catalog) -> dict[str, list[list[int]]]:
    """Read pattern orders from an existing LODO prediction table.

    Only ``step`` and ``pattern_id`` are consumed. The structured-failure
    column in that table is ignored so this loader cannot score the metric.
    """
    buckets: dict[tuple[int, str], list[tuple[int, int]]] = {}
    identities: dict[int, tuple[str, str]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"split", "fold", "lot_id", "die_id", "method", "step", "pattern_id"}
        if reader.fieldnames is None or not required <= set(reader.fieldnames):
            raise ValueError(f"{path} is missing LODO execution columns")
        for row in reader:
            if row["split"] != "lodo":
                continue
            fold = int(row["fold"])
            method = row["method"]
            if method not in METHODS:
                continue
            identity = (row["lot_id"], row["die_id"])
            if fold in identities and identities[fold] != identity:
                raise AssertionError(f"fold {fold} changed identity inside the LODO orders")
            identities[fold] = identity
            buckets.setdefault((fold, method), []).append((int(row["step"]), int(row["pattern_id"])))
    if set(identities) != set(range(catalog.n_dies)):
        raise AssertionError("LODO orders do not cover every catalog die")
    orders = {method: [None] * catalog.n_dies for method in METHODS}
    for fold, (lot_id, die_id) in identities.items():
        if catalog.lot_key[fold] != lot_id or catalog.die_key[fold] != die_id:
            raise AssertionError(f"fold {fold} does not match catalog die {lot_id} {die_id}")
        for method in METHODS:
            pairs = buckets.get((fold, method))
            if not pairs:
                raise AssertionError(f"{method} has no LODO order for fold {fold}")
            pairs.sort(key=lambda item: item[0])
            steps = [step for step, _pattern_id in pairs]
            pattern_ids = [pattern_id for _step, pattern_id in pairs]
            if steps != list(range(1, len(pattern_ids) + 1)):
                raise AssertionError(f"{method} fold {fold} has a gap in the execution order")
            if len(pattern_ids) != N_PATTERNS or set(pattern_ids) != set(range(1, N_PATTERNS + 1)):
                raise AssertionError(f"{method} fold {fold} is not a full pattern permutation")
            orders[method][fold] = pattern_ids
    return orders


def evaluate_orders(catalog: Catalog, orders_by_method: dict[str, list[list[int]]]) -> dict:
    """Score saved orders with catalog structured labels.

    A die enters the mean only when its structured-label vector contains a 1
    and the order discovers that 1. Dies with no structured failure keep a
    status string and are omitted from the numeric summary.
    """
    if list(orders_by_method) != list(METHODS):
        raise AssertionError("evaluation policies left the existing method list")
    per_die = []
    discovered = {method: [] for method in METHODS}
    missing_on_positive = {method: [] for method in METHODS}
    positive_dies = 0
    dies_without_structured_failure = 0
    for die in range(catalog.n_dies):
        labels = [int(value) for value in catalog.label[die]]
        positives = sum(labels)
        if positives > 0:
            positive_dies += 1
        else:
            dies_without_structured_failure += 1
        row = {
            "fold": die,
            "lot_id": catalog.lot_key[die],
            "die_id": catalog.die_key[die],
            "structured_failure_count": positives,
        }
        for method in METHODS:
            outcome = first_failure_outcome(orders_by_method[method][die], labels)
            row[f"{method}_patterns_to_first_structured_failure"] = outcome[
                "patterns_to_first_structured_failure"
            ]
            row[f"{method}_outcome"] = outcome["outcome"]
            step = outcome["patterns_to_first_structured_failure"]
            if positives > 0 and step is not None:
                discovered[method].append(step)
            elif positives > 0:
                missing_on_positive[method].append(
                    {"lot_id": catalog.lot_key[die], "die_id": catalog.die_key[die]}
                )
        per_die.append(row)
    summaries = {}
    for method in METHODS:
        if missing_on_positive[method]:
            raise AssertionError(
                f"{method} did not discover a structured failure on a positive die: "
                f"{missing_on_positive[method]}"
            )
        if len(discovered[method]) != positive_dies:
            raise AssertionError(f"{method} did not score every positive die")
        summaries[method] = summarize_first_failure(discovered[method])
    return {
        "dies": catalog.n_dies,
        "positive_dies": positive_dies,
        "dies_without_structured_failure": dies_without_structured_failure,
        "methods": summaries,
        "per_die": per_die,
        "missing_on_positive_dies": missing_on_positive,
    }


def run_first_structured_failure_evaluation(root: Path | None = None) -> dict:
    """Score the existing LODO orders. This does not refit a model or call the agent."""
    base = root or project_root()
    catalog = load_catalog(base)
    assert_lodo_boundaries(catalog)
    orders = load_lodo_execution_orders(base / "reports" / "scoring_correction_predictions.csv", catalog)
    measured = evaluate_orders(catalog, orders)
    existing = json.loads((base / "reports" / "scoring_correction_results.json").read_text(encoding="utf-8"))
    existing_lodo = existing["lodo"]["methods"]
    for method in METHODS:
        for field in EXISTING_METRIC_FIELDS:
            if field not in existing_lodo[method]:
                raise AssertionError(f"existing metric {field} is missing for {method}")
    payload = {
        "dataset": "synthetic",
        "split": "leave_one_die_out",
        "target": "structured_pattern_failure",
        "production_policy_unchanged": "ml_adaptive",
        "order_source": "reports/scoring_correction_predictions.csv",
        "existing_metrics_source": "reports/scoring_correction_results.json",
        "std_definition": "population standard deviation, divisor n",
        "dies": measured["dies"],
        "positive_dies": measured["positive_dies"],
        "dies_without_structured_failure": measured["dies_without_structured_failure"],
        "methods": measured["methods"],
        "existing_lodo_metrics": {method: existing_lodo[method] for method in METHODS},
        "per_die": measured["per_die"],
        "good_die_note": _good_die_note(catalog, measured["per_die"]),
    }
    payload["interpretation"] = interpret(payload["methods"])
    _write_outputs(base, payload)
    return payload


def interpret(methods: dict[str, dict]) -> list[str]:
    """Describe the means. Lower is sooner. No significance test is applied."""
    frequency = methods["historical_frequency_naive_bayes"]["mean"]
    forest = methods["random_forest_naive_bayes"]["mean"]
    gap = abs(frequency - forest)
    if frequency < forest:
        winner = "Historical Frequency + NB"
        other = "RF + NB"
        low, high = frequency, forest
    elif forest < frequency:
        winner = "RF + NB"
        other = "Historical Frequency + NB"
        low, high = forest, frequency
    else:
        winner = None
        low = high = frequency
    lines = []
    if winner is None:
        lines.append(
            "RF + NB and Historical Frequency + NB have the same mean patterns to first structured failure."
        )
    elif gap < 1.0:
        lines.append(
            f"{winner} has the lower mean ({low:.2f} versus {high:.2f} for {other}). "
            f"The difference is {gap:.2f} patterns, which is small."
        )
    else:
        spread = max(
            methods["historical_frequency_naive_bayes"]["std"],
            methods["random_forest_naive_bayes"]["std"],
        )
        sentence = (
            f"{winner} reaches the first structured failure sooner "
            f"(mean {low:.2f} versus {high:.2f} for {other})."
        )
        if gap < spread:
            sentence += " The difference is smaller than the within-policy spread, so it is small relative to that spread."
        lines.append(sentence)
    best = min(METHODS, key=lambda method: methods[method]["mean"])
    lines.append(f"Among the six policies, {POLICY_LABELS[best]} has the lowest mean.")
    lines.append(
        "Statistical significance was not calculated. This measurement does not change the production policy."
    )
    return lines


def _good_die_note(catalog: Catalog, per_die: list[dict]) -> str:
    zero = [row for row in per_die if row["structured_failure_count"] == 0]
    filename_good = 0
    for row in zero:
        filename = catalog.die_filename[row["fold"]]
        if "GOOD" in filename.upper():
            filename_good += 1
    examined = {row["sequential_outcome"] for row in zero}
    if examined != {f"no structured failure found within {N_PATTERNS} patterns"}:
        raise AssertionError("a die with no structured failure received a numeric first-failure value")
    return (
        f"{len(zero)} dies have no structured failure. Each is reported as "
        f"\"no structured failure found within {N_PATTERNS} patterns\" and is excluded from the mean. "
        f"{filename_good} of those dies have GOOD in the filename. The filename was not an input to the metric."
    )


def _write_outputs(root: Path, payload: dict) -> None:
    reports = root / "reports"
    docs = root / "docs"
    reports.mkdir(parents=True, exist_ok=True)
    docs.mkdir(parents=True, exist_ok=True)
    text = _render(payload)
    (reports / "first_structured_failure_report.md").write_text(text, encoding="utf-8")
    (docs / "FIRST_STRUCTURED_FAILURE.md").write_text(text, encoding="utf-8")
    (reports / "first_structured_failure_results.json").write_text(
        json.dumps(_json_ready({key: value for key, value in payload.items() if key != "per_die"}), indent=2),
        encoding="utf-8",
    )
    _write_csv(reports / "first_structured_failure_per_die.csv", payload["per_die"])


def _render(payload: dict) -> str:
    lines = [
        "# Patterns to first structured failure",
        "",
        "Offline leave-one-die-out evaluation on the synthetic dataset. The production policy remains ML Adaptive (random forest + Naive Bayes). This metric does not change the agent, the model, or the dashboard.",
        "",
        "For each held-out die the execution order is taken from the existing LODO prediction record. The evaluator then walks that order and records the 1-based step of the first pattern whose hidden `structured_pattern_failure` label is 1. Compare PASS/FAIL mismatches are not counted.",
        "",
        "A die with no structured failure does not receive a first-failure number. Its outcome is `no structured failure found within 200 patterns`. That absence is not stored as zero.",
        "",
        f"Positive dies evaluated: {payload['positive_dies']}.",
        f"Dies with no structured failure: {payload['dies_without_structured_failure']}.",
        f"Catalog dies: {payload['dies']}.",
        "",
        payload["good_die_note"],
        "",
        "Standard deviation is the population standard deviation (divisor n).",
        "",
        "## Patterns to first structured failure",
        "",
        "Lower is sooner. The mean, median, standard deviation, minimum, and maximum use only the positive dies.",
        "",
        "| Policy | Mean to First Structured Failure | Median | Std | Min | Max |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for method in METHODS:
        row = payload["methods"][method]
        lines.append(
            "| "
            + " | ".join(
                [
                    POLICY_LABELS[method],
                    _fmt(row["mean"], 2),
                    _fmt(row["median"], 2),
                    _fmt(row["std"], 2),
                    str(row["min"]),
                    str(row["max"]),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            f"Positive/FAIL dies in the numeric summary: {payload['positive_dies']}.",
            "",
            "## Existing LODO metrics",
            "",
            "These values are copied from the existing scoring-correction LODO results. They were not recomputed and no previous metric was removed.",
            "",
            "| method | P@5 | P@10 | P@20 | R@5 | R@10 | R@20 | mean rank | MRR | to 25% | to 50% | to 75% | to 90% | to 100% |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for method in METHODS:
        row = payload["existing_lodo_metrics"][method]
        lines.append(
            "| "
            + " | ".join(
                [
                    method,
                    _fmt(row["precision_at_5"], 3),
                    _fmt(row["precision_at_10"], 3),
                    _fmt(row["precision_at_20"], 3),
                    _fmt(row["recall_at_5"], 3),
                    _fmt(row["recall_at_10"], 3),
                    _fmt(row["recall_at_20"], 3),
                    _fmt(row["mean_rank"], 2),
                    _fmt(row["mrr"], 3),
                    _fmt(row["patterns_to_25pct"], 2),
                    _fmt(row["patterns_to_50pct"], 2),
                    _fmt(row["patterns_to_75pct"], 2),
                    _fmt(row["patterns_to_90pct"], 2),
                    _fmt(row["patterns_to_100pct"], 2),
                ]
            )
            + " |"
        )
    lines.extend(["", "## Interpretation", ""])
    for sentence in payload["interpretation"]:
        lines.append(sentence)
        lines.append("")
    lines.extend(
        [
            "## Artifacts",
            "",
            "- `reports/first_structured_failure_report.md`",
            "- `reports/first_structured_failure_results.json`",
            "- `reports/first_structured_failure_per_die.csv`",
            "- `docs/FIRST_STRUCTURED_FAILURE.md`",
            "",
            "Phase 5, 7, 9, 10, 11, and 12 reports were not overwritten.",
            "",
        ]
    )
    return "\n".join(lines)


def _fmt(value, digits: int) -> str:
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
    fieldnames = [
        "fold",
        "lot_id",
        "die_id",
        "structured_failure_count",
    ]
    for method in METHODS:
        fieldnames.append(f"{method}_patterns_to_first_structured_failure")
        fieldnames.append(f"{method}_outcome")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: "" if row.get(field) is None else row.get(field) for field in fieldnames})
