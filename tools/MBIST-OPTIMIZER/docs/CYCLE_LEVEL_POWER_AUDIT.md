# Phase 1 — Cycle-Level MBIST Power Audit

**Date:** 2026-12-21  
**Status:** Read-only audit complete. No application code, datasets, APIs, tests, or baselines were modified.

---

> [!WARNING]
> ### Mandatory Synthetic Data Disclosure
> All PMIC-7A architecture, timing, and power numbers in `PMIC-7A-SYNTH-V1.2` (`1.0.0-generated-v1.2`) are **synthetic engineering models**, not physical silicon or Automatic Test Equipment (ATE) hardware measurements. Future cycle-level power extensions must preserve this disclosure and never present synthetic waveforms or modeled peaks as measured silicon data.

---

## 1. Executive Summary

The current MBIST-Optimizer platform models **static, aggregate per-memory power** (`modeled_test_power_mw` / `active_power_mw`) and **session-level constant power sums** (`PMICSession.total_power_mw`). It does **not** record or compute cycle-level power, per-operation (read vs. write vs. idle) power, intra-session power decay as shorter memories finish early, or transient peak-current timestamps.

However, the existing codebase already contains clean, reusable building blocks—exact March operation/read/write counts (`timing.py`), March element sequences (`march_catalog.csv`), nominal rail voltages and leakage values (`power_profiles.csv`), and per-memory durations inside each synchronized session (`PMICSessionResponse.memory_durations_us`)—that support an **additive, backward-compatible** time-resolved/cycle-level power layer in future phases without touching existing scheduling solvers, KPIs, or APIs.

---

## 2. Inventory of Existing Components

### 2.1 Datasets, Config, and Generators
| Component | Exact Path | Current Power / Cycle Content |
| :--- | :--- | :--- |
| **Power Profiles CSV** | `data/PMIC Dataset/generated/power_profiles.csv` | 24 rows (`test_mode=MARCH_SS_NOMINAL`). Stores `voltage_nominal_v` (`1.1`/`1.8`/`3.3 V`), `active_power_mw` (`1.2`–`4.5 mW`), `leakage_power_mw` (`0.01`/`0.02`/`0.05 mW`), `peak_current_ma`, `irdrop_zone`, `power_density_mw_per_mm2`. |
| **Memory Catalog CSV** | `data/PMIC Dataset/generated/memory_catalog.csv` | 24 rows. Stores `modeled_test_power_mw`, `test_clock_mhz` (`25.0`/`20.0 MHz`), `march_ss_cycles`, `march_ss_time_ms`, `march_ss_time_us`, `controller_id`, `power_domain_id`, `irdrop_zone`. |
| **Controller Map CSV** | `data/PMIC Dataset/generated/controller_map.csv` | 24 rows. Maps each `memory_id` to `controller_id` (`CTRL_SRAM_0`, `CTRL_SRAM_1`, `CTRL_SEQ_0`, `CTRL_ANA_0`), `controller_concurrency_limit=1`, `controller_total_workload_ms`. |
| **March Catalog CSV** | `data/PMIC Dataset/generated/march_catalog.csv` | 4 algorithms (`MATS_PLUS`, `MARCH_C_MINUS`, `MARCH_SS`, `MARCH_LR`) with `ops_per_address` and `algorithm_sequence` strings; zero power columns. |
| **Memory Test Results CSV** | `data/PMIC Dataset/generated/memory_test_results.csv` | 72,000 fault-free baseline rows (`3,000 dies × 24 memories`) for `MARCH_SS` with `total_cycles` and `execution_time_ms`; zero power columns. |
| **Architecture Config & Manifest** | `data/PMIC Dataset/config/pmic_memory_architecture.json`, `data/PMIC Dataset/manifest.json` | Defines global caps (`80.0`, `11.0`, `8.0 mW`), domain caps (`VDD_CORE: 50.0/4.0`, `VDD_AON: 25.0/2.5`, `VDD_IO_ANA: 35.0/3.0 mW`), and `total_modeled_inventory_power_mw=62.8 mW`. |
| **Dataset Generator** | `data/PMIC Dataset/generator/pmic_generator.py` | `generate_table_i_power_profiles` (lines 448–486) derives `peak_current_ma = round(p_active / v_nom, 4)` and `power_density_mw_per_mm2 = round(p_active / 0.2, 3)`. |

### 2.2 March Operations & Timing Calculations
- **`backend/app/techniques/march_selection/timing.py`**:
  - Defines `_Algorithm` metadata for `MATS+` (`5` ops: `2` reads, `3` writes), `MarchC-` (`10` ops: `5` reads, `5` writes), and `MarchSS` (`22` ops: `13` reads, `9` writes), each with `UNIFIED_BACKGROUNDS = 2` and traversal counts (`ascending`, `descending`, `either`).
  - `mats_plus_cycles`, `march_c_minus_cycles`, `march_ss_cycles`: `ops_per_address * words * 2 * ports`.
  - `*_time_us`: `round(cycles / float(test_clock_mhz), 2)`.

### 2.3 Scheduling, Power Aggregation & Peak/Average Calculations
- **`backend/app/data/pmic_adapter.py`**: Maps `memory_catalog.csv` (`modeled_test_power_mw` → `test_power_mw`) into `Inventory` (`backend/app/techniques/scheduling/inventory.py`). Does **not** load `power_profiles.csv` (`leakage_power_mw`, `voltage_nominal_v`, `peak_current_ma`).
- **`backend/app/techniques/scheduling/pmic_engine.py`**:
  - `PMICSession` (lines 109–129): Stores `duration_ms`, `duration_us = max(member durations)`, `total_power_mw = sum(member power_mw)`, and `domain_power_mw` (sum per domain).
  - `_build_sessions_from_indices` (lines 300–334): Computes `dur_us = inventory.duration_us[indices].max()` and `pwr_tot = inventory.power_mw[indices].sum()`. Because it sums static `power_mw` across all members of a session, it assumes every memory in a session draws its full `active_power_mw` for the entire `dur_us` (conservative synchronized upper bound).
  - `validate_schedule` (lines 198–271): Checks `s.total_power_mw <= global_power_cap_mw + 1e-6` and `s.domain_power_mw[d] <= cap + 1e-6` per session.
  - `run_cpsat_schedule` (lines 558–765): Scales power by `POWER_SCALE = 1000` and time by `TIME_SCALE = 100`, enforces global and domain caps per session slot `s`, and minimizes `sum(dur)`.
  - `PMICScheduleResult`: Reports `peak_power_mw = max((s.total_power_mw for s in sessions), default=0.0)` across `run_serial_schedule`, `_run_greedy_heuristic`, and `run_cpsat_schedule`. **Backend does not compute average power.**

### 2.4 APIs, Schemas & Frontend
- **`backend/app/api/pmic_scheduling.py`** & **`backend/app/schemas/pmic_scheduling.py`**:
  - `PMICSessionResponse` exposes `duration_ms`, `duration_us`, `total_power_mw`, `global_headroom_mw`, `domain_power_mw`, `domain_headroom_mw`, `memory_powers_mw`, and `memory_durations_us`.
  - `PMICScheduleResponse` exposes `peak_power_mw`, `power_headroom_mw`, `total_makespan_ms`, `sessions`, and `controller_allocation_summary`.
- **`backend/app/api/memory_profile.py`** & **`backend/app/services/memory_profile_service.py`**:
  - Serves `reports/memory_profiling/pmic_7a_synth_v1_2.memory_profile.json` (validated against `memory_profile.schema.json` and `pmic_7a_synth_v1_2.validation.json`), including `power_profiles` (`active_power`, `leakage_power`, `nominal_voltage`, `peak_current`, `power_density`).
- **`frontend/src/features/scheduling/analytics/PMICAnalytics.tsx`**:
  - Displays `peakPowerMw` KPI, `powerHeadroomMw`, per-session `total_power_mw`, and `domain_power_mw`.
  - Computes `averageSessionPower(sessions)` (lines 855–861) as the **unweighted arithmetic mean** of `session.total_power_mw` across sessions (`sum / sessions.length`), not a time-weighted average.
- **`frontend/src/features/scheduling/analytics/ScheduleVisualizationPanel.tsx`** & **`frontend/src/features/scheduling_visualization_lab/deriveSchedule.ts`**:
  - Derives per-memory start/end intervals inside each synchronized session (`sessionStart + 0` to `sessionStart + memoryDurationMs`), while plotting session-level total power.
- **`frontend/src/features/scheduling/analytics/SelectedMemoryProfile.tsx`**:
  - Displays `March SS timing` and `Power characteristics` from `/api/memory-profiles/...`.

### 2.5 Existing Tests Pinning Power & Profile Behavior
- `backend/tests/test_pmic_scheduling.py` (27 tests): Pins makespans, session counts, power cap enforcement, scenario immutability, and 10-run CP-SAT reproducibility.
- `backend/tests/test_pmic_api.py` (21 tests): Pins `peak_power_mw`, `global_headroom_mw`, `domain_headroom_mw`, and `/optimize` / `/recommend` contracts.
- `backend/tests/test_pmic_memory_profile.py` (4 tests) & `backend/tests/test_memory_profile_api.py` (20 tests): Pin SHA-256 hashes and byte-for-byte snapshot schema validation of `pmic_7a_synth_v1_2.memory_profile.json`.
- `backend/tests/test_pmic_overview_dashboard.py` (6 tests): Pins Overview KPIs and raw dataset preservation.

---

## 3. Aggregate vs. Time-Dependent Values & Missing Cycle-Level Fields

| Dimension | Current Behavior (Aggregate) | Missing for Cycle-Level / Time-Resolved Power |
| :--- | :--- | :--- |
| **Per-memory power** | Single constant `modeled_test_power_mw` (`active_power_mw`) + constant `leakage_power_mw`. | Read power vs. write power vs. idle/standby power; address-transition or data-background switching factor. |
| **Peak current** | Static algebraic ratio `peak_current_ma = active_power_mw / voltage_nominal_v`. | Instantaneous `I(t)` waveform, peak-current cycle index, or timestamp. |
| **Intra-session timeline** | All memories in a session are treated as active for the full `max(duration_us)` (e.g., `MEM_TRIM_RF0` at `450.56 µs` is counted in `total_power_mw` for all `3604.48 µs` alongside a Core SRAM). | Step-wise power drop-off when shorter memories finish before `session.duration_us` (active → leakage-only). |
| **Multi-clock alignment** | Session duration is in `µs`; `CTRL_ANA_0` mixes `20.0 MHz` (`MEM_ADC_FIFO*`, `50 ns` period) and `25.0 MHz` (`MEM_COMM_BUF*`, `40 ns` period). | Common fine-grained time grid (e.g., `10 ns` GCD tick of `40 ns` and `50 ns`, or continuous event timestamps in `µs`). |
| **Average power** | `averageSessionPower` in `PMICAnalytics.tsx` is an unweighted mean over sessions. | Time-weighted average power `E_total / makespan` (`sum(P_i * dur_i) / makespan`). |

---

## 4. Reusable Logic & Dependencies

1. **Sequence & Cycle Decomposition (`timing.py` + `march_catalog.csv`):** `reads_per_address`, `writes_per_address`, `operations_per_address`, `UNIFIED_BACKGROUNDS`, `test_clock_mhz`, and `algorithm_sequence` are already defined and tested.
2. **Power Metadata (`power_profiles.csv` + `MemoryProfileService`):** `active_power_mw`, `leakage_power_mw`, `voltage_nominal_v`, and `irdrop_zone` are already published with provenance and SHA-256 checks.
3. **Interval Geometry (`PMICSessionResponse` + `deriveSchedule.ts`):** Every scheduled session already carries `memory_ids`, `memory_durations_us`, `memory_powers_mw`, and `power_domains`, so exact per-memory `[start_us, end_us]` intervals are immediately computable without changing the scheduler.

---

## 5. Safe, Additive Integration Design & Phased Recommendations

To preserve all existing functionality, schemas, solver optimality, and tests (`test_pmic_scheduling.py`, `test_pmic_api.py`, `test_memory_profile_api.py`), future work must be **strictly additive, isolated, and backward-compatible**:

1. **Do NOT alter `pmic_engine.py` constraints or `PMICScheduleResponse` existing fields:** Keep `PMICSession.total_power_mw` as the conservative synchronized session bound used by CP-SAT and heuristics so existing makespans and `24.33024 ms` / `18.02240 ms` baselines remain invariant.
2. **Do NOT mutate `power_profiles.csv` or `pmic_7a_synth_v1_2.memory_profile.json`:** Any cycle-level or operation-level power parameters belong in a separate, explicitly labeled synthetic config/module so existing SHA-256-pinned snapshots stay valid.
3. **Phased Roadmap (awaiting explicit approval before any implementation):**
   - **Phase 2 — Intra-Session Time-Resolved Power Evaluator (Zero New Power Assumptions):** Add an isolated backend evaluator (e.g., `backend/app/techniques/scheduling/time_power.py`) that takes a `PMICScheduleResult` + `power_profiles.csv` (`active_power_mw`, `leakage_power_mw`, `voltage_nominal_v`) and computes an exact piecewise-constant power/current timeline `P(t)`, `I(t)` over `[0, makespan_us]` where each memory draws `active_power_mw` during `[session_start_us, session_start_us + memory_duration_us]` and `leakage_power_mw` outside its active window, plus time-weighted average power and energy (`mJ` / `µJ`).
   - **Phase 3 — Optional Synthetic Operation-Level (Read/Write) Power Trace (Requires Explicit Model Approval):** If operation-level cycle resolution is desired, define an explicitly labeled synthetic read/write power multiplier config mapped onto `march_catalog.csv` sequences and `timing.py` clock periods (`40 ns` / `50 ns`), exposed via a new additive endpoint (e.g., `POST /api/scheduling/pmic/cycle-power`).
   - **Phase 4 — Additive UI Visualization & Regression Tests:** Add an optional waveform/timeline panel in `ScheduleVisualizationPanel.tsx` with mandatory synthetic-model disclosure badges, plus dedicated unit/API tests without modifying existing test assertions.

---

**Audit complete. No files were modified outside creating this audit document. Waiting for approval before beginning Phase 2.**
