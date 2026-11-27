# Phase 4 adaptive recommendation

This phase starts from the static ML prior and re-scores unexecuted patterns after each revealed compare result on the current die. The numbers below are performance on this synthetic dataset. They are not a measurement of production semiconductor hardware.

## Method

- Persisted adaptive method: `naive_bayes`
- Naive Bayes reaches 50% of structured failures in fewer patterns than the second-stage model on leave-one-die-out with the logistic prior.

Both of these updates were evaluated. History for every table excludes the die, or the whole lot, being scored. Weights are not tuned on that held-out die.

### Naive Bayes evidence update

For history dies only, with Laplace smoothing α = 1:

`P(compare outcome of j | structured label of i)`

After revealed outcomes `r_j`, the log-odds of candidate pattern i are

`logit(static probability of i) + Σ_j log P(r_j | structured i = 1) / P(r_j | structured i = 0)`

The reported adaptive score is the sigmoid of that log-odds. The order uses the log-odds, because the sigmoid flattens large evidence totals to the same probability.

### Second-stage logistic model

A logistic regression is fit inside each fold on history dies. For a training die, relationship tables exclude that die as well as the holdout. Partial compare outcomes are revealed along a deterministic permutation, at 1, 5, 10, 20, and 40 executed patterns. The target is `structured_pattern_failure` on the still-unexecuted patterns.

Features:

- `logit_pre_execution_score`
- `naive_bayes_llr`
- `logit_history_bma`
- `historical_vector_overlap`
- `patterns_already_executed`
- `current_die_observed_compare_failure_rate`

During training, `logit_pre_execution_score` is the historical structured-failure rate with that training die removed. During evaluation it is replaced by the held-out die's static ML probability, which is the corresponding pre-execution score. The Bayesian model average treats each history die as a hypothesis: the likelihood is 0.9 when the history die's compare-fail bit matches the reveal and 0.1 otherwise. Vector overlap is the share of that pattern's historical structured-hit vector bits that have already failed a compare on this die.

The second-stage coefficients are standardized associations with the training labels. They are not physical causes.

## How an observation changes the remaining order

The first recommendation uses the static prior, because the current-die state is empty. After a reveal, unexecuted patterns are scored again. Rank deltas below ignore the one-position shift from deleting the executed pattern. A non-zero delta means the relative order of the remaining patterns changed.

First recorded reorder on a die that has structured failures, from the persisted method:

- Die: `LOT_1` / `DIE_04` step 1
- Ranking before the observation: `[141, 18, 11, 146, 142]`
- Observation: pattern 141 = PASS
- Ranking after deleting that pattern and re-scoring: `[142, 11, 140, 144, 187]`
- Ranking after deletion only, with scores left unchanged: `[18, 11, 146, 142, 176]`
- State after the observation: `{'number_executed': 1, 'number_observed_failures': 0, 'number_observed_passes': 1}`

## Leave-one-die-out

Averages are over the 27 dies with at least one structured failure. Precision and recall at K use the execution order, which is the adaptive policy's sequence rather than a single frozen ranking.

| method | P@5 | P@10 | P@20 | R@10 | to 25% | to 50% | to 75% | to 90% | to 100% | mean rank | MRR first | fraction at 10 | fraction at 35 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sequential | 0.2000 | 0.1815 | 0.1796 | 0.0519 | 48.63 | 99.85 | 151.56 | 179.56 | 197.26 | 100.02 | 0.4531 | 0.0519 | 0.1746 |
| random | 0.2370 | 0.2037 | 0.2056 | 0.0582 | 46.89 | 96.19 | 153.44 | 179.74 | 195.78 | 98.74 | 0.5039 | 0.0582 | 0.1979 |
| logistic_regression static | 0.1185 | 0.1259 | 0.1463 | 0.0360 | 58.33 | 102.89 | 143.48 | 170.56 | 190.78 | 100.86 | 0.2955 | 0.0360 | 0.1471 |
| logistic_regression naive Bayes | 0.2593 | 0.3037 | 0.3389 | 0.0868 | 29.00 | 56.70 | 81.96 | 110.04 | 153.70 | 59.23 | 0.3819 | 0.0868 | 0.3460 |
| logistic_regression second stage | 0.2667 | 0.3111 | 0.3185 | 0.0889 | 31.30 | 57.74 | 83.22 | 110.74 | 154.74 | 60.42 | 0.3931 | 0.0889 | 0.3079 |
| random_forest static | 0.1630 | 0.1778 | 0.1833 | 0.0508 | 44.81 | 86.59 | 135.15 | 168.67 | 193.26 | 91.70 | 0.3209 | 0.0508 | 0.1894 |
| random_forest naive Bayes | 0.2741 | 0.3481 | 0.3630 | 0.0995 | 26.56 | 53.89 | 80.48 | 109.37 | 156.52 | 57.55 | 0.3787 | 0.0995 | 0.3619 |
| random_forest second stage | 0.2444 | 0.2593 | 0.2870 | 0.0741 | 31.81 | 60.89 | 88.26 | 115.48 | 156.59 | 63.28 | 0.3827 | 0.0741 | 0.3048 |

### Adaptation statistics

These measure whether reveals change the remaining recommendation. They are not capture metrics.

| model | method | rank-change rate | mean patterns moved | mean abs rank change | mean abs probability change | fraction of later selections differing from static | fraction of dies with a different full order |
|---|---|---:|---:|---:|---:|---:|---:|
| logistic_regression | naive_bayes | 0.9455 | 68.87 | 4.55 | 0.0177 | 0.9725 | 1.0000 |
| logistic_regression | second_stage | 0.9487 | 68.97 | 6.56 | 0.0086 | 0.9754 | 1.0000 |
| random_forest | naive_bayes | 0.9468 | 66.28 | 4.20 | 0.0207 | 0.9647 | 1.0000 |
| random_forest | second_stage | 0.9551 | 69.05 | 6.54 | 0.0077 | 0.9717 | 1.0000 |

### Second-stage coefficient means

Mean standardized coefficient across leave-one-die-out folds, using the logistic-prior folds' models. The same fit is applied to both priors; only the pre-execution score substituted at evaluation time differs.

| feature | mean standardized coefficient | std across folds |
|---|---:|---:|
| `logit_pre_execution_score` | -0.1934 | 0.0073 |
| `naive_bayes_llr` | 2.2582 | 0.0405 |
| `logit_history_bma` | 0.6354 | 0.0148 |
| `historical_vector_overlap` | -0.3110 | 0.0147 |
| `patterns_already_executed` | -0.5809 | 0.0180 |
| `current_die_observed_compare_failure_rate` | 0.2514 | 0.0062 |

## Leave-one-lot-out

History is the other eight lots. Same-lot dies are absent, so no same-lot statistic is used. Sequential and random orders are the same pattern sequences as in leave-one-die-out; the static and adaptive rows use leave-one-lot-out priors and relationship tables.

| method | P@5 | P@10 | P@20 | R@10 | to 25% | to 50% | to 75% | to 90% | to 100% | mean rank | MRR first | fraction at 10 | fraction at 35 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sequential | 0.2000 | 0.1815 | 0.1796 | 0.0519 | 48.63 | 99.85 | 151.56 | 179.56 | 197.26 | 100.02 | 0.4531 | 0.0519 | 0.1746 |
| random | 0.2370 | 0.2037 | 0.2056 | 0.0582 | 46.89 | 96.19 | 153.44 | 179.74 | 195.78 | 98.74 | 0.5039 | 0.0582 | 0.1979 |
| logistic_regression static | 0.1556 | 0.1778 | 0.1500 | 0.0508 | 54.33 | 105.67 | 156.48 | 182.52 | 196.48 | 104.97 | 0.3353 | 0.0508 | 0.1651 |
| logistic_regression naive Bayes | 0.2444 | 0.3037 | 0.3333 | 0.0868 | 28.33 | 54.52 | 80.93 | 108.67 | 156.26 | 58.83 | 0.4041 | 0.0868 | 0.3503 |
| logistic_regression second stage | 0.3852 | 0.3519 | 0.3796 | 0.1005 | 26.93 | 52.44 | 82.52 | 109.26 | 159.74 | 58.19 | 0.5068 | 0.1005 | 0.3608 |
| random_forest static | 0.2222 | 0.1963 | 0.1870 | 0.0561 | 49.26 | 105.22 | 150.07 | 177.41 | 196.78 | 101.17 | 0.4507 | 0.0561 | 0.1714 |
| random_forest naive Bayes | 0.3481 | 0.3556 | 0.3500 | 0.1016 | 27.67 | 55.52 | 83.44 | 112.07 | 157.93 | 59.03 | 0.4691 | 0.1016 | 0.3587 |
| random_forest second stage | 0.3778 | 0.3704 | 0.3352 | 0.1058 | 28.81 | 54.93 | 85.37 | 112.19 | 152.70 | 59.88 | 0.4758 | 0.1058 | 0.3333 |

## Sanity checks

- `history_excludes_held_out_die`: True
- `reveal_has_no_structured_label`: True
- `first_recommendation_matches_static_prior`: True
- `every_simulation_executes_200_patterns`: True
- `observed_results_cover_only_executed_patterns`: True
- `rank_deltas_ignore_removal_of_the_executed_pattern`: True
- `second_stage_fit_excludes_the_holdout`: True
- `lolo_history_excludes_the_held_out_lot`: True

## Artifacts

- `reports/phase4_adaptive_results.json`
- `reports/phase4_adaptive_report.md`
- `reports/adaptive_predictions.csv`
- `reports/ranking_changes.csv`
- `models/phase4/adaptive_config.json`

The static `InitialStaticModel.predict_with_current_die_state` method still refuses current-die state. Adaptive scoring lives in `AdaptiveRecommendationEngine`, so a static probability cannot silently consume a current-die observation.
