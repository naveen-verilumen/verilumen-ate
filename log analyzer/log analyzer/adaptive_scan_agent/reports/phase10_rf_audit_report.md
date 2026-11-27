# Phase 10 Random Forest explainability audit

RF Explainability Audit — temporary analysis model.

This audit reproduces the static Random Forest prior for one held-out die. It does not change the live model, the Naive Bayes update, or the dashboard ranking.

On this synthetic dataset, feature use is model behavior. It is not a physical description of semiconductor failures, and it is not a measured reduction in production test time.

Case: LOT_1 / DIE_04. History dies: 53. Holdout included in training: False.

## Reproduced probabilities

| pattern | count | rate | RF probability | rank |
|---|---:|---:|---:|---:|
| P38 | 3 | 0.056604 | 0.5735525489 | 1 |
| P45 | 11 | 0.207547 | 0.5505318207 | 2 |
| P110 | 4 | 0.075472 | 0.5493153054 | 3 |
| P100 | 5 | 0.094340 | 0.2661142735 | 160 |

## Feature importance

Importance is how often a feature is used for tree splitting. It is not a causal effect.

| group | importance |
|---|---:|
| frequency | 0.221384 |
| severity | 0.140173 |
| pattern_identity | 0.108572 |
| lot | 0.186713 |
| vector | 0.343158 |

The feature used most often for splitting is `historical_mean_fail_records_on_structured_hits` (0.140173). Count plus rate total 0.221384. The 23 vector features total 0.343158.

| rank | feature | group | importance | cumulative |
|---:|---|---|---:|---:|
| 1 | historical_mean_fail_records_on_structured_hits | severity | 0.140173 | 0.140173 |
| 2 | historical_structured_failure_count | frequency | 0.118173 | 0.258346 |
| 3 | pattern_id | pattern_identity | 0.108572 | 0.366918 |
| 4 | historical_structured_failure_rate | frequency | 0.103211 | 0.470129 |
| 5 | historical_structured_lot_count | lot | 0.084699 | 0.554828 |
| 6 | same_lot_historical_structured_failure_rate | lot | 0.057317 | 0.612145 |
| 7 | same_lot_historical_structured_failure_count | lot | 0.044698 | 0.656842 |
| 8 | hist_vector_14 | vector | 0.020697 | 0.677539 |
| 9 | hist_vector_13 | vector | 0.019472 | 0.697011 |
| 10 | hist_vector_23 | vector | 0.019032 | 0.716043 |
| 11 | hist_vector_2 | vector | 0.018722 | 0.734766 |
| 12 | hist_vector_15 | vector | 0.017393 | 0.752158 |
| 13 | hist_vector_3 | vector | 0.017248 | 0.769407 |
| 14 | hist_vector_11 | vector | 0.017157 | 0.786564 |
| 15 | hist_vector_9 | vector | 0.016604 | 0.803168 |
| 16 | hist_vector_18 | vector | 0.015934 | 0.819102 |
| 17 | hist_vector_7 | vector | 0.015927 | 0.835029 |
| 18 | hist_vector_10 | vector | 0.015332 | 0.850362 |
| 19 | hist_vector_19 | vector | 0.015077 | 0.865439 |
| 20 | hist_vector_8 | vector | 0.014721 | 0.880160 |
| 21 | hist_vector_4 | vector | 0.013802 | 0.893961 |
| 22 | hist_vector_22 | vector | 0.012747 | 0.906708 |
| 23 | hist_vector_12 | vector | 0.012505 | 0.919213 |
| 24 | hist_vector_1 | vector | 0.012261 | 0.931474 |
| 25 | hist_vector_16 | vector | 0.012224 | 0.943698 |
| 26 | hist_vector_21 | vector | 0.012116 | 0.955814 |
| 27 | hist_vector_6 | vector | 0.011877 | 0.967691 |
| 28 | hist_vector_5 | vector | 0.011598 | 0.979289 |
| 29 | hist_vector_17 | vector | 0.011239 | 0.990529 |
| 30 | hist_vector_20 | vector | 0.009471 | 1.000000 |

## Per-tree probabilities

| pattern | RF probability | mean tree | min | max | trees >= 0.5 | trees < 0.5 |
|---|---:|---:|---:|---:|---:|---:|
| P38 | 0.573553 | 0.573553 | 0.000000 | 0.921505 | 77 | 23 |
| P45 | 0.550532 | 0.550532 | 0.000000 | 0.934988 | 70 | 30 |
| P110 | 0.549315 | 0.549315 | 0.000000 | 0.867111 | 73 | 27 |
| P100 | 0.266114 | 0.266114 | 0.000000 | 0.667487 | 7 | 93 |

## Decision paths

A feature that appears often was used along the decision path. That is not a statement that the feature caused the prediction.

### P38

| feature | sample value | trees using it | median threshold | splits with value above threshold |
|---|---:|---:|---:|---:|
| historical_mean_fail_records_on_structured_hits | 69.6667 | 77 | 69.9167 | 37 |
| historical_structured_failure_rate | 0.0566 | 72 | 0.0673077 | 22 |
| historical_structured_failure_count | 3.0000 | 69 | 3.5 | 18 |
| historical_structured_lot_count | 3.0000 | 66 | 3.5 | 29 |
| pattern_id | 38.0000 | 56 | 104.5 | 14 |
| same_lot_historical_structured_failure_count | 0.0000 | 48 | 0.5 | 0 |
| same_lot_historical_structured_failure_rate | 0.0000 | 47 | 0.1 | 0 |
| hist_vector_14 | 1.0000 | 25 | 0.5 | 25 |

### P100

| feature | sample value | trees using it | median threshold | splits with value above threshold |
|---|---:|---:|---:|---:|
| historical_mean_fail_records_on_structured_hits | 65.4000 | 87 | 68.575 | 42 |
| historical_structured_failure_count | 5.0000 | 84 | 7.5 | 29 |
| pattern_id | 100.0000 | 74 | 122 | 31 |
| same_lot_historical_structured_failure_rate | 0.2000 | 74 | 0.1 | 41 |
| historical_structured_failure_rate | 0.0943 | 70 | 0.144231 | 17 |
| historical_structured_lot_count | 5.0000 | 65 | 4.5 | 44 |
| same_lot_historical_structured_failure_count | 1.0000 | 57 | 0.5 | 46 |
| hist_vector_10 | 1.0000 | 21 | 0.5 | 21 |


## Frequency inversions

Ordered pairs where the historical rate is higher but the RF probability is lower: 7645.
That is 45.94% of the 16642 pairs with a strict frequency order, and 19.21% of all 39800 ordered pairs.
The previously observed count was 7645. This run matches that count.

| higher-rate pattern | count | RF | lower-rate pattern | count | RF | probability gap |
|---|---:|---:|---|---:|---:|---:|
| P122 | 7 | 0.1661 | P38 | 3 | 0.5736 | 0.4074 |
| P81 | 15 | 0.1882 | P38 | 3 | 0.5736 | 0.3854 |
| P122 | 7 | 0.1661 | P110 | 4 | 0.5493 | 0.3832 |
| P122 | 7 | 0.1661 | P101 | 3 | 0.5439 | 0.3777 |
| P122 | 7 | 0.1661 | P79 | 4 | 0.5410 | 0.3749 |
| P81 | 15 | 0.1882 | P45 | 11 | 0.5505 | 0.3624 |
| P77 | 4 | 0.2114 | P38 | 3 | 0.5736 | 0.3622 |
| P122 | 7 | 0.1661 | P57 | 4 | 0.5281 | 0.3619 |
| P122 | 7 | 0.1661 | P72 | 4 | 0.5276 | 0.3614 |
| P81 | 15 | 0.1882 | P110 | 4 | 0.5493 | 0.3612 |

## Ablation

Each row is a temporary analysis model fit on the same history with the same forest settings. None of these models replaces the live ML Adaptive policy.

| variant | features | ROC-AUC | PR-AUC | Brier | P@5 | P@10 | P@20 | mean rank | MRR | to 50% | mean abs rank change | P38 rank | P100 rank |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| full | 30 | 0.4419 | 0.1574 | 0.1999 | 0.2000 | 0.1000 | 0.0500 | 110.0857 | 0.2500 | 123.0000 | 0.0000 | 1 | 160 |
| remove_pattern_id | 29 | 0.4345 | 0.1512 | 0.2040 | 0.0000 | 0.1000 | 0.1000 | 111.3429 | 0.1429 | 120.0000 | 13.4900 | 2 | 172 |
| remove_vector | 7 | 0.5041 | 0.2275 | 0.1963 | 0.4000 | 0.3000 | 0.2000 | 99.8286 | 1.0000 | 108.0000 | 32.6900 | 3 | 176 |
| remove_severity | 29 | 0.4532 | 0.1965 | 0.2016 | 0.4000 | 0.2000 | 0.1000 | 108.2286 | 1.0000 | 116.0000 | 14.6300 | 7 | 169 |
| remove_frequency | 28 | 0.4514 | 0.1712 | 0.2071 | 0.2000 | 0.2000 | 0.1000 | 108.5143 | 0.5000 | 111.0000 | 22.6100 | 54 | 182 |
| frequency_severity | 3 | 0.4126 | 0.1545 | 0.2039 | 0.2000 | 0.1000 | 0.0500 | 114.9714 | 0.5000 | 118.0000 | 48.3900 | 4 | 124 |
| frequency_only | 2 | 0.5256 | 0.1852 | 0.2399 | 0.0000 | 0.2000 | 0.1500 | 95.9143 | 0.1111 | 86.0000 | 49.5900 | 4 | 132 |
| frequency_vector | 25 | 0.3603 | 0.1371 | 0.2036 | 0.2000 | 0.1000 | 0.0500 | 123.5429 | 0.2000 | 139.0000 | 37.9000 | 27 | 140 |

The frequency-only row is a temporary forest trained on count and rate. It is not the Frequency Adaptive policy, which ranks by the clipped historical rate directly.

## SHAP

SHAP values describe the model output under SHAP's assumptions. They are not physical causes.

### P38

| rank | feature | value | SHAP | absolute |
|---:|---|---:|---:|---:|
| 1 | historical_structured_failure_rate | 0.0566 | 0.037155 | 0.037155 |
| 2 | historical_structured_failure_count | 3.0000 | 0.035155 | 0.035155 |
| 3 | historical_structured_lot_count | 3.0000 | 0.029970 | 0.029970 |
| 4 | same_lot_historical_structured_failure_count | 0.0000 | 0.023365 | 0.023365 |
| 5 | same_lot_historical_structured_failure_rate | 0.0000 | 0.020883 | 0.020883 |
| 6 | historical_mean_fail_records_on_structured_hits | 69.6667 | -0.020581 | 0.020581 |
| 7 | hist_vector_13 | 0.0000 | 0.019702 | 0.019702 |
| 8 | hist_vector_10 | 0.0000 | -0.010608 | 0.010608 |

### P45

| rank | feature | value | SHAP | absolute |
|---:|---|---:|---:|---:|
| 1 | historical_structured_failure_rate | 0.2075 | 0.037095 | 0.037095 |
| 2 | historical_structured_failure_count | 11.0000 | 0.034432 | 0.034432 |
| 3 | same_lot_historical_structured_failure_rate | 0.2000 | -0.018986 | 0.018986 |
| 4 | same_lot_historical_structured_failure_count | 1.0000 | -0.018323 | 0.018323 |
| 5 | historical_structured_lot_count | 8.0000 | -0.014440 | 0.014440 |
| 6 | historical_mean_fail_records_on_structured_hits | 78.1818 | 0.014287 | 0.014287 |
| 7 | hist_vector_1 | 1.0000 | 0.004006 | 0.004006 |
| 8 | pattern_id | 45.0000 | -0.003311 | 0.003311 |

### P110

| rank | feature | value | SHAP | absolute |
|---:|---|---:|---:|---:|
| 1 | same_lot_historical_structured_failure_count | 0.0000 | 0.022796 | 0.022796 |
| 2 | same_lot_historical_structured_failure_rate | 0.0000 | 0.022771 | 0.022771 |
| 3 | historical_mean_fail_records_on_structured_hits | 72.7500 | 0.017741 | 0.017741 |
| 4 | hist_vector_10 | 0.0000 | 0.017691 | 0.017691 |
| 5 | hist_vector_9 | 0.0000 | 0.013664 | 0.013664 |
| 6 | hist_vector_3 | 0.0000 | -0.011999 | 0.011999 |
| 7 | hist_vector_23 | 1.0000 | -0.008423 | 0.008423 |
| 8 | pattern_id | 110.0000 | -0.006356 | 0.006356 |

### P100

| rank | feature | value | SHAP | absolute |
|---:|---|---:|---:|---:|
| 1 | same_lot_historical_structured_failure_count | 1.0000 | -0.041231 | 0.041231 |
| 2 | historical_structured_failure_count | 5.0000 | -0.033274 | 0.033274 |
| 3 | same_lot_historical_structured_failure_rate | 0.2000 | -0.032639 | 0.032639 |
| 4 | historical_mean_fail_records_on_structured_hits | 65.4000 | -0.032613 | 0.032613 |
| 5 | historical_structured_failure_rate | 0.0943 | -0.027672 | 0.027672 |
| 6 | historical_structured_lot_count | 5.0000 | -0.025718 | 0.025718 |
| 7 | hist_vector_14 | 0.0000 | -0.016198 | 0.016198 |
| 8 | pattern_id | 100.0000 | -0.014555 | 0.014555 |


## Measured answers

A. Across the 100 trees, splitting importance is vector features 0.343, frequency 0.221, lot features 0.187, severity 0.140, and pattern id 0.109. The single feature used most often for splitting is `historical_mean_fail_records_on_structured_hits`.

B. P38 is rank 1 at RF probability 0.573553 with historical count 3/53. Its severity value is 69.6667 and its same-lot structured-failure count is 0. 77 of 100 trees give it class-1 probability at least 0.5, and the tree probabilities run from 0 to 0.922, so the score is a majority of moderately positive trees rather than one extreme tree. The three largest SHAP contributions are historical_structured_failure_rate +0.0372, historical_structured_failure_count +0.0352, historical_structured_lot_count +0.0300. Removing the two frequency columns drops P38 from rank 1 to rank 54. The low count is involved in the high score, but not as a rule that more historical failures produce a higher probability.

C. P100 is rank 160 at RF probability 0.266114 with historical count 5/53. Its severity value is 65.4 and its same-lot count is 1. Only 7 of 100 trees give it class-1 probability at least 0.5. The three largest SHAP contributions are same_lot_historical_structured_failure_count -0.0412, historical_structured_failure_count -0.0333, same_lot_historical_structured_failure_rate -0.0326. Those negative contributions are model associations. They are not a claim that a higher historical count prevents failure.

D. Count plus rate account for 0.221 of splitting importance. Removing them changes 198 ranks, mean absolute movement 22.61, and this die's patterns-to-50% from 123 to 111. The forest still uses frequency, but 7645 ordered pairs have the higher rate and the lower RF probability.

E. Severity accounts for 0.140 of splitting importance and is the most-used single feature. It appears on 77 of P38's decision paths and 87 of P100's. Removing it moves P38 from rank 1 to rank 7 and the mean absolute rank by 14.63.

F. The 23 vector indicators together account for 0.343 of splitting importance. No individual vector feature exceeds 0.021. Removing all of them changes the mean absolute rank by 32.69 and moves this die's patterns-to-50% from 123 to 108, P@5 from 0.200 to 0.400, and first-positive MRR from 0.250 to 1.000. P38 remains near the top, at rank 3. On this one die, dropping the vector features makes 50% discovery earlier. That does not show that the vector indicators add useful discovery signal here.

G. pattern_id accounts for 0.109 of splitting importance. Its SHAP contribution is small and negative for both P38 and P100. Removing it moves P38 from rank 1 to rank 2 and patterns-to-50% from 123 to 120. It is used for splitting, and on synthetic data that use can be an artifact. It is not the local source of P38's lead.

H. Removing pattern_id moves the mean absolute rank by 13.49 positions and changes 198 pattern ranks. That meets the audit threshold of 5 mean rank positions. P38 rank becomes 2 and P100 rank becomes 172. Patterns-to-50% on this die becomes 120.

I. Removing the vector features moves the mean absolute rank by 32.69 positions and changes 199 pattern ranks. That meets the audit threshold of 5 mean rank positions. P38 rank becomes 3 and P100 rank becomes 176. Patterns-to-50% on this die becomes 108.

J. Removing severity moves the mean absolute rank by 14.63 positions and changes 192 pattern ranks. That meets the audit threshold of 5 mean rank positions. P38 rank becomes 7 and P100 rank becomes 169. Patterns-to-50% on this die becomes 116.

K. On this one die, the temporary frequency-only forest reaches 50% of structured failures in 86 patterns. The full forest takes 123. Frequency-only also has the higher ROC-AUC (0.526 versus 0.442) and the better mean rank (95.91 versus 110.09). The full forest has the better P@5 (0.200 versus 0.000) and the better first-positive MRR (0.250 versus 0.111). This frequency-only forest is not the Frequency Adaptive ranking: under it, P45 (11/53) receives probability 0.

L. The other 28 features do change the ranking. The frequency-only forest and the full forest have rank Spearman 0.388. On this die, that change does not produce earlier 50% discovery than count and rate alone. The published leave-one-die-out result, where ML Adaptive reaches 50% sooner than Frequency Adaptive, includes the later Naive Bayes update and the other dies. This audit did not remeasure that result.

M. The measurements do not justify a hybrid policy. On this synthetic die, adding the non-frequency features moves P38 to rank 1 and makes 50% discovery later, not earlier. A hybrid would need its own multi-die evaluation. This audit does not run one and does not implement one.

N. Leave ML Adaptive and Frequency Adaptive as they are. The useful next reading of this audit is that P38's lead is a non-monotonic model association involving low historical frequency, zero same-lot count, and frequent severity splits, while vector indicators and pattern id are synthetic-data-sensitive splitting features. Do not promote any of those features to a new prior without a separate evaluation.

## Static prior and adaptive update

RF probability determines initial priority.

PASS/FAIL observations are applied later by the existing Naive Bayes log-likelihood update. That update is not part of this audit.

Protected files unchanged during this run: True.
