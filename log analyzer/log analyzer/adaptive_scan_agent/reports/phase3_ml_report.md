# Phase 3 initial static model

This is the initial static model. It estimates
`P(structured_pattern_failure = 1)` for one die and one pattern from
pattern identity and historical structured-failure features.

It does not use current-die execution results, and it does not re-rank
after a pattern runs. That behavior belongs to the adaptive phase.
`InitialStaticModel.predict_with_current_die_state` is reserved for that
phase and raises `PhaseNotImplemented`.

## Dataset

- Rows: 10800 (54 dies × 200 patterns)
- Positives: 945
- Negatives: 9855
- Positive rate: 0.087500
- These counts were computed from `structured_pattern_failure` and checked against `reports/phase2_target_analysis.json`.
- File: `data/features/ml_training_dataset.csv`
- Feature columns in that file are the leave-one-die-out features of the row's own die, built from the other 53 dies.
- Training did not read those columns back. Inside each fold, a training die is featurized from the history partition with that training die removed as well.
- Observation columns are stored and are not model inputs.

## Features used

Leave-one-die-out:

- `pattern_id`
- `historical_structured_failure_count`
- `historical_structured_failure_rate`
- `historical_structured_lot_count`
- `historical_mean_fail_records_on_structured_hits`
- `hist_vector_1`
- `hist_vector_2`
- `hist_vector_3`
- `hist_vector_4`
- `hist_vector_5`
- `hist_vector_6`
- `hist_vector_7`
- `hist_vector_8`
- `hist_vector_9`
- `hist_vector_10`
- `hist_vector_11`
- `hist_vector_12`
- `hist_vector_13`
- `hist_vector_14`
- `hist_vector_15`
- `hist_vector_16`
- `hist_vector_17`
- `hist_vector_18`
- `hist_vector_19`
- `hist_vector_20`
- `hist_vector_21`
- `hist_vector_22`
- `hist_vector_23`
- `same_lot_historical_structured_failure_count`
- `same_lot_historical_structured_failure_rate`

`hist_vector_1` … `hist_vector_23` are the multi-hot encoding of the single approved feature `historical_vector_ids_seen_on_structured_hits`. They are log vector ids, not a new physical measurement.

Leave-one-lot-out uses the same columns except the two same-lot features, which are omitted because the held-out lot has no history dies.

## Features rejected

Rejected as leakage or as current-die / generator information:

- `structured_pattern_failure`
- `pattern_failed`
- `fail_records`
- `pass_records`
- `failure_rate`
- `failing_vector_count`
- `failing_vector_ids`
- `first_failure_cycle`
- `last_failure_cycle`
- `HL_mismatch_count`
- `LH_mismatch_count`
- `filename_quality_class`
- `ground_truth_failed_patterns`
- `ground_truth_failure_profile`
- `generator_fail_channels`
- `generator_fail_mode`
- `patterns_already_executed`
- `structured_or_compare_failures_observed`
- `current_die_observed_compare_failure_rate`
- `observed_failing_vector_ids`
- `observed_mismatch_counts`
- `overlap_with_historical_structured_patterns`
- `current_die_fail_count`
- `current_die_failure_rate`
- `current_die_cycles`
- `current_die_vector_ids`
- `filename_GOOD_FAIL`

## Evaluation design

- Primary: leave-one-die-out, 54 folds, 53 history dies, 200 predictions per held-out die.
- Secondary: leave-one-lot-out, 9 folds, 48 history dies, same-lot features omitted.
- The two splits are reported separately.
- Decision threshold for class metrics: 0.5. Ranking uses probability order, with ties broken by smaller `pattern_id`.
- Class weight: `balanced`, because the positive rate is 0.0875. No oversampling and no SMOTE.
- Preprocessing, fit inside the training fold: median imputation, then standard scaling for logistic regression.
- Random seed: 42.

## Leave-one-die-out logistic regression

- ROC-AUC: 0.5363
- PR-AUC: 0.0902
- Precision: 0.0984
- Recall: 0.5735
- F1: 0.1679
- Brier score: 0.2437
- Constant-score references on this label: PR-AUC equals the positive rate 0.0875; Brier score of a constant probability at that rate is 0.0798.
- Confusion matrix at 0.5 (rows true 0/1, columns predicted 0/1): `[[4887, 4968], [403, 542]]`

Ranking and discovery are macro-averages over the dies that have at least one structured failure. Dies with an empty structured set have no percent-captured curve.

- Dies with structured failures: 27
- Dies without structured failures: 27
- Precision@5 / @10 / @20: 0.1185 / 0.1259 / 0.1463
- Recall@5 / @10 / @20: 0.0169 / 0.0360 / 0.0836
- Mean reciprocal rank of the first structured failure: 0.2955
- Mean reciprocal rank across actual structured failures: 0.0248
- Mean rank of actual structured failures: 100.86
- Patterns to 25% / 50% / 75% / 90% / 100%: 58.33 / 102.89 / 143.48 / 170.56 / 190.78

### Calibration bins

| bin | count | mean predicted | fraction positive |
|---|---:|---:|---:|
| 0.0–0.1 | 0 | undefined | undefined |
| 0.1–0.2 | 16 | 0.1798 | 0.0000 |
| 0.2–0.3 | 410 | 0.2647 | 0.0415 |
| 0.3–0.4 | 2146 | 0.3643 | 0.0559 |
| 0.4–0.5 | 2718 | 0.4509 | 0.0979 |
| 0.5–0.6 | 4496 | 0.5486 | 0.1030 |
| 0.6–0.7 | 1008 | 0.6269 | 0.0784 |
| 0.7–0.8 | 6 | 0.7113 | 0.0000 |
| 0.8–0.9 | 0 | undefined | undefined |
| 0.9–1.0 | 0 | undefined | undefined |

## Leave-one-lot-out logistic regression

This split is a new lot. Same-lot features are not used.

- ROC-AUC: 0.4747
- PR-AUC: 0.0820
- Precision: 0.0817
- Recall: 0.4021
- F1: 0.1358
- Brier score: 0.2474
- Confusion matrix: `[[5585, 4270], [565, 380]]`
- Precision@5 / @10 / @20: 0.1556 / 0.1778 / 0.1500
- Recall@5 / @10 / @20: 0.0222 / 0.0508 / 0.0857
- Mean rank of actual structured failures: 104.97
- Patterns to 25% / 50% / 75% / 90% / 100%: 54.33 / 105.67 / 156.48 / 182.52 / 196.48

## Failure discovery

Averages are over dies with at least one structured failure. Cumulative fraction is the share of that die's structured failures found after the stated number of patterns.

| method | P@5 | P@10 | P@20 | R@10 | patterns to 50% | patterns to 100% | mean rank | MRR first | fraction at 10 | fraction at 35 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sequential | 0.2000 | 0.1815 | 0.1796 | 0.0519 | 99.85 | 197.26 | 100.02 | 0.4531 | 0.0519 | 0.1746 |
| random | 0.2370 | 0.2037 | 0.2056 | 0.0582 | 96.19 | 195.78 | 98.74 | 0.5039 | 0.0582 | 0.1979 |
| logistic_regression | 0.1185 | 0.1259 | 0.1463 | 0.0360 | 102.89 | 190.78 | 100.86 | 0.2955 | 0.0360 | 0.1471 |
| random_forest | 0.1630 | 0.1778 | 0.1833 | 0.0508 | 86.59 | 193.26 | 91.70 | 0.3209 | 0.0508 | 0.1894 |

## Learned associations

Coefficients are mean standardized logistic-regression coefficients across the 54 leave-one-die-out folds. A larger absolute value is a stronger model association with predicted log-odds. It is not a physical cause.

Inside one leave-one-die-out training fold every row uses the same number of history dies, so `historical_structured_failure_rate` is `historical_structured_failure_count` divided by that constant. After scaling, those two columns are the same feature, and their coefficients are not separately interpretable. Same-lot count and rate are only partly separated: a training die in the held-out die's lot has 4 same-lot history dies, and a training die in another lot has 5. Opposite signs on that pair are a joint association, not two physical effects.

| feature | mean standardized coefficient | std across folds |
|---|---:|---:|
| `same_lot_historical_structured_failure_rate` | -0.5384 | 1.3731 |
| `same_lot_historical_structured_failure_count` | 0.1823 | 1.3590 |
| `historical_structured_lot_count` | -0.1122 | 0.0322 |
| `hist_vector_19` | 0.0945 | 0.0141 |
| `hist_vector_20` | 0.0886 | 0.0233 |
| `historical_structured_failure_rate` | 0.0830 | 0.0187 |
| `historical_structured_failure_count` | 0.0830 | 0.0187 |
| `hist_vector_4` | -0.0792 | 0.0158 |
| `hist_vector_15` | 0.0714 | 0.0156 |
| `historical_mean_fail_records_on_structured_hits` | 0.0702 | 0.0191 |
| `hist_vector_21` | -0.0658 | 0.0111 |
| `hist_vector_1` | 0.0653 | 0.0172 |
| `hist_vector_3` | -0.0593 | 0.0165 |
| `hist_vector_10` | -0.0551 | 0.0211 |
| `hist_vector_22` | -0.0481 | 0.0133 |

## Model comparison

- Selected and persisted model: `logistic_regression`
- Logistic regression remains the persisted baseline. Random forest has higher leave-one-die-out PR-AUC, a lower Brier score, and reaches 50% of structured failures in fewer patterns, but the PR-AUC gain is below 0.02 and its Precision@10 does not beat the deterministic random order. Logistic regression itself does not beat sequential or random ordering on early discovery.
- Random forest minus logistic PR-AUC: 0.0125
- Patterns earlier at 50% discovery (logistic minus forest): 16.30
- Random forest Precision@10 on dies with structured failures: 0.1778
- Random-order Precision@10 on those dies: 0.2037
- XGBoost: installed, but not added: logistic regression and random forest already cover the comparison

Random-forest leave-one-die-out classification:

- ROC-AUC: 0.5848
- PR-AUC: 0.1027
- Brier score: 0.1581
- Patterns to 50%: 86.59

## Sanity checks

- `target_not_in_feature_matrix`: True
- `current_die_outcome_not_in_feature_matrix`: True
- `ground_truth_fields_not_in_feature_matrix`: True
- `held_out_die_not_in_own_history`: True
- `held_out_lot_not_in_lolo_history`: True
- `two_hundred_predictions_per_die`: True
- `probabilities_in_unit_interval`: True
- `ranks_are_1_through_200_per_die`: True
- `actual_target_used_only_as_label`: True
- `historical_features_built_inside_each_fold`: True
- `approved_feature_groups_only`: True
- `dataset_keeps_observations_out_of_model_columns`: True

## Artifacts

- `data/features/ml_training_dataset.csv`
- `data/features/column_roles.json`
- `models/phase3/model_config.json`
- `models/phase3/lodo/*.joblib` (54 logistic models, each fit without its held-out die)
- `models/phase3/lolo/*.joblib` (9 logistic models, each fit without its held-out lot)
- `reports/phase3_predictions.csv` (10,800 leave-one-die-out logistic predictions)
- `reports/phase3_lolo_predictions.csv`
- `reports/phase3_ml_results.json`
- `reports/phase3_ml_report.md`

No model in `models/phase3` was fit on all 54 dies.
