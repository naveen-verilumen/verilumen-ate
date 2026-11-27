# Phase 9 policy selection

This phase adds an explicit choice between two recommendation policies in the review API and React dashboard. It does not retrain the random forest, change the Naive Bayes update, or replace the measured Phase 5, Phase 7, or scoring-correction results.

On this synthetic dataset, these figures are not a measured reduction in production semiconductor test time.

## 1. Purpose

The review dashboard can now start a die under either policy. The selected policy chooses the initial prior. Both policies then use the same current-die PASS/FAIL update.

## 2. Why two policies exist

The two policies answer different questions.

ML Adaptive is the stronger discovery policy on the published leave-one-die-out evaluation. Its initial score is a random-forest probability.

Frequency Adaptive makes the project requirement explicit: a pattern with a higher historical structured-failure rate receives a higher initial priority. That ordering is visible in the prior itself.

## 3. ML Adaptive policy

Public id: `ml_adaptive`. Display name: ML Adaptive.

The prior is the existing random-forest class-1 probability from `forest_naive_bayes_history`. The forest is the Phase 3 pipeline: 100 trees, max depth 8, minimum 5 samples per leaf, `balanced_subsample`, `random_state=42`. It is refit for the held-out die from the other dies. It is not retrained by this phase.

Description shown in the dashboard: "Random Forest historical model + adaptive Naive Bayes evidence".

## 4. Frequency Adaptive policy

Public id: `frequency_adaptive`. Display name: Frequency Adaptive.

The prior is the clipped historical structured-failure rate from `frequency_naive_bayes_history`.

Description shown in the dashboard: "Historical structured-failure frequency + adaptive Naive Bayes evidence".

Initial order, before any current-die observation:

1. historical structured-failure rate descending
2. historical structured-failure count descending
3. pattern id ascending

Inside one fold the count is the rate times the history size, so the count key does not change the order.

## 5. Exact scoring formulas

Shared update, implemented by `AdaptiveRecommendationEngine` with method `naive_bayes`:

```text
no observations:
    ranking value = prior
    adaptive score = prior

after observations:
    adaptive log-odds = logit(prior) + sum of observation likelihood ratios
    adaptive score = sigmoid(adaptive log-odds)
```

`logit` clips its input to `[1e-4, 1 - 1e-4]`. Likelihood ratios are the existing Laplace tables with alpha 1. PASS and FAIL use separate tables. Several observations add in log-odds. The history Bayesian model average and vector overlap are not added to the score.

ML Adaptive sets `prior` to the forest probability.

Frequency Adaptive sets:

```text
count_i = number of history dies where pattern i has structured_pattern_failure = 1
rate_i = count_i / |H|
prior_i = clip(rate_i, 1e-4, 1 - 1e-4)
```

## 6. Historical structured-failure definition

A history die counts as a structured failure for pattern i when i is listed in that die's `failed_patterns` entry. GOOD dies have no list and contribute zero. The scored die is not in `|H|`. Leave-one-die-out uses the other 53 dies. Compare mismatches are not this count.

## 7. Three different numbers

- Historical failure rate: `count_i / |H|`. Example: 15 of 53 history dies is 28.30%.
- Random-forest model probability: the ML Adaptive prior. It is not the historical failure rate. A pattern with fewer historical structured failures can outrank one with more.
- Adaptive score: the prior before any observation, and `sigmoid(logit(prior) + likelihood ratio)` after PASS/FAIL evidence. It is not the historical failure rate once an observation has been applied.

The dashboard labels these separately: Model Prior or Historical Frequency Prior, Adaptive Score, Historical Structured-Failure Count, and Historical Structured-Failure Rate.

## 8. Policy selection behavior

`prepare_adaptive_history` still defaults to the library policy `historical_frequency_naive_bayes`. That default is for the scoring library.

The dashboard and HTTP API default is `ml_adaptive`. A session that omits `policy` uses the forest prior. Reset keeps the policy chosen at start. Observe does not change it. The selector in the React page is sent only when Start is clicked.

## 9. API behavior

`POST /api/session/start` accepts `{lot_id, die_id, policy}`. `die_id` is unchanged. `policy` defaults to `ml_adaptive`. `frequency_adaptive` selects the frequency prior. Any other policy returns HTTP 400 with a short detail and no traceback. Extra fields, including ground truth, are still rejected.

Session and recommendation responses include `policy` and `policy_name`. `GET /api/health` reports `policy: ml_adaptive`, the dashboard default.

## 10. Dashboard behavior

The die panel offers ML Adaptive and Frequency Adaptive, each with the description above. The recommendation card shows the adaptive score, the historical frequency as `count / history dies`, the rate as a percent, and whether current-die observations have been applied. The explanation text is produced in Python from those values. The top-pattern table shows the same count and rate. TypeScript does not recompute them.

## 11. Leakage boundaries

History for a catalog die excludes that die. Frequency counts, rates, forest features, and likelihood tables are built from that history. The held-out die's structured labels are not an observe argument. Hidden future compare results stay on the simulator until the selected pattern is revealed. Filename GOOD/FAIL is not a feature.

## 12. Evaluation comparison

These leave-one-die-out numbers were already measured. This phase did not refit them. Averages are on the 27 dies with at least one structured failure. The archived Phase 7 random-forest plus Naive Bayes patterns-to-50% figure is 53.89, and the scoring-correction rerun of that same policy matched it.

| method | P@5 | P@10 | P@20 | mean rank | patterns to 50% |
|---|---:|---:|---:|---:|---:|
| Sequential | 0.200 | 0.181 | 0.180 | 100.02 | 99.85 |
| Random | 0.237 | 0.204 | 0.206 | 98.74 | 96.19 |
| ML Adaptive static | 0.163 | 0.178 | 0.183 | 91.70 | 86.59 |
| ML Adaptive, forest plus Naive Bayes | 0.274 | 0.348 | 0.363 | 57.55 | 53.89 |
| Frequency Adaptive static | 0.378 | 0.241 | 0.183 | 105.16 | 114.37 |
| Frequency Adaptive plus Naive Bayes | 0.370 | 0.293 | 0.317 | 63.33 | 62.19 |

## 13. Why ML Adaptive remains the default

On this synthetic dataset, ML Adaptive reaches half of the structured failures in fewer patterns than Frequency Adaptive (53.89 versus 62.19) and has higher precision at 10 and 20. Keeping it as the dashboard default preserves the previous review behavior.

## 14. Why Frequency Adaptive is retained

Frequency Adaptive is the interpretable policy for the requirement that patterns with more historical structured failures are tried first. On this synthetic dataset it leads at precision at 5 (0.370 versus 0.274) and still changes rank after PASS/FAIL evidence. It is available when that ordering, rather than the forest probability, is the prior the reviewer wants to see.
