# Data discovery report

The measurements below were taken when the raw logs were reached through `data/raw/logs_by_sv`. That junction is obsolete. The same dataset now lives in the renamed directory `new logs 1k`. This historical report is unchanged below that note.

Phase 1 of the project contract. This report answers the contract's open dataset questions from the supplied logs. It does not choose an ML algorithm, build features, or rank patterns.

Measurements come from a full read of every compare record. Sidecar files and earlier processed tables were compared afterwards. They are not the source of the counts below.

Evidence labels used in this report:

- **Directly observed** — present in the raw log text or in the file tree.
- **Derived analytically** — computed from those records, without using a sidecar.
- **Supported by metadata** — a header field inside the raw log, or a sidecar, cited separately from the compare body.
- **Unresolved** — not settled by the logs.

---

## 1. Dataset location

**Directly observed.**

| Item | Value |
|---|---|
| Project | `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\adaptive_scan_agent` |
| Raw tree | `data\raw\logs_by_sv` |
| How it is mounted | Directory junction |
| Junction target | `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\logs_by_sv` |

The junction was read and was not modified. The log-generation project was not modified. Discovery writes only under `reports\` and `docs\`, plus the discovery code that performs the read.

Raw logs are the primary evidence. These are derived and were not used to fill the measurements:

- `data\processed\pattern_level.csv`
- `data\processed\die_level.csv`
- `data\processed\die_level.json`
- `data\processed\lot_level.csv`
- `data\processed\lot_pattern_frequency.csv`
- `data\processed\column_roles.json`
- `reports\phase1_validation.json`
- `reports\phase1_validation.md`

Existing analysis code (`src\ingestion`, `src\analysis`, `scripts\run_phase1.py`) was not used as a counter. Section 13 compares its table to this scan.

---

## 2. Raw file inventory

**Directly observed.**

```text
data/raw/logs_by_sv/
    generation_config.json
    ground_truth.json
    manifest.json
    LOT_1_Center/   DIE_01_GOOD.log ... DIE_03_GOOD.log, DIE_04_FAIL.log ... DIE_06_FAIL.log
    LOT_2_Donut/
    LOT_3_Edge-Loc/
    LOT_4_Edge-Ring/
    LOT_5_Local/
    LOT_6_Near-Full/
    LOT_7_Normal/
    LOT_8_Random/
    LOT_9_Scratch/
```

| Quantity | Observed value |
|---|---|
| Lot directories | 9 |
| Logs per directory | 6 |
| Log files | 54 |
| Filename classes | 27 `*_GOOD.log`, 27 `*_FAIL.log` |
| Sidecar JSON files | 3 |
| Duplicate file contents (MD5) | none |

Each directory contains exactly these names:

`DIE_01_GOOD.log`, `DIE_02_GOOD.log`, `DIE_03_GOOD.log`, `DIE_04_FAIL.log`, `DIE_05_FAIL.log`, `DIE_06_FAIL.log`.

No log failed to parse. No malformed line, duplicate compare slot, or missing state line was found.

---

## 3. Log structure

**Directly observed**, from `LOT_1_Center\DIE_01_GOOD.log` and `LOT_9_Scratch\DIE_04_FAIL.log`, then checked on all 54 files.

A log has three parts:

1. A title banner (`AUTOMATIC TEST EQUIPMENT LOG`).
2. A header of `KEY : value` lines.
3. Compare records as line pairs, then one completion line.

Header keys present on every log:

`TESTER_NAME`, `TEST_PROGRAM`, `DEVICE_NAME`, `LOT_ID`, `DEFECT_TYPE`, `DIE_LABEL`, `DIE_ROW`, `DIE_COL`, `X1`, `Y1`, `X2`, `Y2`, `WAFER_X`, `WAFER_Y`, `TEST_MODE`, `SHIFT_CYCLES`, `CAPTURE_CYCLES`, `SCAN_CHAINS`, `TOTAL_PATTERNS`, `START_TIME`, `END_TIME`.

There is no `WAFER_ID` key.

Header values that are the same on every log:

| Field | Value |
|---|---|
| TESTER_NAME | ADVANTEST_V93000 |
| TEST_PROGRAM | ATPG_SCAN_V5 |
| DEVICE_NAME | AI_SOC_5NM |
| TEST_MODE | SCAN_ATSPEED |
| SHIFT_CYCLES | 234 |
| CAPTURE_CYCLES | 2 |
| SCAN_CHAINS | 23 |
| TOTAL_PATTERNS | 200 |

`DEFECT_TYPE` is constant inside a lot and matches the directory suffix, with hyphens written as underscores:

| Directory | LOT_ID | DEFECT_TYPE |
|---|---|---|
| LOT_1_Center | LOT_1 | CENTER |
| LOT_2_Donut | LOT_2 | DONUT |
| LOT_3_Edge-Loc | LOT_3 | EDGE_LOC |
| LOT_4_Edge-Ring | LOT_4 | EDGE_RING |
| LOT_5_Local | LOT_5 | LOCAL |
| LOT_6_Near-Full | LOT_6 | NEAR_FULL |
| LOT_7_Normal | LOT_7 | NORMAL |
| LOT_8_Random | LOT_8 | RANDOM |
| LOT_9_Scratch | LOT_9 | SCRATCH |

Example compare pair, first record of every log:

```text
Pattern name [patterns.pat_scan_1] Site[1] Status[PASS] Cycle[1] Vector[1]
ExpectedStateChar[L] ReceivedStateChar[L]
```

The first slot is always pattern 1, vector 1, cycle 1, status PASS. The expected character on later records varies.

Example FAIL compare from a FAIL-labelled log (`LOT_9_Scratch\DIE_04_FAIL.log` is one such file; this line is the first FAIL compare found in a FAIL-labelled log during the scan):

```text
Pattern name [patterns.pat_scan_4] Site[1] Status[FAIL] Cycle[6000517] Vector[3]
ExpectedStateChar[H] ReceivedStateChar[L]
```

Example FAIL compare from a GOOD-labelled log (`LOT_1_Center\DIE_01_GOOD.log`):

```text
Pattern name [patterns.pat_scan_1] Site[1] Status[FAIL] Cycle[1262] Vector[6]
ExpectedStateChar[L] ReceivedStateChar[H]
```

Completion line, identical on every log:

```text
[message:10:ScanTestLong] Executing test suite done: Main.Scan.ScanTestLong
```

`Site` is `1` on all 58,125,600 compare records. No signal or pin name appears on the compare line.

---

## 4. Pattern structure

**Directly observed** from the compare body, not from `TOTAL_PATTERNS`.

| Fact | Observed value |
|---|---|
| Patterns per log | 200 on every log |
| Pattern token | `patterns.pat_scan_<integer>` |
| Integer range | 1 through 200 |
| Contiguous | yes, no missing ids |
| Duplicate pattern ids | none |
| Order in the file | pattern 1, then 2, then 3, through 200, with no interleaving |
| Nonstandard names | none |

The header field `TOTAL_PATTERNS : 200` agrees with the body count. The body count is the measurement.

---

## 5. Vector structure

**Directly observed**, with one limit called out as unresolved.

The compare line names the field `Vector`. On every pattern of every log the values are the integers 1 through 23. They are contiguous. Each pattern has 23 distinct vector ids and no gaps. Vector id is not the pattern id: each pattern contains all 23 values.

What is known:

- The log's word for this field is `Vector`.
- There are 23 values, 1..23, on every pattern.
- Header `SCAN_CHAINS` is `23` on every log, the same cardinality.

What is not known:

- The compare record does not call the field a scan chain, a channel, or a pin.
- No signal name is stored on the compare record.

**Supported by metadata, not by the compare line.** `generation_config.json` uses `channel_count: 23` and lists signals `IO_0`, `IO_1`, `IO_2`. Those three names do not appear in the logs, so they do not identify the 23 vector values. The sidecar word "channel" is not used here as a physical definition.

**Conclusion.** Treat `Vector` as the log's vector identifier. A numeric match with header `SCAN_CHAINS` is observed. Physical scan-chain identity is **unresolved**.

---

## 6. Compare-record structure

**Directly observed.**

Each compare is two lines: the pattern/site/status/cycle/vector line, then `ExpectedStateChar` / `ReceivedStateChar`.

| Quantity | Observed value | Min | Max | Distinct values across logs |
|---|---|---|---|---|
| Records per vector | 234 | 234 | 234 | 1 |
| Records per pattern | 5,382 | 5,382 | 5,382 | 1 |
| Records per log | 1,076,400 | 1,076,400 | 1,076,400 | 1 |
| Records in the dataset | 58,125,600 | | | |

5,382 = 23 × 234, and 1,076,400 = 200 × 5,382, and 58,125,600 = 54 × 1,076,400. Those products match the counted records. They were not inputs to the scanner.

Header `SHIFT_CYCLES : 234` equals the measured records per vector. Header `CAPTURE_CYCLES : 2` has no separate label on compare records, so shift versus capture cannot be split inside the body. That separation is **unresolved**.

---

## 7. Cycle structure

**Derived analytically** from the compare bodies.

On every log:

- Inside one vector, each cycle is the previous cycle plus 1. The count of records equals `max(cycle) - min(cycle) + 1`. No gaps and no internal duplicates.
- Inside one pattern, vector `v+1` starts at the cycle immediately after vector `v` ends.
- The first compare of pattern 1 is cycle 1.
- The first cycle of pattern `p+1` minus the first cycle of pattern `p` is 2,000,016 on every consecutive pair of every log. One stride only.
- Cycle numbers do not repeat inside a log. Each cycle value identifies one compare record in that file. The same cycle numbers recur across different logs.

Closed form, which reproduces those observations:

```text
cycle(pattern_id, vector_id, offset) =
    (pattern_id - 1) * 2000016
    + (vector_id - 1) * 234
    + offset
```

`offset` is 1..234 within that vector. `pattern_id` is 1..200. `vector_id` is 1..23.

A direct read of the last compare line of `LOT_1_Center\DIE_01_GOOD.log` is cycle 398008566, vector 23, pattern 200. That equals `(200-1)*2000016 + 23*234`.

`generation_config.json` also contains `cycle_stride: 2000016`. That sidecar agrees with the stride measured from the logs. The formula above was inferred from the logs, not copied from the sidecar.

---

## 8. Physical identity structure

**Directly observed.** The contract's sketch `(lot_id, wafer_id, die_id)` cannot be filled as written: no wafer id exists.

Fields that do exist:

| Source | Field | Repeats across logs? |
|---|---|---|
| Directory | `LOT_1_Center` and the other eight names | one directory per lot |
| Header | `LOT_ID` (`LOT_1` … `LOT_9`) | shared by the six logs in that lot |
| Filename | `DIE_01` … `DIE_06` | the same six names occur in every lot |
| Filename suffix | `GOOD` or `FAIL` | see section 12 |
| Header | `DIE_LABEL` | `good_die_1..3`, `fail_die_1..3`, repeated in every lot |
| Header | `DIE_ROW`, `DIE_COL` | not globally unique |
| Header | `WAFER_X`, `WAFER_Y` | coordinates, not a wafer id; not globally unique |
| Header | `X1`, `Y1`, `X2`, `Y2` | corner coordinates |

Filename and `DIE_LABEL` pair the same way in every lot:

| File | DIE_LABEL |
|---|---|
| DIE_01_GOOD.log | good_die_1 |
| DIE_02_GOOD.log | good_die_2 |
| DIE_03_GOOD.log | good_die_3 |
| DIE_04_FAIL.log | fail_die_1 |
| DIE_05_FAIL.log | fail_die_2 |
| DIE_06_FAIL.log | fail_die_3 |

Uniqueness, tested on all 54 logs:

| Key | Unique? |
|---|---|
| `DIE_nn` alone | no |
| filename stem alone (`DIE_01_GOOD`) | no |
| `DIE_LABEL` alone | no |
| `WAFER_X`, `WAFER_Y` alone | no |
| `DIE_ROW`, `DIE_COL` alone | no |
| header `LOT_ID` + `DIE_LABEL` | yes |
| header `LOT_ID` + `DIE_nn` | yes |
| lot directory + filename | yes |
| header `LOT_ID` + row + column | yes |
| header `LOT_ID` + wafer x/y + `DIE_LABEL` | yes |

One coordinate collision crosses lots. Both of these logs have `WAFER_X=31`, `WAFER_Y=150`, `DIE_ROW=37`, `DIE_COL=7`:

- `LOT_6_Near-Full\DIE_03_GOOD.log`
- `LOT_8_Random\DIE_06_FAIL.log`

So coordinates are not an identity by themselves. They are unique once the lot is included.

**Identity to use later:** header `LOT_ID` together with header `DIE_LABEL`, which matches lot directory plus filename. Do not key a die by `DIE_01` or `good_die_1` alone. Do not invent a wafer id.

---

## 9. PASS/FAIL semantics

**Derived analytically** from all 58,125,600 compare records. Zero exceptions.

| Status | Expected vs received | Records |
|---|---|---|
| PASS | equal | 58,032,819 |
| FAIL | different | 92,781 |
| PASS | different | 0 |
| FAIL | equal | 0 |
| any other status | | 0 |

Compare-level rule:

```text
Status[PASS]  iff  ExpectedStateChar == ReceivedStateChar
Status[FAIL]  iff  ExpectedStateChar != ReceivedStateChar
```

State characters on both sides are only `H` and `L` (section 11). Site plays no role in the status: it is always 1.

There is no separate pattern-level PASS/FAIL line. A pattern result is a rollup of its compare records.

---

## 10. Pattern-failure definition

**Derived analytically.** This is the rollup the records support. It is not taken from filenames or from `ground_truth.json`.

```text
A pattern contains a failure
    iff at least one of its compare records has Status[FAIL]
```

On this dataset that set is identical to the set of patterns with at least one expected/received mismatch, because status and mismatch never disagree.

Under that definition the counts are uniform:

| Filename class | Logs | Patterns with at least one FAIL compare | Patterns with none |
|---|---|---|---|
| `*_GOOD.log` | 27 | 200 of 200 | 0 |
| `*_FAIL.log` | 27 | 35 of 200 | 165 |

FAIL compare records by filename class: 29,119 in GOOD-labelled logs, 63,662 in FAIL-labelled logs.

The log does not state a second rule (majority, threshold, or "ignore sparse mismatches"). Those would be new definitions. They are not adopted here.

**Unresolved for the ML target, not for the observation.** The any-FAIL rollup is a faithful pattern observation, and it marks every pattern on every GOOD-labelled die as containing a failure. A later phase must say, explicitly, whether the supervised target is that observation or a narrower event. This discovery does not make that choice, and it does not substitute the filename or the sidecar pattern list.

---

## 11. X / don't-care findings

**Directly observed.**

Across every expected and received token:

| Token | Count |
|---|---|
| H | 58,125,593 |
| L | 58,125,607 |
| X or x | 0 |

No `IGNORE` status. No other state token. No other don't-care spelling was present in the compare lines.

`H` and `L` counts sum to `2 × 58,125,600`, which is both sides of every compare.

The logs do not say that a preprocessor removed `X`. Absence is what was scanned. The reason they are absent is **unresolved**. Discovery did not add, delete, or rewrite any state.

---

## 12. GOOD/FAIL label interpretation

**Directly observed.**

GOOD/FAIL filename label is a file-name class. It is repeated by header `DIE_LABEL` (`good_die_*` / `fail_die_*`). It is not a compare result and it is not the pattern-failure observation in section 10.

Evidence:

- The class is carried by the filename and by `DIE_LABEL`, not by a pattern-result field.
- Every GOOD-labelled log still contains `Status[FAIL]` compares (29,119 of them).
- Under the compare rollup, every one of the 200 patterns in every GOOD-labelled log contains at least one FAIL compare.
- Every FAIL-labelled log has FAIL compares on 35 patterns, not on all 200.

So the filename is coarser than the compare stream. It must not be used as the ML target. A model that needs a pattern label has to use the compare rollup, or a later rule that is written down as a departure from that rollup.

---

## 13. Sidecar-file assessment

Sidecars were opened after the scan. Agreement is recorded. It does not make the sidecar the source of truth.

### `manifest.json`

**Supported by metadata.** Generator summary (`dataset_name: scan_log_dataset_v2`, `generator_version: 2.0`). Its stated lot count, log count, patterns per die, and total compare count match the raw-log measurements. It calls the vector cardinality `channel_count`. That naming is the sidecar's, not the compare line's.

Use: provenance only. Exclude from ML features. The raw logs already contain the counts.

### `generation_config.json`

**Supported by metadata.** Generator settings, including a failure recipe (`source_fail_channels`, `lot_fail_modes`, rates). `cycle_stride` matches the stride derived from the logs. `signals` is `IO_0`, `IO_1`, `IO_2`, which is not what the compare records contain.

Use: provenance only. Exclude from ML features. The failure recipe would leak intended failing vectors into the model.

### `ground_truth.json`

**Supported by metadata.** Per lot and per `DIE_01`…`DIE_06` it stores `quality` and, for FAIL-quality dies, `failed_patterns`.

Cross-check against the raw rollup:

- All 54 sidecar dies match exactly one log.
- 27 dies have no `failed_patterns` list. Those are the GOOD-labelled logs.
- Where `failed_patterns` is present, the list equals the patterns that contain `Status[FAIL]`. Mismatches: 0.
- The sidecar therefore records the 35-pattern set on FAIL-labelled dies and does not record the FAIL compares inside GOOD-labelled logs.

Use: a check against the FAIL-labelled pattern lists only. Exclude from ML features. It is an answer list for those dies. It is not a substitute for the compare stream.

### Processed tables and `reports\phase1_validation.*`

**Derived analytically** by earlier code in this repository, from the same logs. `pattern_level.csv` has 10,800 rows (54 × 200). For every die, its row count equals the scanned pattern count, and its `pattern_failed` count equals the number of patterns with at least one `Status[FAIL]`. Mismatches against this scan: 0.

That agreement does not promote the CSV to raw evidence. This phase did not rewrite those files. Their `pattern_failed` column is the section 10 observation, including the 200-of-200 result on GOOD-labelled dies. It is still an after-the-fact observation and must not be used as a feature for the same die and pattern.

---

## 14. Dataset statistics

All figures below were measured from the 54 raw logs.

| Statistic | Value |
|---|---|
| Lots | 9 |
| Logs / dies | 54 |
| Filename labels | 27 GOOD, 27 FAIL |
| Patterns per log | 200 (ids 1..200) |
| Vector ids per pattern | 23 (ids 1..23) |
| Compare records per vector | 234 |
| Compare records per pattern | 5,382 |
| Compare records per log | 1,076,400 |
| Compare records in total | 58,125,600 |
| State values | H, L only |
| Status values | PASS, FAIL only |
| PASS compares | 58,032,819 |
| FAIL compares | 92,781 |
| Status/mismatch disagreements | 0 |
| Duplicate slots or duplicate cycles inside a log | 0 |
| Cycle stride between consecutive pattern ids | 2,000,016 |
| Patterns with a FAIL compare, GOOD-labelled logs | 200 on every such log |
| Patterns with a FAIL compare, FAIL-labelled logs | 35 on every such log |
| Parse failures | 0 |

---

## 15. Candidate leakage-safe split strategies

**Not finalized.** The split is a later decision. These candidates follow the hierarchy that is actually present.

Available groups:

- **Lot** — header `LOT_ID` and the lot directory. Six dies share a lot. Nine lots exist.
- **Wafer** — no wafer id. Coordinates are not a wafer key, and one coordinate pair is shared by two lots.
- **Die** — one log per die. A die is unique only with its lot.

| Candidate | Supported now? | Why |
|---|---|---|
| Leave-one-lot-out | yes | A new lot is a real grouping in the files, and lot + die label is unique. |
| Leave-one-wafer-out | no | No wafer id. Building one from coordinates would invent a group. |
| Leave-one-die-out | yes | Each file is one die. Dies in the same lot can still share lot-level behavior, so this split is weaker than a lot holdout if the claim is "a new lot." |

Row-wise shuffling of die × pattern records is not a candidate. It would place the same die on both sides of the split.

Whichever split is chosen later, historical rates for a die must exclude that die, and the initial ranking must not see that die's pattern results. `ground_truth.json`, `generation_config.json`, and full-sample frequency tables are excluded from features.

---

## 16. Open questions that remain unresolved

1. Whether `Vector` is a physical scan chain. Cardinality matches header `SCAN_CHAINS`. The compare line does not say so.
2. Which cycles, if any, are the header's two capture cycles. The body does not label them.
3. Whether `START_TIME` / `END_TIME` are tester clocks or generated strings. They are present and were not interpreted.
4. Why `X` is absent. It is absent. The files do not describe a removal step.
5. Which pattern-level event is the supervised target. The any-FAIL observation is defined in section 10. Using it as the training label marks all 200 patterns on GOOD-labelled dies. Narrowing that label is a modeling decision, not a log fact.
6. The train/test split. Leave-one-lot-out and leave-one-die-out are possible. Leave-one-wafer-out is not. No split is selected.

---

## 17. Explicit assumptions

1. A compare record is the two-line pair described above. Every supplied log matched that pair; lines that did not would have been counted as errors. None were.
2. The pattern integer is the trailing number of `patterns.pat_scan_<n>`. Every pattern name had that shape.
3. "Contains a failure" for a pattern means at least one `Status[FAIL]` compare. The log does not print a pattern summary line, so this rollup is an analytical definition justified by the compare rule, not a second field copied from the file.
4. The junction target is the same bytes as `data\raw\logs_by_sv`. Discovery did not compare the two paths byte for byte beyond reading through the junction.
5. No assumption was taken from the contract's illustrative examples, from `configs\dataset.yaml`, or from the processed CSV. Where those sources agree with the measurements, section 13 says so after the fact.

---

## What this phase did not do

No model was trained. No features were built. No patterns were ranked. No adaptive loop, dashboard, or API was added. Raw logs were not edited or regenerated.
