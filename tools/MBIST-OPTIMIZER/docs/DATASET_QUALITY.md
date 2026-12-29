# Dataset quality

The live report is `GET /api/dataset/validation`. It reads `data/raw` on each process and does not trust a saved number. This note records what those checks mean and the limitations an engineer must keep visible.

The source CSVs are not modified. Repeated die-memory events are not deleted or merged.

## What the checks cover

- File presence, parse errors, row counts, and column names against the discovery schema.
- Missing cells and fully duplicated rows.
- `mem_id` and `die_id` uniqueness.
- Uniqueness of `(wafer_id, die_x, die_y)`.
- Foreign keys from fault events to dies and memories.
- Agreement of `mem_type` and `bitcell` on an event with the inventory.
- Repeated `(die_id, mem_id)` keys. These are a warning. The rows stay in the file.
- `det_MarchSS` being true on every event.
- Absence of March RAW in `fault_type`.
- Correlation of `leakage_na` and `iddq_ua`.
- Retention and Vmin-corner dies that have no fault event.
- `early_mats_fails` never exceeding `march_failing_mems`.
- March SS cycle and time formulas.
- `t_repair_ms` matching the fail-count formula. A match is reported as a warning, because the column is derived rather than measured.
- `t_total_baseline_ms` equaling the four components.
- `final_bin` following the priority rule.
- The gap between the serial sum of `march_ss_time_us` and the mean of `t_march_ms`.
- Lot count, wafer count, and a single dies-per-wafer value.

A failure means the file disagrees with an integrity rule. A warning means the file is internally consistent and still cannot support a production conclusion.

## Limitations that stay in the product

1. The data is synthetic. It is not ATE production data.
2. `det_MarchSS` cannot independently validate March SS coverage.
3. Fault events are not bitmaps, addresses, or March element traces.
4. March RAW is not in the event table.
5. Repeated die-memory pairs exist, including a repeated SAF event, and are retained.
6. Retention and Vmin-corner labels do not always have event rows.
7. `leakage_na` and `iddq_ua` move together while their names imply different units.
8. `repaired_rows` and `repaired_cols` are not approved pre-test features.
9. Die baseline times are formula-generated.
10. Inventory March SS time and die-level March time are different quantities.

`final_bin` hides concurrent flags. `PASS_REPAIRED` means the March fail count was positive after higher-priority flags were false. It does not mean a spare was used.

No power cap, IR-drop limit, tester identity, timestamp, retest flag, or downstream return label is in the files.
