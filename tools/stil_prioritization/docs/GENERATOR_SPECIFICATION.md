# STIL & Synthetic ATE Log Generator Specification (Finalized)

> **Status:** Finalized Specification (Ready for Implementation; no code, data, STIL files, or logs generated)  
> **Active Workspace:** `c:\Users\Keerthan\OneDrive\Desktop\Production Stil analyzer`  
> **Reference Sample (Read-Only):** [`pro log w pat info(2).log`](../pro%20log%20w%20pat%20info(2).log)

---

## 1. Confirmed Facts (Directly Observed in Sample IG-XL Log)

All items below are strictly observed in [`pro log w pat info(2).log`](../pro%20log%20w%20pat%20info(2).log). No tester-specific fields have been invented.

- **Report Header:** `Job`, `Lot`, `Wafer`, `Operator`, `Start Time`, `Tester`, `IG-XL Ver`
  - Sample values: `SYNTH_SOC_PROD_REV2_X4`, `SYNTH_LOT_01`, `01`, `SYNTH_OP_402`, `02-Dec-2026 07:12:12`, `SYNTH_UltraFLEX_04`, `10.40.02_uflx`
- **Site/Die Header:** `Site: 0`, `X: 10`, `Y: -10`
- **Parametric / DC Tests:** Columns `Test#`, `Site`, `Test Name`, `Pin`, `Channel`, `Low Limit`, `Measured`, `High Limit`, `Force`, `Status`
  - `1000`–`1002`: `Continuity_Neg` (`VDD_CORE` `101.0`, `SCAN_IN_0` `104.0`, `SCAN_OUT_0` `105.0`) — `PASS`
  - `2000`: `IDDQ_Standby` (`VDD_CORE` `101.0`) — `PASS`
- **Functional / Scan Failure Representation:**
  - `3060   0     Synth_Scan_Transition_003 (Functional/Scan)                                                    FAIL`
  - `Pattern:  pat_synth_tr_003.pat`
  - `Cycle: 82861`, `Vector: 15226`, `Repeat: 1` → `SCAN_OUT_0` (`105.0`), Expected `H`, Actual `L`, `FAIL`
  - `Cycle: 387638`, `Vector: 71230`, `Repeat: 1` → `SCAN_OUT_2` (`107.0`), Expected `H`, Actual `L`, `FAIL`
- **Site Summary & Footer:**
  - `Site: 0   Bin: 6 (SoftBin: 503 - SCAN_TRANSITION_FAIL)   Result: FAIL`
  - `Total Execution Time: 0.340 s`

---

## 2. Pilot Configuration & Synthetic Assumptions

All items below are **synthetic assumptions** for the pilot dataset:

- **Pilot Dataset Size:** `50` dies (`DIE_001` … `DIE_050`): **`20 PASS`**, **`30 FAIL`**
- **Random Seed:** `42` (deterministic)
- **Log File Granularity:** One IG-XL-style log file per die
- **Defect Types:** `STUCK_AT`, `TRANSITION`, `MULTIPLE` (configurable defect frequencies, combinations, and pattern sensitivities)
- **Pattern-Type Distribution:** Balanced across all `10` STIL files per die
- **Vector & Cycle Counts:** Configurable `vector_count` and `cycle_count` ranges per pattern (synthetic assumption; not derived from a tester)
- **Bin / SoftBin Codes:** Configurable in generator settings; passing-log format and passing `Bin`/`SoftBin` codes remain configurable placeholders until validated against real IG-XL examples
- **Compatibility:** Synthetic STIL generation is kept strictly separate from tester-compatible STIL generation; **no tester compatibility is claimed**

---

## 3. Directory & Pattern Structure

```text
dataset/
├── DIE_001/
│   ├── STIL_001.stil ... STIL_010.stil
├── DIE_002/
│   └── STIL_001.stil ... STIL_010.stil
└── ... (through DIE_050)
```

- **STIL Files per Die:** Exactly `10` (`STIL_001.stil` … `STIL_010.stil`)
- **Patterns per STIL File:** Exactly `200` unique patterns
- **Total Patterns per Die:** `2,000` unique patterns
- **Uniqueness Invariant:** Zero duplicate patterns within a die; each pattern belongs to exactly one STIL file per die (`file_idx = idx // 200`, `local_idx = idx % 200` for `idx ∈ [0, 1999]`)

---

## 4. Execution Modes

- **Characterization Mode:** Executes all `2,000` patterns across all `10` STIL files for complete ground truth (`PASS` or `FAIL` with full `FailureEvidence` for every pattern).
- **Production Mode:** Executes patterns sequentially and **stops at the first failure**; all remaining unexecuted patterns are marked `UNKNOWN`.

---

## 5. End-to-End Pipeline Architecture (Historical Failure Analysis Only)

> [!NOTE]
> **Scope Update:** ML training, predictive models, and model-based feature engineering have been removed from the roadmap. Prioritization uses **historical failure analysis and Bayesian/Laplace-smoothed ranking only**.

1. **STIL Generation (M1):** Produce `10` STIL files × `200` unique patterns per die with balanced pattern-type tags and configurable `vector_count`/`cycle_count`.
2. **Die / Defect Generation (M2):** Generate `50` dies (`20 PASS`, `30 FAIL`) using seed `42`, assigning `STUCK_AT`, `TRANSITION`, or `MULTIPLE` defect profiles to failing dies.
3. **ATE Simulation (M3):** Evaluate pattern sensitivities against each die's defect profile under both **Characterization** and **Production** execution modes.
4. **Log Generation (M4):** Render one IG-XL-style `.log` file per die using confirmed failure representation and configurable passing/bin placeholders.
5. **Parsing (M5):** Parse generated ATE logs into structured per-pattern and per-STIL-file records without accessing ground truth.
6. **Historical Failure Analysis & Ranking (M6):**
   - **Pattern-Level & STIL-File-Level Aggregation:** Track `executions`, `failures`, raw failure rate, and smoothed failure rate at both pattern and STIL-file granularity.
   - **UNKNOWN Exclusion:** Exclude `UNKNOWN` (unexecuted) observations from all execution and failure counts.
   - **Bayesian / Laplace Smoothing:** Compute configurable smoothed failure rate $\hat{p} = \frac{\text{failures} + \alpha}{\text{executions} + \alpha + \beta}$ and rank by $\hat{p}$ descending.
   - **Leakage Prevention & Mode Separation:** Use only historical evidence available at ranking time, and maintain separate Characterization and Production execution histories.

---

## 6. Unresolved Tester-Specific Details (Blockers for Tester Compatibility)

1. **Passing Functional Test & Binning Format:** Exact IG-XL log line format for a passing `3xxx` functional/scan test and validated passing `Bin`/`SoftBin` codes.
2. **Full Pin & Channel Map:** Complete device pin list, directions (`In`/`Out`/`InOut`), and channel assignments beyond the 4 observed pins.
3. **STIL Compiler Requirements:** Validated `Timing`/`WaveformTable`, `ScanStructures`, `Procedures`/`MacroDefs`, and STIL-to-`.pat` naming conventions for the target ATE.
