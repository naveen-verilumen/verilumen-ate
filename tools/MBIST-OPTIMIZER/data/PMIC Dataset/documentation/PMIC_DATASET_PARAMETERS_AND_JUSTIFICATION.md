# PMIC Dataset Parameters and Justification

**Dataset Name:** PMIC MBIST 3000-Die Mid-range Dataset (`1.0.0-generated-v1.2`)  
**Architecture Model:** `PMIC-7A-SYNTH-V1.2`  
**Audience:** Engineers, researchers, or students who are new to **MBIST (Memory Built-In Self-Test)** and want a plain-language guide to every key parameter in `data/PMIC Dataset/`.

---

> [!WARNING]
> ### Important Notice: Synthetic Model, Not Hardware Measurements
> Everything in `data/PMIC Dataset/` is a **synthetic engineering dataset**, not physical silicon or real Automatic Test Equipment (ATE) hardware measurements:
> - The source workbook (`MAIN 3000 Dies data.xlsx`) explicitly states: *"All values in this workbook are synthetic. Nothing here is measured tester data."*
> - The 24-memory PMIC-7A architecture, power numbers, and fault/repair experiments are modeled engineering assumptions created for algorithm development and method validation.
> - Where information is missing or not modeled (such as which specific memory failed on the 21 failing dies, physical sub-bank topology, or hardware qualification), this dataset marks it **`UNKNOWN`** or **`UNAVAILABLE`** rather than guessing.

---

## Quick Primer: Stored vs. Derived Values

To read this dataset accurately, it helps to separate **inputs (stored/specified parameters)** from **calculated/derived values**:

1. **Specified / Stored Inputs:** Values defined directly in the architecture config or source workbook (for example: `words`, `word_width`, `test_clock_mhz`, `modeled_test_power_mw`, `controller_id`, `power_domain_id`, `ops_per_address`).
2. **Calculated / Derived Values:** Values computed mathematically by `data/PMIC Dataset/generator/pmic_generator.py` from those inputs:
   - `capacity_bits` = `words × word_width`
   - `march_ss_cycles` = `22 × words × 2 × test_ports` (for March SS: 22 operations/address, 2 data backgrounds, multiplied by `test_ports`)
   - `march_ss_time_ms` = `march_ss_cycles / (test_clock_mhz × 1,000)`
   - `march_ss_time_us` = `round(march_ss_time_ms × 1,000, 3)`
   - `peak_current_ma` = `round(active_power_mw / voltage_nominal_v, 4)`
   - `power_density_mw_per_mm2` = `round(active_power_mw / 0.2, 3)` (using an approximate `0.2 mm²` instance area)
   - `controller_total_workload_ms` = sum of `march_ss_time_ms` for all memories assigned to that controller

---

## 1. `manifest.json`

### What this file contains
`data/PMIC Dataset/manifest.json` is the **master inventory and rulebook** for the dataset. It records the dataset version, when and how it was generated, the SHA-256 checksums of every generated CSV file, and strict rules about what claims are (and are not) allowed.

### Important Parameters

| Parameter | Type | Plain-Language Meaning | Why It Is Included & What It Helps Us Do |
| :--- | :--- | :--- | :--- |
| `dataset_name` & `dataset_version` | Stored metadata | Identifies the dataset (`PMIC MBIST 3000-Die Mid-range Dataset`, `1.0.0-generated-v1.2`). | Ensures scripts and reports always know the exact version of the data they are reading. |
| `generator_version` & `random_seed` | Stored metadata | Records the script (`pmic_generator.py-v1.0`) and random seed (`42`) used to build the CSVs. | Allows the dataset to be regenerated deterministically and audited for reproducibility. |
| `provenance_disclosure` | Stored disclosure | States that the workbook and architecture are synthetic models, not physical silicon measurements. | Prevents anyone from mistaking modeled test times or power numbers for lab silicon measurements. |
| `data_semantics_rules.original_die_level_mbist_fails` | Stored rule | Records that `21` of `3,000` dies have `MBIST fail = 1`, with `memory_instance_assignment: "UNAVAILABLE_DO_NOT_ASSIGN"`. | Prevents false inference: the original data only tells us *which die* failed, not *which memory* inside the die failed. |
| `architecture_specification.total_memory_power_mw` | Derived summary (`62.8`) | Sum of `modeled_test_power_mw` across all 24 memories. | Gives the worst-case power if all 24 memories ran at once (which hardware constraints forbid). |
| `architecture_specification.theoretical_serial_makespan_ms` | Derived summary (`46.85824`) | Total test time if all 24 memories are tested one after another. | Serves as the "no-parallelism" baseline for measuring scheduling speedups. |
| `architecture_specification.theoretical_parallel_makespan_ms` | Derived summary (`14.41792`) | Minimum possible test time if controllers run in parallel with unlimited power. | Sets the physical controller-concurrency lower bound (`CTRL_SRAM_0` and `CTRL_SRAM_1` bottleneck). |
| `architecture_specification.ate_timing_reconciliation` | Illustrative model | Breaks down the `640.0 ms` mean ATE MBIST block time into setup (`60.0`), parallel March (`14.41792`), retention (`300.0`), settling (`80.0`), and a calculated residual (`185.58208`). | Explains why a single `640.0 ms` tester block is much longer than the `14.418 ms` March execution alone. Marked `ILLUSTRATIVE_SCENARIO_ONLY_NOT_SILICON_MEASURED`. |
| `generated_tables.<file>.sha256` & `row_count` | Derived verification | Cryptographic hash and expected row count for each generated CSV. | Lets validation tests prove that no CSV file was corrupted or silently edited. |

### Simple Example
If you open `manifest.json` under `generated_tables.memory_catalog.csv`, it states `row_count: 24` and a fixed `sha256` hash. Any loader can verify those 24 rows against that hash before running optimization.

---

## 2. `architecture/memory_architecture_specification.md`

### What this file contains
`data/PMIC Dataset/architecture/memory_architecture_specification.md` is the **human-readable engineering design document** (`ARCH-PMIC-3000-SYNTH-V1.2`). It explains the target chip (PMIC-7A), why each of the 24 memories exists in a Power Management IC, the exact timing equations, and the rules separating observed data from synthetic experiments.

### Important Parameters & Sections

| Parameter / Section | Origin | Plain-Language Meaning | Why It Is Included & What It Helps Us Do |
| :--- | :--- | :--- | :--- |
| **Die Dimensions** (`4.0 mm × 4.0 mm`, `16.0 mm²`) | Specified assumption | Modeled physical size of the PMIC-7A chip (~70% analog/power FETs, ~30% digital core). | Gives context for why memory arrays are small and power-constrained on a PMIC. |
| **MBIST Test Clocks** (`25.0 MHz`, `20.0 MHz`) | Specified assumption | Clock speed used during memory testing (`25 MHz` default; `20 MHz` for ADC FIFOs). | Directly converts cycle counts into test time in milliseconds (`cycles / (MHz × 1000)`). |
| **Memory Categories** (Core SRAM, Sequencer Patch, Trim RF, ADC FIFO, Comm Buffers) | Specified design | Explains the functional role of all 5 memory families (24 instances total). | Helps beginners understand *why* a PMIC has different memory types, widths, and port counts. |
| **Timing Formula** (`cycles = 22 × words × 2 × test_ports`) | Derived model | Formula for March SS cycle count (22 ops/word × 2 data backgrounds × port passes). | Makes every duration in `memory_catalog.csv` transparent and verifiable. |
| **Controller Critical Path** (`14.41792 ms`) | Derived analysis | Shows that `CTRL_SRAM_0` and `CTRL_SRAM_1` each take `14.41792 ms`, whereas `CTRL_SEQ_0` only takes `5.40672 ms`. | Proves why no parallel schedule can finish faster than `14.41792 ms` under `C <= 1`. |
| **4-Dimension Qualification Taxonomy** | Specified rules | Separates simulator support, memory width/port compatibility, timing eligibility, and silicon reality. | Prevents claiming that a 1-bit toy simulator validates multi-bit or multi-port hardware. |
| **Layer Segregation (Layers 1–4)** | Specified policy | Isolates original 3,000-die outcomes (Layer 1) from fault-free baselines (Layer 2) and synthetic fault/repair runs (Layers 3–4). | Prevents data leakage and stops ML models or analysts from inventing memory-level labels on original dies. |

### Simple Example
For `MEM_SRAM_B0` (`2,048` words, `1` test port, `25.0 MHz`):
- Cycles = `22 × 2,048 × 2 × 1 = 90,112` cycles
- Time = `90,112 / (25.0 × 1,000) = 3.60448 ms`
Because `CTRL_SRAM_0` tests 4 such banks one at a time, its workload is `4 × 3.60448 = 14.41792 ms`.

---

## 3. `config/pmic_memory_architecture.json`

### What this file contains
`data/PMIC Dataset/config/pmic_memory_architecture.json` is the **machine-readable master configuration** for `PMIC-7A-SYNTH-V1.2`. The generator script reads this JSON to build the CSV tables (`memory_catalog.csv`, `controller_map.csv`, `power_profiles.csv`, etc.).

### Important Parameters

| Parameter | Origin | Plain-Language Meaning | Why It Is Included & What It Helps Us Do |
| :--- | :--- | :--- | :--- |
| `architecture_version` & `chip_family` | Specified | Version tag (`PMIC-7A-SYNTH-V1.2`) and chip family (`PMIC-7A`). | Binds generated tables and API responses to one exact architecture version. |
| `clock_specifications_mhz` | Specified | Lists `default_mbist_clock` (`25.0`), `adc_telemetry_mbist_clock` (`20.0`), `pll_clock` (`100.0`), `rtc_clock` (`0.032`). | Defines the clock domains used for timing calculations. |
| `power_architecture.global_caps_mw` | Specified scenario budgets | Global chip-wide power caps for scheduling scenarios: `nominal_unconstrained` (`80.0 mW`), `sensitivity_moderate` (`11.0 mW`), `sensitivity_strict` (`8.0 mW`). | Sets the maximum power all concurrently running memories may draw in a test session. |
| `power_architecture.power_domains[]` | Specified domain specs | Defines the 3 power rails (`VDD_CORE` at `1.1 V`, `VDD_AON` at `1.8 V`, `VDD_IO_ANA` at `3.3 V`), each with a `nominal_power_cap_mw` (`50.0`, `25.0`, `35.0 mW`) and `throttled_sensitivity_cap_mw` (`4.0`, `2.5`, `3.0 mW`). | Enforces per-rail power limits so one voltage domain is never overloaded even if total chip power is under the global cap. |
| `controllers[]` | Specified controller specs | Lists the 4 MBIST controllers (`CTRL_SRAM_0`, `CTRL_SRAM_1`, `CTRL_SEQ_0`, `CTRL_ANA_0`), `concurrency_limit` (`1`), `total_workload_time_ms`, `supported_algorithms`, `provisional_unqualified_algorithms`, and `bira_supported`. | Enforces controller exclusivity (at most 1 memory per controller per session) and BIRA repair eligibility. |
| `timing_summary` | Derived + illustrative | Holds `theoretical_serial_makespan_ms` (`46.85824`), `theoretical_parallel_makespan_ms` (`14.41792`), `critical_path_controllers`, and the illustrative `640.0 ms` ATE reconciliation. | Gives schedulers and dashboards instant reference baselines. |
| `memory_inventory[]` | Specified per-memory | Array of all 24 memory objects (size, ports, clock, power, controller, domain, coordinates, and `repair_capability`). | Serves as the single source of truth for generating `memory_catalog.csv` and `power_profiles.csv`. |

### Simple Example
In `power_architecture.power_domains`, `VDD_CORE` has `nominal_voltage_v: 1.1` and `nominal_power_cap_mw: 50.0`. Notice that each Core SRAM (`MEM_SRAM_B0`–`B7`) draws `4.5 mW`, so at `throttled_sensitivity_cap_mw: 4.0`, a Core SRAM cannot fit inside `VDD_CORE`—which is why the 4 mW scenario is mathematically infeasible.

---

## 4. `generated/memory_catalog.csv`

### What this file contains
`data/PMIC Dataset/generated/memory_catalog.csv` has **24 rows**—one row for each memory instance in PMIC-7A. This is the primary table loaded by the **Technique 1 (Power-Aware Scheduling)** optimizer and the **Overview** dashboard.

### Columns and Justification

| Column | Origin | Plain-Language Meaning | Why It Is Included & What It Helps Us Do |
| :--- | :--- | :--- | :--- |
| `memory_id` | Stored | Unique name of the memory (e.g., `MEM_SRAM_B0`). | Primary key used to join memories across all tables and schedules. |
| `memory_type` | Stored | Architecture class: `SRAM_SP` (single-port SRAM), `SRAM_DP` (dual-port SRAM), or `RF_2P` (2-port register file). | Distinguishes memory structures and drives leakage/compatibility rules. |
| `bitcell` | Stored | Bitcell design style: `HD` (High Density) or `HC` (High Current / High Reliability). | Documents the synthetic cell type assumption per memory class. |
| `words` | Stored | Number of addressable words (rows/entries) in the memory (e.g., `2048`). | Core multiplier in capacity and March test cycle count (`cycles ∝ words`). |
| `word_width` | Stored | Number of bits stored in each word (e.g., `32` or `16`). | Combined with `words` to calculate total storage capacity in bits. |
| `capacity_bits` | **Derived** | Total size in bits (`words × word_width`). | Verifies geometry consistency (`pmic_generator.py` checks `words * word_width == capacity_bits`). |
| `ports` | Stored | Number of functional read/write ports on the memory (`1` or `2`). | Identifies multi-port memories (`RF_2P` and `SRAM_DP` have 2 functional ports). |
| `test_ports` | Stored | Number of ports exercised sequentially by MBIST (`1` or `2`). | Multiplies test cycles (`2` for `MEM_ADC_FIFO*` and `MEM_COMM_BUF*`; `1` for `MEM_TRIM_RF*` even though `ports=2`). |
| `test_clock_mhz` | Stored | MBIST clock frequency in MHz (`25.0` or `20.0`). | Converts test cycles into execution time (`ms` and `µs`). |
| `modeled_test_power_mw` | Stored assumption | Modeled average active power (mW) drawn while testing this memory (`1.2` to `4.5 mW`). | Used by Technique 1 schedulers to ensure concurrent sessions stay under global and domain power caps. |
| `march_ss_cycles` | **Derived** | Total clock cycles for March SS (`22 × words × 2 × test_ports`). | Shows exact cycle-level workload before dividing by clock frequency. |
| `march_ss_time_ms` | **Derived** | March SS duration in milliseconds (`march_ss_cycles / (test_clock_mhz × 1000)`). | Used for makespan reporting and the Overview chart (sum = `46.85824 ms`). |
| `march_ss_time_us` | **Derived** | March SS duration in microseconds (`round(march_ss_time_ms × 1000, 3)`). | Used by CP-SAT and heuristics (`TIME_SCALE = 100`) for exact integer scheduling math. |
| `controller_id` | Stored | Which of the 4 MBIST controllers owns this memory. | Enforces controller exclusivity (`C <= 1` memory per controller per session). |
| `power_domain_id` | Stored | Voltage rail supplying this memory (`VDD_CORE`, `VDD_AON`, `VDD_IO_ANA`). | Enforces per-domain power limits in each test session. |
| `irdrop_zone` | Stored | Physical IR-drop region label (`Z00`, `Z01`, `Z10`, `Z11`). | Records spatial power-grid grouping (note: no numeric IR-drop zone cap is defined in the model). |
| `physical_x_mm`, `physical_y_mm` | Stored | Modeled `(x, y)` die coordinates in millimeters. | Records physical placement across the `4.0 × 4.0 mm` die. |
| `has_repair` | **Derived** (`0` or `1`) | `1` if the memory has redundancy (`MEM_SRAM_B0`–`B7`), `0` otherwise. | Indicates whether BIRA/BISR repair simulation applies to this memory. |
| `spare_row_count`, `spare_column_count` | Stored | Number of spare rows (`1` or `0`) and spare columns (`1` or `0`). | Determines how many row/column defects can be repaired in Technique 4 experiments. |
| `repair_mechanism` | Stored | Redundancy hardware type (`eFuse_Redundancy_Register` or `None`). | Documents how repair addresses are stored on the modeled SRAM banks. |

### Simple Example
Row `MEM_ADC_FIFO0` has `words=512`, `word_width=16`, `test_ports=2`, `test_clock_mhz=20.0`, `modeled_test_power_mw=2.2`:
- **Capacity:** `512 × 16 = 8,192 bits` (1 KB).
- **March SS Cycles:** `22 × 512 × 2 × 2 = 45,056` cycles.
- **Duration:** `45,056 / (20.0 × 1,000) = 2.2528 ms` (`2,252.8 µs`).

---

## 5. `generated/controller_map.csv`

### What this file contains
`data/PMIC Dataset/generated/controller_map.csv` has **24 rows** mapping each memory instance to its assigned MBIST controller and that controller's capabilities.

### Columns and Justification

| Column | Origin | Plain-Language Meaning | Why It Is Included & What It Helps Us Do |
| :--- | :--- | :--- | :--- |
| `memory_id` | Stored | Unique memory identifier (foreign key to `memory_catalog.csv`). | Links each memory to its controller rules. |
| `controller_id` | Stored | Assigned controller (`CTRL_SRAM_0`, `CTRL_SRAM_1`, `CTRL_SEQ_0`, or `CTRL_ANA_0`). | Groups memories that share one hardware test engine. |
| `controller_concurrency_limit` | Stored (`1`) | Maximum memories this controller can test at the same time (`1`). | Defines the `C <= 1` exclusivity rule in scheduling. |
| `controller_description` | Stored | Human-readable role of the controller (e.g., *Core SRAM Lower Banks (0-3)*). | Explains the architectural partitioning of the 4 controllers. |
| `controller_total_workload_ms` | **Derived** | Total March SS time of all memories attached to this controller (`14.41792`, `12.61568`, or `5.40672 ms`). | Identifies the critical-path bottleneck (`CTRL_SRAM_0` and `CTRL_SRAM_1` at `14.41792 ms`). |
| `bira_supported` | Stored (`1` or `0`) | Whether the controller includes Built-In Redundancy Analysis (`1` for SRAM controllers, `0` for SEQ/ANA). | Tells repair modules which controllers can compute spare-row/column repair solutions. |
| `supported_algorithms` | Stored | Qualified algorithms supported by the controller (`"MATS+, March C-, March SS"`). | Lists which March algorithms are valid for that controller. |

### Simple Example
`MEM_SEQ_P0` and `MEM_TRIM_RF0` both map to `CTRL_SEQ_0` (`concurrency_limit = 1`, `controller_total_workload_ms = 5.40672 ms`, `bira_supported = 0`). Because `concurrency_limit = 1`, `MEM_SEQ_P0` and `MEM_TRIM_RF0` can **never** run in the same test session.

---

## 6. `generated/march_catalog.csv`

### What this file contains
`data/PMIC Dataset/generated/march_catalog.csv` has **4 rows** defining the four March test algorithms referenced in the project.

### Columns and Justification

| Column | Origin | Plain-Language Meaning | Why It Is Included & What It Helps Us Do |
| :--- | :--- | :--- | :--- |
| `algorithm_id` | Stored | Machine identifier (`MATS_PLUS`, `MARCH_C_MINUS`, `MARCH_SS`, `MARCH_LR`). | Primary key used across timing, simulation, and profile snapshots. |
| `algorithm_name` | Stored | Display name (`MATS+`, `March C-`, `March SS`, `March LR`). | Human-readable label for UI and reports. |
| `complexity` | Stored | Standard big-O notation in memory addresses `N` (`5N`, `10N`, `22N`, `14N`). | Summarizes how test length scales with memory depth (`words`). |
| `ops_per_address` | Stored | Exact number of read/write operations applied to each word (`5`, `10`, `22`, `14`). | Multiplier in the timing equation (`cycles = ops_per_address × words × 2 × test_ports`). |
| `algorithm_sequence` | Stored | Exact March elements (e.g., `"{w0}; {r0, w1}; {r1, w0}"` for MATS+). | Defines the exact sequence of writes (`w0`/`w1`) and reads (`r0`/`r1`) executed per address. |
| `qualification_status` | Stored | `QUALIFIED_BASELINE` (`MATS+`, `March C-`, `March SS`) or `PROVISIONAL_UNQUALIFIED` (`March LR`). | Prevents unqualified candidate algorithms from entering production selection. |
| `timing_model_eligibility` | Stored | Eligibility tag (`ELIGIBLE_MARCH_SS`, `ELIGIBLE_MARCH_CM`, `ELIGIBLE_MATS_PLUS`, `PROVISIONAL_UNQUALIFIED_MARCH_LR`). | Controls which algorithms are permitted in timing comparisons. |
| `simulator_support` | Stored | Whether the fault simulator supports the sequence (`SUPPORTED_BY_SEQUENCE`). | Indicates sequence parser support (separate from multi-bit/multi-port compatibility). |
| `description` | Stored | Plain summary of what faults the algorithm targets and any qualification caveats. | Helps beginners understand why `March SS` (`22N`) is the approved baseline over `MATS+` (`5N`). |

### Simple Example
`MARCH_SS` has `complexity = 22N`, `ops_per_address = 22`, and `qualification_status = QUALIFIED_BASELINE`, whereas `MARCH_LR` (`14N`, `ops_per_address = 14`) is marked `PROVISIONAL_UNQUALIFIED` and excluded from qualified production selection.

---

## 7. `generated/memory_test_results.csv`

### What this file contains
`data/PMIC Dataset/generated/memory_test_results.csv` has **72,000 rows** (`3,000 dies × 24 memories`). It represents **Layer 2: nominal, fault-free baseline simulation records** for the `MARCH_SS` algorithm—**not** hardware per-memory fail logs.

### Columns and Justification

| Column | Origin | Plain-Language Meaning | Why It Is Included & What It Helps Us Do |
| :--- | :--- | :--- | :--- |
| `die_id` | Stored | Die identifier from the 3,000-die table (e.g., `P72410-W01-001`). | Links each simulated memory test record back to a die ID. |
| `memory_id` | Stored | Memory instance tested (`MEM_SRAM_B0` through `MEM_COMM_BUF3`). | Links each row to `memory_catalog.csv`. |
| `algorithm_id` | Stored | Algorithm simulated (`MARCH_SS` for all 72,000 rows). | Records which March sequence produced the cycle and time values. |
| `test_ports_tested` | Stored | Number of test ports exercised (`1` or `2`, copied from `memory_catalog.csv`). | Documents port-pass count used in the timing formula. |
| `test_clock_mhz` | Stored | Clock frequency in MHz (`25.0` or `20.0`). | Documents the clock speed used to convert `total_cycles` to `execution_time_ms`. |
| `ops_per_address` | Stored (`22`) | Operations per address for `MARCH_SS`. | Preserves the algorithm length alongside each record. |
| `backgrounds` | Stored (`2`) | Number of data backgrounds tested (`2`). | Confirms the two-background timing convention used in the dataset. |
| `total_cycles` | **Derived** | Total clock cycles (`march_ss_cycles`). | Exact integer cycle duration for `(die_id, memory_id)` under fault-free `MARCH_SS`. |
| `execution_time_ms` | **Derived** | Simulated run time in milliseconds (`march_ss_time_ms`). | Exact modeled test duration per memory instance. |
| `pass_fail_status` | Stored label (`PASS_NOMINAL_MODEL`) | Indicates a nominal fault-free simulation baseline. | Explicitly distinguishes fault-free modeling from the 21 failing dies in `die_master.csv`. |
| `fault_detected_count` | Stored (`0`) | Number of faults detected in this nominal fault-free baseline (`0`). | Confirms zero faults were injected in Layer 2 baseline records. |
| `provenance` | Stored (`NOMINAL_BASELINE_FAULT_FREE_SIMULATION`) | Audit tag stating how the row was produced. | Prevents anyone from misinterpreting these 72,000 rows as measured tester pass/fail logs. |

### Simple Example
Row 1 (`die_id=P72410-W01-001`, `memory_id=MEM_SRAM_B0`) has `total_cycles=90112`, `execution_time_ms=3.60448`, `pass_fail_status=PASS_NOMINAL_MODEL`, and `provenance=NOMINAL_BASELINE_FAULT_FREE_SIMULATION`. Even for the 21 dies that failed MBIST at the die level in `die_master.csv`, this file stays `PASS_NOMINAL_MODEL` because per-memory failure locations are **UNAVAILABLE** in the source data.

---

## 8. `generated/power_profiles.csv`

### What this file contains
`data/PMIC Dataset/generated/power_profiles.csv` has **24 rows**—one per memory instance—describing **aggregate, steady-state modeled power and current** during `MARCH_SS_NOMINAL` testing.

> [!NOTE]
> This table contains **only aggregate per-memory values**. It does **not** record cycle-by-cycle power, timestamps, power waveforms, or per-operation (read vs. write) power.

### Columns and Justification

| Column | Origin | Plain-Language Meaning | Why It Is Included & What It Helps Us Do |
| :--- | :--- | :--- | :--- |
| `memory_id` | Stored | Unique memory identifier (foreign key to `memory_catalog.csv`). | Joins power characteristics to each memory instance. |
| `test_mode` | Stored (`MARCH_SS_NOMINAL`) | Operating mode represented by the power numbers. | Clarifies that these numbers apply to nominal March SS testing. |
| `power_domain_id` | Stored | Power rail (`VDD_CORE`, `VDD_AON`, or `VDD_IO_ANA`). | Groups power draw by voltage domain for per-rail budget checks. |
| `voltage_nominal_v` | Stored (`1.1`, `1.8`, `3.3`) | Nominal supply voltage (Volts) of that power domain. | Used to convert power (`mW`) into current (`mA`). |
| `active_power_mw` | Stored (`modeled_test_power_mw`) | Modeled active power in milliwatts (`1.2` to `4.5 mW`). | Primary power budget input used by Technique 1 scheduling. |
| `leakage_power_mw` | Stored assumption | Static leakage power (`0.05 mW` for `SRAM_SP`, `0.01 mW` for `RF_2P`, `0.02 mW` for `SRAM_DP`). | Separates static standby leakage from active switching power. |
| `peak_current_ma` | **Derived** | Modeled current in milliamps: `round(active_power_mw / voltage_nominal_v, 4)`. | Estimates steady-state current draw per memory (`P / V`); it is **not** a transient spike linked to a specific clock cycle. |
| `irdrop_zone` | Stored | Physical IR-drop zone (`Z00`, `Z01`, `Z10`, `Z11`). | Records spatial power-grid grouping for future IR-drop modeling. |
| `power_density_mw_per_mm2` | **Derived** | Power per unit area: `round(active_power_mw / 0.2, 3)` using `0.2 mm²` approx. instance area. | Highlights thermal/power concentration (`22.5 mW/mm²` on Core SRAMs vs `6.0 mW/mm²` on Trim RFs). |

### Simple Example
For `MEM_SRAM_B0` (`VDD_CORE`, `voltage_nominal_v = 1.1 V`, `active_power_mw = 4.5 mW`):
- `peak_current_ma` = `4.5 / 1.1 = 4.0909 mA`
- `power_density_mw_per_mm2` = `4.5 / 0.2 = 22.5 mW/mm²`

---

## 9. Honest Accounting of `UNKNOWN` / `UNAVAILABLE` Values

When the dataset is packaged into the validated memory profile snapshot (`reports/memory_profiling/pmic_7a_synth_v1_2.validation.json`), **552 out of 1,554 fields** are explicitly marked **`UNKNOWN`** (alongside `1,002` `KNOWN` fields, of which `909` are `SYNTHETIC` and `93` are `ENGINEERING_SPECIFIED`), and zero fields have unresolved conflicts (`CONFLICT = 0`). Rather than inventing missing hardware details, the dataset leaves the following items explicitly unknown:

1. **Per-Memory Failure Locations on the 21 Failing Dies (`UNAVAILABLE`):** `die_master.csv` records 21 dies with `MBIST fail = 1`, but the source workbook has no memory-level diagnostic log. Memory IDs and repair eligibility for those 21 dies are never inferred.
2. **Hardware Qualification (`UNKNOWN`):** No physical silicon qualification evidence exists in the PMIC model (`UNVERIFIED_SYNTHETIC_MODEL`, `NOT_SILICON_MEASURED`).
3. **Per-Memory Hardware Compatibility (`UNKNOWN`):** Controller algorithm support (`MATS+`, `March C-`, `March SS`) does not prove that the toy 1-bit, 1-port simulator covers multi-bit (`32`-bit / `16`-bit) or multi-port (`2`-port) hardware effects.
4. **Named Bank Instances & Physical Sub-Bank Topology (`UNKNOWN`):** The modeled inventory lists logical memory IDs (`MEM_SRAM_B0`, etc.) without physical netlist bank names, parent-bank IDs, sub-bank counts, or sub-bank address maps.
5. **IR-Drop Zone Power Caps (`UNKNOWN`):** Memories carry `irdrop_zone` labels (`Z00`–`Z11`), and the architecture defines domain caps (`VDD_CORE`, `VDD_AON`, `VDD_IO_ANA`), but no numeric IR-drop zone limits are specified.
6. **Per-Memory Baseline Timing for Non-March-SS Algorithms (`UNKNOWN`):** `memory_test_results.csv` only records `72,000` baseline rows for `MARCH_SS`; no per-memory baseline simulation rows exist for `MATS+`, `March C-`, or `March LR`.
7. **Scenario IDs on Architecture Domain Limits (`UNKNOWN`):** Domain power limits defined in `pmic_memory_architecture.json` (nominal `50 / 25 / 35 mW` and throttled `4.0 / 2.5 / 3.0 mW`) are architectural parameters without standalone `scenario_id` tags.
8. **Cycle-Level / Time-Resolved Power Data (Absent):** Neither `power_profiles.csv` nor any other table records cycle-by-cycle current, power waveforms, or read-vs-write power differences.
