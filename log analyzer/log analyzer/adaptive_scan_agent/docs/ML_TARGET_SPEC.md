# ML target specification

Phase 2 contract. This document defines the supervised target, who is in the training rows, and the evaluation split. It does not train a model.

Evidence is the Phase 1 discovery plus a join of `data/processed/pattern_level.csv` to `ground_truth.json` in the renamed dataset directory `new logs 1k`. The join checks labels. It does not treat the CSV as the source of the compare counts; those counts were already checked against the raw logs in discovery. Raw logs were not modified. The old `data/raw/logs_by_sv` junction is not used.

## A. Prediction unit

One row is one die and one pattern.

Identity of the die is header `LOT_ID` plus `DIE_LABEL`, which matches the lot directory plus the log filename. There are 54 dies and 200 patterns, so the full table has 10,800 rows. The model scores each row before that pattern is executed on that die.

## B. Prediction target

```text
structured_pattern_failure
    = 1  if pattern_id is listed in ground_truth.json failed_patterns
           for this die
    = 0  otherwise
```

`ground_truth.json` records `failed_patterns` only on FAIL-quality dies. GOOD-quality records have `quality: GOOD` and no list. A missing list on a GOOD record means the structured set is empty. It does not mean the label is unknown. A FAIL record without a list would be an error; none occur.

## C. Positive class

A pattern is positive when it belongs to that die's structured failing-pattern set, as listed in `failed_patterns`.

On this dataset that is 35 patterns on each of the 27 FAIL-labelled dies: 945 positives.

## D. Negative class

A pattern is negative when it is not in that list.

That includes:

- all 200 patterns on each of the 27 GOOD-labelled dies (5,400 rows)
- the 165 unlisted patterns on each FAIL-labelled die (4,455 rows)

Negatives: 9,855. Positive rate: 0.0875. The rate is not adjusted.

## E. Source of target evidence

**Label source:** `ground_truth.json` field `failed_patterns`, permitted only as the supervised label.

**Corroboration from compare counts**, measured on `pattern_level.csv` after discovery had tied that table to the raw logs:

| Group | Rows | FAIL compares per pattern |
|---|---|---|
| GOOD-labelled dies, every pattern | 5,400 | 1 to 12 (median 5) |
| FAIL-labelled dies, pattern not listed | 4,455 | 0 |
| FAIL-labelled dies, pattern listed | 945 | 13 to 134 (median 64) |

The listed patterns and the unlisted patterns do not overlap in fail-compare count. On every one of the 10,800 rows, `structured_pattern_failure` equals `fail_records >= 13`. Zero rows disagree. The threshold 13 is the minimum observed on a listed pattern in this dataset. It is not a physical constant and must not be copied to new hardware without a new measurement.

`generation_config.json` describes the same split of mechanisms: `good_failure_rate` for background mismatches, and per-lot failure modes that inject a structured pattern set. That file explains why the gap exists. It is not the label and it is not a feature.

Filename `GOOD` / `FAIL` matches sidecar `quality` on all 54 dies. It is a die class, not the pattern target.

## F. Why this is the recommendation problem

The agent is asked which patterns to run first because they are likely to be among the die's meaningful structured failures. The sidecar names that set, and the logs show it as the high-count mismatch patterns. Ranking by this label prefers those patterns over patterns that only carry sparse background mismatches.

## G. Why any-FAIL is not the target

`pattern_failed = 1` when any compare mismatches is a true description of the compare stream. It is the wrong training label:

- every GOOD-labelled die is 200/200 positive under that rollup
- every FAIL-labelled die is 35/200 positive

Those 200 GOOD-die positives are the background mismatches (1–12 FAIL compares). Calling them the same event as the structured set would train the model to treat background noise as the thing to prioritize. GOOD-die rows are not relabeled as compare-PASS. Their compare mismatches stay in the raw observation. They are negative only for `structured_pattern_failure`.

## H. GOOD-labelled logs

They participate in training as negative examples.

They are not dropped to balance the classes. They are the background population: every pattern has target 0, and their mismatch counts define the top of the background range. Excluding them would leave only FAIL dies, where the 165 negative patterns have zero mismatches, and the model would never see a sparse mismatch that is still a negative.

## I. FAIL-labelled logs

They participate in training. Each contributes 35 positives and 165 negatives.

## J. Sidecar ground truth for the label

Permitted. `failed_patterns` is the target source. Discovery showed that this list is exactly the patterns on FAIL dies that contain at least one FAIL compare, and the count gap above separates those patterns from background.

## K. Sidecar ground truth as a feature

Forbidden. The model must not receive `failed_patterns`, `failure_profile`, `quality`, the filename GOOD/FAIL class, or any column that restates the label. Filename class is forbidden because it identifies whether the die has a structured set at all: GOOD dies have 0 positives and FAIL dies have 35.

Also forbidden as features: `generation_config.json` fields `source_fail_channels`, `lot_fail_modes`, and the generator rates. Those are the recipe that created the label.

## L. Known before the pattern executes

- pattern id
- die and lot identity
- historical structured labels and compare summaries from dies in the history partition
- same-lot history only when the split still contains other dies from that lot

Not included: this die's compare result for this pattern, this die's structured label, and the filename quality class.

## M. Known only after the pattern executes

- this pattern's compare status, fail count, failing vector ids, and mismatch counts on this die
- whether this execution landed in the structured set

The adaptive phase may store the compare summary. It must not be handed the ground-truth bit. A later phase may compare the observed fail count with the dataset gap, but that comparison is an observation rule for this dataset, not a feature copied from `ground_truth.json`.

## How the adaptive phase uses current-die observations

The initial model and the adaptive state stay separate.

```text
Static model
    uses history and pattern id only
    emits P(structured_pattern_failure) for every unexecuted pattern
    produces the initial rank

Execute one pattern
    reveal that pattern's compare summary only

Current-die state
    records the executed pattern id and the compare summary
    does not record the ground-truth label as an input

Adaptive update
    rescores the patterns that have not been executed
    the new observations must be able to change their relative order

Next pattern
    the new top of that order
```

Deleting the executed pattern from a frozen list is not this update.

## Primary split

**Leave-one-die-out.**

The decision in the product sentence is a new die, with other dies already known. Each fold holds out one die (200 rows). History is the other 53 dies. The held-out die is not in that history.

Same-lot history is the other 5 dies in the lot. Structured pattern-id sets of FAIL dies inside one lot are not copies of each other: 27 within-lot pairs have Jaccard similarity min 0.014, mean 0.082, max 0.273. Across lots the mean is 0.105. Leave-one-die-out does not hand the model a sibling with the same pattern list.

`START_TIME` is not used as an order. Discovery did not establish that those timestamps are a real test sequence. History means "every die except the holdout," not "earlier clocks."

## Secondary split

**Leave-one-lot-out.**

This is required, and it is not the headline number. It answers a harder claim: the new die's lot has no tested dies yet. Each fold holds out one lot (6 dies, 1,200 rows). History is the other 48 dies. Same-lot features are omitted, not filled from the held-out lot.

Lot remains the coarser group in the files (`LOT_ID`, one defect type per lot). A result that exists only under leave-one-die-out must not be described as generalization to an unseen lot.

Neither split is a row shuffle of the 10,800 die-pattern rows.

## Distribution

| Quantity | Value |
|---|---|
| Rows | 10,800 |
| Positives | 945 |
| Negatives | 9,855 |
| Positive rate | 0.0875 |
| Positives on a FAIL die | 35 / 200 |
| Positives on a GOOD die | 0 / 200 |

No SMOTE, oversampling, or class reweighting is specified. The imbalance is part of the problem.

## Limitations this dataset cannot settle

- `Vector` is not shown to be a physical scan chain.
- Compare cycles are not shown to separate shift from the header's two capture cycles.
- Why `X` is absent is unknown.
- The gap at 13 FAIL compares is a fact about this generated set. It is not evidence that the same cutoff exists on other hardware.
- `ground_truth.json` and `generation_config.json` would not ship with raw ATE logs from a new production die. Here they are the supplied record of which mismatches were structured. A different data source needs its own structured-failure label, or a gap that is measured again.
- Low overlap of pattern ids does not prove that a model will generalize. That is a later measurement.
- Filename GOOD/FAIL is not a pattern result and is not a feature.

## What this phase does not do

No model is trained. No ranking is produced. Raw logs are unchanged.
