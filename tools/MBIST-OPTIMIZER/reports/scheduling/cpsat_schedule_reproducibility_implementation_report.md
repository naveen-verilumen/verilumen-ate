# CP-SAT Schedule Reproducibility Implementation Report

Date: 2026-12-11

Status: Implemented and validated.

## 1. Summary

`run_cpsat_schedule` in `backend/app/techniques/scheduling/pmic_engine.py` previously used `num_search_workers = 4` without an explicit `random_seed`. Because multiple optimal packings share the minimum makespan (`24.33024 ms` on `sensitivity_moderate`), parallel portfolio search returned different session groupings across identical calls.

Configuring `num_search_workers = 1` and `random_seed = 1` (while preserving the primary objective `model.Minimize(sum(dur))`, time limit `timeout_s`, and all constraints) made CP-SAT 100% deterministic across 10/10 runs on `sensitivity_moderate` as well as across all other canonical PMIC scenarios. Because single-worker + fixed-seed search already produced identical complete schedule signatures, no secondary tie-breaking objective was added.

---

## 2. Original Behavior (Before Change)

From `reports/scheduling/cpsat_schedule_reproducibility_investigation.md`:
- Solver configuration: `num_search_workers = 4`, `random_seed` unset (protobuf default `1`), `max_time_in_seconds = float(timeout_s)`.
- Across 10 sequential calls on `sensitivity_moderate` (`11.0 mW`):
  - **10/10** returned `OPTIMAL` with scaled objective `2433024`, best bound `2433024`, optimality gap `0`, and makespan `24.33024 ms`.
  - **10 distinct schedule signatures** were observed (session count varied between `9` and `10`, peak power varied between `10.5 mW` and `10.8 mW`, conflicts ranged `1172–13964`, branches ranged `13129–72753`).

---

## 3. Single-Worker & Fixed-Seed Configuration (Phase 2)

In `backend/app/techniques/scheduling/pmic_engine.py` (`run_cpsat_schedule`), only the solver parameters were updated:

```python
    # Solver invocation
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(timeout_s)
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 1
```

- **Primary objective**: Unchanged (`model.Minimize(sum(dur))`).
- **Time limit**: Unchanged (`float(timeout_s)`, `10.0 s` default).
- **Constraints**: Unchanged (complete assignment, controller exclusivity `C <= 1`, global power cap, per-domain power caps, and duration symmetry breaking `dur[s] >= dur[s + 1]`).
- **Secondary objective**: **Not required.** Phase 2 acceptance criteria were fully met (10/10 identical complete schedule signatures), so no secondary objective was introduced.

---

## 4. Before / After 10-Run Comparison (`sensitivity_moderate`, 11.0 mW)

### Summary Comparison

| Metric | Before (`num_search_workers = 4`, no seed) | After (`num_search_workers = 1`, `random_seed = 1`) |
| --- | --- | --- |
| Runs | 10 | 10 |
| Status | 10/10 `OPTIMAL` | 10/10 `OPTIMAL` |
| Scaled Objective / Bound / Gap | `2433024` / `2433024` / `0` | `2433024` / `2433024` / `0` |
| Makespan | `24.33024 ms` (10/10) | `24.33024 ms` (10/10) |
| Unique Schedule Signatures | **10** (every run differed) | **1** (`20aa032d684a7794`, 10/10 identical) |
| Session Count | 9 (5 runs), 10 (5 runs) | **9** (10/10 runs) |
| Peak Power | 10.5 mW (9 runs), 10.8 mW (1 run) | **10.50 mW** (10/10 runs) |
| Conflicts / Branches | 1172–13964 / 13129–72753 | **2634** / **15636** (10/10 identical) |

### Detailed After-Change 10-Run Table

| Run | Status | Objective (scaled) | Best Bound | Gap | Sessions | Makespan (ms) | Peak (mW) | Solver Wall (s) | Conflicts | Branches | Schedule Signature |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.4815 | 2634 | 15636 | `20aa032d684a7794` |
| 2 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.4492 | 2634 | 15636 | `20aa032d684a7794` |
| 3 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.5156 | 2634 | 15636 | `20aa032d684a7794` |
| 4 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.5994 | 2634 | 15636 | `20aa032d684a7794` |
| 5 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.4688 | 2634 | 15636 | `20aa032d684a7794` |
| 6 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.4763 | 2634 | 15636 | `20aa032d684a7794` |
| 7 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.4278 | 2634 | 15636 | `20aa032d684a7794` |
| 8 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.5606 | 2634 | 15636 | `20aa032d684a7794` |
| 9 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.8197 | 2634 | 15636 | `20aa032d684a7794` |
| 10 | `OPTIMAL` | 2433024 | 2433024 | 0 | 9 | 24.33024 | 10.50 | 0.7734 | 2634 | 15636 | `20aa032d684a7794` |

### Reproducible Schedule (`20aa032d684a7794`, 10/10 runs)

| Session | Duration (ms) | Power (mW) | Members |
| ---: | ---: | ---: | --- |
| 1 | 3.60448 | 7.90 | `MEM_ADC_FIFO1`, `MEM_SRAM_B4`, `MEM_TRIM_RF3` |
| 2 | 3.60448 | 10.50 | `MEM_COMM_BUF1`, `MEM_SRAM_B1`, `MEM_SRAM_B5` |
| 3 | 3.60448 | 10.20 | `MEM_SRAM_B0`, `MEM_SRAM_B6`, `MEM_TRIM_RF2` |
| 4 | 3.60448 | 8.50 | `MEM_ADC_FIFO0`, `MEM_SEQ_P2`, `MEM_SRAM_B7` |
| 5 | 3.60448 | 8.50 | `MEM_ADC_FIFO2`, `MEM_SEQ_P0`, `MEM_SRAM_B3` |
| 6 | 3.60448 | 7.90 | `MEM_ADC_FIFO3`, `MEM_SRAM_B2`, `MEM_TRIM_RF1` |
| 7 | 0.90112 | 3.30 | `MEM_COMM_BUF3`, `MEM_SEQ_P1` |
| 8 | 0.90112 | 3.30 | `MEM_COMM_BUF0`, `MEM_SEQ_P3` |
| 9 | 0.90112 | 2.70 | `MEM_COMM_BUF2`, `MEM_TRIM_RF0` |

Controller busy times (identical across all 10 runs):
- `CTRL_ANA_0`: `12.61568 ms`
- `CTRL_SEQ_0`: `5.40672 ms`
- `CTRL_SRAM_0`: `14.41792 ms`
- `CTRL_SRAM_1`: `14.41792 ms`

### Additional Canonical Scenarios (5 runs each)

| Scenario | Statuses | Unique Signatures | Signature | Makespan (ms) |
| --- | --- | ---: | --- | ---: |
| `nominal_unconstrained` (80.0 mW) | `OPTIMAL` | 1 | `daaca7188ac3e360` | 18.02240 |
| `sensitivity_strict` (8.0 mW) | `OPTIMAL` | 1 | `3a401beb5ecdd27c` | 28.83584 |
| `core_throttled_4mw` (4.0 mW) | `INFEASIBLE` | 1 | `4f53cda18c2baa0c` | 0.00000 |
| `core_throttled_5mw` (5.0 mW) | `OPTIMAL` | 1 | `57cf5c842b73ab61` | 28.83584 |

---

## 5. Regression & Heuristic Verification (Phase 4)

- **Heuristics at 11.0 mW (unchanged)**:
  - `FF`: makespan `28.83584 ms`, 8 sessions, peak `8.50 mW`, signature `f0d8e106be36479c`
  - `FFD`: makespan `27.03360 ms`, 12 sessions, peak `10.80 mW`, signature `99703361fe4f255e`
  - `LPT`: makespan `25.23136 ms`, 12 sessions, peak `10.50 mW`, signature `5567aa4d691bef40`
- **Relevant Scheduling Test Suite** (`tests/test_pmic_scheduling.py`, `tests/test_pmic_api.py`, `tests/test_scheduling_constraints.py`, `tests/test_scheduling_engine.py`, `tests/test_pmic_controller_grouping.py`):
  - **93 passed, 0 failed** in 35.90s (includes new `TestPMICCPSATReproducibility::test_cpsat_reproducible_across_10_runs`).
- **Full Repository Test Suite** (`pytest -q` from `backend/`):
  - **1261 passed, 26 failed** in 820.72s (0:13:40).
  - All 26 failures are pre-existing / unrelated to Technique 1 CP-SAT scheduling:
    - `test_march_selection_checker.py` (2) & `test_selection_checker_validation.py` (2): legacy `/api/techniques/march-selection/check` returns `410 Gone`.
    - `test_pmic_march_extensions.py` (3) & `test_pmic_march_selection_api.py` (18): Technique 2 March Selection tests failing due to deprecated/moved paths or `backend/` CWD assumptions.
    - `test_risk_prediction_governance_api.py::test_risk_route_preservation` (1): checks `to="/risk"` in `AppLayout.tsx`.

---

## 6. Protected Hash Verification (SHA-256)

| File | Before SHA-256 | After SHA-256 | Status |
| --- | --- | --- | --- |
| `backend/app/techniques/scheduling/pmic_engine.py` | `60B43F738F9D9BAF13DFF4C4EC083744040A45C4941B28DA314138F4DAA00CB0` | `88991C3EE284565A3F3C3A39165FF030D6EB53046718DDAC0A42BB5EE7C35D4F` | Modified (expected) |
| `backend/app/techniques/scheduling/inventory.py` | `555E1C146CB8F652D4936749331802180AC39C8D6E5B23E4545F29197BC15DB0` | `555E1C146CB8F652D4936749331802180AC39C8D6E5B23E4545F29197BC15DB0` | Unchanged |
| `backend/app/api/pmic_scheduling.py` | `429268460849BBFDA293ECA42FBC8D7801E7052683A5AF7D3B9A6FB4EFDC08A0` | `429268460849BBFDA293ECA42FBC8D7801E7052683A5AF7D3B9A6FB4EFDC08A0` | Unchanged |
| `backend/app/schemas/pmic_scheduling.py` | `26A201CE9B605BE54819ECC8C9C7C5D85CB79F822066B4B7365258DD92264939` | `26A201CE9B605BE54819ECC8C9C7C5D85CB79F822066B4B7365258DD92264939` | Unchanged |
| `frontend/src/features/scheduling/analytics/PMICAnalytics.tsx` | `3287C74759EDB3FCA6D029AF63066D4567E140A8ED18226FCD7B46744284756E` | `3287C74759EDB3FCA6D029AF63066D4567E140A8ED18226FCD7B46744284756E` | Unchanged |
| `data/PMIC Dataset/manifest.json` | `856AA51CB5508DA28DD4D12598943ACD6DAC0794D252139E9AD6675B86DC3351` | `856AA51CB5508DA28DD4D12598943ACD6DAC0794D252139E9AD6675B86DC3351` | Unchanged |

---

## 7. Remaining Reproducibility Limitations

1. **OR-Tools version / platform dependence**: Single-worker search (`num_search_workers = 1`) with `random_seed = 1` replays the exact deterministic search tree on the installed OR-Tools build and hardware. Upgrading OR-Tools or running on a different CPU architecture/build could still select a different optimal packing with the same `24.33024 ms` makespan because no secondary tie-break term is present in the objective.
2. **Wall-clock timeout sensitivity**: `max_time_in_seconds = float(timeout_s)` is a wall-clock limit rather than `max_deterministic_time`. All observed single-worker solves on the 24-memory PMIC-7A problem finished in `0.43–0.82 s` (well inside the `10.0 s` default limit), so wall-clock jitter does not truncate search under normal load; however, on much larger instances or under heavy CPU contention, a wall-clock limit could theoretically stop a solve at a different point.
