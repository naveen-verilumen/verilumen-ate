# ML dataset specification

Phase 2 contract for the table a later phase may build. This phase does not write that table.

## Row

One die × one pattern. 10,800 rows if every discovered die and pattern is kept. GOOD-labelled and FAIL-labelled dies are both kept.

## Identifiers

| Column | Role |
|---|---|
| `lot_id` | Header `LOT_ID` / lot directory. Split group. Not a feature |
| `die_label` | Header `DIE_LABEL`. With `lot_id`, the die key. Not a feature |
| `pattern_id` | Canonical pattern id. Also the only Group A feature |

## Target

| Column | Role |
|---|---|
| `structured_pattern_failure` | 1 if `pattern_id` is in `ground_truth.json` `failed_patterns` for this die, else 0. See `docs/ML_TARGET_SPEC.md` |

## Observation columns

Stored so the raw compare rollup is not thrown away. Forbidden as inputs to the initial model. The adaptive state may copy them only after the pattern has been executed.

`pattern_failed`, `fail_records`, `pass_records`, `failure_rate`, `failing_vector_count`, `failing_vector_ids`, `first_failure_cycle`, `last_failure_cycle`, `HL_mismatch_count`, `LH_mismatch_count`.

`pattern_failed` remains the any-FAIL observation. It is not renamed to the target.

## Feature columns

Initial model, from history dies only:

- `historical_structured_failure_count`
- `historical_structured_failure_rate`
- `historical_structured_lot_count`
- `historical_mean_fail_records_on_structured_hits`
- `historical_vector_ids_seen_on_structured_hits`

Leave-one-die-out only:

- `same_lot_historical_structured_failure_count`
- `same_lot_historical_structured_failure_rate`

Definitions are in `docs/ML_FEATURE_SPEC.md`.

## Forbidden columns

Never model inputs:

- `structured_pattern_failure`
- every observation column listed above, for the row being scored
- `filename_quality_class`
- `ground_truth_failed_patterns`
- `ground_truth_failure_profile`
- `generator_fail_channels`
- `generator_fail_mode`

## Historical feature rule

```text
history dies  = all dies except the holdout
features      = aggregates of structured labels on those dies
prediction    = one holdout die, or each die in a holdout lot
```

The holdout die's rows do not enter the aggregates. A rate computed on all 54 dies and then joined back is leakage even if the target column is dropped afterward.

## Adaptive fields

Separate from the initial feature columns. Filled only as patterns are executed:

- `patterns_already_executed`
- `structured_or_compare_failures_observed`
- `current_die_observed_compare_failure_rate`
- `observed_failing_vector_ids`
- `observed_mismatch_counts`
- `overlap_with_historical_structured_patterns`

They are not in the initial-model matrix.

## Split fields

| Field | Use |
|---|---|
| `lot_id` | Leave-one-lot-out group. Also the parent of same-lot history |
| `die_label` | Leave-one-die-out group, together with `lot_id` |

### Leave-one-die-out (primary)

54 folds.

```text
TRAIN/HISTORY     53 dies
TARGET            1 die, 200 patterns
FEATURES          Group A, Group B from the 53, Group C from the other 5 dies in the lot
PREDICTION        P(structured_pattern_failure) before any of the 200 executions
LABEL             used only to score the fold
```

The target pair `(lot_id, die_label)` is absent from history. Measured: 0 of 54 folds contain the target in history. Same-lot history size is 5.

### Leave-one-lot-out (secondary)

9 folds.

```text
TRAIN/HISTORY     48 dies from the other 8 lots
TARGET            6 dies in one lot, scored one die at a time
FEATURES          Group A and Group B from the 48. Group C omitted
PREDICTION        before any execution on that die
LABEL             used only to score the fold
```

No die from the held-out lot is in history. Measured: 0 of 9 folds violate that. Same-lot history size is 0.

## Label construction versus features

| Artifact | Label | Feature |
|---|---|---|
| `ground_truth.json` `failed_patterns` | yes | no |
| `ground_truth.json` `quality`, `failure_profile` | no | no |
| filename GOOD/FAIL | no | no |
| `generation_config.json` failure recipe | no | no |
| `manifest.json` | no | no |
| compare counts on history dies | used only to form history aggregates | yes, as Group B/C |
| compare counts on the target pattern of the target die | no | no, until the adaptive state after execution |

## Not in this phase

The 10,800-row training file is not written. No model is fit. No pattern is ranked.
