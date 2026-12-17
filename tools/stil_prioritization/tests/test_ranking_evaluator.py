"""Automated tests for M7 Historical Ranking Evaluation."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ranking_evaluator import (
    pr_auc,
    precision_at_k,
    recall_at_k,
    roc_auc,
    spearman_correlation,
)


def test_ir_metrics_exact_values() -> None:
    ranked = ["a", "b", "c", "d", "e"]
    relevant = {"a", "c", "e"}

    assert precision_at_k(ranked, relevant, 1) == 1.0
    assert precision_at_k(ranked, relevant, 3) == round(2 / 3, 6)
    assert precision_at_k(ranked, relevant, 5) == 0.6

    assert recall_at_k(ranked, relevant, 1) == round(1 / 3, 6)
    assert recall_at_k(ranked, relevant, 3) == round(2 / 3, 6)
    assert recall_at_k(ranked, relevant, 5) == 1.0

    # AP = (1/1 + 2/3 + 3/5) / 3 = (1 + 0.666667 + 0.6)/3 = 0.755556
    assert pr_auc(ranked, relevant) == 0.755556
    # Concordant pairs: a>(b,d)=2, c>(d)=1, e>none=0 -> 3 / (3*2) = 0.5
    assert roc_auc(ranked, relevant) == 0.5


def test_spearman_correlation() -> None:
    assert spearman_correlation(["a", "b", "c"], ["a", "b", "c"]) == 1.0
    assert spearman_correlation(["a", "b", "c"], ["c", "b", "a"]) == -1.0
