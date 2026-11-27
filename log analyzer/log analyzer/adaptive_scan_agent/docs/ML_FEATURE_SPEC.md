# ML feature specification

Phase 2 contract. These are the columns a later training phase may compute. This phase does not compute the training matrix and does not fit a model.

Historical numbers are computed inside a fold, from the history partition only. They are never computed on all 54 dies and then sliced.

`Vector` means the log field `Vector`. It is not treated as a scan chain.

## Group A — static pattern features

Known before any pattern on the target die runs.

| Feature | Definition |
|---|---|
| `pattern_id` | Canonical id 1..200 from `patterns.pat_scan_<n>` |

`pattern_id / 200` is the same information. It is not a second feature.

Lot id, defect type, coordinates, tester name, and the GOOD/FAIL filename class are not features. The filename class separates dies that have a structured set from dies that do not, so using it would leak the die-level label. Lot id is the split key. Defect type is constant per lot and is unseen under leave-one-lot-out.

## Group B — historical pattern features

Computed from history dies only, for the pattern being scored. The target die contributes nothing. The structured label of history dies is allowed, because those dies are already "tested" under the split. The structured label of the target die is not.

| Feature | Definition |
|---|---|
| `historical_structured_failure_count` | History dies on which this `pattern_id` has `structured_pattern_failure = 1` |
| `historical_structured_failure_rate` | That count divided by the number of history dies |
| `historical_structured_lot_count` | History lots with at least one such die |
| `historical_mean_fail_records_on_structured_hits` | Mean `fail_records` of this pattern over history dies where the structured label is 1. Empty history hits use a documented missing value, not a value from the target die |
| `historical_vector_ids_seen_on_structured_hits` | Vector ids that contained a FAIL compare for this pattern on those history hits |

These rates use the structured label, not the any-FAIL rollup. An any-FAIL rate would mark every pattern on every GOOD history die as a hit.

There is no "recent" rate. `START_TIME` is not a proven order.

## Group C — historical lot features

| Feature | Definition |
|---|---|
| `same_lot_historical_structured_failure_count` | Same count as Group B, restricted to other dies in the target die's lot that are inside the history partition |
| `same_lot_historical_structured_failure_rate` | That count divided by the number of those same-lot history dies |

Leave-one-die-out has 5 such dies. The features are allowed in that split.

Leave-one-lot-out has none. The features are omitted in that split. They are not set to zero using the held-out lot, and they are not taken from dies in the held-out lot.

## Group D — pattern structural features

No current-die structural feature is available before execution.

The compare body does not name a pin, a signal, or a scan chain. `generation_config.json` lists `IO_0`, `IO_1`, `IO_2`, which are not in the logs. Those names are not features.

Vector ids from history dies are already in Group B. They stay labeled as log vector ids.

Nothing else in Group D is specified.

## Group E — current-die features

For the adaptive phase only.

| Feature | Meaning |
|---|---|
| `patterns_already_executed` | How many patterns on this die have a revealed compare summary |
| `structured_or_compare_failures_observed` | Count of executed patterns whose revealed compare summary shows FAIL compares. This is an observation, not the ground-truth bit |
| `current_die_observed_compare_failure_rate` | FAIL compares so far divided by compares revealed so far |
| `observed_failing_vector_ids` | Vector ids with a FAIL compare in the revealed patterns |
| `observed_mismatch_counts` | HL and LH mismatch counts on the revealed patterns |
| `overlap_with_historical_structured_patterns` | A documented similarity between the revealed pattern ids and the history structured set |

Initial model: no. Adaptive model: yes.

The adaptive update must be able to change the order of the patterns that are still unexecuted. Removing the executed id from a fixed ranking does not qualify.

## Availability

| Feature | Before first pattern | After some observations | Safe for initial model |
|---|---|---|---|
| `pattern_id` | yes | yes | yes |
| `historical_structured_failure_count` | yes, from history dies | yes | yes |
| `historical_structured_failure_rate` | yes, from history dies | yes | yes |
| `historical_structured_lot_count` | yes, from history dies | yes | yes |
| `historical_mean_fail_records_on_structured_hits` | yes, from history dies | yes | yes |
| `historical_vector_ids_seen_on_structured_hits` | yes, from history dies | yes | yes |
| `same_lot_historical_structured_failure_count` | yes only if same-lot history dies exist | yes, under that same limit | yes only in leave-one-die-out |
| `same_lot_historical_structured_failure_rate` | yes only if same-lot history dies exist | yes, under that same limit | yes only in leave-one-die-out |
| `patterns_already_executed` | no (it is zero and carries no rank signal) | yes | no |
| `structured_or_compare_failures_observed` | no | yes | no |
| `current_die_observed_compare_failure_rate` | no | yes | no |
| `observed_failing_vector_ids` | no | yes | no |
| `observed_mismatch_counts` | no | yes | no |
| `overlap_with_historical_structured_patterns` | no | yes | no |
| `structured_pattern_failure` on the target row | no | only as a held-out label for scoring, never as an input | no |
| `pattern_failed`, `fail_records`, rates, cycles, vector ids on the target row | no | only inside the adaptive state after that pattern runs | no |
| filename GOOD/FAIL, `failure_profile`, generator channel lists | must not be used | must not be used | no |

Pre-execution knowledge is Groups A and B, plus Group C when the split leaves same-lot dies in history. Post-execution knowledge is Group E. The initial model does not read Group E.
