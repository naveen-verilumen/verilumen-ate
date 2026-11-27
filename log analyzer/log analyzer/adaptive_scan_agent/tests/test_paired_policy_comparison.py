"""Paired comparison checks. These tests do not refit a model."""

import numpy as np

from evaluation.paired_policy_comparison import (
    ALPHA,
    BOOTSTRAP_SEED,
    answer_questions,
    compare_differences,
    paired_difference,
    winner,
)


def _summary(mean: float, pvalue: float, low: float, high: float) -> dict:
    return {
        "mean_difference": mean,
        "wilcoxon_pvalue": pvalue,
        "bootstrap_ci_low": low,
        "bootstrap_ci_high": high,
        "bootstrap_ci_includes_zero": low <= 0.0 <= high,
    }


def test_negative_difference_is_a_frequency_win() -> None:
    assert paired_difference(2, 5) == -3
    assert winner(-3) == "frequency_nb"
    assert winner(4) == "rf_nb"
    assert winner(0) == "tie"


def test_wilcoxon_and_bootstrap_are_reproducible() -> None:
    differences = [-2, -1, 0, 1, 4, -3, 2]
    first = compare_differences(differences, seed=BOOTSTRAP_SEED, replicates=200)
    second = compare_differences(differences, seed=BOOTSTRAP_SEED, replicates=200)
    assert first["frequency_nb_wins"] == 3
    assert first["ties"] == 1
    assert first["rf_nb_wins"] == 3
    assert first["wilcoxon_nonzero_pairs"] == 6
    assert first["bootstrap_ci_low"] == second["bootstrap_ci_low"]
    assert first["bootstrap_ci_high"] == second["bootstrap_ci_high"]
    assert first["wilcoxon_pvalue"] == second["wilcoxon_pvalue"]
    assert 0.0 <= first["wilcoxon_pvalue"] <= 1.0


def test_constant_negative_difference_interval_excludes_zero() -> None:
    summary = compare_differences([-3, -3, -3, -3, -3, -3], seed=1, replicates=100)
    assert summary["mean_difference"] == -3
    assert summary["median_difference"] == -3
    assert summary["frequency_nb_wins"] == 6
    assert summary["rf_nb_wins"] == 0
    assert summary["bootstrap_ci_low"] == summary["bootstrap_ci_high"] == -3
    assert summary["bootstrap_ci_includes_zero"] is False
    assert summary["wilcoxon_pvalue"] < ALPHA
    assert summary["cohen_d_paired"] is None
    assert summary["rank_biserial"] == 1


def test_answers_require_both_the_rank_test_and_the_interval() -> None:
    significant_frequency = _summary(mean=-2, pvalue=0.01, low=-3, high=-1)
    significant_forest = _summary(mean=8, pvalue=0.01, low=2, high=14)
    inconclusive = _summary(mean=-1, pvalue=0.20, low=-4, high=1)
    metrics = {
        "patterns_to_first_structured_failure": significant_frequency,
        "patterns_to_50pct": significant_forest,
    }
    answers = answer_questions(metrics)
    assert answers["frequency_nb_significantly_better_for_first_failure"] is True
    assert answers["rf_nb_significantly_better_for_50pct_discovery"] is True
    assert answers["rf_nb_should_remain_active_policy"] is True

    rank_only = _summary(mean=-1.4, pvalue=0.01, low=-2.6, high=0.1)
    metrics["patterns_to_first_structured_failure"] = rank_only
    answers = answer_questions(metrics)
    assert answers["frequency_nb_significantly_better_for_first_failure"] is False
    assert answers["first_failure_statement"].startswith("No.")
    assert answers["first_failure_ci_includes_zero"] is True


def test_bootstrap_seed_changes_the_interval_when_the_sample_varies() -> None:
    differences = np.array([-2, 1, 4, -6, 3, 0, 2, -1], dtype=float)
    one = compare_differences(differences, seed=42, replicates=300)
    other = compare_differences(differences, seed=99, replicates=300)
    assert (one["bootstrap_ci_low"], one["bootstrap_ci_high"]) != (
        other["bootstrap_ci_low"],
        other["bootstrap_ci_high"],
    )
