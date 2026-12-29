# Global and Per-Controller Power Headroom — Verification & Final Design

**Date:** 2026-12-24  
**Status:** Design & Verification Specification (Read-Only; No Code Modified)  
**Companion Audit:** `docs/CONTROLLER_POWER_HEADROOM_AUDIT.md`

---

## 1. Source Verification & Reconciliation

All four controller peak-power calculations in `docs/CONTROLLER_POWER_HEADROOM_AUDIT.md` were verified row-by-row against `MBIST-OPTIMIZER/data/PMIC Dataset/generated/controller_map.csv` and `MBIST-OPTIMIZER/data/PMIC Dataset/generated/power_profiles.csv`. **Zero discrepancies** were found.

### 1.1 Exact Calculation Formulas

Let $M_c$ be the set of memories assigned to controller $c$ in `controller_map.csv`, with per-memory `active_power_mw` ($a_i$) and `leakage_power_mw` ($\ell_i$) from `power_profiles.csv`.

1. **Aggregate Controller Active Power:**
   $$A_c = \sum_{i \in M_c} a_i$$
2. **Aggregate Controller Idle Leakage:**
   $$L_c = \sum_{i \in M_c} \ell_i$$
3. **Controller Active Power in Session $S_s$:**
   $$P_{c,\text{active}}(S_s) = \sum_{i \in S_s \cap M_c} a_i$$
4. **Controller Total Power (Active + Idle Leakage) at Session $S_s$ Start:**
   $$P_{c,\text{total}}(S_s) = \sum_{i \in S_s \cap M_c} a_i + \sum_{i \in M_c \setminus S_s} \ell_i = L_c + \sum_{i \in S_s \cap M_c} (a_i - \ell_i)$$
   Under `controller_concurrency_limit = 1` ($|S_s \cap M_c| \le 1$) and $a_i > \ell_i$:
   $$\text{Peak}_{c,\text{total}}(C \le 1) = \max_{i \in M_c} \big(a_i + (L_c - \ell_i)\big) = L_c + \max_{i \in M_c} (a_i - \ell_i)$$

### 1.2 Row-by-Row Verification Table

| Controller | Memory Group (Count) | Domain | $a_i$ (mW) | $\ell_i$ (mW) | $a_i - \ell_i$ (mW) | Group Active (mW) | Group Leak (mW) |
|---|---|---|---:|---:|---:|---:|---:|
| `CTRL_ANA_0` | `MEM_ADC_FIFO0..3` (4) | `VDD_IO_ANA` | `2.2000` | `0.0200` | `2.1800` | `8.8000` | `0.0800` |
| `CTRL_ANA_0` | `MEM_COMM_BUF0..3` (4) | `VDD_IO_ANA` | `1.5000` | `0.0200` | `1.4800` | `6.0000` | `0.0800` |
| **`CTRL_ANA_0` Total** | **8 memories ($C \le 1$)** | `VDD_IO_ANA` | — | — | — | **`14.8000`** | **`0.1600`** |
| `CTRL_SEQ_0` | `MEM_SEQ_P0..3` (4) | `VDD_AON` | `1.8000` | `0.0500` | `1.7500` | `7.2000` | `0.2000` |
| `CTRL_SEQ_0` | `MEM_TRIM_RF0..3` (4) | `VDD_AON` | `1.2000` | `0.0100` | `1.1900` | `4.8000` | `0.0400` |
| **`CTRL_SEQ_0` Total** | **8 memories ($C \le 1$)** | `VDD_AON` | — | — | — | **`12.0000`** | **`0.2400`** |
| `CTRL_SRAM_0` | `MEM_SRAM_B0..3` (4) | `VDD_CORE` | `4.5000` | `0.0500` | `4.4500` | `18.0000` | `0.2000` |
| **`CTRL_SRAM_0` Total** | **4 memories ($C \le 1$)** | `VDD_CORE` | — | — | — | **`18.0000`** | **`0.2000`** |
| `CTRL_SRAM_1` | `MEM_SRAM_B4..7` (4) | `VDD_CORE` | `4.5000` | `0.0500` | `4.4500` | `18.0000` | `0.2000` |
| **`CTRL_SRAM_1` Total** | **4 memories ($C \le 1$)** | `VDD_CORE` | — | — | — | **`18.0000`** | **`0.2000`** |

**Reconciled Peak Total Power ($C \le 1$):**
- `CTRL_ANA_0`: `2.2000 + (0.1600 - 0.0200) = 2.3400 mW` (matches `aggregate_cycle_level_power`: `2.3400 mW`)
- `CTRL_SEQ_0`: `1.8000 + (0.2400 - 0.0500) = 1.9900 mW` (matches `aggregate_cycle_level_power`: `1.9900 mW`)
- `CTRL_SRAM_0`: `4.5000 + (0.2000 - 0.0500) = 4.6500 mW` (matches `aggregate_cycle_level_power`: `4.6500 mW`)
- `CTRL_SRAM_1`: `4.5000 + (0.2000 - 0.0500) = 4.6500 mW` (matches `aggregate_cycle_level_power`: `4.6500 mW`)

**Clarification on `80 mW` Active Session Ordering:**  
In `80 mW` Active (`18.02240 ms`), `aggregate_cycle_level_power` reports the *first* interval hitting `4.6500 mW` for `CTRL_SRAM_0` and `CTRL_SRAM_1` at `0.00–450.56 µs` (labeled `session_index = 1` / Session 2 in that schedule because Session 2 and Session 1 share identical `3.60448 ms` duration). Both controllers also reach `4.6500 mW` in other SRAM-active sessions.

---

## 2. Finalized Dataset-Independent Design

### 2.1 Dynamic Controller Discovery (No Hardcoded Controller Assumptions)
1. **Controller Set:** Discover controllers dynamically from `sorted(set(inventory.controller))` rather than hardcoding `EXPECTED_CONTROLLERS`.
2. **Concurrency Limits:** Represent per-controller concurrency limits as `controller_concurrency_limits: dict[str, int] | None = None`:
   - When `controller_exclusivity=True` and `controller_concurrency_limits` is `None`, default every discovered controller $c$ to $K_c = 1$.
   - When `controller_map.csv` (or another dataset's controller config) supplies `controller_concurrency_limit` $K_c \ge 1$, enforce $\sum_{i \in M_c} x_{i,s} \le K_c$.
3. **Dataset-Parameterized Leakage:** Load leakage values via a dataset-scoped mapping `{mem_id: leakage_power_mw}`:
   - In `"active"` mode, leakage is not required (so datasets without leakage profiles, such as legacy `memories.csv`, remain fully supported).
   - In `"total"` mode, if leakage profiles are absent or incomplete for `inventory.mem_id`, raise `DatasetLoadError` explicitly rather than inventing zero or synthetic leakage.

### 2.2 Scenario, Request, and Response Models (Additive)
- **`PMICScenarioConfig` (`pmic_engine.py`):**
  - Add `controller_power_caps_mw: dict[str, float] = field(default_factory=dict)`
  - Add `controller_concurrency_limits: dict[str, int] = field(default_factory=dict)`
  - Existing fields (`global_power_cap_mw`, `domain_power_caps_mw`, `power_limit_mode="active"`) remain unchanged.
- **API Requests (`PMICOptimizeRequest`, `PMICRecommendRequest`, `CyclePowerAnalysisRequest`):**
  - Add `controller_power_limits_mw: dict[str, float] | None = None`
- **API Responses (`PMICSessionResponse`, `PMICScheduleResponse`, `PMICRecommendResponse`):**
  - Additive optional fields (populated cleanly without altering existing KPIs):
    - `controller_power_mw: dict[str, float]` (per-session controller power under the active `power_limit_mode`)
    - `controller_headroom_mw: dict[str, float]` (for `PMICScheduleResponse` / `PMICRecommendResponse`: `round(cap_c - peak_ctrl_c, 3)` **only** for controllers present in `controller_power_caps_mw`; uncapped controllers are omitted rather than assigned invented headroom)

### 2.3 Simultaneous Algorithm Enforcement (Active & Total Modes)

Let $a_i$ be `inventory.power_mw[i]`, $\ell_i$ be leakage (`0.0` in `"active"` mode), $\Delta_i = a_i - \ell_i$, $L_{\text{total}} = \sum_{i=0}^{n-1} \ell_i$, and $L_c = \sum_{i \in M_c} \ell_i$.

| Algorithm | Global Power Constraint | Per-Controller Power Constraint ($c \in \text{caps}$) | Concurrency Constraint |
|---|---|---|---|
| **CP-SAT** (`run_cpsat_schedule`) | `scaled_L_total + sum(round(delta_i * 1000) * x[i, s]) <= scaled_global_cap` | `scaled_L_c + sum(round(delta_i * 1000) * x[i, s] for i in M_c) <= scaled_cap_c` | `sum(x[i, s] for i in M_c) <= K_c` |
| **FF / FFD / LPT** (`_run_greedy_heuristic`) | `session["total_chip_power"] + delta_i <= global_cap + 1e-6` | `session["ctrl_power"][c] + delta_i <= cap_c + 1e-6` (initialized to $L_c$ per session) | `session["ctrl_counts"][c] + 1 <= K_c` |
| **Serial** (`run_serial_schedule`) | Preflight + `validate_schedule` on 1-memory sessions | Preflight + `validate_schedule` on 1-memory sessions | Always $1 \le K_c$ |

*Note:* In `"active"` mode, $\ell_i = 0 \implies \Delta_i = a_i, L_{\text{total}} = 0, L_c = 0$, so the exact same linear code path handles both modes uniformly.

### 2.4 Validation Rules & Infeasibility Handling

1. **Input / API Validation (HTTP `422`):**
   - `power_limit_mode` must be `"active"` or `"total"`.
   - Every key in `controller_power_limits_mw` must exist in `set(inventory.controller)` (unknown controller IDs raise `SchedulingError` -> HTTP `422`).
   - Every value in `controller_power_limits_mw` must be finite and $> 0$ (non-positive or NaN/Inf raises `SchedulingError` -> HTTP `422`).
   - `max_sessions` in `run_cpsat_schedule` should default dynamically to `max(scenario.max_sessions, inventory.n)` when `scenario.max_sessions` is not explicitly tighter, avoiding hardcoded `24`-memory bounds.
2. **Preflight Single-Memory Feasibility (`_check_single_memory_feasibility`):**
   - For each memory $i$ with controller $c = c(i)$, compute single-memory controller power:
     - Active mode: $a_i$
     - Total mode: $L_c + (a_i - \ell_i)$
   - If this exceeds $P_c^{\text{cap}} + 10^{-6}$, immediately return `INFEASIBLE` with an explicit message naming `mem_id`, `controller_id`, required power, mode, and `cap_c`.
3. **Post-Schedule Validation (`validate_schedule`):**
   - Check coverage, duplicates, concurrency ($\le K_c$), global power cap, domain power caps, and every capped controller's power ($\le P_c^{\text{cap}} + 10^{-6}$) across every session.
   - **Edge-case guard for $\min_i (a_i - \ell_i) < 0$:** If any dataset has a memory whose leakage exceeds its active power, session start is not guaranteed to be the intra-session maximum; run interval-level peak verification via `evaluate_schedule_time_power` and reject if any interval breaches global or controller caps.
   - Record all controller violations in `PMICConstraintValidation.violations` and add `controller_power_satisfied: bool = True`.

### 2.5 Backward Compatibility Guarantees
- All 5 canonical `PMIC_SCENARIOS` remain untouched (`controller_power_caps_mw={}`, `power_limit_mode="active"`).
- Omitting `controller_power_limits_mw` and `power_limit_mode` on `/optimize`, `/recommend`, and `/cycle-power/analyze` produces byte-for-byte identical schedules, KPIs, and tie-breaks to current production behavior.
- Existing `PMICScheduleResponse` fields (`peak_power_mw`, `power_headroom_mw`, `total_makespan_ms`, `session_count`, `sessions[].total_power_mw`) preserve their exact semantics.
- Phases 2–6 (`time_power.py`, `cycle_generator.py`, `cycle_power_aggregator.py`, `CyclePowerAnalysisSection.tsx`) require no changes to existing calculations.

---

## 3. Approval Gate
- Read-only verification and design complete (`docs/CONTROLLER_POWER_HEADROOM_DESIGN.md` created; no code, datasets, APIs, or baselines modified).
- Waiting for approval to proceed with implementation.
