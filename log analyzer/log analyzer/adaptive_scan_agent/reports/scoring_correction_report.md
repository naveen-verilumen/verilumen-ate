# Scoring correction results

On this synthetic dataset, these figures compare the corrected frequency policy with the preserved baselines. They are not a measured reduction in production semiconductor test time.

The archived Phase 7 random forest + Naive Bayes patterns-to-50% figure is 53.89. That number belongs to the old policy. The random forest + Naive Bayes column below is a fresh run of that same policy.

Leave-one-die-out forest features include same-lot history, which is the Phase 7 setup. Leave-one-lot-out forest features omit same-lot columns, which is the Phase 4 setup for that split, because the held-out lot contributes no same-lot history.

## Answers

1. On this synthetic dataset, the initial ranking of historical_frequency_naive_bayes is the historical structured-failure rate, then the count, then the smaller pattern id. A higher rate has the higher initial priority.

2. On this synthetic dataset, leave-one-die-out historical frequency + Naive Bayes reaches patterns-to-50% 62.1852. The recomputed random forest + Naive Bayes baseline reaches 53.8889. The archived Phase 7 figure for the old policy is 53.89.

3. On this synthetic dataset, historical frequency + Naive Bayes uses fewer patterns to reach 50% than random forest + Naive Bayes on 8 positive dies, ties on 1, and uses more on 18.

4. On this synthetic dataset, the frequency policy changes at least one remaining pattern's relative rank on 54 of 54 leave-one-die-out dies. The mean ranking-change rate is 0.9376.

5. History for every fold excludes the held-out die, and leave-one-lot-out history excludes the held-out lot. The frequency prior and the likelihood tables are rebuilt from that history.

6. These figures describe the project's synthetic dataset. They are not a measured reduction in production semiconductor test time.

## LODO metrics

Metrics are macro averages on dies with at least one structured failure. Patterns-to-50% is the mean number of executed patterns required to reach half of those failures.

| method | P@5 | P@10 | P@20 | R@5 | R@10 | R@20 | mean rank | MRR | to 25% | to 50% | to 75% | to 90% | to 100% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sequential | 0.200 | 0.181 | 0.180 | 0.029 | 0.052 | 0.103 | 100.02 | 0.453 | 48.63 | 99.85 | 151.56 | 179.56 | 197.26 |
| random | 0.237 | 0.204 | 0.206 | 0.034 | 0.058 | 0.117 | 98.74 | 0.504 | 46.89 | 96.19 | 153.44 | 179.74 | 195.78 |
| historical_frequency_static | 0.378 | 0.241 | 0.183 | 0.054 | 0.069 | 0.105 | 105.16 | 0.658 | 53.11 | 114.37 | 152.59 | 173.04 | 193.67 |
| random_forest_static | 0.163 | 0.178 | 0.183 | 0.023 | 0.051 | 0.105 | 91.70 | 0.321 | 44.81 | 86.59 | 135.15 | 168.67 | 193.26 |
| historical_frequency_naive_bayes | 0.370 | 0.293 | 0.317 | 0.053 | 0.084 | 0.181 | 63.33 | 0.719 | 32.48 | 62.19 | 86.89 | 110.70 | 159.78 |
| random_forest_naive_bayes | 0.274 | 0.348 | 0.363 | 0.039 | 0.099 | 0.207 | 57.55 | 0.379 | 26.56 | 53.89 | 80.48 | 109.37 | 156.52 |

### Patterns to 50% comparisons

- frequency_nb_vs_rf_nb: fewer 8, tied 1, more 18, dies without structured failures 27
- frequency_nb_vs_frequency_static: fewer 27, tied 0, more 0, dies without structured failures 27
- frequency_nb_vs_random: fewer 24, tied 0, more 3, dies without structured failures 27
- frequency_nb_vs_sequential: fewer 27, tied 0, more 0, dies without structured failures 27

### Adaptation

- historical_frequency_naive_bayes: dies with a relative rank change 54 of 54; mean ranking-change rate 0.9376; mean absolute rank movement 4.5160; mean patterns whose rank changed 66.1012; mean fraction of steps beyond static removal 0.9869; dies that leave the static order 54; mean first divergence step 2.0741
- random_forest_naive_bayes: dies with a relative rank change 54 of 54; mean ranking-change rate 0.9468; mean absolute rank movement 4.1981; mean patterns whose rank changed 66.2798; mean fraction of steps beyond static removal 0.9911; dies that leave the static order 54; mean first divergence step 2.3519

### Mean structured failures by step 50

- sequential: 8.7778
- random: 9.7037
- historical_frequency_static: 9.3333
- random_forest_static: 9.9630
- historical_frequency_naive_bayes: 14.8519
- random_forest_naive_bayes: 18.0370

## LOLO metrics

Metrics are macro averages on dies with at least one structured failure. Patterns-to-50% is the mean number of executed patterns required to reach half of those failures.

| method | P@5 | P@10 | P@20 | R@5 | R@10 | R@20 | mean rank | MRR | to 25% | to 50% | to 75% | to 90% | to 100% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sequential | 0.200 | 0.181 | 0.180 | 0.029 | 0.052 | 0.103 | 100.02 | 0.453 | 48.63 | 99.85 | 151.56 | 179.56 | 197.26 |
| random | 0.237 | 0.204 | 0.206 | 0.034 | 0.058 | 0.117 | 98.74 | 0.504 | 46.89 | 96.19 | 153.44 | 179.74 | 195.78 |
| historical_frequency_static | 0.356 | 0.259 | 0.200 | 0.051 | 0.074 | 0.114 | 101.89 | 0.643 | 54.04 | 107.96 | 149.30 | 171.07 | 193.85 |
| random_forest_static | 0.222 | 0.196 | 0.187 | 0.032 | 0.056 | 0.107 | 101.17 | 0.451 | 49.26 | 105.22 | 150.07 | 177.41 | 196.78 |
| historical_frequency_naive_bayes | 0.341 | 0.348 | 0.328 | 0.049 | 0.099 | 0.187 | 61.41 | 0.721 | 30.33 | 57.74 | 83.81 | 113.41 | 166.81 |
| random_forest_naive_bayes | 0.348 | 0.356 | 0.350 | 0.050 | 0.102 | 0.200 | 59.03 | 0.469 | 27.67 | 55.52 | 83.44 | 112.07 | 157.93 |

### Patterns to 50% comparisons

- frequency_nb_vs_rf_nb: fewer 12, tied 1, more 14, dies without structured failures 27
- frequency_nb_vs_frequency_static: fewer 27, tied 0, more 0, dies without structured failures 27
- frequency_nb_vs_random: fewer 24, tied 2, more 1, dies without structured failures 27
- frequency_nb_vs_sequential: fewer 26, tied 1, more 0, dies without structured failures 27

### Adaptation

- historical_frequency_naive_bayes: dies with a relative rank change 54 of 54; mean ranking-change rate 0.9423; mean absolute rank movement 4.4098; mean patterns whose rank changed 66.2701; mean fraction of steps beyond static removal 0.9863; dies that leave the static order 54; mean first divergence step 2.1852
- random_forest_naive_bayes: dies with a relative rank change 54 of 54; mean ranking-change rate 0.9491; mean absolute rank movement 4.3836; mean patterns whose rank changed 67.6187; mean fraction of steps beyond static removal 0.9932; dies that leave the static order 54; mean first divergence step 2.0556

### Mean structured failures by step 50

- sequential: 8.7778
- random: 9.7037
- historical_frequency_static: 8.7037
- random_forest_static: 8.7778
- historical_frequency_naive_bayes: 16.0741
- random_forest_naive_bayes: 17.2222

## Artifacts

- `reports/scoring_correction_results.json`
- `reports/scoring_correction_report.md`
- `reports/scoring_correction_per_die.csv`
- `reports/scoring_correction_predictions.csv`
- `docs/SCORING_POLICY_CORRECTION.md`

Phase 5 and Phase 7 report files were not overwritten.
