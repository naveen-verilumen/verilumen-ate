# Dataset schema

Source files: `data/raw/memories.csv`, `data/raw/die_results.csv`, `data/raw/fail_events.csv`.

These are copies of the synthetic tables described in the parent discovery report. Units below are the units implied by the column names and the dataset generator. There is no separate calibration record.

Counts below are the discovery expectations used as validation checks. The API reports the count it computes from the file.

## memories.csv

One row is one memory instance on a single generated SoC. Primary key: `mem_id`.

Expected size: 1,200 rows, 19 columns.

| Column | Role |
|---|---|
| mem_id | Identifier |
| mem_type | SRAM_SP, SRAM_DP, RF_2P, ROM |
| bitcell | HD, HC, or ROM |
| words, width_bits, total_bits | Geometry. `total_bits = words * width_bits` |
| ports | 1 or 2 |
| test_clock_mhz | Test clock, MHz |
| test_power_mw | Modeled test power, mW |
| x_mm, y_mm | Floorplan millimetres. Not wafer coordinates |
| power_domain | Domain label. No power limit is stored |
| irdrop_zone | Zone label. No zone limit is stored |
| controller_id | Fixed controller assignment |
| has_repair, spare_rows, spare_cols | Design redundancy, not a die result |
| march_ss_cycles | `22 * words * 2 * ports` |
| march_ss_time_us | `march_ss_cycles / test_clock_mhz`, microseconds |

## die_results.csv

One row is one die. Primary key: `die_id`. Physical key: `(wafer_id, die_x, die_y)`. `(lot_id, die_x, die_y)` is not unique, because the site repeats on every wafer of the lot.

Expected size: 76,080 rows, 26 columns. 20 lots, 240 wafers, 317 dies on each wafer.

| Column | Role |
|---|---|
| die_id, lot_id, wafer_id | Identifiers. `wafer_id` embeds the lot |
| die_x, die_y, radial_pos | Wafer map. `radial_pos` is 0 at the centre and 1 at the edge |
| ro_speed_mhz, leakage_na, iddq_ua, bitcell_vmin_mv | Synthetic parametrics |
| scan_pass | Scan outcome |
| march_failing_mems | Count of memories treated as failing full March |
| early_mats_fails | Shorter MATS+ count. Not larger than `march_failing_mems` |
| repaired_rows, repaired_cols | Die-level repair counts. Not per-memory, and not an approved pre-test feature |
| neighbor_fail_cnt | Neighbouring dice on the same wafer with an early fail or scan fail |
| retention_fail, dynamic_fault_fail, vmin_corner_only_fail, unrepairable | Synthetic ground-truth flags |
| final_bin | One label chosen by priority. Concurrent flags stay on their own columns |
| t_march_ms, t_retention_ms, t_repair_ms, t_setup_readout_ms | Formula-generated baseline components, milliseconds |
| t_total_baseline_ms | Sum of those four components |

`t_repair_ms` matches `60 + 30 * (march_failing_mems > 0) + 6 * min(march_failing_mems, 5)`.

## fail_events.csv

One row is one synthetic fault event. It is not a fail bitmap, a failing address, or a March element trace.

Foreign keys: `die_id` → `die_results.die_id`, `mem_id` → `memories.mem_id`. `(die_id, mem_id)` is not unique. Repeated pairs are kept.

Expected size: 10,467 rows, 13 columns.

| Column | Role |
|---|---|
| die_id, mem_id | Foreign keys |
| mem_type, bitcell | Copied from the inventory |
| fault_type | SAF, TF, ADF, CFid, CFin, RDF, DRDF, WDF. March RAW is absent |
| cheapest_detecting_algo | Detecting algorithm with the smallest documented N |
| detect_background, detect_corner | Attributes of the event |
| det_MATSplus, det_MarchCm, det_MarchCm_RD, det_MarchLR, det_MarchSS | Algorithm-level detection flags |

`det_MarchCm` is March C-. The hyphen was removed when the column was named. `det_MarchSS` is true on every row because the generator sets it true.

Documented operation counts, from the generator and not stored as columns: MATS+ 5N, March C- 10N, March LR 14N, March C- plus read-disturb 15N, March SS 22N.

## Relationships

```
memories.mem_id  ←  fail_events.mem_id
die_results.die_id  ←  fail_events.die_id
die_results.wafer_id  embeds  lot_id
```

There is no session table, no per-memory pass/fail for a passing die, and no join between memory floorplan millimetres and wafer die coordinates.

Retention and Vmin-corner flags do not always have a fail-event row. The event count for a die follows `march_failing_mems`, plus one extra row when `dynamic_fault_fail` is true.
