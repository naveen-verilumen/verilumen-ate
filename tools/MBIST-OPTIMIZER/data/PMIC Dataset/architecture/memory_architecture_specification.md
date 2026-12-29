# PMIC-7A Synthetic Memory Architecture Specification
## Final Data Semantics & Architecture Specification (Task 1)

**Document ID:** `ARCH-PMIC-3000-SYNTH-V1.2`  
**Date:** 2026-11-16  
**Status:** **AUTHORITATIVE DESIGN SPECIFICATION (DESIGN-ONLY — STRICT STOP CONDITION)**  
**Authoritative Workspace:** `data/PMIC Dataset/architecture/`  
**Configuration File:** [`config/pmic_memory_architecture.json`](file:///c:/Users/Keerthan/OneDrive/Desktop/MBIST%20TTO/MBIST-OPTIMIZER/data/PMIC%20Dataset/config/pmic_memory_architecture.json)  

---

> [!WARNING]
> ### Mandatory Synthetic Data Disclosures & Boundary Rules
> 1. **Synthetic Nature of Workbook:** The source workbook README discloses: *"All values in this workbook are synthetic. Nothing here is measured tester data."* Values reflect modeled estimates based on ATE demo parameters for a mid-range PMIC (PMIC-7A, 3,750 ms nominal die test time).
> 2. **Synthetic PMIC Architecture Assumption:** Physical PMIC memory netlists are proprietary. The 24-memory inventory is a synthetic engineering model grounded in PMIC design practices and workbook narrative clues (e.g. "Banks 2-7" in `Candidates`). Zero physical silicon netlist claims are made.
> 3. **Preservation of 21 Original MBIST Failure Labels:** The source workbook records `MBIST fail = 1` for exactly 21 dies. The workbook records **zero memory-level failure locations**. Under no circumstances will failures be assigned to specific memory IDs, inferred from bitcell sensitivity, or manufactured. Memory failure locations for original dies remain strictly **UNAVAILABLE**.
> 4. **Strict Layer Segregation:** Original die-level observations, baseline fault-free simulations, synthetic fault-injection experiments, and synthetic repair experiments must remain completely segregated in data semantics.
> 5. **No Test Skipping / Coverage Invariance:** MBIST tests are never skipped. Full March coverage is preserved on passing dies.
> 6. **Strict Stop Condition:** Task 1 is strictly design-only. No synthetic dataset generator will execute until explicit authorization is granted.

---

## 1. System Profile & Memory Category Justification

### 1.1 PMIC-7A Device Profile
The target device is modeled on a mid-range automotive/industrial multi-rail Power Management IC (**PMIC-7A**):
- **Die Dimensions:** $4.0\text{ mm} \times 4.0\text{ mm}$ (Die Area: $16.0\text{ mm}^2$).
- **Silicon Partitioning:** $\approx 70\%$ of silicon area is occupied by high-voltage DMOS power FETs, charge pumps, inductive switching regulators, and analog bandgap references.
- **Digital Core & Telemetry Area:** $\approx 30\%$ of silicon area ($4.8\text{ mm}^2$) houses the digital power sequencer, fault management state machines, telemetry ADC DSP, communication interfaces, and embedded memory arrays.
- **MBIST Test Clocks:** Default $f_{\text{MBIST}} = 25.0\text{ MHz}$ ($T_{\text{clk}} = 0.04\ \mu\text{s}$). Low-power analog telemetry buffers run at $20.0\text{ MHz}$ ($T_{\text{clk}} = 0.05\ \mu\text{s}$).

### 1.2 Memory Category Justification
Each of the five memory categories represents an authentic functional requirement in a modern programmable PMIC:
1. **Core SRAM Banks 0–7 (64 KB total):** The primary data and program memory for the on-chip microcontroller / DSP managing multi-rail dynamic voltage scaling (DVS) and power sequencing. Grounded directly in the workbook's narrative in sheet `Candidates` (row 13: *"March LR on banks 2-7... No coupling faults on banks 2-7 in 9 months"*). These larger arrays justify dedicated hardware redundancy (spare row/column).
2. **Digital Sequencer Patch RAMs (8 KB total):** Contains programmable microcode routines for rail power-up / power-down timing, soft-start slopes, and fault-handling state machines. Uses high-reliability (`HC` bitcells) for robust low-voltage operation ($V_{\min}$).
3. **Trim & Calibration Register Files (2 KB total):** Stores factory-programmed analog trim codes for bandgap reference voltages, internal oscillator frequencies, and current-limit DACs. Dual-port register files (`RF_2P`) allow asynchronous readout during analog operation. Under MBIST test mode, they execute single-port test sequences.
4. **ADC Telemetry FIFOs (4 KB total):** Dual-port circular buffers storing voltage, current, and temperature samples converted by the on-chip 12-bit ADC. Dual-port architecture allows the ADC to push conversion results while the CPU reads them concurrently.
5. **Communication Buffers (4 KB total):** Dual-port message mailboxes for external communication (I2C, SPMI, SPI) between the PMIC and the host application processor.

---

## 2. Memory Inventory & Individual Timing Calculations

Under the approved March SS timing formula ($22N \times 2\text{ backgrounds} \times \text{ports}$):
$$\text{cycles} = 22 \times \text{words} \times 2 \times \text{test\_ports}, \quad \text{time\_ms} = \frac{\text{cycles}}{f_{\text{MBIST\_MHz}} \times 10^3}$$

The inventory specifies exactly **24 embedded memory instances** ($M = 24$):

| Class | Memory IDs | Count | Type | Bitcell | Words | Width | Test Ports | Clock | Test Power | March SS Cycles | Time per Memory (ms) | Subtotal Time (ms) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Core SRAM Lower** | `MEM_SRAM_B0`–`B3` | 4 | `SRAM_SP` | HD | 2,048 | 32 | 1 | 25.0 MHz | 4.5 mW | 90,112 | **3.60448** | 14.41792 |
| **Core SRAM Upper** | `MEM_SRAM_B4`–`B7` | 4 | `SRAM_SP` | HD | 2,048 | 32 | 1 | 25.0 MHz | 4.5 mW | 90,112 | **3.60448** | 14.41792 |
| **Sequencer Patch** | `MEM_SEQ_P0`–`P3` | 4 | `SRAM_SP` | HC | 512 | 32 | 1 | 25.0 MHz | 1.8 mW | 22,528 | **0.90112** | 3.60448 |
| **Trim Register Files**| `MEM_TRIM_RF0`–`RF3` | 4 | `RF_2P` | HC | 256 | 16 | 1 | 25.0 MHz | 1.2 mW | 11,264 | **0.45056** | 1.80224 |
| **ADC Telemetry FIFO**| `MEM_ADC_FIFO0`–`FIFO3`| 4 | `SRAM_DP` | HC | 512 | 16 | 2 | 20.0 MHz | 2.2 mW | 45,056 | **2.25280** | 9.01120 |
| **Comm Buffers** | `MEM_COMM_BUF0`–`BUF3` | 4 | `SRAM_DP` | HD | 256 | 32 | 2 | 25.0 MHz | 1.5 mW | 22,528 | **0.90112** | 3.60448 |
| **TOTALS** | - | **24**| - | - | - | - | - | - | **62.8 mW** | - | - | **46.85824 ms** |

### 2.1 Theoretical Serial Makespan
Summing all 24 individual execution times:
$$\text{makespan}_{\text{serial}} = 28.83584 + 3.60448 + 1.80224 + 9.01120 + 3.60448 = \mathbf{46.85824\text{ ms}} \approx \mathbf{46.86\text{ ms}}.$$

---

## 3. Controller Architecture & Critical Path Scheduling Analysis

### 3.1 Controller Workloads
The 24 memories are partitioned across **4 physical MBIST controllers**:
- `CTRL_SRAM_0` (Banks 0–3): $4 \times 3.60448 = \mathbf{14.41792\text{ ms}}$ (**Critical Path Bottleneck**)
- `CTRL_SRAM_1` (Banks 4–7): $4 \times 3.60448 = \mathbf{14.41792\text{ ms}}$ (**Critical Path Bottleneck**)
- `CTRL_ANA_0` (4 FIFOs + 4 Comm): $9.01120 + 3.60448 = \mathbf{12.61568\text{ ms}}$ (Slack = $1.80224\text{ ms}$)
- `CTRL_SEQ_0` (4 Patch + 4 Trim): $3.60448 + 1.80224 = \mathbf{5.40672\text{ ms}}$ (Slack = $9.01120\text{ ms}$)

### 3.2 Theoretical Parallel Makespan
Under controller exclusivity ($C \le 1$), the makespan is strictly:
$$\text{makespan}_{\text{parallel}} = \max(14.418, 14.418, 12.616, 5.407) = \mathbf{14.41792\text{ ms}} \approx \mathbf{14.42\text{ ms}}.$$

### 3.3 ATE Aggregate MBIST Time Disclosure (Illustrative Reconciliation Only)
The tester's mean `MBIST time (ms)` of **640.0 ms** is an aggregate die-level benchmark, not an individual memory duration. The proposed decomposition:
$$\mathbf{640.0\text{ ms}} \approx 60.0\text{ ms} (\text{setup}) + 14.41792\text{ ms} (\text{March parallel}) + 300.0\text{ ms} (\text{retention}) + \mathbf{185.58208\text{ ms}} (\text{residual}) + 80.0\text{ ms} (\text{settling})$$
- **Explicit Residual Disclosure:** The **185.58208 ms** component is a **mathematical residual**, not an independently measured tester duration.
- **No Claim of Silicon Validation:** This scenario is **illustrative only**. We make no claim that this decomposition is validated or reproduces physical silicon execution time. The original workbook MBIST time remains strictly unchanged.

---

## 4. Multi-Dimensional Qualification Taxonomy

To prevent conflation of simulator support, hardware compatibility, and silicon reality, every fault and algorithm entry is qualified across four independent dimensions:

| Dimension | Scope | Permitted Values | Definition |
| :--- | :--- | :--- | :--- |
| **1. Simulator Primitive Support** | Algorithm/Fault | `SUPPORTED_BY_SEQUENCE`, `PARTIALLY_SUPPORTED`, `NOT_SUPPORTED_BY_SEQUENCE`, `UNKNOWN` | Whether the single-bit, single-port toy simulator has a verified state machine for this fault primitive. |
| **2. Memory Config Compatibility** | Memory Instance | `COMPATIBLE_1BIT_1PORT`, `INCOMPATIBLE_MULTIBIT_WORD`, `INCOMPATIBLE_MULTIPORT` | Whether the memory's physical width and port count match the restricted simulator. |
| **3. Timing Model Eligibility** | March Sequence | `ELIGIBLE_MARCH_SS`, `ELIGIBLE_MARCH_CM`, `ELIGIBLE_MATS_PLUS`, `PROVISIONAL_UNQUALIFIED_MARCH_LR` | Whether the algorithm's cycle equation is approved for makespan calculation. |
| **4. Physical Silicon Qualification**| Silicon Reality | `UNVERIFIED_SYNTHETIC_MODEL`, `NOT_SILICON_MEASURED` | Explicit notice that all models are synthetic assumptions. |

### 4.1 Fault Catalog Classification (40 Scenarios)
- **Tier 1 — Validated Simulator-Supported (12 Scenarios):** The 12 hand-traced single-cell primitives in `simulator.py` (SAF-0/1, TF-0w1/1w0, RDF-r0/r1, DRDF-r0r0/r1r1, WDF-w0/w1, CFid-0w1-a0-v1/a1-v0).
  - *Limitation Disclosure:* These 12 scenarios are verified **only within the toy 1-bit, 1-port simulator**. They do **not** establish comprehensive fault coverage for the 24-memory PMIC architecture, which includes multi-bit and multi-port memories.
- **Tier 2 — Unsupported Configurations (10 Scenarios):**
  - **ADF (Address Decoder Faults):** Lacks state machine implementation (`UNKNOWN` in `checker.py`).
  - **CFin (Inversion Coupling Faults):** Untraced in `simulator.py`.
  - **Multi-Port & Multi-Bit Word Configurations:** Flagged as `INCOMPATIBLE_MULTIPORT` or `INCOMPATIBLE_MULTIBIT_WORD`.
- **Tier 3 — Additional Synthetic Experimental Scenarios (18 Scenarios):** Modeled coupling primitives and disturb variations, explicitly labeled as synthetic assumptions.

### 4.2 March Algorithm Status
- **MATS+ (5 ops), March C- (10 ops), March SS (22 ops):** `QUALIFIED_BASELINE`.
- **March LR (14 ops):** `PROVISIONAL_UNQUALIFIED`. Excluded from production algorithm selection until its sequence and fault coverage are independently certified.

---

## 5. Strict Data Semantics & Layer Segregation

To guarantee absolute data integrity, the dataset enforces strict separation between observational and experimental records:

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

## 6. Power Architecture & Sensitivity Scenarios

- **Modeled Power Audit:** Total inventory power is **62.8 mW**. Maximum concurrent power under $C \le 1$ is **13.0 mW**.
- **Constraint Assessment:** Nominal 80.0 mW global cap and domain caps **do not bind**. Controller exclusivity ($C \le 1$) is the sole active constraint.
- **Configurable Sensitivity Stress Scenarios (Research Only):**
  - Scenario 1 (Nominal): $P_{\max} = 80.0\text{ mW}$ (makespan = 14.42 ms).
  - Scenario 2 (Moderate Margin): $P_{\max} = 11.0\text{ mW}$ (interleaves core and analog tests).
  - Scenario 3 (Strict Probe Cap): $P_{\max} = 8.0\text{ mW}$ (serializes Core SRAM controllers, makespan $\to 28.84\text{ ms}$).
  - Scenario 4 (Core Domain Cap): $P_{\text{core}} = 4.0\text{ mW}$ (serializes Core SRAM banks).
- **Silicon Disclosure:** All power limits and sensitivity thresholds are synthetic assumptions, not measured silicon power limits.

---

## 7. Technique 3 Sample Size & Target Leakage Boundaries

- **Sample Size Reality:** Only **21 MBIST fail labels** out of 3,000 dies ($0.70\%$, 4.2 fails/lot). 5-fold Leave-One-Lot-Out CV has only ~4 positive dies per test fold. High statistical variance is unavoidable; no claims of production calibration or validated risk tiers are made from this small population.
- **Feature Staging & Target Leakage Prevention:**
  - *Permitted Inputs:* Spatial features ($X, Y$, Wafer, Lot, Site) and Pre-MBIST Parametrics (`Continuity`, `Leakage`, `IDDQ`, `DC parametric`, `Scan ATPG` timings and flags).
  - *Strictly Excluded:* `MBIST time (ms)` and `MBIST fail` (target only), and all Post-MBIST tests (`Func @Vmin`, `Func @Vmax`, `PLL lock`, `ADC linearity`, `Trim/fuse`, `Fmax search`, `Total time`, `Blocks failed`, `Result`, `First fail`).
- **Zero Synthetic Labels:** No synthetic positive labels will be created to artificially inflate the training set.

---

## 8. Summary of Approved, Provisional, and Unresolved Decisions

| Item / Decision | Governance Status | Detail |
| :--- | :---: | :--- |
| **24-Memory Inventory** | **APPROVED** | 8 Core SRAM, 4 Sequencer Patch, 4 Trim RF, 4 ADC FIFO, 4 Comm Buffers ($M = 24$). |
| **Individual Memory Timings** | **APPROVED** | Core SRAM: 3.60448 ms, Patch: 0.90112 ms, Trim: 0.45056 ms, ADC: 2.25280 ms, Comm: 0.90112 ms. |
| **Serial Makespan** | **APPROVED** | Exactly **46.85824 ms** ($\approx 46.86\text{ ms}$). |
| **Parallel Makespan** | **APPROVED** | Exactly **14.41792 ms** ($\approx 14.42\text{ ms}$), bounded by `CTRL_SRAM_0`/`1` critical path. |
| **Controller Architecture** | **APPROVED** | 4 controllers (`CTRL_SRAM_0`, `CTRL_SRAM_1`, `CTRL_SEQ_0`, `CTRL_ANA_0`), $C \le 1$. |
| **Power Architecture** | **APPROVED** | 62.8 mW total power, 13.0 mW peak concurrent. Sensitivity stress scenarios (11 mW, 8 mW, 4 mW). |
| **Fault Catalog Qualification** | **APPROVED** | 12 Tier 1 validated scenarios; 10 Tier 2 unsupported (ADF, CFin, multi-port); 18 Tier 3 synthetic. |
| **March SS, March C-, MATS+** | **APPROVED** | Validated baseline candidates with frozen timing models. |
| **March LR Qualification** | **PROVISIONAL** | Kept as provisional/unqualified. Excluded from production selection until independently resolved. |
| **Technique 3 Model Deployment** | **PROVISIONAL** | Exploratory only due to 21 positive MBIST labels. Zero synthetic labels fabricated. |
| **ATE Datalog Reconciliation** | **APPROVED** | Modeled March test time decoupled from 625.58 ms ATE protocol/retention overhead. |
| **Silicon Physical Routing** | **UNRESOLVED** | Controller placement is a synthetic assumption; physical routing congestion cannot be simulated without GDSII. |

---

## 9. Strict Stop Condition

Execution is **STOPPED**. All design corrections have been implemented in the authoritative files under `data/PMIC Dataset/`.

Awaiting explicit user authorization before executing Task 2 dataset generation.
