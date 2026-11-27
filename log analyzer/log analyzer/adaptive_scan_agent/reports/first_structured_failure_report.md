# Patterns to first structured failure

Offline leave-one-die-out evaluation on the synthetic dataset. The production policy remains ML Adaptive (random forest + Naive Bayes). This metric does not change the agent, the model, or the dashboard.

For each held-out die the execution order is taken from the existing LODO prediction record. The evaluator then walks that order and records the 1-based step of the first pattern whose hidden `structured_pattern_failure` label is 1. Compare PASS/FAIL mismatches are not counted.

A die with no structured failure does not receive a first-failure number. Its outcome is `no structured failure found within 200 patterns`. That absence is not stored as zero.

Positive dies evaluated: 27.
Dies with no structured failure: 27.
Catalog dies: 54.

27 dies have no structured failure. Each is reported as "no structured failure found within 200 patterns" and is excluded from the mean. 27 of those dies have GOOD in the filename. The filename was not an input to the metric.

Standard deviation is the population standard deviation (divisor n).

## Patterns to first structured failure

Lower is sooner. The mean, median, standard deviation, minimum, and maximum use only the positive dies.

| Policy | Mean to First Structured Failure | Median | Std | Min | Max |
|---|---:|---:|---:|---:|---:|
| Sequential | 3.00 | 3.00 | 1.44 | 1 | 5 |
| Random | 3.48 | 2.00 | 3.04 | 1 | 12 |
| Historical Frequency Static | 4.70 | 1.00 | 7.05 | 1 | 25 |
| RF Static | 5.52 | 5.00 | 3.69 | 1 | 16 |
| Historical Frequency + NB | 2.63 | 1.00 | 3.19 | 1 | 13 |
| RF + NB | 4.00 | 4.00 | 2.21 | 1 | 9 |

Positive/FAIL dies in the numeric summary: 27.

## Existing LODO metrics

These values are copied from the existing scoring-correction LODO results. They were not recomputed and no previous metric was removed.

| method | P@5 | P@10 | P@20 | R@5 | R@10 | R@20 | mean rank | MRR | to 25% | to 50% | to 75% | to 90% | to 100% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sequential | 0.200 | 0.181 | 0.180 | 0.029 | 0.052 | 0.103 | 100.02 | 0.453 | 48.63 | 99.85 | 151.56 | 179.56 | 197.26 |
| random | 0.237 | 0.204 | 0.206 | 0.034 | 0.058 | 0.117 | 98.74 | 0.504 | 46.89 | 96.19 | 153.44 | 179.74 | 195.78 |
| historical_frequency_static | 0.378 | 0.241 | 0.183 | 0.054 | 0.069 | 0.105 | 105.16 | 0.658 | 53.11 | 114.37 | 152.59 | 173.04 | 193.67 |
| random_forest_static | 0.163 | 0.178 | 0.183 | 0.023 | 0.051 | 0.105 | 91.70 | 0.321 | 44.81 | 86.59 | 135.15 | 168.67 | 193.26 |
| historical_frequency_naive_bayes | 0.370 | 0.293 | 0.317 | 0.053 | 0.084 | 0.181 | 63.33 | 0.719 | 32.48 | 62.19 | 86.89 | 110.70 | 159.78 |
| random_forest_naive_bayes | 0.274 | 0.348 | 0.363 | 0.039 | 0.099 | 0.207 | 57.55 | 0.379 | 26.56 | 53.89 | 80.48 | 109.37 | 156.52 |

## Interpretation

Historical Frequency + NB reaches the first structured failure sooner (mean 2.63 versus 4.00 for RF + NB). The difference is smaller than the within-policy spread, so it is small relative to that spread.

Among the six policies, Historical Frequency + NB has the lowest mean.

Statistical significance was not calculated. This measurement does not change the production policy.

## Artifacts

- `reports/first_structured_failure_report.md`
- `reports/first_structured_failure_results.json`
- `reports/first_structured_failure_per_die.csv`
- `docs/FIRST_STRUCTURED_FAILURE.md`

Phase 5, 7, 9, 10, 11, and 12 reports were not overwritten.
