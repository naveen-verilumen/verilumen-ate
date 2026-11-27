# Phase 11 hybrid policy evaluation

This is an offline evaluation on the synthetic dataset. It does not change the production policy, the dashboard, the API, the Naive Bayes update, or the existing ML Adaptive and Frequency Adaptive implementations. The dashboard default remains `ml_adaptive`.

## Why the hybrid was tested

Phase 10 inspected one die and found that the Random Forest prior and the historical frequency prior rank structured-failure patterns differently. That audit said a hybrid should not be built from one die. Phase 11 asks whether a log-odds mixture of those two existing priors, followed by the existing Naive Bayes update, discovers structured-failing patterns sooner across the same leave-one-die-out and leave-one-lot-out protocol used for the adaptive agent.

## Formula

For each pattern i, P_RF(i) is the existing Random Forest probability and P_FREQ(i) is the existing clipped historical structured-failure rate. Both pass through the existing logit clip before the mixture:

```text
L_RF(i) = logit(P_RF(i))
L_FREQ(i) = logit(P_FREQ(i))
L_HYBRID(i) = alpha * L_RF(i) + (1 - alpha) * L_FREQ(i)
P_HYBRID(i) = sigmoid(L_HYBRID(i))
L_ADAPTIVE(i) = L_HYBRID(i) + L_NB(i)
adaptive_score(i) = sigmoid(L_ADAPTIVE(i))
```

The clip inside `logit` is `0.0001`. L_NB is the existing Laplace likelihood ratio from observations already revealed on the current die. Empty state ranks by the prior. After an observation, the existing engine ranks by `logit(prior) + likelihood ratio` and displays the sigmoid of that log-odds. Storing P_HYBRID as the prior reuses that engine. Probabilities are not averaged.

Alpha 0 is Frequency Adaptive and alpha 1 is ML Adaptive. The study checked that the formula reproduces those priors and that a full `start_new_die` / `recommend_next` / `observe` trajectory matches the existing agent on every held-out die. Intermediate labels `hybrid_25`, `hybrid_50`, and `hybrid_75` use alpha 0.25, 0.50, and 0.75. They are evaluation labels. `AdaptiveHistory` still requires an existing internal policy tag, so an intermediate mixture carries `random_forest_naive_bayes` only to be accepted by the agent. That object is not the ML Adaptive benchmark row, and it is not in the dashboard registry.

## Why log-odds

The Naive Bayes step adds a likelihood ratio to the logit of the prior. A weighted average of probabilities is not that quantity, and it would treat a change from 0.01 to 0.02 like a change from 0.50 to 0.51. Combining the priors in log-odds puts them in the same space as the update that already runs.

## Evaluation protocol

The splits are the existing leave-one-die-out and leave-one-lot-out partitions. LODO history is every other die, including other dies from the same lot, matching the Phase 7 agent evaluation. LOLO history excludes the entire held-out lot, and the forest features for that fold are built with `include_same_lot=False`. The held-out die's structured labels are not history rows and are not model targets.

Each die is executed by the public agent. The loop recommends one unexecuted pattern, reveals only that pattern's PASS/FAIL compare result (`fail_records > 0` means FAIL), calls `observe`, and ranks again. The structured label is read only after `observe`, and only to score the metric. The agent never receives it. Unexecuted compare results stay inside the simulator.

The forest pipeline keeps `random_state=42`. Phase 5 seeds [42, 7, 21, 100, 123] stress observation order for a different study; the canonical adaptive digest in that study was identical across those seeds. Phase 11 does not refit the forest at those seeds and does not add a new random protocol. Dispersion below is the sample standard deviation across positive dies.

Paired wins, ties, and losses use patterns required to discover 50% of the structured failures. Fewer patterns is a win. Dies with no structured failures are skipped. A hybrid is not treated as better because one macro metric moves.

## Previously measured baselines

The scoring-correction report previously measured LODO patterns to 50% as 53.89 for random forest plus Naive Bayes and 62.19 for frequency plus Naive Bayes. The archived Phase 7 figure for the forest agent is 53.89. Those files were not rewritten. Tables below are new Phase 11 measurements of the same online agent.

Phase 11 remeasured LODO patterns to 50% as 53.89 for ML Adaptive and 62.19 for Frequency Adaptive. The absolute gaps from the previously measured scoring-correction figures are 0.0000 and 0.0000. Phase 11 remeasured LOLO patterns to 50% as 55.52 for ML Adaptive and 57.74 for Frequency Adaptive. The absolute gaps from the previously measured scoring-correction figures are 0.0000 and 0.0000.

## LODO results

Positive held-out dies: 27.

| Policy | RF Weight | Freq Weight | P@5 | P@10 | P@20 | Mean Rank | MRR | 25% | 50% | 75% | 90% | 100% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| frequency_adaptive | 0.00 | 1.00 | 0.370 | 0.293 | 0.317 | 63.33 | 0.719 | 32.48 | 62.19 | 86.89 | 110.70 | 159.78 |
| hybrid_25 | 0.25 | 0.75 | 0.348 | 0.307 | 0.328 | 60.43 | 0.646 | 29.11 | 57.48 | 84.22 | 109.93 | 162.37 |
| hybrid_50 | 0.50 | 0.50 | 0.311 | 0.274 | 0.337 | 59.78 | 0.426 | 28.44 | 57.41 | 83.63 | 108.96 | 153.00 |
| hybrid_75 | 0.75 | 0.25 | 0.259 | 0.322 | 0.354 | 58.88 | 0.356 | 26.56 | 56.04 | 83.52 | 110.52 | 153.22 |
| ml_adaptive | 1.00 | 0.00 | 0.274 | 0.348 | 0.363 | 57.55 | 0.379 | 26.56 | 53.89 | 80.48 | 109.37 | 156.52 |

Patterns to 50% across positive dies (mean, sample std, min, max):

- frequency_adaptive: 62.19, std 19.08, min 34.00, max 91.00
- hybrid_25: 57.48, std 18.94, min 32.00, max 90.00
- hybrid_50: 57.41, std 17.93, min 34.00, max 94.00
- hybrid_75: 56.04, std 19.71, min 29.00, max 93.00
- ml_adaptive: 53.89, std 17.09, min 32.00, max 93.00

Recall@5, Recall@10, and Recall@20 are in `reports/phase11_hybrid_results.json` and `reports/phase11_hybrid_summary.csv`.

## LOLO results

Positive held-out dies: 27.

| Policy | RF Weight | Freq Weight | P@5 | P@10 | P@20 | Mean Rank | MRR | 25% | 50% | 75% | 90% | 100% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| frequency_adaptive | 0.00 | 1.00 | 0.341 | 0.348 | 0.328 | 61.41 | 0.721 | 30.33 | 57.74 | 83.81 | 113.41 | 166.81 |
| hybrid_25 | 0.25 | 0.75 | 0.326 | 0.307 | 0.331 | 59.99 | 0.632 | 28.85 | 56.96 | 82.11 | 112.70 | 158.26 |
| hybrid_50 | 0.50 | 0.50 | 0.333 | 0.330 | 0.341 | 60.16 | 0.497 | 27.48 | 56.37 | 83.93 | 113.11 | 160.44 |
| hybrid_75 | 0.75 | 0.25 | 0.304 | 0.319 | 0.339 | 60.06 | 0.482 | 28.78 | 55.44 | 84.37 | 112.93 | 157.74 |
| ml_adaptive | 1.00 | 0.00 | 0.348 | 0.356 | 0.350 | 59.03 | 0.469 | 27.67 | 55.52 | 83.44 | 112.07 | 157.93 |

Patterns to 50% across positive dies (mean, sample std, min, max):

- frequency_adaptive: 57.74, std 18.79, min 33.00, max 99.00
- hybrid_25: 56.96, std 18.58, min 31.00, max 99.00
- hybrid_50: 56.37, std 18.66, min 28.00, max 98.00
- hybrid_75: 55.44, std 19.19, min 24.00, max 98.00
- ml_adaptive: 55.52, std 17.05, min 27.00, max 93.00

## Comparison against ML Adaptive

Wins mean fewer patterns to 50% than ML Adaptive.

### LODO

| Policy | Wins vs ML | Ties vs ML | Losses vs ML |
| --- | ---: | ---: | ---: |
| frequency_adaptive | 8 | 1 | 18 |
| hybrid_25 | 12 | 1 | 14 |
| hybrid_50 | 6 | 1 | 20 |
| hybrid_75 | 12 | 5 | 10 |
| ml_adaptive | 0 | 27 | 0 |

### LOLO

| Policy | Wins vs ML | Ties vs ML | Losses vs ML |
| --- | ---: | ---: | ---: |
| frequency_adaptive | 12 | 1 | 14 |
| hybrid_25 | 13 | 1 | 13 |
| hybrid_50 | 11 | 4 | 12 |
| hybrid_75 | 13 | 5 | 9 |
| ml_adaptive | 0 | 27 | 0 |

## Comparison against Frequency Adaptive

Wins mean fewer patterns to 50% than Frequency Adaptive.

### LODO

| Policy | Wins vs Frequency | Ties vs Frequency | Losses vs Frequency |
| --- | ---: | ---: | ---: |
| frequency_adaptive | 0 | 27 | 0 |
| hybrid_25 | 16 | 5 | 6 |
| hybrid_50 | 15 | 2 | 10 |
| hybrid_75 | 19 | 2 | 6 |
| ml_adaptive | 18 | 1 | 8 |

### LOLO

| Policy | Wins vs Frequency | Ties vs Frequency | Losses vs Frequency |
| --- | ---: | ---: | ---: |
| frequency_adaptive | 0 | 27 | 0 |
| hybrid_25 | 11 | 7 | 9 |
| hybrid_50 | 15 | 1 | 11 |
| hybrid_75 | 14 | 1 | 12 |
| ml_adaptive | 14 | 1 | 12 |

## Per-die wins, ties, and losses

Every positive die is in `reports/phase11_hybrid_per_die.csv`. The lists below are the dies each side wins on patterns to 50%. Empty means no such die.

### LODO

- hybrid_25 beats ML (12): LOT_1/DIE_06, LOT_2/DIE_04, LOT_2/DIE_06, LOT_3/DIE_05, LOT_4/DIE_06, LOT_5/DIE_05, LOT_6/DIE_04, LOT_6/DIE_05, LOT_6/DIE_06, LOT_7/DIE_05, LOT_8/DIE_06, LOT_9/DIE_04
- hybrid_50 beats ML (6): LOT_2/DIE_06, LOT_5/DIE_04, LOT_5/DIE_05, LOT_6/DIE_04, LOT_6/DIE_05, LOT_8/DIE_06
- hybrid_75 beats ML (12): LOT_1/DIE_06, LOT_2/DIE_04, LOT_2/DIE_06, LOT_4/DIE_05, LOT_5/DIE_04, LOT_5/DIE_05, LOT_6/DIE_05, LOT_7/DIE_06, LOT_8/DIE_05, LOT_8/DIE_06, LOT_9/DIE_04, LOT_9/DIE_06
- ML beats every hybrid (8): LOT_1/DIE_05, LOT_2/DIE_05, LOT_3/DIE_04, LOT_3/DIE_06, LOT_5/DIE_06, LOT_7/DIE_04, LOT_8/DIE_04, LOT_9/DIE_05
- Frequency beats every hybrid (1): LOT_6/DIE_05

### LOLO

- hybrid_25 beats ML (13): LOT_1/DIE_05, LOT_1/DIE_06, LOT_2/DIE_04, LOT_3/DIE_05, LOT_4/DIE_06, LOT_5/DIE_04, LOT_5/DIE_05, LOT_5/DIE_06, LOT_6/DIE_05, LOT_7/DIE_04, LOT_7/DIE_05, LOT_9/DIE_04, LOT_9/DIE_06
- hybrid_50 beats ML (11): LOT_1/DIE_05, LOT_1/DIE_06, LOT_3/DIE_05, LOT_5/DIE_04, LOT_5/DIE_05, LOT_5/DIE_06, LOT_7/DIE_04, LOT_7/DIE_05, LOT_8/DIE_04, LOT_8/DIE_06, LOT_9/DIE_05
- hybrid_75 beats ML (13): LOT_1/DIE_06, LOT_2/DIE_04, LOT_3/DIE_04, LOT_3/DIE_05, LOT_3/DIE_06, LOT_5/DIE_04, LOT_5/DIE_05, LOT_5/DIE_06, LOT_6/DIE_05, LOT_7/DIE_04, LOT_7/DIE_05, LOT_8/DIE_04, LOT_9/DIE_05
- ML beats every hybrid (6): LOT_1/DIE_04, LOT_2/DIE_06, LOT_6/DIE_04, LOT_6/DIE_06, LOT_7/DIE_06, LOT_8/DIE_05
- Frequency beats every hybrid (6): LOT_2/DIE_04, LOT_2/DIE_06, LOT_4/DIE_05, LOT_5/DIE_06, LOT_6/DIE_06, LOT_9/DIE_06

## Robustness across seeds

The benchmark seed is 42, the forest training seed. Phase 5 established seeds [42, 7, 21, 100, 123]. The adaptive agent does not draw from those seeds, and this phase does not refit a forest for each of them. A unit test reseeds NumPy with each of those seeds and checks that the hybrid trajectory is identical. The mean, sample standard deviation, minimum, and maximum in this report are across positive dies.

## Leakage validation

The run rejected a fold if a held-out die was in the history, if relationship rows were not exactly the history labels, or if a LOLO history die belonged to the held-out lot. LOLO forest features were requested with same-lot features off. Unit tests additionally check that a hidden structured label and an unexecuted compare result do not change the next recommendation, that the first recommendation is the static hybrid prior, and that a PASS versus a FAIL on the observed pattern is what changes the Naive Bayes ranking.

Endpoint equivalence passed: True. Leakage checks passed: True. Protected files unchanged: True.

Random Forest probabilities observed in these folds ranged from 0.049807 to 0.718109. Values outside the logit clip: 0.

## Does the hybrid improve ML Adaptive?

ML Adaptive remains the strongest evaluated policy. No hybrid configuration earned promotion.

On LODO, `hybrid_75` patterns to 50% is 56.04 against ML Adaptive 53.89 and Frequency Adaptive 62.19. P@10 is 0.322 against ML 0.348. P@20 is 0.354 against ML 0.363. Mean rank is 58.88 against ML 57.55. Patterns to 75% is 83.52 against ML 80.48. P@5 is 0.259 against ML 0.274, and MRR is 0.356 against ML 0.379. On LOLO, `hybrid_75` patterns to 50% is 55.44 against ML Adaptive 55.52 and Frequency Adaptive 57.74. P@10 is 0.319 against ML 0.356. P@20 is 0.339 against ML 0.350. Mean rank is 60.06 against ML 59.03. Patterns to 75% is 84.37 against ML 83.44. P@5 is 0.304 against ML 0.348, and MRR is 0.482 against ML 0.469.

## Which alpha performed best

Among the three mixtures, `hybrid_75` (alpha 0.75) has the best LODO patterns-to-50% result, with patterns to 75%, P@10, mean rank, P@20, and P@5 as tie breaks. Best among the mixtures is not the same claim as better than ML Adaptive.

## Meaningful or marginal

On LODO, `hybrid_75` does not reduce patterns to 50% relative to ML Adaptive. Paired LODO result against ML Adaptive: 12 wins, 5 ties, 10 losses. On LOLO, `hybrid_75` reduces patterns to 50% by 0.07 patterns. On 200 patterns that is a small shift, and it counts only if the other primary metrics move with it. Paired LOLO result against ML Adaptive: 13 wins, 5 ties, 9 losses.

## Production promotion

Recommendation: **KEEP ML ADAPTIVE**.

A hybrid is eligible for further testing only when, on both LODO and LOLO, patterns to 50%, patterns to 75%, and mean rank are no worse than ML Adaptive, P@10 and P@20 are no worse, at least one of those five is strictly better, paired wins on patterns to 50% exceed losses, and P@5 and MRR are no worse. One improved metric is not enough.

The production default remains `ml_adaptive`. No hybrid was added to the dashboard or the API.
