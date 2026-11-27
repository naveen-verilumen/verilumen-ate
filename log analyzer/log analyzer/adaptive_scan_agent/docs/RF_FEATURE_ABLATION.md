# RF feature ablation

Offline leave-one-die-out experiment on the synthetic dataset. The active policy remains ML Adaptive (RF + Naive Bayes). The forest configuration and the Naive Bayes relationship tables are unchanged. Only the columns supplied to the forest prior change.

A paired difference is the ablation's patterns-to-50% minus the full RF + NB value on the same positive die. A positive difference means the ablation needed more patterns. Bootstrap seed 42, 10000 resamples. A removal materially hurts when that mean is at least one pattern and the 95% interval lies entirely above zero.

FULL patterns-to-50% is 53.889. The archived RF + NB figure is 53.89. Reproduction within rounding: yes

## Comparison

| RF Variant | P@5 | P@10 | P@20 | Mean Rank | MRR | 25% | 50% Discovery | 75% | 90% | First Failure |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| FULL | 0.274 | 0.348 | 0.363 | 57.55 | 0.379 | 26.56 | 53.89 | 80.48 | 109.37 | 4.00 |
| NO_PATTERN_ID | 0.215 | 0.330 | 0.376 | 56.83 | 0.335 | 24.67 | 53.22 | 79.89 | 108.74 | 4.78 |
| NO_VECTOR | 0.348 | 0.407 | 0.369 | 54.97 | 0.472 | 25.22 | 48.78 | 77.30 | 109.85 | 3.48 |
| NO_SAME_LOT | 0.281 | 0.333 | 0.374 | 57.53 | 0.404 | 26.30 | 54.78 | 80.41 | 108.44 | 3.85 |
| NO_SEVERITY | 0.333 | 0.370 | 0.365 | 56.28 | 0.511 | 26.63 | 52.48 | 78.48 | 108.81 | 3.22 |
| FREQUENCY_ONLY | 0.215 | 0.326 | 0.365 | 58.40 | 0.398 | 27.33 | 54.52 | 81.15 | 112.74 | 4.33 |
| COUNT_RATE_LOT | 0.326 | 0.319 | 0.343 | 58.06 | 0.380 | 27.41 | 53.00 | 82.81 | 110.26 | 3.81 |
| NO_PATTERN_ID_NO_VECTOR | 0.274 | 0.341 | 0.343 | 55.81 | 0.337 | 24.78 | 50.41 | 80.26 | 109.70 | 4.89 |
| NO_PATTERN_ID_NO_VECTOR_NO_SAME_LOT | 0.237 | 0.274 | 0.311 | 57.35 | 0.353 | 27.74 | 51.78 | 79.48 | 111.48 | 5.19 |

## Paired differences versus FULL at 50% discovery

- NO_PATTERN_ID: mean -0.667, median -1.000, ablation wins 14, ties 4, FULL wins 9, 95% CI [-4.926, 3.631], Wilcoxon p=0.6261, Cohen's d -0.057 (negligible)
- NO_VECTOR: mean -5.111, median -2.000, ablation wins 16, ties 3, FULL wins 8, 95% CI [-10.519, -0.481], Wilcoxon p=0.0367, Cohen's d -0.375 (small)
- NO_SAME_LOT: mean 0.889, median 1.000, ablation wins 10, ties 1, FULL wins 16, 95% CI [-1.593, 3.370], Wilcoxon p=0.3527, Cohen's d 0.130 (negligible)
- NO_SEVERITY: mean -1.407, median -3.000, ablation wins 16, ties 1, FULL wins 10, 95% CI [-4.148, 1.556], Wilcoxon p=0.1695, Cohen's d -0.179 (negligible)
- FREQUENCY_ONLY: mean 0.630, median 1.000, ablation wins 12, ties 0, FULL wins 15, 95% CI [-4.111, 5.000], Wilcoxon p=0.5317, Cohen's d 0.051 (negligible)
- COUNT_RATE_LOT: mean -0.889, median 1.000, ablation wins 12, ties 0, FULL wins 15, 95% CI [-5.185, 3.222], Wilcoxon p=0.8663, Cohen's d -0.077 (negligible)
- NO_PATTERN_ID_NO_VECTOR: mean -3.481, median -1.000, ablation wins 14, ties 1, FULL wins 12, 95% CI [-10.407, 3.296], Wilcoxon p=0.2743, Cohen's d -0.190 (negligible)
- NO_PATTERN_ID_NO_VECTOR_NO_SAME_LOT: mean -2.111, median 1.000, ablation wins 9, ties 3, FULL wins 15, 95% CI [-7.704, 2.741], Wilcoxon p=0.7858, Cohen's d -0.149 (negligible)

## Answers

1. Does removing pattern_id materially hurt RF + NB? No clear material hurt. Removing pattern_id changes the mean by -0.667. The 95% interval is [-4.926, 3.631] and includes zero. Ablation wins 14, ties 4, FULL wins 9.

2. Does removing vector features materially hurt RF + NB? No. Removing the historical vector indicators needs 5.111 fewer patterns to reach 50% on average. The 95% interval is [-10.519, -0.481] and lies entirely below zero.

3. Does removing same-lot features materially hurt RF + NB? No clear material hurt. Removing same-lot history changes the mean by 0.889. The 95% interval is [-1.593, 3.370] and includes zero. Ablation wins 10, ties 1, FULL wins 16.

4. Does removing severity materially hurt RF + NB? No clear material hurt. Removing the severity feature changes the mean by -1.407. The 95% interval is [-4.148, 1.556] and includes zero. Ablation wins 16, ties 1, FULL wins 10.

5. Does frequency-only RF approach RF + NB? Yes. Frequency-only RF + NB reaches 50% in 54.519 patterns versus 53.889 for the full prior, a gap of 0.630.

6. Which feature groups appear genuinely useful? No single removed group has a mean patterns-to-50% increase of at least one pattern with a confidence interval entirely above zero.

7. Is the current RF performance likely dependent on synthetic artifacts? Neither removing pattern_id nor removing the vector indicators shows a material patterns-to-50% increase under the interval rule. The current result is not shown to depend on pattern_id as a synthetic sequence artifact. pattern_id remains an allowed identifier feature, not label leakage.

8. Should RF + NB remain the active policy? Yes. This ablation does not replace RF + Naive Bayes. The active policy remains ML Adaptive.

## Artifacts

- `reports/rf_feature_ablation_report.md`
- `reports/rf_feature_ablation_results.json`
- `reports/rf_feature_ablation_per_die.csv`
- `docs/RF_FEATURE_ABLATION.md`

Existing Phase 5, 7, 9, 10, 11, and 12 reports were not overwritten.
