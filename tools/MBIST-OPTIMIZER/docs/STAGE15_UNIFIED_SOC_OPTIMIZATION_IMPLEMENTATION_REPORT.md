# Stage 15 — Unified SoC Optimization Platform Implementation Report

**Status**: IMPLEMENTED & VERIFIED  
**Architecture Plan Reference**: `docs/STAGE15_UNIFIED_SOC_OPTIMIZATION_PLAN.md` (Approved Plan V2.1)  
**Date**: November 2026  
**Target SoC**: PMIC-7A (24 Embedded Memories, 3 Power Domains, 4–7 BIST Controllers)

---

## 1. Executive Summary

Stage 15 successfully integrates all four independently developed optimization techniques of the MBIST-OPTIMIZER platform into a unified, coherent SoC-level optimization framework.

The four integrated techniques are:
1. **Technique 1 — Power-Aware MBIST Scheduling**: CP-SAT exact optimizer and deterministic heuristics (FFD, LPT, First-Fit) respecting controller exclusivity and domain/global power caps.
2. **Technique 2 — March Algorithm Optimization**: Dual timing hypotheses (Single-pass B1 vs. Dual-background B2) and qualitative theoretical fault coverage mapping (7 classes).
3. **Technique 3 — Defect-Risk Governance**: Permanent active refusal guard (`OptimizationRefused`, verified HTTP 403) and authoritative 20-fold LOLO cross-validation diagnostic provenance.
4. **Technique 4 — Controller Grouping & Area Modeling**: Architectural candidate exploration across $K \in [3, 8]$ controllers, physical routing HPWL, and gate-equivalent area proxies.

All existing technique implementations were strictly preserved without modification, refactoring, or dataset mutations. An adapter-based orchestration architecture (`backend/app/services/soc_optimizer/`) operates on detached in-memory objects, guaranteeing zero side effects.

---

## 2. Architectural Implementation & Adapter Pattern

### 2.1 Decoupled Adapter Architecture
To maintain the integrity of previously validated techniques, four clean adapter classes were implemented:
- **`SchedulingAdapter`** (`backend/app/services/soc_optimizer/adapters.py`):
  Interfaces with `PMICScheduleResult` and `run_cpsat_schedule()`. Injects power scenario configurations, enforces timeout controls, and handles deterministic heuristic fallbacks without modifying Technique 1 engine code.
- **`MarchAdapter`** (`backend/app/services/soc_optimizer/adapters.py`):
  Interfaces with `PMICMarchSelectionEngine`, computing per-memory durations under Hypothesis A (B1) or Hypothesis B (B2) and extracting theoretical fault classes.
- **`GroupingAdapter`** (`backend/app/services/soc_optimizer/adapters.py`):
  Interfaces with `PMICControllerGroupingOptimizer` and `pmic_area_model.py`. Maps memory instances to controllers, calculates routing HPWL, and computes total gate-equivalent area proxies.
- **`RiskGovernanceAdapter`** (`backend/app/services/soc_optimizer/adapters.py`):
  Interfaces with `RiskGovernanceService`. Directly audits the locked Parquet ledgers to extract 20-fold LOLO provenance and executes the refusal guard probe.

### 2.2 SoC Optimization Engine
The core orchestrator **`SoCOptimizationEngine`** (`backend/app/services/soc_optimizer/engine.py`) provides:
1. `evaluate_configuration`: Synthesizes a detached in-memory `Inventory` and evaluates the complete schedule, power load, area proxy, and fault models in one pass.
2. `compare_configurations`: Computes relative delta metrics and speedup percentages against the `INTEGRATED_MODEL_BASELINE`.
3. `explore_soc_pareto`: Executes a multi-objective Pareto exploration across grouping partitions and March policies.
4. `get_governance_context`: Exposes read-only governance diagnostics and safety metrics.

### 2.3 API Router Mounting
The router `backend/app/api/unified_soc.py` is mounted in `backend/app/main.py` under the `/api/soc-optimization` prefix:
- `GET /api/soc-optimization/presets`: Returns 6 canonical scenarios.
- `POST /api/soc-optimization/evaluate`: Evaluates an arbitrary configuration.
- `POST /api/soc-optimization/compare`: Returns side-by-side comparison tradeoffs.
- `GET /api/soc-optimization/pareto` & `POST /api/soc-optimization/pareto`: Multi-objective Pareto frontier.
- `GET /api/soc-optimization/governance-context`: Governance diagnostics and refusal status.

---

## 3. Baseline Reconciliation & Mathematical Verification

Stage 15 strictly disambiguates and reproduces both historical and integrated baselines down to the microsecond and decimal micrometer:

| Baseline Classification | Makespan ($ms$) | Area Proxy ($\mu\text{m}^2$) | Controller Count ($K$) | Quota Tuple $(q_{\text{core}}, q_{\text{aon}}, q_{\text{io}})$ | Description & Provenance |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **`PROJECT_REFERENCE_BASELINE`** | **14.41792** | **7,363.20** | 4 | $(2, 1, 1)$ | **Technique 4 Unconstrained Parallel Lower Bound** ($W_{\max} = \max_k \sum_{i \in C_k} t_i$). Assumes ideal unconstrained execution under March SS B2. Serial sum: $46.85824\text{ ms}$. |
| **`INTEGRATED_MODEL_BASELINE`** | **18.02240** | **7,363.20** | 4 | $(2, 1, 1)$ | **Synchronized CP-SAT Block Schedule Baseline**. Evaluated under nominal 80.0 mW global power cap with controller exclusivity across 8 test sessions. |

### 3.1 Synchronization Penalty Gap
The difference between the two figures represents the **Synchronization Penalty Gap**:
$$\Delta = 18.02240\text{ ms} - 14.41792\text{ ms} = 3.60448\text{ ms}$$
This gap is mathematically inevitable in block-based synchronized MBIST architectures:
- Within each session $s$, memories assigned to distinct controllers run concurrently.
- The session duration is dictated by the longest memory test within that session: $T_s = \max_{i \in S_s} t_i$.
- Shorter memories finish earlier, incurring idle time until all controllers in that session finish and synchronize before advancing to session $s+1$.
- Across all feasible candidate configurations, the test suite verifies that $Makespan \ge W_{\max}$ ($Concurrent\ Makespan \ge Bottleneck\ Controller\ Workload$).

### 3.2 Area Proxy Reconciliation
The previously erroneous $8,705.60\ \mu\text{m}^2$ figure was completely eliminated. The true area proxy for candidate `PMIC_GRP_K4_211_003` is:
$$\text{Area} = 4 \times 1,200.0\ (\text{base}) + 2,275.2\ (\text{collars}) + 40 \times (1.4 + 1.4 + 2.2 + 2.2)\ (\text{routing}) = 7,363.20\ \mu\text{m}^2$$
All responses carry the mandatory disclosure tag:
`ASSUMED_GATE_EQUIVALENT_PROXY_NOT_MEASURED_GDSII`.

---

## 4. Canonical Architectural Scenario Presets

The platform defines six canonical presets (`backend/app/services/soc_optimizer/presets.py`) spanning the design space:

1. **`PRESET_BASELINE_SS_K4` (`INTEGRATED_MODEL_BASELINE`)**:
   - March Policy: `CONSERVATIVE` (March SS 22N on all 24 memories)
   - Grouping: `PMIC_GRP_K4_211_003` ($K=4$, Quota: 2, 1, 1)
   - Power Scenario: Nominal 80.0 mW
   - **Makespan**: **18.02240 ms** (8 sessions, 0.0% speedup)
   - **Area Proxy**: **7,363.20 µm²** (0.0% overhead)
   - **Fault Coverage**: `THEORETICAL_STATIC_AND_DYNAMIC` (7 classes)
2. **`PRESET_BALANCED_K4`**:
   - March Policy: `BALANCED` (March SS on 8 Core SRAMs, March C- on 16 Peripherals)
   - Grouping: `PMIC_GRP_K4_211_003` ($K=4$)
   - **Makespan**: **16.05632 ms** (+10.91% speedup)
   - **Area Proxy**: **7,363.20 µm²** (0.0% overhead)
   - **Fault Coverage**: `THEORETICAL_FULL_STATIC` (5 classes; drops dynamic DRDF, WDF)
3. **`PRESET_SPEED_PARETO_K6`**:
   - March Policy: `BALANCED`
   - Grouping: `PMIC_GRP_K6_411_031` ($K=6$, Quota: 4, 1, 1)
   - **Makespan**: **10.89536 ms** (+39.55% speedup)
   - **Area Proxy**: **9,747.20 µm²** (+32.38% overhead)
   - **Fault Coverage**: `THEORETICAL_FULL_STATIC` (5 classes)
4. **`PRESET_MAX_PARALLEL_K7`**:
   - March Policy: `TIME_OPTIMIZED` (Minimal screening baseline)
   - Grouping: `PMIC_GRP_K7_412_072` ($K=7$, Quota: 4, 1, 2)
   - **Makespan**: **2.45760 ms** (+86.36% speedup)
   - **Area Proxy**: **10,939.20 µm²** (+48.57% overhead)
   - **Fault Coverage**: `THEORETICAL_MINIMAL_STATIC` (2 classes: SAF, RDF)
5. **`PRESET_LOW_POWER_THROTTLED`**:
   - March Policy: `CONSERVATIVE`
   - Grouping: `PMIC_GRP_K4_211_003` ($K=4$)
   - Power Scenario: Strict 8.0 mW global cap
   - **Makespan**: **28.83584 ms** (-59.99% speedup / throttled)
   - **Area Proxy**: **7,363.20 µm²**
   - **Fault Coverage**: `THEORETICAL_STATIC_AND_DYNAMIC` (7 classes)
6. **`PRESET_AREA_MINIMIZED_K3`**:
   - March Policy: `CONSERVATIVE`
   - Grouping: `PMIC_GRP_K3_111_001` ($K=3$, Quota: 1, 1, 1)
   - **Makespan**: **28.83584 ms** (-59.99% speedup)
   - **Area Proxy**: **6,155.20 µm²** (-16.41% overhead / area savings)
   - **Fault Coverage**: `THEORETICAL_STATIC_AND_DYNAMIC` (7 classes)

---

## 5. Multi-Objective Pareto Exploration & Solver Semantics

### 5.1 Multi-Objective Non-Domination
A design point $A$ dominates design point $B$ if and only if $A$ is feasible and:
$$Makespan(A) \le Makespan(B) \quad \land \quad AreaProxy(A) \le AreaProxy(B) \quad \land \quad FaultClasses(A) \ge FaultClasses(B)$$
with at least one strict inequality.

The Pareto exploration evaluates 18 representative candidate points, isolating:
- **11 Non-Dominated Pareto Candidates** forming the optimal trade-off frontier.
- **4 Dominated Feasible Candidates** (e.g. sub-optimal controller partitions).
- **1 Infeasible Stress Candidate** (global power cap lower than memory test power).
- **2 Reference Benchmarks**:
  - `REF_BENCHMARK_K1_GLOBAL_SERIAL`: Makespan $46.85824\text{ ms}$, Area $7,667.20\ \mu\text{m}^2$.
  - `REF_BENCHMARK_K24_MAX_PARALLELISM`: Makespan $3.60448\text{ ms}$, Area $31,075.20\ \mu\text{m}^2$.

### 5.2 Solver Status Wording & Infeasibility Handling
The solver reports four mutually exclusive statuses:
- **`OPTIMAL`**: Returned only when CP-SAT proves global mathematical optimality.
- **`FEASIBLE_NOT_PROVEN_OPTIMAL`**: Returned for heuristic solutions (FFD, LPT) or when CP-SAT finds a feasible assignment but times out before proof.
- **`INFEASIBLE`**: Constraint violation or mathematical proof that no feasible assignment exists.
- **`TIMEOUT_NO_FEASIBLE_SOLUTION`**: Solver timed out without finding any feasible assignment.

When an infeasible candidate is evaluated:
- `concurrent_makespan_ms = None` (RFC 8259 JSON `null`)
- `synchronization_gap_ms = None`
- `speedup_vs_baseline_pct = None`
- `is_feasible = False`
- `rejection_reasons` explicitly states the exact violation (e.g., `Memory MEM_ADC_FIFO0 requires 2.20 mW, exceeding global power cap of 1.00 mW.`).

---

## 6. Offline Governance & Safety Refusal Compliance

Technique 3 offline governance diagnostics are seamlessly surfaced in the platform with mandatory safety guards permanently active:
- **Refusal Guard**: Status `LOCKED_EXPERIMENTAL_REFUSAL_GUARD_ACTIVE`. Production risk-model training and test skipping are permanently refused (verified HTTP 403 `OptimizationRefused`).
- **Evaluation Protocol Provenance**:
  - Outer LOLO Folds: 20
  - Primary Calibration Partitions: 100
  - Nested Cutoff Partitions: 400
  - Total Fitted Partitions: 500
  - Base Model Fits: 1,500 (3 models $\times$ 500 partitions)
  - Calibrator Fits: 3,000 (2 calibrators $\times$ 3 models $\times$ 500 partitions)
  - Locked Cutoffs: 300
- **Dataset Distinctions**:
  - The 20-fold LOLO study was conducted on the separate 76,080-record modeling dataset (`data/raw/die_results.csv`, 72,721 eligible dies), distinct from PMIC-7A device data (3,000 dies).
  - Modeled low-risk tier false-negative prevalence: 378.37/M population pooled prevalence, 385.87/M outer-fold mean rate.

---

## 7. Frontend User Interface Implementation

The existing primary MBIST-OPTIMIZER layout and navigation hierarchy were 100% preserved. Under the **General** navigation group, a new link `Unified SoC Platform` navigates to `/soc-optimization`.

The React interface (`frontend/src/features/unified_soc/`) delivers:
1. **`SoCGovernanceBanner`**: Prominent amber safety alert communicating permanent active refusal guard status and LOLO CV provenance.
2. **`SoCPresetsBar`**: Interactive quick-selection cards for all 6 canonical presets plus a "Configure Custom Scenario" action.
3. **`SoCKpiGrid`**: 6 dedicated cards displaying Concurrent Makespan, Speedup vs Model Baseline, Area Proxy, Peak Power Consumption, Power Headroom, and Fault Coverage Classification.
4. **`SoCParetoBubbleChart`**: Interactive 2D scatter visualization plotting Makespan vs. Area Proxy, with bubble size dynamically scaling with unique supported theoretical fault classes, geometric markers for categorical fault coverage levels ($\blacklozenge$ Dynamic, $\blacksquare$ Full Static, $\bullet$ Minimal Static), and Pareto frontier curve. Tooltip displays covered and dropped classes.
5. **`SoCScheduleGantt`**: Visual timeline detailing synchronized test sessions, power load per session, active controllers, and memory blocks.
6. **`SoCTradeoffMatrix`**: Side-by-side comparative table detailing speedup %, area overhead %, power, and feasibility.
7. **`SoCConfigurationModal`**: Interactive configuration dialog for selecting March policies, grouping candidates, scheduling algorithms, power scenarios, solver timeout modes (10s default vs 3s interactive), and heuristic fallbacks.

---

## 8. Verification and Test Results

### 8.1 Dedicated Test Suite
`backend/tests/test_unified_soc_optimization.py`: **20 passed in 30.67 seconds**.
- Test 1: Adapter isolation & in-memory execution.
- Test 2: Reproduction of `PROJECT_REFERENCE_BASELINE` (14.41792 ms, 7,363.20 µm², 46.85824 ms).
- Test 3: Reproduction of `INTEGRATED_MODEL_BASELINE` (18.02240 ms, 3.60448 ms gap, 7,363.20 µm²).
- Test 4: Verification that concurrent makespan $\ge$ bottleneck controller workload.
- Test 5: Theoretical fault coverage classification (7, 5, 2 classes).
- Test 6: Infeasible configuration handling (`makespan_ms = null`).
- Test 7: Separation of configured timeout vs observed solver runtime.
- Test 8: Deterministic heuristic fallback (never labeled `OPTIMAL`).
- Test 9: Multi-objective Pareto non-domination proof.
- Test 10: Reference benchmarks segregation (K=1, K=24).
- Test 11: Governance 20-fold LOLO provenance audit.
- Test 12: Mandatory area and silicon disclosure tags.
- Test 13: Six canonical presets catalog integrity.
- Test 14: Side-by-side tradeoff calculations.
- Test 15: Custom March and controller overrides.
- Test 16: API `/presets` endpoint.
- Test 17: API `/evaluate` and `/compare` endpoints.
- Test 18: API `/pareto` and `/governance-context` endpoints.
- Test 19: Fault class alias deduplication and canonical set bounds.
- Test 20: Mathematical precision of power headroom and speedup calculation.

### 8.2 Frontend Production Build
`npm run build` (`tsc --noEmit && vite build`):
- TypeScript verification: **0 errors**.
- Vite production bundle: **✓ built in 7.18s**.

---

## 9. Final Dashboard and Verification Reconciliation

### 9.1 KPI Completeness (6 Dedicated Metric Cards)
The primary KPI presentation was updated to provide first-class visibility for all six required metrics in `SoCKpiGrid`:
1. **Concurrent Makespan**: Real-time test makespan in milliseconds with controller workload and synchronization gap subtext.
2. **Speedup vs Baseline**: Computed strictly against the 18.02240 ms `INTEGRATED_MODEL_BASELINE`:
   $$\text{Speedup} = \frac{18.02240 - \text{Makespan}}{18.02240} \times 100\%$$
3. **Silicon Area Proxy**: Total gate-equivalent proxy area with overhead % relative to 7,363.20 µm² and controller count $K$.
4. **Peak Power Consumption**: Total peak power across sessions with domain breakdowns (`VDD_CORE`, `VDD_AON`, `VDD_IO_ANA`).
5. **Power Headroom**: Calculated strictly from actual scenario constraints and reported power consumption:
   $$\text{Headroom} = P_{\text{scenario\_cap}} - P_{\text{peak}}$$
   Returns `"Unconstrained"` when no global power limit is enforced.
6. **Theoretical Fault Coverage**: Displays unique supported fault class count (7, 5, or 2), categorical classification, and dropped classes list.

### 9.2 Unique Fault-Class Counting & Alias Handling
- **Deduplication Invariant**: The theoretical fault space is strictly bounded by `THEORETICAL_FAULT_CLASSES = {"SAF", "TF", "AF", "CFid", "RDF", "DRDF", "WDF"}` (7 canonical classes). Aliases such as SAF-0/SAF-1 and 0w1/1w0 are unified. Duplicate catalog entries cannot inflate class counts.
- **Dynamic Bubble Sizing**: In `SoCParetoBubbleChart`, bubble radius scales strictly with the number of unique supported fault classes:
  $$r = 3.5 + 1.25 \times N_{\text{classes}}$$
  yielding $6.0\text{px}$ for 2 classes (Minimal Static), $9.75\text{px}$ for 5 classes (Full Static), and $12.25\text{px}$ for 7 classes (Dynamic).
- **Interactive Tooltips**: Tooltips display both covered classes and dropped classes alongside the mandatory disclaimer: `THEORETICAL_FAULT_MODEL (zero physical PMIC silicon qualification)`.

### 9.3 Configuration Modal Capabilities
`SoCConfigurationModal` enables comprehensive scenario exploration:
- **March Selection Policy**: Conservative (7 classes), Balanced (5 classes), Time-Optimized (2 classes).
- **Controller Grouping**: $K=3$ (Min Area), $K=4$ (Baseline), $K=4$ (Non-Pareto), $K=6$ (Pareto), $K=7$ (Max Parallel).
- **Scheduling Algorithm**: CP-SAT (Exact Optimizer), FFD (Deterministic), LPT, First-Fit, Serial.
- **Power Scenario**: Nominal 80 mW, Moderate 12 mW, Strict 8 mW, Core Throttled 5 mW, and custom cap override.
- **Solver Timeout Modes**: Dedicated options for **10-Second Default Optimality Mode** (exhaustive proof) and **3-Second Interactive Mode** (rapid exploration), with optional custom timeout.
- **Heuristic Fallback**: Toggle to enable deterministic FFD fallback on CP-SAT timeout.
- **Refusal Guard Compliance**: No controls exist that activate Technique 3 production training or prediction.

### 9.4 Application-Level Route Verification
All nine application routes were verified at the application level using Puppeteer against the active production build with API proxy:
- **`GET /`**: **HTTP 200 — PASS** (DOM verified, screenshot: `01_overview.png`)
- **`GET /scheduling`**: **HTTP 200 — PASS** (DOM verified, screenshot: `02_scheduling.png`)
- **`GET /technique-2`**: **HTTP 200 — PASS** (DOM verified, screenshot: `03_technique2.png`)
- **`GET /march`**: **HTTP 200 — PASS** (DOM verified, screenshot: `04_march.png`)
- **`GET /fault-risk`**: **HTTP 200 — PASS** (DOM verified, screenshot: `05_fault_risk.png`)
- **`GET /risk`**: **HTTP 200 — PASS** (DOM verified, screenshot: `06_risk.png`)
- **`GET /repair`**: **HTTP 200 — PASS** (DOM verified, screenshot: `07_repair.png`)
- **`GET /reports`**: **HTTP 200 — PASS** (DOM verified, screenshot: `08_reports.png`)
- **`GET /soc-optimization`**: **HTTP 200 — PASS** (DOM verified, screenshot: `09_soc_optimization.png`)

All screenshots were archived in `docs/screenshots_stage15_routes/` and copied to the system artifact directory.

---

## 10. Conclusion

Stage 15 final reconciliation is complete. All KPI presentations, fault-class counting algorithms, modal controls, and application routes are mathematically verified and functionally validated.

## 11. Testing Time vs. Area configuration names

The Testing Time vs. Area graph now plots the same six saved configuration results that power the strategy cards. Each point uses that card's display name:

| Card | Preset id | Saved configuration name |
| --- | --- | --- |
| Standard | `PRESET_BASELINE_SS_K4` | Integrated Model Baseline (March SS, K=4) |
| Balanced | `PRESET_BALANCED_K4` | Balanced Candidate (K=4) |
| Faster Testing | `PRESET_SPEED_PARETO_K6` | High Throughput (K=6 Pareto) |
| Maximum Speed | `PRESET_MAX_PARALLEL_K7` | Max Parallel (K=7 Pareto, Time-Opt) |
| Power Saving | `PRESET_LOW_POWER_THROTTLED` | Low Power Throttled (Strict 8mW) |
| Minimum Area | `PRESET_AREA_MINIMIZED_K3` | Area Minimized (K=3) |

The display names live in `CONFIGURATION_DISPLAY_NAME` in `SoCPresetsBar.tsx`. The graph reads them from there. Time, controller count, power, power limit, and area are the comparison result already shown on the matching card. They are not new constants.

A point is green when that saved result is already marked `is_pareto_optimal` in the comparison trade-off summary. Otherwise it stays grey. The dashed green line still joins the green points. The baseline reference line is still `model_baseline_makespan_ms`. The selected configuration is the one whose saved `config_name` matches the open card, drawn with the existing light ring. Grouping id is not used for that highlight, because Standard, Balanced, and Power Saving share one grouping id.

The hover tooltip shows the configuration name, testing time, controllers used, power consumption, power limit, estimated hardware area, and whether the point is a best trade-off configuration. The name is also drawn beside the point.

Checked on the running page: all six tooltips matched the six cards. Power Saving is the grey point at 28.83584 ms, 4 controllers, 7.90 mW, 8 mW limit, and 7,363.2 µm², and it is not a best trade-off. Selecting it highlighted only that point and marked its card Viewing. Desktop and a 390 px width kept the page within the viewport. `npm run build` was run after the change.

The Pareto exploration endpoint and its selection rule were not modified. This graph no longer plots that wider candidate set. Scheduling, configuration generation, timing, power limits, and area calculations were not modified.

