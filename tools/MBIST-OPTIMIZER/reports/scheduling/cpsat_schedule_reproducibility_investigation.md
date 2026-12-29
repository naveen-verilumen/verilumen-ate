# CP-SAT schedule reproducibility investigation

Date: 2026-12-11

Status: investigation only. No scheduler, heuristic, constraint, objective, or dashboard code was changed.

## Question

Repeated calls to the production CP-SAT scheduler return different execution timelines for the same inputs. This report records ten identical runs, the solver settings that produced them, and whether those timelines differ in quality or only in which optimal packing was returned.

## Configuration held fixed

Every run called the unmodified function `run_cpsat_schedule` in `backend/app/techniques/scheduling/pmic_engine.py`.

| Input | Value |
| --- | --- |
| Entry | `run_cpsat_schedule(inventory, scenario, timeout_s=10.0)` |
| Scenario | `sensitivity_moderate` |
| Global power cap | 11.0 mW |
| Domain caps | VDD_CORE 50.0 mW, VDD_AON 25.0 mW, VDD_IO_ANA 35.0 mW |
| Controller exclusivity | enabled (`C <= 1` per session) |
| Max session slots | 24 |
| Inventory | one load of the PMIC inventory, reused for all 10 runs |
| Inventory size | 24 memories |
| Inventory order | stable `mergesort` by `mem_id` (`inventory.py`) |
| Memory durations | `march_ss_time_us` from that inventory |
| Memory power | `test_power_mw` from that inventory |
| Controller of each memory | `controller_id` from that inventory |
| Objective | `model.Minimize(sum(dur))` |
| Time limit | 10.0 s (`max_time_in_seconds`) |
| Runs | 10 sequential calls, no model edits between calls |

Inventory order on every run:

`MEM_ADC_FIFO0`, `MEM_ADC_FIFO1`, `MEM_ADC_FIFO2`, `MEM_ADC_FIFO3`, `MEM_COMM_BUF0`, `MEM_COMM_BUF1`, `MEM_COMM_BUF2`, `MEM_COMM_BUF3`, `MEM_SEQ_P0`, `MEM_SEQ_P1`, `MEM_SEQ_P2`, `MEM_SEQ_P3`, `MEM_SRAM_B0`, `MEM_SRAM_B1`, `MEM_SRAM_B2`, `MEM_SRAM_B3`, `MEM_SRAM_B4`, `MEM_SRAM_B5`, `MEM_SRAM_B6`, `MEM_SRAM_B7`, `MEM_TRIM_RF0`, `MEM_TRIM_RF1`, `MEM_TRIM_RF2`, `MEM_TRIM_RF3`.

This is the moderate 11.0 mW case. Dashboard custom 11.00 mW uses the same global cap and the same 50 / 25 / 35 mW domain caps. The model does not depend on the scenario label.

Times below are modeled scheduler fields (`duration_us / 1000`, session duration = max member duration, makespan = sum of sequential session durations). They are not measured tester times.

## How solver bounds were recorded

`run_cpsat_schedule` returns status, makespan, sessions, peak power, and validation. It does not return the objective value, best bound, or gap. A temporary process outside the repository wrapped `CpSolver.Solve` and read those fields from the solver object after each solve. That wrapper was not added to the repository, and `pmic_engine.py` was not edited.

## CP-SAT configuration

Values the implementation assigns, in `run_cpsat_schedule`:

```663:669:backend/app/techniques/scheduling/pmic_engine.py
    # Objective: Minimize total synchronized makespan
    model.Minimize(sum(dur))

    # Solver invocation
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(timeout_s)
    solver.parameters.num_search_workers = 4
```

Observed on the solver object for every run:

| Parameter | Observed | Set by this implementation |
| --- | --- | --- |
| `random_seed` | 1 | No. Protobuf default. The function never assigns it. |
| `num_search_workers` | 4 | Yes. |
| `num_workers` | 0 | No. Unused. Search width is `num_search_workers`. |
| `max_time_in_seconds` | 10.0 | Yes. Matches `timeout_s`. |
| `max_deterministic_time` | unset (read back as infinity) | No. Deterministic time limit is not configured. |
| `randomize_search` | false | No. |
| `interleave_search` | false | No. |
| `search_branching` | 0 (automatic) | No. Protobuf default. |
| `linearization_level` | 1 | No. Protobuf default. |
| `log_search_progress` | false | No. |

Symmetry breaking in the model is only `dur[s] >= dur[s + 1]`. That removes session-order permutations of the same duration profile. It does not choose which memories share a session.

`TIME_SCALE` is 100, applied to durations in microseconds. The objective value 2433024 is `24.33024 ms` expressed as scaled microseconds: `24330.24 µs * 100`.

## Run results

All 10 schedules passed `validate_schedule` (`validation.is_valid = true`).

| Run | Status | Objective (scaled) | Best bound | Gap | Sessions | Makespan (ms) | Peak (mW) | Solver wall (s) | Conflicts | Branches |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | OPTIMAL | 2433024 | 2433024 | 0 | 10 | 24.33024 | 10.5 | 0.6417 | 3093 | 23422 |
| 2 | OPTIMAL | 2433024 | 2433024 | 0 | 10 | 24.33024 | 10.5 | 0.3890 | 1557 | 17067 |
| 3 | OPTIMAL | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.5 | 0.3211 | 1267 | 13916 |
| 4 | OPTIMAL | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.5 | 0.7524 | 4127 | 30868 |
| 5 | OPTIMAL | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.5 | 0.4065 | 1807 | 19585 |
| 6 | OPTIMAL | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.8 | 0.2980 | 1172 | 13129 |
| 7 | OPTIMAL | 2433024 | 2433024 | 0 | 10 | 24.33024 | 10.5 | 0.3431 | 1676 | 16117 |
| 8 | OPTIMAL | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.5 | 0.5023 | 2342 | 18710 |
| 9 | OPTIMAL | 2433024 | 2433024 | 0 | 10 | 24.33024 | 10.5 | 0.5191 | 2431 | 16066 |
| 10 | OPTIMAL | 2433024 | 2433024 | 0 | 10 | 24.33024 | 10.5 | 0.5121 | 13964 | 72753 |

Wrapper-inclusive `optimization_runtime_s` was 0.662, 0.411, 0.334, 0.765, 0.419, 0.310, 0.357, 0.515, 0.535, and 0.527 seconds. Every solve finished far inside the 10 s limit.

Quality is the same on the objective the model optimizes. Ten distinct groupings share one proven optimal makespan. Peak power and session count are not in the objective, so 10.5 mW versus 10.8 mW, and 9 sessions versus 10 sessions, are both optimal for makespan.

## Schedule comparison

### What stayed the same

- Objective value, best bound, gap, and status.
- Makespan: 24.33024 ms on every run.
- Memory-to-controller assignment. Controllers are inventory attributes, not solver decisions. `CTRL_SRAM_0` owns `MEM_SRAM_B0`–`B3`. `CTRL_SRAM_1` owns `MEM_SRAM_B4`–`B7`. `CTRL_ANA_0` owns the ADC FIFO and COMM BUF memories. `CTRL_SEQ_0` owns the SEQ and TRIM memories. That mapping was identical on all 10 runs.
- Numeric controller utilization. Each memory runs once, sessions are sequential, and controller exclusivity prevents overlap, so busy time is the sum of that controller's fixed durations. With the same makespan, utilization does not move:

| Controller | Busy (ms) | Idle (ms) | Utilization |
| --- | --- | --- | --- |
| CTRL_ANA_0 | 12.61568 | 11.71456 | 51.851852% |
| CTRL_SEQ_0 | 5.40672 | 18.92352 | 22.222222% |
| CTRL_SRAM_0 | 14.41792 | 9.91232 | 59.259259% |
| CTRL_SRAM_1 | 14.41792 | 9.91232 | 59.259259% |

- The first six session boundaries. Symmetry breaking places the six SRAM-length sessions first. Each is 3.60448 ms, so those boundaries are 0, 3.60448, 7.20896, 10.81344, 14.41792, 18.02240, and 21.62688 ms on every run.

### What changed

- Which memories share each session. All 10 signatures are distinct.
- The order each controller executes its memories.
- Session count: 9 on runs 3, 4, 5, 6, and 8; 10 on runs 1, 2, 7, 9, and 10.
- Peak global power: 10.5 mW on nine runs; 10.8 mW on run 6. Both are under the 11.0 mW cap.
- The tail after 21.62688 ms. Nine-session runs use three sessions of 0.90112 ms. Ten-session runs use two sessions of 0.90112 ms and two sessions of 0.45056 ms. Both tails sum to 2.70336 ms, so the makespan matches.

Search effort also changed (conflicts from 1172 to 13964, branches from 13129 to 72753). That is separate from solution quality: every search still closed the bound.

### Run 1 — 10 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 7.9 | MEM_ADC_FIFO3, MEM_SRAM_B1, MEM_TRIM_RF3 |
| 2 | 3.60448–7.20896 | 7.9 | MEM_ADC_FIFO2, MEM_SRAM_B5, MEM_TRIM_RF1 |
| 3 | 7.20896–10.81344 | 10.5 | MEM_COMM_BUF2, MEM_SRAM_B0, MEM_SRAM_B7 |
| 4 | 10.81344–14.41792 | 10.5 | MEM_COMM_BUF1, MEM_SRAM_B2, MEM_SRAM_B6 |
| 5 | 14.41792–18.02240 | 8.5 | MEM_ADC_FIFO1, MEM_SEQ_P1, MEM_SRAM_B3 |
| 6 | 18.02240–21.62688 | 8.5 | MEM_ADC_FIFO0, MEM_SEQ_P3, MEM_SRAM_B4 |
| 7 | 21.62688–22.52800 | 3.3 | MEM_COMM_BUF0, MEM_SEQ_P2 |
| 8 | 22.52800–23.42912 | 3.3 | MEM_COMM_BUF3, MEM_SEQ_P0 |
| 9 | 23.42912–23.87968 | 1.2 | MEM_TRIM_RF0 |
| 10 | 23.87968–24.33024 | 1.2 | MEM_TRIM_RF2 |

### Run 2 — 10 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 10.5 | MEM_COMM_BUF0, MEM_SRAM_B3, MEM_SRAM_B4 |
| 2 | 3.60448–7.20896 | 10.5 | MEM_COMM_BUF1, MEM_SRAM_B2, MEM_SRAM_B6 |
| 3 | 7.20896–10.81344 | 7.9 | MEM_ADC_FIFO1, MEM_SRAM_B0, MEM_TRIM_RF1 |
| 4 | 10.81344–14.41792 | 8.5 | MEM_ADC_FIFO2, MEM_SEQ_P0, MEM_SRAM_B1 |
| 5 | 14.41792–18.02240 | 8.5 | MEM_ADC_FIFO0, MEM_SEQ_P3, MEM_SRAM_B7 |
| 6 | 18.02240–21.62688 | 8.5 | MEM_ADC_FIFO3, MEM_SEQ_P1, MEM_SRAM_B5 |
| 7 | 21.62688–22.52800 | 2.7 | MEM_COMM_BUF2, MEM_TRIM_RF0 |
| 8 | 22.52800–23.42912 | 3.3 | MEM_COMM_BUF3, MEM_SEQ_P2 |
| 9 | 23.42912–23.87968 | 1.2 | MEM_TRIM_RF3 |
| 10 | 23.87968–24.33024 | 1.2 | MEM_TRIM_RF2 |

### Run 3 — 9 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 8.5 | MEM_ADC_FIFO2, MEM_SEQ_P3, MEM_SRAM_B7 |
| 2 | 3.60448–7.20896 | 7.9 | MEM_ADC_FIFO0, MEM_SRAM_B5, MEM_TRIM_RF2 |
| 3 | 7.20896–10.81344 | 7.9 | MEM_ADC_FIFO1, MEM_SRAM_B0, MEM_TRIM_RF1 |
| 4 | 10.81344–14.41792 | 10.2 | MEM_SRAM_B2, MEM_SRAM_B6, MEM_TRIM_RF0 |
| 5 | 14.41792–18.02240 | 8.5 | MEM_ADC_FIFO3, MEM_SEQ_P1, MEM_SRAM_B3 |
| 6 | 18.02240–21.62688 | 10.5 | MEM_COMM_BUF0, MEM_SRAM_B1, MEM_SRAM_B4 |
| 7 | 21.62688–22.52800 | 2.7 | MEM_COMM_BUF3, MEM_TRIM_RF3 |
| 8 | 22.52800–23.42912 | 3.3 | MEM_COMM_BUF2, MEM_SEQ_P2 |
| 9 | 23.42912–24.33024 | 3.3 | MEM_COMM_BUF1, MEM_SEQ_P0 |

### Run 4 — 9 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 8.5 | MEM_ADC_FIFO3, MEM_SEQ_P3, MEM_SRAM_B1 |
| 2 | 3.60448–7.20896 | 8.5 | MEM_ADC_FIFO2, MEM_SEQ_P2, MEM_SRAM_B2 |
| 3 | 7.20896–10.81344 | 10.5 | MEM_COMM_BUF0, MEM_SRAM_B0, MEM_SRAM_B4 |
| 4 | 10.81344–14.41792 | 10.2 | MEM_SRAM_B3, MEM_SRAM_B6, MEM_TRIM_RF1 |
| 5 | 14.41792–18.02240 | 7.9 | MEM_ADC_FIFO1, MEM_SRAM_B7, MEM_TRIM_RF2 |
| 6 | 18.02240–21.62688 | 7.9 | MEM_ADC_FIFO0, MEM_SRAM_B5, MEM_TRIM_RF3 |
| 7 | 21.62688–22.52800 | 3.3 | MEM_COMM_BUF2, MEM_SEQ_P1 |
| 8 | 22.52800–23.42912 | 2.7 | MEM_COMM_BUF3, MEM_TRIM_RF0 |
| 9 | 23.42912–24.33024 | 3.3 | MEM_COMM_BUF1, MEM_SEQ_P0 |

### Run 5 — 9 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 8.5 | MEM_ADC_FIFO2, MEM_SEQ_P2, MEM_SRAM_B1 |
| 2 | 3.60448–7.20896 | 8.5 | MEM_ADC_FIFO3, MEM_SEQ_P1, MEM_SRAM_B5 |
| 3 | 7.20896–10.81344 | 7.9 | MEM_ADC_FIFO0, MEM_SRAM_B7, MEM_TRIM_RF1 |
| 4 | 10.81344–14.41792 | 10.5 | MEM_COMM_BUF0, MEM_SRAM_B2, MEM_SRAM_B6 |
| 5 | 14.41792–18.02240 | 7.9 | MEM_ADC_FIFO1, MEM_SRAM_B3, MEM_TRIM_RF0 |
| 6 | 18.02240–21.62688 | 10.2 | MEM_SRAM_B0, MEM_SRAM_B4, MEM_TRIM_RF3 |
| 7 | 21.62688–22.52800 | 3.3 | MEM_COMM_BUF1, MEM_SEQ_P3 |
| 8 | 22.52800–23.42912 | 3.3 | MEM_COMM_BUF2, MEM_SEQ_P0 |
| 9 | 23.42912–24.33024 | 2.7 | MEM_COMM_BUF3, MEM_TRIM_RF2 |

### Run 6 — 9 sessions, peak 10.8 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 10.5 | MEM_COMM_BUF0, MEM_SRAM_B2, MEM_SRAM_B4 |
| 2 | 3.60448–7.20896 | 7.9 | MEM_ADC_FIFO2, MEM_SRAM_B7, MEM_TRIM_RF2 |
| 3 | 7.20896–10.81344 | 7.9 | MEM_ADC_FIFO0, MEM_SRAM_B1, MEM_TRIM_RF1 |
| 4 | 10.81344–14.41792 | 7.9 | MEM_ADC_FIFO1, MEM_SRAM_B6, MEM_TRIM_RF3 |
| 5 | 14.41792–18.02240 | 7.9 | MEM_ADC_FIFO3, MEM_SRAM_B3, MEM_TRIM_RF0 |
| 6 | 18.02240–21.62688 | 10.8 | MEM_SEQ_P1, MEM_SRAM_B0, MEM_SRAM_B5 |
| 7 | 21.62688–22.52800 | 3.3 | MEM_COMM_BUF1, MEM_SEQ_P3 |
| 8 | 22.52800–23.42912 | 3.3 | MEM_COMM_BUF2, MEM_SEQ_P0 |
| 9 | 23.42912–24.33024 | 3.3 | MEM_COMM_BUF3, MEM_SEQ_P2 |

### Run 7 — 10 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 8.5 | MEM_ADC_FIFO2, MEM_SEQ_P2, MEM_SRAM_B0 |
| 2 | 3.60448–7.20896 | 8.5 | MEM_ADC_FIFO1, MEM_SEQ_P3, MEM_SRAM_B2 |
| 3 | 7.20896–10.81344 | 7.9 | MEM_ADC_FIFO0, MEM_SRAM_B4, MEM_TRIM_RF0 |
| 4 | 10.81344–14.41792 | 10.5 | MEM_COMM_BUF3, MEM_SRAM_B1, MEM_SRAM_B6 |
| 5 | 14.41792–18.02240 | 10.5 | MEM_COMM_BUF0, MEM_SRAM_B3, MEM_SRAM_B7 |
| 6 | 18.02240–21.62688 | 8.5 | MEM_ADC_FIFO3, MEM_SEQ_P1, MEM_SRAM_B5 |
| 7 | 21.62688–22.52800 | 3.3 | MEM_COMM_BUF1, MEM_SEQ_P0 |
| 8 | 22.52800–23.42912 | 2.7 | MEM_COMM_BUF2, MEM_TRIM_RF1 |
| 9 | 23.42912–23.87968 | 1.2 | MEM_TRIM_RF2 |
| 10 | 23.87968–24.33024 | 1.2 | MEM_TRIM_RF3 |

### Run 8 — 9 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 8.5 | MEM_ADC_FIFO1, MEM_SEQ_P0, MEM_SRAM_B2 |
| 2 | 3.60448–7.20896 | 7.9 | MEM_ADC_FIFO2, MEM_SRAM_B7, MEM_TRIM_RF2 |
| 3 | 7.20896–10.81344 | 7.9 | MEM_ADC_FIFO3, MEM_SRAM_B5, MEM_TRIM_RF1 |
| 4 | 10.81344–14.41792 | 10.2 | MEM_SRAM_B1, MEM_SRAM_B6, MEM_TRIM_RF3 |
| 5 | 14.41792–18.02240 | 8.5 | MEM_ADC_FIFO0, MEM_SEQ_P1, MEM_SRAM_B3 |
| 6 | 18.02240–21.62688 | 10.5 | MEM_COMM_BUF2, MEM_SRAM_B0, MEM_SRAM_B4 |
| 7 | 21.62688–22.52800 | 3.3 | MEM_COMM_BUF1, MEM_SEQ_P2 |
| 8 | 22.52800–23.42912 | 2.7 | MEM_COMM_BUF0, MEM_TRIM_RF0 |
| 9 | 23.42912–24.33024 | 3.3 | MEM_COMM_BUF3, MEM_SEQ_P3 |

### Run 9 — 10 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 10.5 | MEM_COMM_BUF1, MEM_SRAM_B1, MEM_SRAM_B7 |
| 2 | 3.60448–7.20896 | 7.9 | MEM_ADC_FIFO2, MEM_SRAM_B5, MEM_TRIM_RF1 |
| 3 | 7.20896–10.81344 | 8.5 | MEM_ADC_FIFO3, MEM_SEQ_P0, MEM_SRAM_B4 |
| 4 | 10.81344–14.41792 | 10.5 | MEM_COMM_BUF3, MEM_SRAM_B2, MEM_SRAM_B6 |
| 5 | 14.41792–18.02240 | 7.9 | MEM_ADC_FIFO1, MEM_SRAM_B3, MEM_TRIM_RF2 |
| 6 | 18.02240–21.62688 | 8.5 | MEM_ADC_FIFO0, MEM_SEQ_P1, MEM_SRAM_B0 |
| 7 | 21.62688–22.52800 | 3.3 | MEM_COMM_BUF2, MEM_SEQ_P2 |
| 8 | 22.52800–23.42912 | 3.3 | MEM_COMM_BUF0, MEM_SEQ_P3 |
| 9 | 23.42912–23.87968 | 1.2 | MEM_TRIM_RF3 |
| 10 | 23.87968–24.33024 | 1.2 | MEM_TRIM_RF0 |

### Run 10 — 10 sessions, peak 10.5 mW

| Session | Start–end (ms) | Power (mW) | Members |
| --- | --- | --- | --- |
| 1 | 0.00000–3.60448 | 8.5 | MEM_ADC_FIFO3, MEM_SEQ_P2, MEM_SRAM_B1 |
| 2 | 3.60448–7.20896 | 8.5 | MEM_ADC_FIFO0, MEM_SEQ_P1, MEM_SRAM_B0 |
| 3 | 7.20896–10.81344 | 8.5 | MEM_ADC_FIFO1, MEM_SEQ_P3, MEM_SRAM_B4 |
| 4 | 10.81344–14.41792 | 10.5 | MEM_COMM_BUF2, MEM_SRAM_B3, MEM_SRAM_B6 |
| 5 | 14.41792–18.02240 | 7.9 | MEM_ADC_FIFO2, MEM_SRAM_B7, MEM_TRIM_RF2 |
| 6 | 18.02240–21.62688 | 10.5 | MEM_COMM_BUF0, MEM_SRAM_B2, MEM_SRAM_B5 |
| 7 | 21.62688–22.52800 | 2.7 | MEM_COMM_BUF3, MEM_TRIM_RF3 |
| 8 | 22.52800–23.42912 | 3.3 | MEM_COMM_BUF1, MEM_SEQ_P0 |
| 9 | 23.42912–23.87968 | 1.2 | MEM_TRIM_RF1 |
| 10 | 23.87968–24.33024 | 1.2 | MEM_TRIM_RF0 |

## Root cause

| Class | Verdict | Evidence |
| --- | --- | --- |
| A. Multiple equally optimal schedules | Confirmed. This is why the timelines differ. | 10 distinct groupings, one objective 2433024, best bound 2433024, gap 0, status OPTIMAL. Session count and peak power are free once makespan is optimal. |
| B. Solver search nondeterminism | Confirmed. This is why a different optimum is returned on each call. | `num_search_workers = 4`. Conflict and branch counts differ on every run. Parallel portfolio workers do not repeat the same search path. |
| C. Randomized search configuration | Not the cause. | `randomize_search` is false. The seed value 1 is the protobuf default and is never assigned. A default seed does not make a four-worker search repeatable. |
| D. Time-limited feasible solutions without proven optimality | Ruled out for these runs. | Status is OPTIMAL, not FEASIBLE or TIMEOUT. Gap is 0. Wall time is 0.30–0.75 s against a 10 s limit. |
| E. Input ordering or tie-breaking differences | Input order is not the cause. Missing tie-break is why many optima remain. | The same 24-memory order was used every run. Duration symmetry orders session lengths only. Nothing in the objective picks one equal-makespan grouping. |
| F. Implementation defect | No defect found. | Every schedule is valid under the existing controller, global-power, and domain-power checks. The objective matches the documented makespan minimization. Different timelines are feasible optima of that model. |

The timelines differ because the model has many makespan-optimal packings, and four search workers are free to return any of them.

## Recommended correction

Do not apply this until approved. The proposal leaves the current constraints, the makespan objective, First Fit, FFD, LPT, and the dashboard unchanged.

### 1. Make the search repeatable

In `run_cpsat_schedule` only:

- Set `solver.parameters.num_search_workers = 1`.
- Set `solver.parameters.random_seed = 1` explicitly.
- Keep `max_time_in_seconds` at the existing `timeout_s` (10 s on the production path).
- Leave `randomize_search` unset.
- Leave `max_deterministic_time` unset unless a later measurement shows the wall-clock limit is what cuts a solve off. It did not on these runs.

One worker plus an explicit seed repeats the search on this OR-Tools build. These ten solves already prove optimality in well under a second, so a single worker still has the full 10 s budget on this instance. This change selects one optimal schedule consistently. It does not define which optimal schedule that is, and a future OR-Tools build can still choose a different optimum.

### 2. Pick one optimum without lengthening the schedule

Keep makespan as the dominating term. Add a secondary key only with a coefficient large enough that any longer makespan is worse than every possible tie-break value.

Let `session_of(i)` be the model session slot of memory `i` in the fixed inventory order, `n = 24`, and `max_sessions = 24`.

```
secondary = sum over i of session_of(i) * (n - i)
secondary_max = max_sessions * n * (n + 1) / 2 = 7200
objective = sum(dur) * (secondary_max + 1) + secondary
```

A one-unit increase in `sum(dur)` costs 7201. The largest possible secondary value is 7200. The solver therefore cannot accept a longer makespan in exchange for a better tie term. Lower catalog index is weighted more heavily, so the preferred packing pulls earlier memories into earlier sessions when several makespan-optimal packings exist.

Session count and peak power stay out of this key. Both already vary among proven optima (9 vs 10 sessions, 10.5 vs 10.8 mW). Folding either into the primary objective would change what "optimal" means. If a later approval wants fewer sessions or lower peak among equal makespans, those terms belong behind the makespan coefficient, with their own bounds, so they still cannot increase makespan.

The weighted sum can theoretically collide for two different assignments. After implementation, the check is: freeze the optimal makespan, re-solve, and confirm a second run returns the same session signature. If two optima share the key, add a second dominated term `sum session_of(i) * (i + 1)` under its own bound. A pure lexicographic encoding of all 24 session indices does not fit in a CP-SAT integer (`25^23` exceeds int64), so the weighted key is the practical tie-break.

Single-worker search remains appropriate together with the tie-break, so the path that finds the preferred optimum is itself repeatable.

## Preservation

Not modified:

- CP-SAT constraints
- `model.Minimize(sum(dur))` as it exists today
- First Fit, FFD, and LPT
- Scheduling behavior
- Dashboard components

Implementation is waiting for approval.
