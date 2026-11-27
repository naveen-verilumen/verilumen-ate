# Phase 9 policy comparison

On this synthetic dataset, these figures compare the two review policies with the published baselines. They are not a measured reduction in production semiconductor test time.

This is not a new Phase 9 refit. The numbers are the leave-one-die-out results already recorded by Phase 7 and by the scoring-correction run. Phase 5 and Phase 7 report files were not overwritten.

The dashboard default is ML Adaptive (`ml_adaptive`). Frequency Adaptive (`frequency_adaptive`) is an explicit selection.

## Previously measured leave-one-die-out results

Metrics are macro averages on the 27 dies with structured failures.

| method | P@5 | P@10 | P@20 | R@5 | R@10 | R@20 | mean rank | MRR | to 25% | to 50% | to 75% | to 90% | to 100% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sequential | 0.200 | 0.181 | 0.180 | 0.029 | 0.052 | 0.103 | 100.02 | 0.453 | 48.63 | 99.85 | 151.56 | 179.56 | 197.26 |
| Random | 0.237 | 0.204 | 0.206 | 0.034 | 0.058 | 0.117 | 98.74 | 0.504 | 46.89 | 96.19 | 153.44 | 179.74 | 195.78 |
| ML Adaptive static | 0.163 | 0.178 | 0.183 | 0.023 | 0.051 | 0.105 | 91.70 | 0.321 | 44.81 | 86.59 | 135.15 | 168.67 | 193.26 |
| ML Adaptive, forest plus Naive Bayes | 0.274 | 0.348 | 0.363 | 0.039 | 0.099 | 0.207 | 57.55 | 0.379 | 26.56 | 53.89 | 80.48 | 109.37 | 156.52 |
| Frequency Adaptive static | 0.378 | 0.241 | 0.183 | 0.054 | 0.069 | 0.105 | 105.16 | 0.658 | 53.11 | 114.37 | 152.59 | 173.04 | 193.67 |
| Frequency Adaptive plus Naive Bayes | 0.370 | 0.293 | 0.317 | 0.053 | 0.084 | 0.181 | 63.33 | 0.719 | 32.48 | 62.19 | 86.89 | 110.70 | 159.78 |

Source names in the scoring-correction artifact: sequential, random, random_forest_static, random_forest_naive_bayes, historical_frequency_static, historical_frequency_naive_bayes.

The archived Phase 7 forest plus Naive Bayes patterns-to-50% figure is 53.89. The scoring-correction rerun of that policy was 53.8889, the same result at two decimal places.

## How to read the two priors

ML Adaptive static is the random-forest probability. It is not a historical failure rate.

Frequency Adaptive static is the historical structured-failure rate, ordered by that rate, then count, then pattern id.

After a PASS or FAIL, both adaptive scores are `sigmoid(logit(prior) + likelihood ratio)`. That score is no longer the historical failure rate.
