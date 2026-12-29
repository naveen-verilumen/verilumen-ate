# Global and Per-Controller Power Headroom — Audit & Design Proposal

**Date:** 2026-12-24  
**Scope:** Read-only audit of MBIST-OPTIMIZER controller-memory mappings, power profiles, global/domain/controller constraints, scheduling algorithms (CP-SAT and heuristics), Phase 2–6 cycle-level power aggregation, and multi-dataset representation. No code, datasets, APIs, scheduling, KPIs, or baselines were modified.

---

## 1. Executive Summary

- **Current Global Enforcement:** `PMICScenarioConfig` (`MBIST-OPTIMIZER/backend/app/techniques/scheduling/pmic_engine.py`) enforces a single `global_power_cap_mw` (in `"active"` or `"total"` mode), per-domain caps (`domain_power_caps_mw` for `VDD_CORE`, `VDD_AON`, `VDD_IO_ANA`), and binary controller exclusivity (`controller_exclusivity=True`, i.e., $C \le 1$ memory per controller per session).
- **No Per-Controller Power Caps Exist Today:** Neither `PMICScenarioConfig` nor legacy `StoredConstraints` (`MBIST-OPTIMIZER/backend/app/techniques/scheduling/constraints.py`) supports per-controller power limits (`controller_power_caps_mw`).
- **Controller Power & Headroom Asymmetry:** Across the 4 PMIC-7A controllers, aggregate active power ranges from `12.00 mW` (`CTRL_SEQ_0`) to `18.00 mW` (`CTRL_SRAM_0`, `CTRL_SRAM_1`), while single-session controller peak total power (under $C \le 1$) ranges from `1.99 mW` (`CTRL_SEQ_0`) to `4.65 mW` (`CTRL_SRAM_0`, `CTRL_SRAM_1`). Equal per-controller budgets cannot be assumed.
- **Exact Simultaneous Formulation:** Because $\text{active}_i - \text{leak}_i \ge 1.19\text{ mW} > 0$ for all 24 PMIC memories, both global and per-controller peak total power occur at session start and can be enforced simultaneously via exact linear constraints in CP-SAT, greedy heuristics (`FF`, `FFD`, `LPT`), `Serial`, and `validate_schedule`.

---

## 2. Source Data & Calculation Methods

### 2.1 Primary Source Files
- **Controller Mapping:** `MBIST-OPTIMIZER/data/PMIC Dataset/generated/controller_map.csv`  
  Columns: `memory_id`, `controller_id`, `controller_concurrency_limit`, `controller_description`, `controller_total_workload_ms`, `bira_supported`, `supported_algorithms`.
- **Power Profiles:** `MBIST-OPTIMIZER/data/PMIC Dataset/generated/power_profiles.csv`  
  Columns: `memory_id`, `test_mode`, `power_domain_id`, `voltage_nominal_v`, `active_power_mw`, `leakage_power_mw`, `peak_current_ma`, `irdrop_zone`, `power_density_mw_per_mm2`.  
  Total chip idle leakage across all 24 memories: $L_{\text{total}} = \sum_{i=1}^{24} \text{leak}_i = 0.8000\text{ mW}$.
- **Memory Catalog & Timing:** `MBIST-OPTIMIZER/data/PMIC Dataset/generated/memory_catalog.csv`  
  Provides `modeled_test_power_mw` (matches `active_power_mw` in `power_profiles.csv`), `march_ss_time_us`, `power_domain_id`, and `controller_id`.
- **Architecture Config:** `MBIST-OPTIMIZER/data/PMIC Dataset/config/pmic_memory_architecture.json`  
  Defines synthetic global scenario caps (`80.0`, `11.0`, `8.0 mW`), domain caps (`VDD_CORE`: `50.0`/`4.0 mW`, `VDD_AON`: `25.0`/`2.5 mW`, `VDD_IO_ANA`: `35.0`/`3.0 mW`), and controller metadata (`concurrency_limit: 1`). Does **not** define per-controller power caps.

### 2.2 Calculation Methods in Code
1. **Session Active Power (`pmic_engine.py`):**
   - `PMICSession.total_power_mw` = $\sum_{i \in S_s} \text{active}_i$.
   - `PMICScheduleResult.peak_power_mw` = $\max_s \sum_{i \in S_s} \text{active}_i$.
2. **Global Total Power (`pmic_engine.py` `"total"` mode & `time_power.py`):**
   - At session start: $P_{\text{total}}(S_s) = L_{\text{total}} + \sum_{i \in S_s} (\text{active}_i - \text{leak}_i)$.
   - Within each interval `[t0, t1)` (`time_power.py` lines 154–172): each active memory contributes `active_power_mw` and each idle memory (whether finished early in the session or unassigned to the session) contributes `leakage_power_mw`.
3. **Per-Controller Time-Resolved Power (`time_power.py` & `cycle_power_aggregator.py`):**
   - For controller $c$ with assigned memory set $M_c$:
     $$P_c(t) = \sum_{i \in M_c \cap \text{Active}(t)} \text{active}_i + \sum_{i \in M_c \setminus \text{Active}(t)} \text{leak}_i = L_c + \sum_{i \in M_c \cap \text{Active}(t)} (\text{active}_i - \text{leak}_i)$$
     where $L_c = \sum_{i \in M_c} \text{leak}_i$.
   - Note: `cycle_power_aggregator.py` / `time_power.py` already computes `per_controller_power_mw` (total = active + controller leakage), `per_controller_peak_power_mw`, and `per_controller_avg_power_mw`.

---

## 3. Per-Controller Power Audit (PMIC-7A-SYNTH-V1.2)

### 3.1 Static Profile & Assigned Memories

| Controller | Assigned Memories (Count) | Power Domain | Aggregate Active Power (mW) | Aggregate Leakage $L_c$ (mW) | Max Single Active Power (mW) | Controller-Local Peak Total ($C \le 1$, mW) |
|---|---|---|---:|---:|---:|---:|
| `CTRL_ANA_0` | `MEM_ADC_FIFO0..3`, `MEM_COMM_BUF0..3` (8) | `VDD_IO_ANA` | `14.8000` | `0.1600` | `2.2000` (`MEM_ADC_FIFO0..3`) | `2.3400` |
| `CTRL_SEQ_0` | `MEM_SEQ_P0..3`, `MEM_TRIM_RF0..3` (8) | `VDD_AON` | `12.0000` | `0.2400` | `1.8000` (`MEM_SEQ_P0..3`) | `1.9900` |
| `CTRL_SRAM_0` | `MEM_SRAM_B0..3` (4) | `VDD_CORE` | `18.0000` | `0.2000` | `4.5000` (`MEM_SRAM_B0..3`) | `4.6500` |
| `CTRL_SRAM_1` | `MEM_SRAM_B4..7` (4) | `VDD_CORE` | `18.0000` | `0.2000` | `4.5000` (`MEM_SRAM_B4..7`) | `4.6500` |
| **Total** | **24 memories** | **3 domains** | **`62.8000`** | **`0.8000`** | — | — |

### 3.2 Peak Modeled Power & Occurrence Across Representative CP-SAT Schedules

Measured via `aggregate_cycle_level_power(..., march_algorithm="MARCH_SS")` (`MBIST-OPTIMIZER/backend/app/techniques/scheduling/cycle_power_aggregator.py`):

| Schedule | Controller | Peak Total Power (mW) | Avg Total Power (mW) | First Peak Interval & Session |
|---|---|---:|---:|---|
| `80 mW` Active (`18.02240 ms`, 8 sessions) | `CTRL_ANA_0` | `2.3400` | `1.5460` | `0.00–450.56 µs` (Session 2) |
| | `CTRL_SEQ_0` | `1.9900` | `0.7090` | `14417.92–15319.04 µs` (Session 6) |
| | `CTRL_SRAM_0` | `4.6500` | `3.7600` | `0.00–450.56 µs` (Session 2) |
| | `CTRL_SRAM_1` | `4.6500` | `3.7600` | `0.00–450.56 µs` (Session 2) |
| `11 mW` Active (`24.33024 ms`, 9 sessions) | `CTRL_ANA_0` | `2.3400` | `1.1867` | `0.00–450.56 µs` (Session 2) |
| | `CTRL_SEQ_0` | `1.9900` | `0.5874` | `10813.44–11714.56 µs` (Session 5) |
| | `CTRL_SRAM_0` | `4.6500` | `2.8370` | `3604.48–4505.60 µs` (Session 3) |
| | `CTRL_SRAM_1` | `4.6500` | `2.8370` | `0.00–450.56 µs` (Session 2) |
| `11 mW` Total (`25.23136 ms`, 10 sessions) | `CTRL_ANA_0` | `2.3400` | `1.1500` | `3604.48–4055.04 µs` (Session 3) |
| | `CTRL_SEQ_0` | `1.9900` | `0.5750` | `14417.92–15319.04 µs` (Session 6) |
| | `CTRL_SRAM_0` | `4.6500` | `2.7429` | `0.00–450.56 µs` (Session 2) |
| | `CTRL_SRAM_1` | `4.6500` | `2.7429` | `0.00–450.56 µs` (Session 2) |

*Note:* In `80 mW` Active, `CTRL_SRAM_0` and `CTRL_SRAM_1` also reach `4.65 mW` in Session 1 (and Session 2 starts at `0.00 µs` in the 0-based `session_index` ordering of `aggregate_cycle_level_power` because CP-SAT symmetry-breaking orders sessions by non-increasing duration). Because $C \le 1$, each controller's peak total power equals `sum_leak(ctrl) + max_single_active(ctrl) - leak(max_single_active)`.

### 3.3 Existing Constraints Summary
- **Global Constraints (`pmic_engine.py`):**
  - Canonical scenarios (`PMIC_SCENARIOS`): `nominal_unconstrained` (`80.0 mW`), `sensitivity_moderate` (`11.0 mW`), `sensitivity_strict` (`8.0 mW`), `core_throttled_4mw` (`80.0 mW` global, `VDD_CORE=4.0 mW`), `core_throttled_5mw` (`80.0 mW` global, `VDD_CORE=5.0 mW`).
  - Custom scenarios (`create_custom_power_scenario`): user-entered `global_power_cap_mw` in `"active"` or `"total"` mode, plus baseline domain caps (`VDD_CORE: 50.0`, `VDD_AON: 25.0`, `VDD_IO_ANA: 35.0`).
- **Controller-Specific Constraints:**
  - Structural concurrency only: `controller_exclusivity=True` ($C \le 1$ per session).
  - **No controller-specific power limits or per-controller headroom checks exist** in `PMICScenarioConfig`, `PMICSession`, `validate_schedule`, `run_cpsat_schedule`, `_run_greedy_heuristic`, or `constraints.py`.

---

## 4. Dataset & Controller Configuration Representation

The codebase maintains two distinct dataset pipelines:

| Aspect | PMIC-7A Pipeline (`pmic_adapter.py`, `pmic_engine.py`) | Legacy Pipeline (`loader.py`, `inventory.py`, `constraints.py`, `engine.py`) |
|---|---|---|
| Source Files | `data/PMIC Dataset/generated/{memory_catalog,controller_map,power_profiles}.csv` | `data/raw/memories.csv` |
| Memory Count | `24` | `1,200` |
| Controllers | `4` (`CTRL_ANA_0`, `CTRL_SEQ_0`, `CTRL_SRAM_0`, `CTRL_SRAM_1`) | `64` (`CTRL00`..`CTRL63`) |
| Power Domains / Zones | `3` domains (`VDD_CORE`, `VDD_AON`, `VDD_IO_ANA`) | `8` domains (`PD0`..`PD7`), `16` IR-drop zones (`Z00`..`Z33`) |
| Controller Concurrency | `controller_concurrency_limit = 1` in `controller_map.csv` (`C <= 1` boolean in `PMICScenarioConfig`) | `controller_constraint_enabled` boolean in `StoredConstraints` ($C \le 1$) |
| Leakage Power | Explicit `leakage_power_mw` per memory in `power_profiles.csv` | Not present in `memories.csv` |

**Audit Gap for Dataset Independence:**
1. `pmic_adapter.py` currently hardcodes `EXPECTED_MEMORY_COUNT = 24`, `EXPECTED_CONTROLLERS`, and `EXPECTED_POWER_DOMAINS`, and `pmic_engine.py` hardcodes `max_sessions = 24` and domain caps for `VDD_CORE`/`VDD_AON`/`VDD_IO_ANA`.
2. `controller_concurrency_limit` is present in `controller_map.csv` (`1` for all 4 PMIC controllers) but not read dynamically by `pmic_engine.py` (which only checks boolean `controller_exclusivity`). If a future dataset allows `concurrency_limit > 1` on a controller, multiple memories on that controller could run concurrently, making per-controller power limits even more critical.

---

## 5. Dataset-Independent Design Proposal: Simultaneous Global + Per-Controller Power Limits

To support optional user-defined **global** and **individual per-controller** power limits simultaneously across both **Active** and **Total (Active + Leakage)** modes without modifying default behavior or assuming equal controller budgets:

### 5.1 Configuration & Schema Extension (Additive, Backward-Compatible)
- Extend `PMICScenarioConfig` with optional:
  - `controller_power_caps_mw: dict[str, float] = field(default_factory=dict)` (empty dict by default = no per-controller power cap, preserving all existing scenarios and APIs unchanged).
  - Optional `controller_concurrency_limits: dict[str, int] | None = None` (defaults to `1` per controller when `controller_exclusivity=True`, supporting dataset-driven limits $> 1$ cleanly).
- Extend `PMICOptimizeRequest`, `PMICRecommendRequest`, and `CyclePowerAnalysisRequest` with optional:
  - `controller_power_limits_mw: dict[str, float] | None = None` (keys validated against the loaded `Inventory`'s `set(inventory.controller)`; values must be finite and $> 0$).
- Extend `PMICSessionResponse` / `PMICScheduleResponse` / `PMICRecommendResponse` with optional additive fields:
  - `controller_power_mw: dict[str, float]` (per-controller active or total power per session)
  - `controller_headroom_mw: dict[str, float]` (only populated for controllers with an explicit user-defined cap: `cap_c - peak_c`, never invented for uncapped controllers).

### 5.2 Exact Mathematical Formulation (Arbitrary Concurrency $K_c \ge 1$, Active & Total Modes)
Given an `Inventory` with memories $i \in \{0, \dots, n-1\}$, controller assignment $c(i)$, active power $a_i$, and optional leakage power $\ell_i$ ($\ell_i = 0$ if dataset has no leakage profile or mode is `"active"`):
- Let $M_c = \{i : c(i) = c\}$, $L_c = \sum_{i \in M_c} \ell_i$, and $L_{\text{total}} = \sum_{i=0}^{n-1} \ell_i$.
- For every session $s$ and binary assignment $x_{i,s} \in \{0, 1\}$:
  1. **Controller Concurrency:** $\sum_{i \in M_c} x_{i,s} \le K_c$ (defaults to $K_c = 1$).
  2. **Global Power Limit ($P_{\text{global}}^{\text{cap}}$):**
     - **Active mode:** $\sum_{i=0}^{n-1} a_i x_{i,s} \le P_{\text{global}}^{\text{cap}}$
     - **Total mode:** $L_{\text{total}} + \sum_{i=0}^{n-1} (a_i - \ell_i) x_{i,s} \le P_{\text{global}}^{\text{cap}}$
  3. **Per-Controller Power Limit ($P_c^{\text{cap}}$ for each $c \in \text{controller\_power\_caps\_mw}$):**
     - **Active mode:** $\sum_{i \in M_c} a_i x_{i,s} \le P_c^{\text{cap}}$
     - **Total mode:** $L_c + \sum_{i \in M_c} (a_i - \ell_i) x_{i,s} \le P_c^{\text{cap}}$
  4. **Domain Power Limits:** Existing `domain_power_caps_mw` remain independently enforced.

*Edge-Case Guard:* If any dataset has a memory with $a_i < \ell_i$, session start is not guaranteed to be the intra-session maximum; `validate_schedule` should additionally verify interval-level peak power via `evaluate_schedule_time_power` in `"total"` mode whenever $\min_i(a_i - \ell_i) < 0$.

### 5.3 Engine Integration Points
1. **Preflight (`_check_single_memory_feasibility`):** For every memory $i$, check $a_i \le P_{c(i)}^{\text{cap}}$ (Active) or $L_{c(i)} + (a_i - \ell_i) \le P_{c(i)}^{\text{cap}}$ (Total) alongside global and domain caps. Reject immediately with a clear `INFEASIBLE` message naming the controller, memory, required power, and cap.
2. **CP-SAT (`run_cpsat_schedule`):** Add Constraint 5 looping over `sorted(scenario.controller_power_caps_mw.items())` using `POWER_SCALE = 1000` integer arithmetic.
3. **Greedy Heuristics (`_run_greedy_heuristic` — `FF`, `FFD`, `LPT`):** Track `ctrl_active[c]` and `ctrl_total[c]` (initialized to $L_c$ on session creation) per session in `raw_sessions`, and enforce the controller cap inside `can_place()`.
4. **Validation (`validate_schedule`):** Verify every session satisfies `ctrl_power <= cap + 1e-6` for every capped controller, recording explicit violations and setting `is_valid=False` on any breach.
5. **Dataset-Independent Leakage Loader:** Parameterize `power_profiles.csv` path / leakage lookup by dataset bundle (raising a clear `DatasetLoadError` if `"total"` mode is requested on a dataset without leakage profiles, rather than inventing leakage values).

---

## 6. Verification & Approval Gate
- **No files modified** outside creating `MBIST-OPTIMIZER/docs/CONTROLLER_POWER_HEADROOM_AUDIT.md`.
- **Waiting for user approval** before implementing per-controller power limits, API fields, or UI controls.
