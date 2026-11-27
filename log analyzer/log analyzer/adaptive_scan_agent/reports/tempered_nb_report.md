# Tempered Naive Bayes

Offline leave-one-die-out experiment on the synthetic dataset. The active policy remains ML Adaptive. The random-forest prior and the standard Naive Bayes tables are unchanged.

The tempered score is `logit(prior) + tau * likelihood_ratio`. tau = 1.00 is the current update. Tau is a fixed value, not chosen from the held-out die. The updater sees only the raw PASS/FAIL result of the pattern it selects.

A paired difference is the tempered value minus tau = 1.00 on the same positive die. A negative difference means the tempered update needed fewer patterns. Bootstrap seed 42, 10000 resamples. An improvement is significant only when the two-sided Wilcoxon p-value is below 0.05 and the 95% interval lies entirely below zero.

tau = 1.00 patterns-to-50% is 53.889. The archived RF + NB figure is 53.89. Reproduction within rounding: yes.

## Comparison

| tau | P@5 | P@10 | P@20 | Mean Rank | MRR | 25% | 50% | 75% | 90% | First Failure |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.00 | 0.274 | 0.348 | 0.363 | 57.55 | 0.379 | 26.56 | 53.89 | 80.48 | 109.37 | 4.00 |
| 0.75 | 0.274 | 0.352 | 0.365 | 57.93 | 0.372 | 25.70 | 54.89 | 81.52 | 108.63 | 3.93 |
| 0.50 | 0.281 | 0.344 | 0.372 | 55.96 | 0.385 | 25.30 | 50.89 | 79.81 | 108.67 | 3.89 |
| 0.25 | 0.252 | 0.330 | 0.391 | 55.73 | 0.375 | 24.89 | 49.59 | 79.41 | 109.19 | 3.85 |

## Paired patterns to 50% versus tau = 1.00

- tau = 0.75: mean 1.000, median 0.000, tempered wins 13, ties 2, tau = 1.00 wins 12, 95% CI [-2.963, 4.889], Wilcoxon p=0.8607, Cohen's d 0.094 (negligible)
- tau = 0.50: mean -3.000, median -1.000, tempered wins 16, ties 0, tau = 1.00 wins 11, 95% CI [-7.556, 1.112], Wilcoxon p=0.3477, Cohen's d -0.252 (small)
- tau = 0.25: mean -4.296, median -3.000, tempered wins 18, ties 2, tau = 1.00 wins 7, 95% CI [-9.407, 0.519], Wilcoxon p=0.0801, Cohen's d -0.325 (small)

## Paired patterns to first structured failure versus tau = 1.00

- tau = 0.75: mean -0.074, median 0.000, tempered wins 3, ties 20, tau = 1.00 wins 4, 95% CI [-0.556, 0.333], Wilcoxon p=0.9062, Cohen's d -0.063 (negligible)
- tau = 0.50: mean -0.111, median 0.000, tempered wins 6, ties 14, tau = 1.00 wins 7, 95% CI [-0.778, 0.481], Wilcoxon p=0.9414, Cohen's d -0.066 (negligible)
- tau = 0.25: mean -0.148, median 0.000, tempered wins 7, ties 13, tau = 1.00 wins 7, 95% CI [-0.852, 0.519], Wilcoxon p=0.7995, Cohen's d -0.081 (negligible)

## Answers

1. Which tau gives the best patterns-to-50% result? tau = 0.25 has the lowest mean patterns to 50% (49.593 versus 53.889 at tau = 1.00).

2. Which tau gives the best first-failure result? tau = 0.25 has the lowest mean first structured failure (3.852 versus 4.000 at tau = 1.00).

3. Does any tau significantly outperform tau = 1.0? No. No tempered tau significantly outperforms tau = 1.00 on either metric.

4. Does the result support the hypothesis that standard NB over-counts correlated evidence? Not as a significant result. tau = 0.25 has the largest patterns-to-50% reduction (-4.296 patterns versus tau = 1.00). Its 95% interval includes zero and the Wilcoxon p-value is 0.0801. The direction matches the idea that standard Naive Bayes over-weights correlated observations, but the difference is inconclusive on this dataset.

5. Does standard NB remain the best choice? Yes as the production choice. tau = 0.25 has a lower patterns-to-50% point estimate, but the difference versus tau = 1.00 is not significant.

6. Should the active RF + NB policy remain unchanged? Yes. The active policy remains ML Adaptive with standard Naive Bayes (tau = 1).

## Artifacts

- `reports/tempered_nb_report.md`
- `reports/tempered_nb_results.json`
- `reports/tempered_nb_per_die.csv`
- `docs/TEMPERED_NB_EVALUATION.md`

Existing evaluation reports were not overwritten.
