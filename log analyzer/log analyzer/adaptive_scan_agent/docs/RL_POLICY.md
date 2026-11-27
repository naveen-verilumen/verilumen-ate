# Offline contextual bandit

This is an experiment. The live dashboard still ranks with the frozen Random Forest prior in `RandomForestLiveAgent`. Nothing in `src/rl` is imported by the API or the React app.

## Question

Can a linear contextual bandit, trained only on other dies, order the 200 patterns of a held-out die so that structured failures show up earlier than the existing Random Forest static ranking?

The result is whatever `reports/rl_policy_report.md` says after `python scripts/run_rl_lodo.py`. A better number is not required for the implementation to be valid, and it is not a reason to change the live policy inside this experiment.

## What the policy is allowed to see

`PolicyObservation` is a frozen value object. `RidgeBandit.act` accepts that object and the legal pattern ids. It does not accept the episode, the catalog, or a reward.

Visible at a decision:

- Which patterns have already been executed, and the compare result of each. Compare FAIL means `fail_records > 0`. Unexecuted patterns have no compare result.
- The remaining pattern ids.
- Random Forest scores for this die. The holdout forest is the existing `forest_pipeline`, fit on the training partition only.
- Historical structured-failure count and rate, and the same-lot count and rate, from `features_for_patterns`. The die being featurized is not in that history.
- A summary of compare FAILs already seen: how many, their mean RF score, and their mean historical rate. Before any compare FAIL those means are the standardized value of 0.

Not visible:

- The current die's `catalog.label` vector.
- `failed_patterns` or `ground_truth.json`.
- The compare outcome of a pattern that has not been selected.
- The reward.

Python's underscore convention is not a sandbox. The protection is the separate type and the `act` signature. Tests check the field list, reject an episode object, and check that `bandit.py` does not name the private label fields.

## Reward

`reward = 1.0 * structured_label - step_cost`

The primary step cost is 0.01. It was chosen before the holdout comparison. Sensitivity reruns use step cost 0, 0.01, and 0.05, and seeds 42, 43, and 44. The report prints every cell. Only cost 0.01 and seed 42 is the primary result. The best sensitivity cell is not promoted.

A structured label is 1 only when the pattern id is in that die's ground-truth `failed_patterns`. A compare mismatch whose structured label is 0 receives `-step_cost`, not a hit. The label is read inside `ScanEpisode.step` after the action is accepted.

Every episode executes all 200 patterns. There is no stop or skip action. Because of that, the sum of rewards on a die does not depend on order: it equals `hit_weight * (number of structured failures) - step_cost * 200`. The model learns from the per-step pairs, which do depend on the pattern. That is a myopic objective: pick the remaining pattern with the highest predicted immediate reward. It does not plan for the information value of a test.

Ties break toward the smaller pattern id, including when every weight is still zero.

## Training

For each leave-one-die-out fold:

1. History is every die except the holdout. `lodo_partitions` builds that list.
2. Each training die's feature row also excludes that die, which is what `training_matrix` and `features_for_patterns` already do.
3. The holdout Random Forest score uses one fit of the existing pipeline on the full training partition. Hyperparameters are unchanged: 100 trees, depth 8, `min_samples_leaf` 5, `random_state` 42.
4. During bandit training, a die is not scored by a forest that trained on its labels. The training dies are split in sorted order into two groups of at least two dies. Each group is scored by a forest fit on the other group. Those scores are a training feature only. The holdout still uses the full training forest, and so does the RF static baseline.
5. Median, mean, and scale of the six static features are fit on the training rows, then frozen. The holdout does not update them.
6. The bandit walks each training die in index order with epsilon 0.1. The context is taken from the observation before `step`. The reward is applied after `step`.
7. `freeze` runs before the holdout. The holdout pass uses epsilon 0. `update` raises if anything tries to learn from the holdout reward.

The ridge model is `A = alpha I + X'X`, `b = X'r`, with `alpha = 1`. The predicted reward is the linear score. No new package is required.

Pattern id is one numeric feature, not a one-hot. It cannot memorize a separate weight per pattern. It can only learn a weak trend across ids. The forest score and the historical rate are what carry pattern identity, and both are built without the current die.

## Evaluation

Orders are scored with the existing functions:

- `capture_curve` for patterns to 50 percent. With N structured failures on the die, the target count is `ceil(0.5 * N)`. The metric is the 1-based step where that many have been executed. This is the project function, not a second definition.
- `patterns_to_first_structured_failure` for the 1-based step of the first structured failure.
- `ranking_at_k` for precision and recall at 10.
- `cumulative_fraction` for the discovery curve. At step t the value is the fraction of that die's structured failures found in the first t patterns. The curve area reported here is the mean of those 200 fractions. Larger means earlier discovery. It is not `numpy.trapz`.

Dies with no structured failures stay in precision. They are excluded from patterns-to-50, patterns-to-first, recall, mean rank, and curve area. The report gives both counts.

Paired comparison is RL minus RF static on the same held-out die. The interval is `mean ± 1.96 * sample_std / sqrt(n)` with `ddof=1`. With a few dozen dies that normal interval is approximate. Overlap of two separate policy intervals is not the test.

Recomputed baselines, same folds and same metric functions: RF static, historical-frequency static (`frequency_sort_order`), random (`random_scores`), and sequential. Archived RF+NB and frequency+NB numbers are not refit and are not paired.

## Deployment mismatch

A tester sees compare PASS/FAIL as patterns run. The training reward also uses the structured label after the action. Production does not provide that label as a learning signal, so this policy is not updated online. A frozen greedy policy can still act from compare results alone. That is what the holdout pass does.

Same-lot features exist for catalog dies that have siblings in the training history. A new lot would not have them. The live forest has the same property.

The synthetic logs are not production ATE data. Compare mismatches are common and are not the structured-failure target.

## Decision rule

The live policy stays Random Forest either way.

If the primary paired patterns-to-50 interval lies entirely below zero, the report marks the bandit as a follow-up study only. Otherwise it rejects the bandit for production consideration. Sensitivity and extra seeds do not override that.

## Run

```bash
python -m pytest -q tests/test_rl_environment.py tests/test_rl_bandit.py tests/test_rl_evaluation.py tests/test_dataset_paths.py
python scripts/run_rl_lodo.py --ground-truth PATH
```

Each fold prints a started line and a completed line with the fold number and elapsed seconds. Those lines are flushed. `reports/rl_policy_run_status.json` is written at the start with a run id. `reports/rl_policy_results.json` and `reports/rl_policy_report.md` are written only after every fold finishes, and both carry that same run id and status `completed`. A failed run leaves the status file as `failed` and does not replace those two reports.

The catalog reads `ground_truth.json` from the renamed dataset directory `new logs 1k` (`ADAPTIVE_SCAN_RAW_ROOT` overrides that directory, and `--ground-truth` or `ADAPTIVE_SCAN_GROUND_TRUTH` overrides the file). `data/raw/logs_by_sv` is an obsolete junction and is not opened. The script accepts a file only after it reproduces `reports/phase2_target_analysis.json` on `data/processed/pattern_level.csv`. A matching filename is not enough.
