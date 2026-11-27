# Paired policy comparison

Offline comparison on the synthetic dataset. The active policy remains ML Adaptive (RF + Naive Bayes). No model, dashboard, API, or dataset was changed.

The comparison uses the same 27 positive leave-one-die-out dies. The paired difference on each die is Historical Frequency + Naive Bayes minus RF + Naive Bayes. A negative difference means Historical Frequency + Naive Bayes executed fewer patterns and is better on that metric.

Bootstrap seed: 42. Replicates: 10000. The interval is the percentile interval of the resampled mean difference.

The Wilcoxon signed-rank test is two-sided. Exact zero differences are removed before the rank test, which is the `wilcox` zero method. The bootstrap still includes those ties. A result is called significantly better only when the two-sided p-value is below 0.05 and the 95% bootstrap interval lies entirely on the side that favors that policy.

Paired Cohen's d is the mean difference divided by the sample standard deviation of the differences. The rank-biserial correlation is `(negative rank sum - positive rank sum) / (negative rank sum + positive rank sum)`. A positive rank-biserial value means the negative differences, which favor Historical Frequency + Naive Bayes, carry more rank mass.

## Patterns to first structured failure

- Mean paired difference: -1.370
- Median paired difference: -2.000
- Historical Frequency + NB wins: 21
- Ties: 2
- RF + NB wins: 4
- Wilcoxon signed-rank statistic: 67.000
- Wilcoxon two-sided p-value: 0.0098
- Nonzero pairs in the rank test: 25
- Bootstrap 95% CI for the mean difference: [-2.593, 0.111]
- Confidence interval includes zero: Yes.
- Paired Cohen's d: -0.368 (small)
- Rank-biserial correlation: 0.588

## Patterns to 50% structured-failure discovery

- Mean paired difference: 8.296
- Median paired difference: 3.000
- Historical Frequency + NB wins: 8
- Ties: 1
- RF + NB wins: 18
- Wilcoxon signed-rank statistic: 78.500
- Wilcoxon two-sided p-value: 0.0136
- Nonzero pairs in the rank test: 26
- Bootstrap 95% CI for the mean difference: [2.556, 14.407]
- Confidence interval includes zero: No.
- Paired Cohen's d: 0.516 (medium)
- Rank-biserial correlation: -0.553

## Answers

1. Is Historical Frequency + NB significantly better for first structured failure? No. The Wilcoxon signed-rank test rejects a zero center (p=0.0098), and the mean difference favors Historical Frequency + NB, but the 95% bootstrap interval for the mean includes zero. The mean difference is inconclusive, so this is not a significant mean advantage.

2. Is RF + NB significantly better for 50% discovery? Yes. RF + NB is significantly better. The two-sided Wilcoxon p-value is 0.0136 and the 95% bootstrap interval for the mean difference excludes zero on the favorable side.

3. Are either differences inconclusive because the confidence interval includes zero? Yes for first structured failure. The patterns-to-50% interval does not include zero.

4. Based on these results, should RF + NB remain the active policy? Yes. Patterns-to-50% favors RF + NB, and first-failure does not significantly favor a replacement. RF + NB should remain the active policy.

## Artifacts

- `reports/paired_policy_comparison_report.md`
- `reports/paired_policy_comparison_results.json`
- `reports/paired_policy_comparison_per_die.csv`
- `docs/PAIRED_POLICY_COMPARISON.md`

Existing evaluation reports were not overwritten.
