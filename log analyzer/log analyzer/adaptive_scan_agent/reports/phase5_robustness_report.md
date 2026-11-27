# Phase 5 robustness and validation

These measurements are on this synthetic dataset. They are not a claim about production semiconductor hardware.

Canonical adaptive path: `recommendation.phase4_engine.AdaptiveRecommendationEngine`.

The evaluation seed controls the random baseline and the observation-order stress test. Logistic and random-forest training stay at seed 42, loaded or refit with `random_state=42`. Naive Bayes tables are a deterministic function of the history dies, so they do not move when only the evaluation seed changes.

## Answers

1. On this synthetic dataset, forest + naive Bayes patterns-to-50% stays at 53.89 across seeds [42, 7, 21, 100, 123] (std 0.00). The evaluation seed does not retrain the static models, so this stability is reproducibility of a deterministic policy, not an average over retrained forests. The random baseline does move: patterns-to-50% ranges from 96.19 to 104.85.

2. By patterns-to-50%, the order is random_forest_naive_bayes, logistic_naive_bayes, random_forest_static, random, sequential, logistic_static. By precision at 10, the order is random_forest_naive_bayes, logistic_naive_bayes, random, sequential, random_forest_static, logistic_static. Forest static patterns-to-50% is 86.59. The Phase 4 second-stage model is not re-selected in this phase.

3. Turning current-die observations off matches static forest on 54 of 54 dies. Removing executed patterns from the frozen ranking matches static forest on 54 of 54 dies. Zeroing the historical likelihood ratios matches static forest on 54 of 54 dies and reaches patterns-to-50% 86.59. Shuffling the revealed compare result, while preserving how many patterns compare-fail, moves patterns-to-50% to 101.37.

4. The real forest + naive Bayes gain over static forest is 32.70 patterns. After permuting history labels, the mean gain is -12.26 patterns (permuted patterns-to-50% 98.85 versus static 86.59). The advantage shrinks by more than half, which is the expected pattern when the update is using historical co-occurrence.

5. Held-out label edits leave history tables unchanged, flipping the hidden structured label leaves the next recommendation unchanged, and the feature lists do not include ground_truth, generation_config, manifest, or filename GOOD/FAIL. The recorded leakage checks all passed.

6. The canonical execution digest is identical across the five evaluation seeds. Forcing the first execution to be one of the static top five, then returning control to the engine, gives patterns-to-50% from 50.52 to 53.89 (mean 52.61).

7. On this synthetic dataset the largest patterns-to-50% gains versus static forest are LOT_1 DIE_04 (difference 67.00), LOT_6 DIE_06 (difference 65.00), LOT_8 DIE_04 (difference 64.00), LOT_1 DIE_06 (difference 57.00), LOT_4 DIE_05 (difference 54.00). Improved dies: 25.

8. The smallest non-negative gains are LOT_3 DIE_05 (difference 0.00), LOT_8 DIE_05 (difference 4.00), LOT_6 DIE_04 (difference 6.00), LOT_2 DIE_05 (difference 9.00), LOT_7 DIE_04 (difference 15.00). The adaptive order is slower on LOT_4 DIE_06 (difference -2.00). Tied dies: 1.

9. The compare PASS/FAIL observation on these generated logs lines up with the structured-versus-background gap measured in Phase 2. A model that uses that observation can look strong here and still be unproven on real tester hardware.

10. The robustness checks support moving to the next engineering phase on this synthetic dataset: leakage checks passed, the policy repeats exactly, and the negative control behaves as a broken-history experiment should.

## Seed summary for patterns to 50%

| method | mean | std | median | min | max |
|---|---:|---:|---:|---:|---:|
| sequential | 99.85 | 0.00 | 99.85 | 99.85 | 99.85 |
| random | 99.67 | 3.28 | 98.00 | 96.19 | 104.85 |
| logistic_static | 102.89 | 0.00 | 102.89 | 102.89 | 102.89 |
| random_forest_static | 86.59 | 0.00 | 86.59 | 86.59 | 86.59 |
| logistic_naive_bayes | 56.70 | 0.00 | 56.70 | 56.70 | 56.70 |
| random_forest_naive_bayes | 53.89 | 0.00 | 53.89 | 53.89 | 53.89 |

## Ablations

| method | P@5 | P@10 | P@20 | R@10 | mean rank | patterns to 50% | patterns to 100% |
|---|---:|---:|---:|---:|---:|---:|---:|
| A_static_forest | 0.163 | 0.178 | 0.183 | 0.051 | 91.7 | 86.59 | 193.3 |
| B_forest_naive_bayes | 0.274 | 0.348 | 0.363 | 0.099 | 57.5 | 53.89 | 156.5 |
| C_observations_disabled | 0.163 | 0.178 | 0.183 | 0.051 | 91.7 | 86.59 | 193.3 |
| D_historical_evidence_disabled | 0.163 | 0.178 | 0.183 | 0.051 | 91.7 | 86.59 | 193.3 |
| E_shuffled_observations | 0.207 | 0.259 | 0.239 | 0.074 | 98.9 | 101.37 | 193.0 |
| F_static_removal_only | 0.163 | 0.178 | 0.183 | 0.051 | 91.7 | 86.59 | 193.3 |

## Negative control

Structured labels were permuted inside each history die, preserving that die's positive count. Compare outcomes on the held-out die were left unchanged. Relationship tables were rebuilt from the permuted history.

- Real forest + naive Bayes patterns to 50%: 53.89
- Permuted-history mean patterns to 50%: 98.85
- Permuted-history std: 3.36
- Static forest patterns to 50%: 86.59

## Paired per-die patterns to 50%

Difference is static forest minus forest + naive Bayes. A positive difference means the adaptive order reached 50% of structured failures in fewer patterns.

- Dies with structured failures: 27
- Mean difference: 32.70
- Std: 20.08
- Median: 36.00
- Min: -2.00
- Max: 67.00
- Improved: 25
- Tied: 1
- Hurt: 1

No significance test was applied. The paired numbers are descriptive.

## Dies that change the most

### Largest improvements

| lot | die | static to 50% | adaptive to 50% | difference | first change step | first result |
|---|---|---:|---:|---:|---:|---|
| LOT_1 | DIE_04 | 123.00 | 56.00 | 67.00 | 1 | PASS |
| LOT_6 | DIE_06 | 107.00 | 42.00 | 65.00 | 1 | PASS |
| LOT_8 | DIE_04 | 113.00 | 49.00 | 64.00 | 1 | PASS |
| LOT_1 | DIE_06 | 111.00 | 54.00 | 57.00 | 1 | PASS |
| LOT_4 | DIE_05 | 99.00 | 45.00 | 54.00 | 1 | FAIL |

### Smallest improvements

| lot | die | static to 50% | adaptive to 50% | difference | first change step | first result |
|---|---|---:|---:|---:|---:|---|
| LOT_3 | DIE_05 | 62.00 | 62.00 | 0.00 | 1 | PASS |
| LOT_8 | DIE_05 | 79.00 | 75.00 | 4.00 | 1 | PASS |
| LOT_6 | DIE_04 | 98.00 | 92.00 | 6.00 | 1 | PASS |
| LOT_2 | DIE_05 | 58.00 | 49.00 | 9.00 | 1 | FAIL |
| LOT_7 | DIE_04 | 83.00 | 68.00 | 15.00 | 1 | PASS |

### Adaptive order is slower than static forest

| lot | die | static to 50% | adaptive to 50% | difference | first change step | first result |
|---|---|---:|---:|---:|---:|---|
| LOT_4 | DIE_06 | 91.00 | 93.00 | -2.00 | 1 | PASS |

## Observation-order stress test

The canonical policy has no random step. Across the five evaluation seeds its execution digest is identical. A separate stress test executes one of the static top-five patterns first, using the seed index, and then hands every later choice back to the canonical engine.

- Canonical digest identical across seeds: True
- Stress-test patterns to 50% mean: 52.61
- Stress-test std: 1.37
- Stress-test min / max: 50.52 / 53.89

## Reproducibility

- Two forest + naive Bayes passes, seed 42, identical fingerprints: True

## Leakage checks recorded by the run

- `held_out_target_modification_leaves_history_tables_unchanged`: True
- `hidden_label_flip_leaves_the_next_recommendation_unchanged`: True
- `future_outcomes_are_recorded_only_after_selection`: True
- `held_out_die_is_absent_from_every_lodo_history`: True
- `sidecar_names_are_absent_from_model_features`: True
- `filename_good_fail_is_absent_from_model_features`: True

## Artifacts

- `docs/PHASE5_ROBUSTNESS_VALIDATION.md`
- `reports/phase5_robustness_results.json`
- `reports/phase5_robustness_report.md`
- `reports/phase5_seed_results.csv`
- `reports/phase5_ablation_results.csv`
- `reports/phase5_negative_control.csv`
- `reports/phase5_per_die_results.csv`
- `reports/phase5_observation_order.csv`
