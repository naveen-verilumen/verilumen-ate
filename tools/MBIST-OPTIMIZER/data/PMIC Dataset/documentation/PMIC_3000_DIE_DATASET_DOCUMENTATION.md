# PMIC MBIST Optimization Agent — 3,000 Mid-range Dies
## Complete Dataset Documentation (Task 1 Final Semantic Specification)

**Document ID:** `DOC-PMIC-3000-MBIST-V1.2`  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE DESIGN SPECIFICATION (DESIGN-ONLY — ZERO CODE MODIFICATIONS)**  
**Workspace:** `data/PMIC Dataset/`  
**Source File:** `data/PMIC Dataset/MAIN 3000 Dies data.xlsx` (`Datalog Mid-range`)  

---

> [!WARNING]
> ### Mandatory Synthetic Data Disclosures & Boundary Rules
> 1. **Synthetic Nature of Workbook:** The source workbook README discloses: *"All values in this workbook are synthetic. Nothing here is measured tester data."* Values reflect modeled estimates based on ATE demo parameters for a mid-range PMIC (PMIC-7A, 3,750 ms nominal die test time).
> 2. **Synthetic PMIC Memory Architecture:** Physical silicon PMIC memory netlists are proprietary. The 24-memory inventory is synthetic but architecturally grounded in real-world automotive/industrial PMIC design practices and workbook narrative clues (e.g. "Banks 2-7" in `Candidates`). Zero physical silicon netlist claims are made.
> 3. **Preservation of 21 Original MBIST Failure Labels:** The source workbook records `MBIST fail = 1` for exactly 21 dies. The workbook records **zero memory-level failure locations**. Under no circumstances will failures be assigned to specific memory IDs, inferred from bitcell sensitivity, or manufactured. Memory failure locations for original dies remain strictly **UNAVAILABLE**.
> 4. **Strict Layer Segregation:** Original die-level observations, baseline fault-free simulations, synthetic fault-injection experiments, and synthetic repair experiments must remain completely segregated in data semantics.
> 5. **No Test Skipping / Coverage Invariance:** MBIST tests are never skipped. Full March coverage is preserved on passing dies.
> 6. **Technique 3 Sample Size Reality:** Only **21 dies fail MBIST** ($0.70\%$ fail rate) across 3,000 dies (4.2 fails/lot). Machine learning classifiers are strictly exploratory; no claims of production calibration or validated risk tiers are made from this small positive population.
> 7. **Complete Workspace Isolation:** All generator scripts, schemas, datasets, validation reports, and documentation reside exclusively inside `data/PMIC Dataset/`. Zero files in `data/raw/` or `data/synthetic/` are modified.

---

## 1. System Overview & Source Workbook Audit

### 1.1 Source Hierarchy
- **File:** `MAIN 3000 Dies data.xlsx` (SHA-256: `59d8a5c94bd0d8b18d06bb4a38d73043d6807fd26c0a4aa457817b6dcec770a7`)
- **Worksheet:** `Datalog Mid-range`
- **Extracted Snapshot:** `source/die_master_source.csv` (SHA-256: `53d960c4b2739d139989732e35aee2b4d45908c458aeaf781cd6a82ddee1c887`)
- **Die Population:** Exactly **3,000 rows** across **5 lots** (`P72410`–`P72414`, 600 dies/lot) and **30 wafers** (6 wafers/lot, 100 dies/wafer).
- **ATE Test Blocks (12 Blocks):** Continuity, Leakage, IDDQ, DC parametric, Scan ATPG, MBIST, Func @Vmin, Func @Vmax, PLL lock, ADC linearity, Trim / fuse, Fmax search.
- **Fail Counts:** 2,809 Pass, 191 Fail. Exactly **21 dies fail MBIST** (20 unique fails + 1 multi-fail die `P72411-W04-081`).
- **MBIST Execution Time:** Mean 640.0 ms (range: 610.5–667.8 ms). Represents the **total aggregate ATE block test time**, not an individual memory duration.

---

## 2. Corrected Memory Architecture & Timing Model

### 2.1 The 24-Memory Inventory ($M = 24$)
The modeled PMIC-7A contains 24 embedded memory instances:

| Memory Class | Instances | Words | Width | Ports | Clock | Test Power | March SS Cycles | Time / Memory | Subtotal Time |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Core SRAM Lower** (`MEM_SRAM_B0`–`B3`) | 4 | 2,048 | 32 | 1 | 25 MHz | 4.5 mW | 90,112 | **3.60448 ms** | 14.41792 ms |
| **Core SRAM Upper** (`MEM_SRAM_B4`–`B7`) | 4 | 2,048 | 32 | 1 | 25 MHz | 4.5 mW | 90,112 | **3.60448 ms** | 14.41792 ms |
| **Sequencer Patch** (`MEM_SEQ_P0`–`P3`) | 4 | 512 | 32 | 1 | 25 MHz | 1.8 mW | 22,528 | **0.90112 ms** | 3.60448 ms |
| **Trim Register Files** (`MEM_TRIM_RF0`–`RF3`)| 4 | 256 | 16 | 1 | 25 MHz | 1.2 mW | 11,264 | **0.45056 ms** | 1.80224 ms |
| **ADC Telemetry FIFO** (`MEM_ADC_FIFO0`–`FIFO3`)| 4 | 512 | 16 | 2 | 20 MHz | 2.2 mW | 45,056 | **2.25280 ms** | 9.01120 ms |
| **Comm Buffers** (`MEM_COMM_BUF0`–`BUF3`) | 4 | 256 | 32 | 2 | 25 MHz | 1.5 mW | 22,528 | **0.90112 ms** | 3.60448 ms |
| **TOTALS** | **24**| - | - | - | - | **62.8 mW** | - | - | **46.85824 ms** |

### 2.2 Makespan Calculations
- **Theoretical Serial Makespan:** Sum of all 24 individual durations = **46.85824 ms** ($\approx \mathbf{46.86\text{ ms}}$).
- **Theoretical Parallel Makespan:** Bounded by `CTRL_SRAM_0` and `CTRL_SRAM_1` workloads ($4 \times 3.60448\text{ ms} = \mathbf{14.41792\text{ ms}} \approx \mathbf{14.42\text{ ms}}$).
- **Controller Workloads:**
  - `CTRL_SRAM_0`: 14.41792 ms (Critical path bottleneck)
  - `CTRL_SRAM_1`: 14.41792 ms (Critical path bottleneck)
  - `CTRL_ANA_0`: 12.61568 ms (Slack = 1.80224 ms)
  - `CTRL_SEQ_0`: 5.40672 ms (Slack = 9.01120 ms)
- **ATE Aggregate Reconciliation Disclosure (~640 ms):**
  $$\text{MBIST}_{\text{total}} = 60.0\text{ ms} (\text{setup}) + 14.41792\text{ ms} (\text{March parallel}) + 300.0\text{ ms} (\text{retention}) + \mathbf{185.58208\text{ ms}} (\text{residual}) + 80.0\text{ ms} (\text{settling}) = \mathbf{640.0\text{ ms}}.$$
  - *Explicit Disclosure:* The **185.58208 ms** component is a **mathematical residual**, not an independently measured tester duration. This scenario is **illustrative only**. We make no claim that this decomposition is validated or reproduces physical silicon execution time. The original workbook MBIST time remains strictly unchanged.

---

## 3. Multi-Dimensional Qualification Taxonomy

Every fault and algorithm entry is qualified across four independent dimensions:

1. **Simulator Primitive Support:**
   - `SUPPORTED_BY_SEQUENCE`: 12 hand-traced single-cell fault scenarios in `simulator.py` (SAF-0/1, TF-0w1/1w0, RDF-r0/r1, DRDF-r0r0/r1r1, WDF-w0/w1, CFid-0w1-a0-v1/a1-v0).
     - *Limitation:* Supported **only within the toy 1-bit, 1-port simulator**. Does **not** establish comprehensive fault coverage for multi-bit or multi-port PMIC memories.
   - `PARTIALLY_SUPPORTED`: Sequence sensitizes a subset of fault transitions.
   - `NOT_SUPPORTED_BY_SEQUENCE`: Sequence does not detect the fault primitive.
   - `UNKNOWN`: Primitives lacking simulator implementation (e.g. ADF, CFin).
2. **Memory Configuration Compatibility:**
   - `COMPATIBLE_1BIT_1PORT`: Single-port 1-bit arrays.
   - `INCOMPATIBLE_MULTIBIT_WORD`: Multi-bit words (unsupported by 1-bit simulator).
   - `INCOMPATIBLE_MULTIPORT`: Dual-port arrays (unsupported by 1-port simulator).
3. **Timing Model Eligibility:**
   - `ELIGIBLE_MARCH_SS`, `ELIGIBLE_MARCH_CM`, `ELIGIBLE_MATS_PLUS`: Approved baseline candidate models.
   - `PROVISIONAL_UNQUALIFIED_MARCH_LR`: Unqualified candidate from workbook notes. Excluded from production selection.
4. **Physical Silicon Qualification:**
   - `UNVERIFIED_SYNTHETIC_MODEL`, `NOT_SILICON_MEASURED`: Explicit notice that all parameters are synthetic assumptions.

---

## 4. Strict Data Semantics & Layer Segregation

```mermaid
graph TD
    subgraph Layer1 ["Layer 1: Original Observed Die-Level Data (Immutable)"]
        DM["die_master.csv<br/>(3,000 dies, 21 MBIST fails)"]
        DRF["die_risk_features.csv<br/>(Pre-MBIST features only)"]
    end

    subgraph Layer2 ["Layer 2: Baseline Modeled Architecture & Test Execution"]
        MC["memory_catalog.csv (24 memories)"]
        MTR["memory_test_results.csv (72,000 records)<br/>(Fault-Free Nominal Baseline Only)"]
    end

    subgraph Layer3 ["Layer 3: Independent Synthetic Experimentation"]
        SFE["synthetic_fault_experiments.csv<br/>(Controlled Injected Defects)"]
        SRE["synthetic_repair_experiments.csv<br/>(BIRA/BISR Spares Evaluation)"]
    end

    Layer1 -.->|"ZERO MIXING / NO INFERRED LOCATIONS"| Layer3
    Layer2 -.->|"SEPARATE EXPERIMENTAL TABLES"| Layer3
```

1. **Original Observed-at-Die-Level Synthetic Outcomes:**
   - Preserves all 21 original die-level failure labels (`MBIST fail = 1`).
   - Zero memory-level failure locations are assigned or inferred.
   - Repair eligibility for original dies is officially **UNAVAILABLE**.
2. **Baseline Modeled Memory Execution Records (`memory_test_results.csv`):**
   - Exactly **72,000 records** ($3000 \times 24$).
   - Represents **nominal fault-free baseline simulated test execution**.
   - `pass_fail_status = PASS_NOMINAL_MODEL`.
3. **Synthetic Fault-Injection Experiments (`synthetic_fault_experiments.csv`):**
   - Independent controlled defect injections.
   - Composite primary key: `(experiment_id, scenario_id, die_id, memory_id, fault_id)`.
   - Completely decoupled from the 21 original die-level failure labels.
4. **Synthetic BIRA/BISR Repair Experiments (`synthetic_repair_experiments.csv`):**
   - Evaluates whether explicitly injected synthetic faults in Core SRAM banks can be repaired by configured spare rows/columns.
   - **Zero repair success labels assigned to original dies.**

---

## 5. Power Architecture & Sensitivity Scenarios

- **Modeled Power Audit:** Total inventory power is **62.8 mW**. Maximum concurrent power under $C \le 1$ is **13.0 mW**.
- **Constraint Assessment:** Nominal 80.0 mW global cap and domain caps **do not bind**. Controller exclusivity ($C \le 1$) is the sole active constraint.
- **Configurable Sensitivity Stress Scenarios (Research Only):**
  - Scenario 1 (Nominal): $P_{\max} = 80.0\text{ mW}$ (makespan = 14.42 ms).
  - Scenario 2 (Moderate Margin): $P_{\max} = 11.0\text{ mW}$ (interleaves core and analog tests).
  - Scenario 3 (Strict Probe Cap): $P_{\max} = 8.0\text{ mW}$ (serializes Core SRAM controllers, makespan $\to 28.84\text{ ms}$).
  - Scenario 4 (Core Domain Cap): $P_{\text{core}} = 4.0\text{ mW}$ (serializes Core SRAM banks).
- **Silicon Disclosure:** All power limits and sensitivity thresholds are synthetic assumptions, not measured silicon power limits.

---

## 6. Technique 3 Limitations & Target Leakage Prevention

- **Sample Size Reality:** Only **21 MBIST fail labels** out of 3,000 dies ($0.70\%$, 4.2 fails/lot). 5-fold Leave-One-Lot-Out CV has only ~4 positive dies per test fold. High statistical variance is unavoidable; no claims of production calibration or validated risk tiers are made from this small population.
- **Feature Staging & Target Leakage Prevention:**
  - *Permitted Inputs:* Spatial features ($X, Y$, Wafer, Lot, Site) and Pre-MBIST Parametrics (`Continuity`, `Leakage`, `IDDQ`, `DC parametric`, `Scan ATPG` timings and flags).
  - *Strictly Excluded:* `MBIST time (ms)` and `MBIST fail` (target only), and all Post-MBIST tests (`Func @Vmin`, `Func @Vmax`, `PLL lock`, `ADC linearity`, `Trim/fuse`, `Fmax search`, `Total time`, `Blocks failed`, `Result`, `First fail`).
- **Zero Synthetic Labels:** No synthetic positive labels will be created to artificially inflate the training set.

---

## 7. Relational Dataset Schemas (12 Tables)

1. `die_master.csv`: 3,000 rows (original dies, lots, wafers, times, flags).
2. `memory_catalog.csv`: 24 rows (24 modeled PMIC memories).
3. `die_memory_map.csv`: 72,000 rows ($3000 \times 24$).
4. `march_catalog.csv`: 4 rows (MATS+, March C-, March SS, March LR [unqualified]).
5. `fault_catalog.csv`: 40 rows (qualified across the 4 independent dimensions).
6. `memory_test_results.csv`: Exactly 72,000 baseline fault-free simulation records.
7. `synthetic_fault_experiments.csv`: Controlled fault injection scenarios (composite primary key).
8. `controller_map.csv`: 24 rows (controller assignments, concurrency $C \le 1$).
9. `power_profiles.csv`: 24 rows (modeled power, IR-drop zones).
10. `die_risk_features.csv`: 3,000 rows (leakage-safe pre-MBIST features and targets).
11. `repair_resources.csv`: 8 rows (spares on Core SRAM Banks 0–7).
12. `synthetic_repair_experiments.csv`: Controlled BIRA/BISR repair evaluations on injected defects.

---

## 8. Decision Governance Summary

- **Approved:** 24-memory inventory, individual timings (3.60448, 0.90112, 0.45056, 2.25280, 0.90112 ms), 46.86 ms serial makespan, 14.42 ms parallel makespan, 4-controller architecture, 3-domain power architecture, 4-dimension qualification taxonomy, layer segregation policy.
- **Provisional:** March LR qualification, Technique 3 exploratory modeling with 21 labels.
- **Unresolved:** Physical silicon routing congestion (requires GDSII).
