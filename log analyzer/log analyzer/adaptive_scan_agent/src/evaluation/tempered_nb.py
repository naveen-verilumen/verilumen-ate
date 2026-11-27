"""Offline tempered Naive Bayes on the existing random-forest prior.

The production update remains ``logit(prior) + likelihood ratio``. This module
scales only that likelihood ratio by a fixed tau. It does not refit tau, and it
does not change the forest or the relationship tables.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from evaluation.first_structured_failure import patterns_to_first_structured_failure
from evaluation.paired_policy_comparison import BOOTSTRAP_REPLICATES, BOOTSTRAP_SEED, compare_differences
from evaluation.phase7_online import _flatten, _packaged
from ml.phase3_data import N_PATTERNS, Catalog, load_catalog, project_root
from ml.phase3_eval import lodo_partitions
from recommendation.phase4_engine import METHOD_NAIVE_BAYES, AdaptiveRecommendationEngine, rank_patterns
from recommendation.phase4_eval import record_from_slots
from recommendation.phase4_relationships import HistoryRelationship, logit
from recommendation.phase4_state import AdaptiveDieState
from recommendation.recommender import forest_naive_bayes_history
from recommendation.state import AgentDieState

ARCHIVED_PATTERNS_TO_50 = 53.89
TAUS = (1.0, 0.75, 0.5, 0.25)
ALPHA = 0.05
METRIC_NAMES = (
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


def tau_key(tau: float) -> str:
    return f"{tau:.2f}"


class TemperedNaiveBayesEngine:
    """Same Naive Bayes evidence as production, multiplied by a fixed tau."""

    def __init__(self, prior: np.ndarray, relationship: HistoryRelationship, tau: float) -> None:
        value = float(tau)
        if not 0.0 < value <= 1.0:
            raise ValueError("tau must be in (0, 1]")
        self.prior = np.asarray(prior, dtype=np.float64)
        self.relationship = relationship
        self.tau = value
        self._baseline = AdaptiveRecommendationEngine(self.prior, relationship, METHOD_NAIVE_BAYES)

    def ranking_values(self, state: AdaptiveDieState) -> np.ndarray:
        if self.prior.shape != (state.pattern_count,):
            raise ValueError("prior length does not match the die pattern count")
        if state.number_executed == 0:
            return self.prior.copy()
        baseline = self._baseline.ranking_values(state)
        if self.tau == 1.0:
            return baseline
        obs_fail, obs_pass, _vector_bits = state.observation_counts()
        llr, _bma = self.relationship.evidence(obs_fail, obs_pass)
        return logit(self.prior) + self.tau * llr

    def recommend(self, state: AdaptiveDieState) -> list[int]:
        return rank_patterns(self.ranking_values(state), state.unexecuted_patterns)


def execute_tempered_order(prior: np.ndarray, relationship: HistoryRelationship, compare: list[str], tau: float) -> list[int]:
    """Recommend and observe raw PASS/FAIL only. Structured labels are not an argument."""
    if len(compare) != int(np.asarray(prior).shape[0]):
        raise ValueError("compare length does not match the prior")
    engine = TemperedNaiveBayesEngine(prior, relationship, tau)
    state = AgentDieState("TEMPERED", "LOT", len(compare))
    order: list[int] = []
    for _step in range(len(compare)):
        remaining = engine.recommend(state.scoring_state())
        pattern_id = remaining[0]
        if pattern_id not in state.unexecuted_patterns:
            raise AssertionError("the updater selected an executed pattern")
        state.record_observation(pattern_id, compare[pattern_id - 1])
        order.append(pattern_id)
    if len(order) != len(compare) or len(set(order)) != len(compare):
        raise AssertionError("the tempered order is not a permutation of the die")
    return order


def run_tempered_nb_evaluation(root: Path | None = None) -> dict:
    """Score fixed tau values on the existing leave-one-die-out forest prior."""
    base = root or project_root()
    catalog = load_catalog(base)
    slots = {tau_key(tau): [None] * catalog.n_dies for tau in TAUS}
    per_die: list[dict] = []
    for holdout, history in lodo_partitions(catalog):
        _assert_fold(catalog, holdout, history)
        prepared = forest_naive_bayes_history(catalog, holdout_index=holdout)
        prior_before = np.array(prepared.prior, copy=True)
        llr_before = np.array(prepared.relationship.llr_fail, copy=True)
        compare = ["FAIL" if catalog.fail_records[holdout, slot] > 0 else "PASS" for slot in range(N_PATTERNS)]
        labels = catalog.label[holdout].astype(int)
        row = {
            "fold": holdout,
            "lot_id": catalog.lot_key[holdout],
            "die_id": catalog.die_key[holdout],
            "positives": int(labels.sum()),
        }
        for tau in TAUS:
            order = execute_tempered_order(prepared.prior, prepared.relationship, compare, tau)
            if len(order) != N_PATTERNS or set(order) != set(range(1, N_PATTERNS + 1)):
                raise AssertionError(f"tau {tau} did not rank every pattern")
            key = tau_key(tau)
            pattern_slots = [pattern_id - 1 for pattern_id in order]
            slots[key][holdout] = pattern_slots
            metrics = _flatten(record_from_slots(labels, pattern_slots))
            first = patterns_to_first_structured_failure(order, labels)
            if int(labels.sum()) == 0 and first is not None:
                raise AssertionError("a die with no structured failure received a first-failure step")
            if int(labels.sum()) > 0 and first is None:
                raise AssertionError("a positive die has no first structured failure")
            row[f"{key}_patterns_to_first_structured_failure"] = first
            for name in METRIC_NAMES:
                if name == "patterns_to_first_structured_failure":
                    continue
                row[f"{key}_{name}"] = metrics[name]
        if not np.array_equal(prepared.prior, prior_before):
            raise AssertionError("tempering modified the random-forest prior")
        if not np.array_equal(prepared.relationship.llr_fail, llr_before):
            raise AssertionError("tempering modified the Naive Bayes likelihood table")
        per_die.append(row)
        print(
            f"tempered nb fold {holdout} {catalog.lot_key[holdout]} {catalog.die_key[holdout]} "
            f"tau1_to_50 {row['1.00_patterns_to_50pct']}",
            flush=True,
        )
    if any(item is None for key in slots for item in slots[key]):
        raise AssertionError("a die has no tempered order")
    summaries = {tau_key(tau): _summary(catalog, slots[tau_key(tau)], per_die, tau_key(tau)) for tau in TAUS}
    paired = {
        tau_key(tau): {
            "patterns_to_50pct": _paired(per_die, tau_key(tau), "patterns_to_50pct"),
            "patterns_to_first_structured_failure": _paired(
                per_die, tau_key(tau), "patterns_to_first_structured_failure"
            ),
        }
        for tau in TAUS
        if tau != 1.0
    }
    payload = {
        "dataset": "synthetic",
        "split": "leave_one_die_out",
        "production_policy_unchanged": "ml_adaptive",
        "prior": "full random forest",
        "update": "logit(prior) + tau * likelihood_ratio",
        "taus": [tau_key(tau) for tau in TAUS],
        "tau_selected_on_held_out_die": False,
        "positive_dies": summaries["1.00"]["positive_dies"],
        "archived_patterns_to_50pct": ARCHIVED_PATTERNS_TO_50,
        "reproduction": {
            "patterns_to_50pct": summaries["1.00"]["patterns_to_50pct"],
            "matches_archived_within_rounding": abs(summaries["1.00"]["patterns_to_50pct"] - ARCHIVED_PATTERNS_TO_50)
            < 0.01,
        },
        "variants": summaries,
        "paired_vs_tau_1": paired,
        "per_die": per_die,
    }
    payload["answers"] = _answers(payload)
    _write_outputs(base, payload)
    return payload


def _assert_fold(catalog: Catalog, holdout: int, history: list[int]) -> None:
    if holdout in history:
        raise AssertionError("held-out die entered the history index")
    if set(history) | {holdout} != set(range(catalog.n_dies)):
        raise AssertionError("LODO fold does not cover the catalog")


def _summary(catalog: Catalog, slots_by_die: list[list[int]], per_die: list[dict], key: str) -> dict:
    packaged = _packaged(catalog, slots_by_die)
    first_values = [
        row[f"{key}_patterns_to_first_structured_failure"] for row in per_die if row["positives"] > 0
    ]
    packaged["patterns_to_first_structured_failure"] = float(np.mean(np.asarray(first_values, dtype=np.float64)))
    packaged["positive_dies"] = len(first_values)
    return packaged


def _paired(per_die: list[dict], key: str, metric: str) -> dict:
    differences = []
    for row in per_die:
        if row["positives"] <= 0:
            continue
        baseline = row[f"1.00_{metric}"]
        other = row[f"{key}_{metric}"]
        if baseline is None or other is None:
            raise AssertionError(f"a positive die is missing {metric}")
        differences.append(float(other) - float(baseline))
    compared = compare_differences(differences, seed=BOOTSTRAP_SEED, replicates=BOOTSTRAP_REPLICATES)
    return {
        "dies": compared["dies"],
        "mean_difference": compared["mean_difference"],
        "median_difference": compared["median_difference"],
        "tempered_wins": compared["frequency_nb_wins"],
        "ties": compared["ties"],
        "tau_1_wins": compared["rf_nb_wins"],
        "bootstrap_seed": compared["bootstrap_seed"],
        "bootstrap_replicates": compared["bootstrap_replicates"],
        "bootstrap_ci_low": compared["bootstrap_ci_low"],
        "bootstrap_ci_high": compared["bootstrap_ci_high"],
        "bootstrap_ci_includes_zero": compared["bootstrap_ci_includes_zero"],
        "wilcoxon_pvalue": compared["wilcoxon_pvalue"],
        "cohen_d_paired": compared["cohen_d_paired"],
        "cohen_d_label": compared["cohen_d_label"],
        "significantly_better_than_tau_1": _significantly_better(compared),
    }


def _significantly_better(summary: dict) -> bool:
    """Fewer patterns than tau=1, with both the rank test and an interval below zero."""
    return (
        summary["mean_difference"] < 0
        and summary["wilcoxon_pvalue"] is not None
        and summary["wilcoxon_pvalue"] < ALPHA
        and summary["bootstrap_ci_includes_zero"] is False
        and summary["bootstrap_ci_high"] < 0
    )


def _answers(payload: dict) -> dict:
    variants = payload["variants"]
    paired = payload["paired_vs_tau_1"]
    best_half = min(TAUS, key=lambda tau: variants[tau_key(tau)]["patterns_to_50pct"])
    best_first = min(TAUS, key=lambda tau: variants[tau_key(tau)]["patterns_to_first_structured_failure"])
    significant = [
        tau_key(tau)
        for tau in TAUS
        if tau != 1.0 and paired[tau_key(tau)]["patterns_to_50pct"]["significantly_better_than_tau_1"]
    ]
    significant_first = [
        tau_key(tau)
        for tau in TAUS
        if tau != 1.0 and paired[tau_key(tau)]["patterns_to_first_structured_failure"]["significantly_better_than_tau_1"]
    ]
    half_gaps = {tau_key(tau): paired[tau_key(tau)]["patterns_to_50pct"] for tau in TAUS if tau != 1.0}
    inconclusive = all(row["bootstrap_ci_includes_zero"] for row in half_gaps.values())
    return {
        "best_patterns_to_50": tau_key(best_half),
        "best_first_failure": tau_key(best_first),
        "taus_significantly_better_than_1_on_50pct": significant,
        "taus_significantly_better_than_1_on_first_failure": significant_first,
        "patterns_to_50_comparisons_inconclusive": inconclusive,
        "any_tau_significantly_outperforms_tau_1": bool(significant or significant_first),
        "hypothesis_supported": bool(significant),
        "standard_nb_remains_best_choice": not bool(significant),
        "active_policy_remains_unchanged": True,
        "best_50_statement": _best_statement("patterns to 50%", tau_key(best_half), variants, "patterns_to_50pct"),
        "best_first_statement": _best_statement(
            "first structured failure", tau_key(best_first), variants, "patterns_to_first_structured_failure"
        ),
        "significance_statement": _significance_statement(significant, significant_first),
        "hypothesis_statement": _hypothesis_statement(significant, inconclusive, half_gaps),
        "choice_statement": _choice_statement(significant, tau_key(best_half)),
        "policy_statement": "Yes. The active policy remains ML Adaptive with standard Naive Bayes (tau = 1).",
    }


def _best_statement(metric: str, key: str, variants: dict, field: str) -> str:
    value = variants[key][field]
    baseline = variants["1.00"][field]
    if key == "1.00":
        return f"tau = 1.00 has the lowest mean {metric} ({_fmt(value)})."
    return (
        f"tau = {key} has the lowest mean {metric} ({_fmt(value)} versus {_fmt(baseline)} at tau = 1.00)."
    )


def _significance_statement(significant: list[str], significant_first: list[str]) -> str:
    if not significant and not significant_first:
        return "No. No tempered tau significantly outperforms tau = 1.00 on either metric."
    parts = []
    if significant:
        parts.append("patterns to 50% for tau = " + ", ".join(significant))
    if significant_first:
        parts.append("first structured failure for tau = " + ", ".join(significant_first))
    return "Yes. A significant improvement over tau = 1.00 appears for " + "; ".join(parts) + "."


def _hypothesis_statement(significant: list[str], inconclusive: bool, half_gaps: dict) -> str:
    if significant:
        return (
            "Yes on patterns to 50%. A lower tau significantly needs fewer patterns than tau = 1.00, "
            "which is consistent with standard Naive Bayes over-weighting correlated observations on this dataset."
        )
    if inconclusive:
        strongest = min(half_gaps, key=lambda key: half_gaps[key]["mean_difference"])
        gap = half_gaps[strongest]["mean_difference"]
        pvalue = half_gaps[strongest]["wilcoxon_pvalue"]
        if gap < 0:
            return (
                f"Not as a significant result. tau = {strongest} has the largest patterns-to-50% reduction "
                f"({_fmt(gap)} patterns versus tau = 1.00). Its 95% interval includes zero and the Wilcoxon "
                f"p-value is {_fmt(pvalue, 4)}. The direction matches the idea that standard Naive Bayes "
                "over-weights correlated observations, but the difference is inconclusive on this dataset."
            )
        return (
            "No. Lower tau does not improve the patterns-to-50% point estimates, and every confidence interval "
            "versus tau = 1.00 includes zero."
        )
    return (
        "No. Lower tau values do not significantly reduce patterns to 50% versus tau = 1.00. "
        "The current update strength appears appropriate on this dataset."
    )


def _choice_statement(significant: list[str], best_half: str) -> str:
    if significant:
        return (
            "No. At least one lower tau significantly improves patterns to 50% on this synthetic dataset. "
            "The production updater is still tau = 1."
        )
    if best_half == "1.00":
        return "Yes. tau = 1.00 has the best patterns-to-50% point estimate, and no lower tau significantly beats it."
    return (
        f"Yes as the production choice. tau = {best_half} has a lower patterns-to-50% point estimate, "
        "but the difference versus tau = 1.00 is not significant."
    )


def _write_outputs(root: Path, payload: dict) -> None:
    reports = root / "reports"
    docs = root / "docs"
    reports.mkdir(parents=True, exist_ok=True)
    docs.mkdir(parents=True, exist_ok=True)
    text = _render(payload)
    (reports / "tempered_nb_report.md").write_text(text, encoding="utf-8")
    (docs / "TEMPERED_NB_EVALUATION.md").write_text(text, encoding="utf-8")
    public = {key: value for key, value in payload.items() if key != "per_die"}
    (reports / "tempered_nb_results.json").write_text(json.dumps(_json_ready(public), indent=2), encoding="utf-8")
    _write_csv(reports / "tempered_nb_per_die.csv", payload["per_die"])


def _render(payload: dict) -> str:
    answers = payload["answers"]
    lines = [
        "# Tempered Naive Bayes",
        "",
        "Offline leave-one-die-out experiment on the synthetic dataset. The active policy remains ML Adaptive. The random-forest prior and the standard Naive Bayes tables are unchanged.",
        "",
        "The tempered score is `logit(prior) + tau * likelihood_ratio`. tau = 1.00 is the current update. Tau is a fixed value, not chosen from the held-out die. The updater sees only the raw PASS/FAIL result of the pattern it selects.",
        "",
        "A paired difference is the tempered value minus tau = 1.00 on the same positive die. A negative difference means the tempered update needed fewer patterns. Bootstrap seed "
        f"{BOOTSTRAP_SEED}, {BOOTSTRAP_REPLICATES} resamples. An improvement is significant only when the two-sided Wilcoxon p-value is below 0.05 and the 95% interval lies entirely below zero.",
        "",
        f"tau = 1.00 patterns-to-50% is {_fmt(payload['variants']['1.00']['patterns_to_50pct'])}. "
        f"The archived RF + NB figure is {ARCHIVED_PATTERNS_TO_50:.2f}. "
        f"Reproduction within rounding: {_yes_no(payload['reproduction']['matches_archived_within_rounding'])}.",
        "",
        "## Comparison",
        "",
        "| tau | P@5 | P@10 | P@20 | Mean Rank | MRR | 25% | 50% | 75% | 90% | First Failure |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tau in TAUS:
        row = payload["variants"][tau_key(tau)]
        lines.append(
            "| "
            + " | ".join(
                [
                    tau_key(tau),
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
    for metric, title in (
        ("patterns_to_50pct", "Paired patterns to 50% versus tau = 1.00"),
        ("patterns_to_first_structured_failure", "Paired patterns to first structured failure versus tau = 1.00"),
    ):
        lines.extend(["", f"## {title}", ""])
        for tau in TAUS:
            if tau == 1.0:
                continue
            row = payload["paired_vs_tau_1"][tau_key(tau)][metric]
            lines.append(
                f"- tau = {tau_key(tau)}: mean {_fmt(row['mean_difference'])}, median {_fmt(row['median_difference'])}, "
                f"tempered wins {row['tempered_wins']}, ties {row['ties']}, tau = 1.00 wins {row['tau_1_wins']}, "
                f"95% CI [{_fmt(row['bootstrap_ci_low'])}, {_fmt(row['bootstrap_ci_high'])}], "
                f"Wilcoxon p={_fmt(row['wilcoxon_pvalue'], 4)}, Cohen's d {_fmt(row['cohen_d_paired'])} ({row['cohen_d_label']})"
            )
    lines.extend(
        [
            "",
            "## Answers",
            "",
            f"1. Which tau gives the best patterns-to-50% result? {answers['best_50_statement']}",
            "",
            f"2. Which tau gives the best first-failure result? {answers['best_first_statement']}",
            "",
            f"3. Does any tau significantly outperform tau = 1.0? {answers['significance_statement']}",
            "",
            f"4. Does the result support the hypothesis that standard NB over-counts correlated evidence? {answers['hypothesis_statement']}",
            "",
            f"5. Does standard NB remain the best choice? {answers['choice_statement']}",
            "",
            f"6. Should the active RF + NB policy remain unchanged? {answers['policy_statement']}",
            "",
            "## Artifacts",
            "",
            "- `reports/tempered_nb_report.md`",
            "- `reports/tempered_nb_results.json`",
            "- `reports/tempered_nb_per_die.csv`",
            "- `docs/TEMPERED_NB_EVALUATION.md`",
            "",
            "Existing evaluation reports were not overwritten.",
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
    for tau in TAUS:
        key = tau_key(tau)
        for name in METRIC_NAMES:
            fieldnames.append(f"{key}_{name}")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: "" if row.get(field) is None else row.get(field) for field in fieldnames})
