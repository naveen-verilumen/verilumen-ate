"""Paired offline comparison of Historical Frequency + NB and RF + NB.

Differences are Frequency + NB minus RF + NB on the same positive die.
A negative difference means Frequency + NB executed fewer patterns.
This module only reads existing evaluation tables. It does not refit a model.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from scipy.stats import rankdata, wilcoxon

from ml.phase3_data import project_root

BOOTSTRAP_SEED = 42
BOOTSTRAP_REPLICATES = 10_000
ALPHA = 0.05
FREQUENCY_POLICY = "historical_frequency_naive_bayes"
FOREST_POLICY = "random_forest_naive_bayes"


def paired_difference(frequency_value: float, forest_value: float) -> float:
    """Frequency + NB minus RF + NB. Negative means Frequency + NB is better."""
    return float(frequency_value) - float(forest_value)


def winner(difference: float) -> str:
    """Name the policy that used fewer patterns. Equal values are ties."""
    if difference < 0:
        return "frequency_nb"
    if difference > 0:
        return "rf_nb"
    return "tie"


def compare_differences(differences, seed: int = BOOTSTRAP_SEED, replicates: int = BOOTSTRAP_REPLICATES) -> dict:
    """Summarize one paired metric. Bootstrap resamples dies; Wilcoxon drops exact zeros."""
    values = np.asarray(list(differences), dtype=np.float64)
    if values.size == 0:
        raise ValueError("a paired comparison needs at least one die")
    if np.any(~np.isfinite(values)):
        raise ValueError("paired differences must be finite")
    counts = _counts(values)
    effect = _effect_sizes(values)
    interval = _bootstrap_mean_interval(values, seed, replicates)
    signed_rank = _wilcoxon(values)
    return {
        "dies": int(values.size),
        "mean_difference": float(values.mean()),
        "median_difference": float(np.median(values)),
        "frequency_nb_wins": counts["frequency_nb_wins"],
        "ties": counts["ties"],
        "rf_nb_wins": counts["rf_nb_wins"],
        "cohen_d_paired": effect["cohen_d_paired"],
        "cohen_d_label": effect["cohen_d_label"],
        "rank_biserial": effect["rank_biserial"],
        "positive_rank_sum": effect["positive_rank_sum"],
        "negative_rank_sum": effect["negative_rank_sum"],
        "wilcoxon_statistic": signed_rank["statistic"],
        "wilcoxon_pvalue": signed_rank["pvalue"],
        "wilcoxon_alternative": "two-sided",
        "wilcoxon_zero_method": "wilcox",
        "wilcoxon_nonzero_pairs": signed_rank["nonzero_pairs"],
        "bootstrap_seed": int(seed),
        "bootstrap_replicates": int(replicates),
        "bootstrap_ci_low": interval["low"],
        "bootstrap_ci_high": interval["high"],
        "bootstrap_ci_includes_zero": bool(interval["low"] <= 0.0 <= interval["high"]),
    }


def compare_positive_dies(rows: list[dict], seed: int = BOOTSTRAP_SEED) -> dict:
    """Compare the two policies on rows that already contain both metrics."""
    if len(rows) != 27:
        raise AssertionError(f"expected 27 positive dies, found {len(rows)}")
    first = []
    half = []
    per_die = []
    for row in rows:
        first_difference = paired_difference(row["frequency_nb_first"], row["rf_nb_first"])
        half_difference = paired_difference(row["frequency_nb_to_50"], row["rf_nb_to_50"])
        first.append(first_difference)
        half.append(half_difference)
        per_die.append(
            {
                "fold": row["fold"],
                "lot_id": row["lot_id"],
                "die_id": row["die_id"],
                "structured_failure_count": row["structured_failure_count"],
                "frequency_nb_patterns_to_first": row["frequency_nb_first"],
                "rf_nb_patterns_to_first": row["rf_nb_first"],
                "first_difference": first_difference,
                "first_winner": winner(first_difference),
                "frequency_nb_patterns_to_50pct": row["frequency_nb_to_50"],
                "rf_nb_patterns_to_50pct": row["rf_nb_to_50"],
                "to_50_difference": half_difference,
                "to_50_winner": winner(half_difference),
            }
        )
    metrics = {
        "patterns_to_first_structured_failure": compare_differences(first, seed=seed),
        "patterns_to_50pct": compare_differences(half, seed=seed),
    }
    return {
        "dataset": "synthetic",
        "split": "leave_one_die_out",
        "positive_dies": 27,
        "difference_definition": "historical_frequency_naive_bayes - random_forest_naive_bayes",
        "lower_is_better": True,
        "production_policy_unchanged": "ml_adaptive",
        "alpha": ALPHA,
        "metrics": metrics,
        "per_die": per_die,
        "answers": answer_questions(metrics),
    }


def answer_questions(metrics: dict) -> dict:
    """Answer the four decision questions without treating a mixed result as a policy change."""
    first = metrics["patterns_to_first_structured_failure"]
    half = metrics["patterns_to_50pct"]
    frequency_better_first = _significantly_better(first, favor_negative=True)
    forest_better_half = _significantly_better(half, favor_negative=False)
    first_includes_zero = bool(first["bootstrap_ci_includes_zero"])
    half_includes_zero = bool(half["bootstrap_ci_includes_zero"])
    remain, reason = _remain_active(
        frequency_better_first,
        forest_better_half,
        first_includes_zero,
        half_includes_zero,
    )
    return {
        "frequency_nb_significantly_better_for_first_failure": frequency_better_first,
        "rf_nb_significantly_better_for_50pct_discovery": forest_better_half,
        "first_failure_ci_includes_zero": first_includes_zero,
        "patterns_to_50_ci_includes_zero": half_includes_zero,
        "rf_nb_should_remain_active_policy": remain,
        "reason": reason,
        "first_failure_statement": _better_statement(
            "Historical Frequency + NB",
            frequency_better_first,
            first,
            favor_negative=True,
        ),
        "patterns_to_50_statement": _better_statement(
            "RF + NB",
            forest_better_half,
            half,
            favor_negative=False,
        ),
    }


def run_paired_policy_comparison(root: Path | None = None) -> dict:
    """Join the existing LODO tables and write a new comparison report."""
    base = root or project_root()
    rows = load_positive_die_rows(
        base / "reports" / "first_structured_failure_per_die.csv",
        base / "reports" / "scoring_correction_per_die.csv",
    )
    payload = compare_positive_dies(rows, seed=BOOTSTRAP_SEED)
    _write_outputs(base, payload)
    return payload


def load_positive_die_rows(first_path: Path, half_path: Path) -> list[dict]:
    """Keep dies with at least one structured failure. Both metric tables must agree."""
    first_rows = _read_csv(first_path)
    half_rows = {
        _identity(row): row
        for row in _read_csv(half_path)
        if row["split"] == "lodo"
    }
    selected = []
    for row in first_rows:
        identity = _identity(row)
        other = half_rows.get(identity)
        if other is None:
            raise AssertionError(f"LODO patterns-to-50% row is missing for {identity}")
        first_count = int(row["structured_failure_count"])
        half_count = int(other["positives"])
        if first_count != half_count:
            raise AssertionError(f"structured-failure counts disagree for {identity}")
        if first_count == 0:
            if row["historical_frequency_naive_bayes_patterns_to_first_structured_failure"] != "":
                raise AssertionError("a die with no structured failure has a numeric first-failure value")
            continue
        selected.append(
            {
                "fold": int(row["fold"]),
                "lot_id": row["lot_id"],
                "die_id": row["die_id"],
                "structured_failure_count": first_count,
                "frequency_nb_first": _required_number(
                    row, "historical_frequency_naive_bayes_patterns_to_first_structured_failure"
                ),
                "rf_nb_first": _required_number(
                    row, "random_forest_naive_bayes_patterns_to_first_structured_failure"
                ),
                "frequency_nb_to_50": _required_number(
                    other, "historical_frequency_naive_bayes_patterns_to_50pct"
                ),
                "rf_nb_to_50": _required_number(other, "random_forest_naive_bayes_patterns_to_50pct"),
            }
        )
    selected.sort(key=lambda item: item["fold"])
    return selected


def _better_statement(policy: str, significant: bool, summary: dict, favor_negative: bool) -> str:
    pvalue = summary["wilcoxon_pvalue"]
    if significant:
        return (
            f"Yes. {policy} is significantly better. The two-sided Wilcoxon p-value is {_fmt(pvalue, 4)} "
            "and the 95% bootstrap interval for the mean difference excludes zero on the favorable side."
        )
    rank_rejects = pvalue is not None and pvalue < ALPHA
    mean_favors = summary["mean_difference"] < 0 if favor_negative else summary["mean_difference"] > 0
    if rank_rejects and mean_favors and summary["bootstrap_ci_includes_zero"]:
        return (
            f"No. The Wilcoxon signed-rank test rejects a zero center (p={_fmt(pvalue, 4)}), "
            f"and the mean difference favors {policy}, but the 95% bootstrap interval for the mean "
            "includes zero. The mean difference is inconclusive, so this is not a significant mean advantage."
        )
    if summary["bootstrap_ci_includes_zero"]:
        return (
            f"No. The 95% bootstrap interval for the mean difference includes zero "
            f"(Wilcoxon p={_fmt(pvalue, 4)})."
        )
    return (
        f"No. The tests do not support a significant advantage for {policy} "
        f"(Wilcoxon p={_fmt(pvalue, 4)})."
    )


def _significantly_better(summary: dict, favor_negative: bool) -> bool:
    """Require both the rank test and a confidence interval that excludes zero."""
    if summary["wilcoxon_pvalue"] >= ALPHA:
        return False
    if summary["bootstrap_ci_includes_zero"]:
        return False
    if favor_negative:
        return summary["mean_difference"] < 0 and summary["bootstrap_ci_high"] < 0
    return summary["mean_difference"] > 0 and summary["bootstrap_ci_low"] > 0


def _remain_active(
    frequency_better_first: bool,
    forest_better_half: bool,
    first_includes_zero: bool,
    half_includes_zero: bool,
) -> tuple[bool, str]:
    if frequency_better_first and forest_better_half:
        return (
            True,
            "The two metrics favor different policies, so this comparison does not justify replacing RF + NB.",
        )
    if frequency_better_first and not forest_better_half:
        return (
            True,
            "First-failure favors Historical Frequency + NB, but patterns-to-50% does not significantly favor a replacement. RF + NB remains the active policy.",
        )
    if forest_better_half and not frequency_better_first:
        return (
            True,
            "Patterns-to-50% favors RF + NB, and first-failure does not significantly favor a replacement. RF + NB should remain the active policy.",
        )
    if first_includes_zero or half_includes_zero:
        return (
            True,
            "At least one confidence interval includes zero, so the comparison is not strong enough to replace RF + NB.",
        )
    return (
        True,
        "RF + NB remains the active policy. This comparison does not change it.",
    )


def _counts(values: np.ndarray) -> dict:
    frequency_wins = int(np.sum(values < 0))
    forest_wins = int(np.sum(values > 0))
    ties = int(np.sum(values == 0))
    if frequency_wins + forest_wins + ties != int(values.size):
        raise AssertionError("win counts do not cover every die")
    return {
        "frequency_nb_wins": frequency_wins,
        "rf_nb_wins": forest_wins,
        "ties": ties,
    }


def _effect_sizes(values: np.ndarray) -> dict:
    if values.size < 2:
        cohen_d = None
    else:
        scale = float(values.std(ddof=1))
        cohen_d = None if scale == 0 else float(values.mean() / scale)
    nonzero = values[values != 0]
    if nonzero.size == 0:
        return {
            "cohen_d_paired": cohen_d,
            "cohen_d_label": _cohen_label(cohen_d),
            "rank_biserial": None,
            "positive_rank_sum": 0.0,
            "negative_rank_sum": 0.0,
        }
    ranks = rankdata(np.abs(nonzero), method="average")
    positive = float(ranks[nonzero > 0].sum()) if np.any(nonzero > 0) else 0.0
    negative = float(ranks[nonzero < 0].sum()) if np.any(nonzero < 0) else 0.0
    total = positive + negative
    return {
        "cohen_d_paired": cohen_d,
        "cohen_d_label": _cohen_label(cohen_d),
        "rank_biserial": float((negative - positive) / total),
        "positive_rank_sum": positive,
        "negative_rank_sum": negative,
    }


def _cohen_label(value: float | None) -> str | None:
    if value is None:
        return None
    magnitude = abs(value)
    if magnitude < 0.2:
        return "negligible"
    if magnitude < 0.5:
        return "small"
    if magnitude < 0.8:
        return "medium"
    return "large"


def _wilcoxon(values: np.ndarray) -> dict:
    nonzero = values[values != 0]
    if nonzero.size == 0:
        return {"statistic": None, "pvalue": None, "nonzero_pairs": 0}
    result = wilcoxon(nonzero, zero_method="wilcox", alternative="two-sided", method="auto", correction=False)
    return {
        "statistic": float(result.statistic),
        "pvalue": float(result.pvalue),
        "nonzero_pairs": int(nonzero.size),
    }


def _bootstrap_mean_interval(values: np.ndarray, seed: int, replicates: int) -> dict:
    if replicates < 1:
        raise ValueError("bootstrap replicates must be positive")
    generator = np.random.default_rng(seed)
    draws = generator.choice(values, size=(replicates, values.size), replace=True)
    means = draws.mean(axis=1)
    low, high = np.quantile(means, [0.025, 0.975])
    return {"low": float(low), "high": float(high)}


def _identity(row: dict) -> tuple[str, str, str]:
    return (row["fold"], row["lot_id"], row["die_id"])


def _required_number(row: dict, field: str) -> float:
    text = row[field]
    if text == "":
        raise AssertionError(f"{field} is missing for a positive die")
    return float(text)


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_outputs(root: Path, payload: dict) -> None:
    reports = root / "reports"
    docs = root / "docs"
    reports.mkdir(parents=True, exist_ok=True)
    docs.mkdir(parents=True, exist_ok=True)
    text = _render(payload)
    (reports / "paired_policy_comparison_report.md").write_text(text, encoding="utf-8")
    (docs / "PAIRED_POLICY_COMPARISON.md").write_text(text, encoding="utf-8")
    public = {key: value for key, value in payload.items() if key != "per_die"}
    (reports / "paired_policy_comparison_results.json").write_text(
        json.dumps(_json_ready(public), indent=2),
        encoding="utf-8",
    )
    _write_csv(reports / "paired_policy_comparison_per_die.csv", payload["per_die"])


def _render(payload: dict) -> str:
    answers = payload["answers"]
    lines = [
        "# Paired policy comparison",
        "",
        "Offline comparison on the synthetic dataset. The active policy remains ML Adaptive (RF + Naive Bayes). No model, dashboard, API, or dataset was changed.",
        "",
        "The comparison uses the same 27 positive leave-one-die-out dies. The paired difference on each die is Historical Frequency + Naive Bayes minus RF + Naive Bayes. A negative difference means Historical Frequency + Naive Bayes executed fewer patterns and is better on that metric.",
        "",
        f"Bootstrap seed: {BOOTSTRAP_SEED}. Replicates: {BOOTSTRAP_REPLICATES}. The interval is the percentile interval of the resampled mean difference.",
        "",
        "The Wilcoxon signed-rank test is two-sided. Exact zero differences are removed before the rank test, which is the `wilcox` zero method. The bootstrap still includes those ties. A result is called significantly better only when the two-sided p-value is below 0.05 and the 95% bootstrap interval lies entirely on the side that favors that policy.",
        "",
        "Paired Cohen's d is the mean difference divided by the sample standard deviation of the differences. The rank-biserial correlation is `(negative rank sum - positive rank sum) / (negative rank sum + positive rank sum)`. A positive rank-biserial value means the negative differences, which favor Historical Frequency + Naive Bayes, carry more rank mass.",
        "",
    ]
    for key, title in (
        ("patterns_to_first_structured_failure", "Patterns to first structured failure"),
        ("patterns_to_50pct", "Patterns to 50% structured-failure discovery"),
    ):
        lines.extend(_metric_section(title, payload["metrics"][key]))
    lines.extend(
        [
            "## Answers",
            "",
            f"1. Is Historical Frequency + NB significantly better for first structured failure? {answers['first_failure_statement']}",
            "",
            f"2. Is RF + NB significantly better for 50% discovery? {answers['patterns_to_50_statement']}",
            "",
            "3. Are either differences inconclusive because the confidence interval includes zero? "
            + _inconclusive_sentence(answers),
            "",
            f"4. Based on these results, should RF + NB remain the active policy? {_yes_no(answers['rf_nb_should_remain_active_policy'])} {answers['reason']}",
            "",
            "## Artifacts",
            "",
            "- `reports/paired_policy_comparison_report.md`",
            "- `reports/paired_policy_comparison_results.json`",
            "- `reports/paired_policy_comparison_per_die.csv`",
            "- `docs/PAIRED_POLICY_COMPARISON.md`",
            "",
            "Existing evaluation reports were not overwritten.",
            "",
        ]
    )
    return "\n".join(lines)


def _metric_section(title: str, summary: dict) -> list[str]:
    return [
        f"## {title}",
        "",
        f"- Mean paired difference: {_fmt(summary['mean_difference'])}",
        f"- Median paired difference: {_fmt(summary['median_difference'])}",
        f"- Historical Frequency + NB wins: {summary['frequency_nb_wins']}",
        f"- Ties: {summary['ties']}",
        f"- RF + NB wins: {summary['rf_nb_wins']}",
        f"- Wilcoxon signed-rank statistic: {_fmt(summary['wilcoxon_statistic'])}",
        f"- Wilcoxon two-sided p-value: {_fmt(summary['wilcoxon_pvalue'], 4)}",
        f"- Nonzero pairs in the rank test: {summary['wilcoxon_nonzero_pairs']}",
        f"- Bootstrap 95% CI for the mean difference: [{_fmt(summary['bootstrap_ci_low'])}, {_fmt(summary['bootstrap_ci_high'])}]",
        f"- Confidence interval includes zero: {_yes_no(summary['bootstrap_ci_includes_zero'])}",
        f"- Paired Cohen's d: {_fmt(summary['cohen_d_paired'])} ({summary['cohen_d_label']})",
        f"- Rank-biserial correlation: {_fmt(summary['rank_biserial'])}",
        "",
    ]


def _inconclusive_sentence(answers: dict) -> str:
    first = answers["first_failure_ci_includes_zero"]
    half = answers["patterns_to_50_ci_includes_zero"]
    if first and half:
        return "Yes. Both confidence intervals include zero."
    if first:
        return "Yes for first structured failure. The patterns-to-50% interval does not include zero."
    if half:
        return "Yes for patterns to 50%. The first-failure interval does not include zero."
    return "No. Neither confidence interval includes zero."


def _yes_no(value: bool) -> str:
    return "Yes." if value else "No."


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
    fieldnames = [
        "fold",
        "lot_id",
        "die_id",
        "structured_failure_count",
        "frequency_nb_patterns_to_first",
        "rf_nb_patterns_to_first",
        "first_difference",
        "first_winner",
        "frequency_nb_patterns_to_50pct",
        "rf_nb_patterns_to_50pct",
        "to_50_difference",
        "to_50_winner",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
