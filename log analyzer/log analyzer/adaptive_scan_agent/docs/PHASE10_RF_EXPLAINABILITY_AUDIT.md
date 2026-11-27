# Phase 10 Random Forest explainability audit

This is an inspection of the static Random Forest prior. It does not change ML Adaptive, Frequency Adaptive, the Naive Bayes update, the dashboard, or the dataset.

Phase 10 validates workflow correctness elsewhere. This document is the separate explainability audit. It is not a replacement for the Phase 7 54-die evaluation.

On this synthetic dataset, the numbers below describe model behavior. They are not a physical account of semiconductor failure and they are not a measured reduction in production test time.

## 1. Objective

Explain why the live Random Forest can assign a higher probability to a pattern with a lower historical structured-failure rate. The documented case is `LOT_1/DIE_04`: P38 at 3/53 is rank 1, and P100 at 5/53 is rank 160.

## 2. Current RF architecture

The audit calls the live `forest_pipeline` and the live holdout feature matrix. The held-out die is excluded from training. The classifier is unchanged:

- 100 trees
- max depth 8
- minimum 5 samples per leaf
- `class_weight="balanced_subsample"`
- `random_state=42`
- `n_jobs=-1`
- median imputation

Temporary ablation forests use that same configuration on column subsets. They are not installed as the live model.

## 3. Target definition

The training target is `structured_pattern_failure`: 1 when the pattern id is in that history die's `failed_patterns`, and 0 otherwise. The filename GOOD/FAIL label is not the target. The held-out die's labels are used only after scoring, to compute this die's audit metrics.

## 4. Feature list

The matrix has 30 historical features and no current-die features:

1. `pattern_id`
2. `historical_structured_failure_count`
3. `historical_structured_failure_rate`
4. `historical_structured_lot_count`
5. `historical_mean_fail_records_on_structured_hits`
6–28. `hist_vector_1` through `hist_vector_23`
29. `same_lot_historical_structured_failure_count`
30. `same_lot_historical_structured_failure_rate`

Current-die PASS/FAIL is not an RF input. It is applied later by the existing Naive Bayes update, which this audit does not run.

## 5. Feature importance

Importance here means how often a feature is used for tree splitting. It is not a causal effect.

| group | importance |
|---|---:|
| Vector indicators, 23 features | 0.343 |
| Frequency, count plus rate | 0.221 |
| Lot features, including same-lot count and rate | 0.187 |
| Severity, mean FAIL records on structured hits | 0.140 |
| Pattern id | 0.109 |

The single most-used feature is `historical_mean_fail_records_on_structured_hits` at 0.140. The next individual features are historical count (0.118), pattern id (0.109), and historical rate (0.103). No single vector indicator exceeds 0.021.

## 6. P38, P45, P110, and P100

The reproduced prior matches the live values.

| pattern | count / 53 | rate | RF probability | rank |
|---|---:|---:|---:|---:|
| P38 | 3 | 0.056604 | 0.5735525489 | 1 |
| P45 | 11 | 0.207547 | 0.5505318207 | 2 |
| P110 | 4 | 0.075472 | 0.5493153054 | 3 |
| P100 | 5 | 0.094340 | 0.2661142735 | 160 |

P38's severity value is 69.6667 and its same-lot structured-failure count is 0. P100's severity value is 65.4 and its same-lot count is 1. All 30 raw feature values are in `reports/phase10_rf_pattern_comparison.csv`.

## 7. Per-tree behavior

The forest probability is the mean of the 100 tree probabilities.

| pattern | mean | min | max | trees with probability >= 0.5 |
|---|---:|---:|---:|---:|
| P38 | 0.573553 | 0.000 | 0.922 | 77 |
| P45 | 0.550532 | 0.000 | 0.935 | 70 |
| P110 | 0.549315 | 0.000 | 0.867 | 73 |
| P100 | 0.266114 | 0.000 | 0.667 | 7 |

P38's score comes from many trees above 0.5, with some trees at 0. P100 is the reverse: 93 trees are below 0.5.

## 8. Decision-path analysis

A feature that appears often was used along the path. That does not mean it caused the prediction.

For P38, severity appears in 77 trees. The sample value 69.6667 sits next to a median split threshold of 69.9167, above that threshold on 37 of those splits. Historical rate appears in 72 trees and historical count in 69. Same-lot count is 0 and is above its threshold in 0 of the 48 trees that split on it.

For P100, severity appears in 87 trees. The sample value 65.4 is above the median threshold 68.575 on 42 of those splits. Same-lot count is 1 and is above its threshold on 46 of 57 splits.

## 9. SHAP analysis

SHAP is installed in this environment. TreeExplainer was applied to the reproduced forest. SHAP values describe the model output under SHAP's assumptions. They are not physical causes.

Largest contributions for P38, all positive: historical rate +0.0372, historical count +0.0352, lot count +0.0300. Severity's contribution is negative, -0.0206, even though severity is the most frequent split.

Largest contributions for P100, all negative: same-lot count -0.0412, historical count -0.0333, same-lot rate -0.0326. Pattern id is only the 9th contribution for P38 (-0.0096) and the 8th for P100 (-0.0146).

The local explanation of P38's high score is therefore a positive association with its low historical frequency and zero same-lot count, not a monotone rule that more historical failures rank higher.

## 10. Frequency inversion analysis

Ordered pairs where pattern A has the higher historical rate and the lower RF probability: 7645. That matches the previously observed count. It is 45.94% of the 16642 pairs that have a strict frequency order, and 19.21% of all 39800 ordered pairs.

The largest probability gap is P122 at 7/53 with RF probability 0.166, against P38 at 3/53 with RF probability 0.574. Ten examples are in the audit report.

## 11. Ablation analysis

Each variant is labeled "RF Explainability Audit — temporary analysis model." Metrics are for `LOT_1/DIE_04` only, which has 35 structured failures. They are not a new production benchmark.

| variant | ROC-AUC | P@5 | P@10 | mean rank | MRR | to 50% | mean abs rank change | P38 rank | P100 rank |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Full, 30 features | 0.442 | 0.200 | 0.100 | 110.09 | 0.250 | 123 | 0.00 | 1 | 160 |
| Remove pattern id | 0.434 | 0.000 | 0.100 | 111.34 | 0.143 | 120 | 13.49 | 2 | 172 |
| Remove 23 vectors | 0.504 | 0.400 | 0.300 | 99.83 | 1.000 | 108 | 32.69 | 3 | 176 |
| Remove severity | 0.453 | 0.400 | 0.200 | 108.23 | 1.000 | 116 | 14.63 | 7 | 169 |
| Remove frequency | 0.451 | 0.200 | 0.200 | 108.51 | 0.500 | 111 | 22.61 | 54 | 182 |
| Frequency plus severity | 0.413 | 0.200 | 0.100 | 114.97 | 0.500 | 118 | 48.39 | 4 | 124 |
| Frequency only | 0.526 | 0.000 | 0.200 | 95.91 | 0.111 | 86 | 49.59 | 4 | 132 |
| Frequency plus vectors | 0.360 | 0.200 | 0.100 | 123.54 | 0.200 | 139 | 37.90 | 27 | 140 |

The complete metric row for every variant is in `reports/phase10_rf_ablation.csv`. A mean absolute rank change of 5 or more is the threshold used below for the word "material."

The frequency-only forest is not Frequency Adaptive. Frequency Adaptive ranks by the clipped rate. This temporary forest, trained only on count and rate, assigns P45 (11/53) probability 0 and rank 197.

## 12. Synthetic-data caveats

Pattern id and vector-id indicators can memorize structure in the generator. Lot and severity associations can do the same. None of these importances is evidence of semiconductor physics. Model behavior and physical interpretation are separate, and this audit reports only model behavior.

## 13. Static RF versus adaptive Naive Bayes

Static stage: the RF probability is the initial priority.

Adaptive stage: after a pattern is observed, PASS or FAIL updates that priority through the existing Naive Bayes log-likelihood ratio. That formula was not changed and was not included in these scores.

## 14. Conclusions

The reproduced forest matches P38, P45, P110, and P100, and it reproduces the 7645 frequency inversions.

P38 ranks above P100 because the fitted forest associates P38's low count, low rate, and zero same-lot count with a higher class-1 probability, while P100's higher count and same-lot count of 1 receive negative SHAP contributions. Severity is the most common split and sits near P38's threshold, but its SHAP contribution is negative for both patterns. Seventy-seven trees are positive for P38 and seven are positive for P100.

Removing frequency features is what knocks P38 out of the top ranks, from 1 to 54. Removing severity moves it to 7. Removing vectors or pattern id leaves it at rank 3 or 2. So the non-monotonic frequency association, together with the same-lot columns, is the local reason for the rank gap. Vector features move 199 ranks and, on this die, removing them makes 50% discovery earlier (108 instead of 123) and raises P@5 from 0.200 to 0.400. That is model behavior consistent with a synthetic correlation, not evidence that the vector indicators add discovery value here.

On this one die, the full static forest reaches half of the structured failures in 123 patterns. The temporary frequency-only forest does so in 86, with a higher ROC-AUC (0.526 versus 0.442) and a better mean rank. The full forest is better at P@5 and at the reciprocal rank of the first structured failure. That mixed, single-die result does not show the extra features producing earlier 50% discovery.

## 15. Whether a hybrid is justified

No. A hybrid policy was not implemented. The one-die ablation does not show a gain in 50% discovery from keeping the full RF prior instead of count and rate, and the extra features include synthetic-sensitive pattern id and vector indicators. The published result that ML Adaptive reaches 50% of structured failures in fewer patterns than Frequency Adaptive includes the Naive Bayes update and the other dies. This audit did not remeasure it. Creating a hybrid would be a new experiment, not a conclusion supported by these measurements.
