# PMIC MBIST Synthetic Failure Event Dataset

Dataset version: `MBIST_FAILURE_EVENTS_V1`
Generation seed: `20261119`

## Provenance and limitations

The original datalog identifies 21 MBIST-failing dies.
It does not identify their failing memories.
The generated memory-level events are synthetic injected scenarios.
They must not be presented as actual silicon diagnostic observations.
They must not be used to claim actual fault frequencies in the PMIC production population.
They are suitable for controlled algorithm evaluation, fault-discovery workflow development and UI validation.

The source file used for die identity is `data/PMIC Dataset/generated/die_master.csv`.
The measured source counts are 3000 dies, 21 rows with `MBIST fail = 1`, 5 lots, and 30 lot-wafer pairs.
This generator reads those rows and does not modify `MBIST fail` or `First fail`.
`original_mbist_fail`, `original_first_fail`, `original_result`, and `original_blocks_failed` are copies of the die-level datalog fields.
`memory_id`, `failure_address`, `failing_bit`, `fault_class`, and `march_operation` are injected by this generator.

`detection_claim` is `NOT_A_DETECTION_RESULT` on every row. Naming a March algorithm on a row records the algorithm used in the injected scenario. It is not a simulator detection result and it is not a silicon observation.
March LR is excluded because `march_catalog.csv` marks it `PROVISIONAL_UNQUALIFIED`.
Only fault records whose catalog field `dimension_1_simulator_primitive_support` is `SUPPORTED_BY_SEQUENCE` are used. In the current catalog those records are the Tier 1 classes SAF, TF, RDF, DRDF, WDF, and CFid, and each one targets `SRAM_SP`. Tier 2 and Tier 3 classes are not injected.
The catalog limits that sequence support to one-bit, single-port traces. Placing one of these labels on a PMIC SRAM_SP memory does not extend the trace to that memory's word width, and it does not mean the named March algorithm detected the fault.

## Generation rules

- Die IDs come from rows where `MBIST fail` is 1. The identifier list is not hardcoded.
- Passing dies are not given events.
- Memory IDs, types, word counts, word widths, ports, and bitcell values are copied from `memory_catalog.csv`.
- A fault is placed on a memory only when the catalog marks it `SUPPORTED_BY_SEQUENCE` and `target_memory_types` is `ALL` or includes that memory type.
- Fault IDs and classes are copied from `fault_catalog.csv`. No fault class is invented. Tier 2 and Tier 3 classes stay in the catalog and are absent from this event file.
- Addresses run from 0 through `words - 1`. Bit positions run from 0 through `word_width - 1`.
- Coupling classes (`CFid`, `CFin`, `MB_COUPLING`, `MULTI_CELL`, `DCF`) receive an injected aggressor address in the same memory, different from the failing address.
- The expected state is the 0 or 1 named by the selected `r0`, `r1`, `w0`, or `w1` operation. The observed state is the other value because the row is an injected failure.
- The qualified algorithm set is MATS+, March C-, and March SS.
- The fixed seed is 20261119. The same seed produces the same records.

The assignment is varied by die index. Each die receives one, two, or three catalog memories, and the first memory on every die receives two fault events. Later memories on the same die receive one or two. Addresses, bits, fault records, and operations are drawn from `random.Random(20261119)`.

## Measured contents

- Generated events: 73
- Represented dies: 21
- Represented memories: 12 of 24 catalog memories
- Represented fault classes: 6 of 26 catalog classes
- Catalog fault records available to the generator: 40

### Events per die

| Die ID | Lot | Wafer | Site | Events | Memories | Original first fail |
| --- | --- | --- | --- | --- | --- | --- |
| P72410-W01-019 | P72410 | 1 | 3 | 2 | 1 | MBIST |
| P72410-W01-072 | P72410 | 1 | 8 | 3 | 2 | MBIST |
| P72411-W02-097 | P72411 | 2 | 5 | 5 | 3 | MBIST |
| P72411-W04-081 | P72411 | 4 | 5 | 2 | 1 | IDDQ |
| P72411-W05-081 | P72411 | 5 | 1 | 4 | 2 | MBIST |
| P72412-W01-093 | P72412 | 1 | 5 | 5 | 3 | MBIST |
| P72412-W02-045 | P72412 | 2 | 1 | 2 | 1 | MBIST |
| P72412-W03-041 | P72412 | 3 | 1 | 3 | 2 | MBIST |
| P72412-W03-045 | P72412 | 3 | 5 | 5 | 3 | MBIST |
| P72412-W04-091 | P72412 | 4 | 7 | 2 | 1 | MBIST |
| P72413-W01-037 | P72413 | 1 | 5 | 4 | 2 | MBIST |
| P72413-W01-082 | P72413 | 1 | 2 | 5 | 3 | MBIST |
| P72413-W03-030 | P72413 | 3 | 6 | 2 | 1 | MBIST |
| P72413-W04-012 | P72413 | 4 | 8 | 3 | 2 | MBIST |
| P72413-W04-030 | P72413 | 4 | 2 | 5 | 3 | MBIST |
| P72413-W05-034 | P72413 | 5 | 2 | 2 | 1 | MBIST |
| P72413-W05-044 | P72413 | 5 | 4 | 4 | 2 | MBIST |
| P72414-W01-046 | P72414 | 1 | 6 | 5 | 3 | MBIST |
| P72414-W04-077 | P72414 | 4 | 1 | 2 | 1 | MBIST |
| P72414-W04-087 | P72414 | 4 | 3 | 3 | 2 | MBIST |
| P72414-W05-011 | P72414 | 5 | 3 | 5 | 3 | MBIST |

### Events per memory

| Memory ID | Type | Events | Dies | Fault classes |
| --- | --- | --- | --- | --- |
| MEM_SEQ_P0 | SRAM_SP | 5 | 3 | 5 |
| MEM_SEQ_P1 | SRAM_SP | 8 | 4 | 6 |
| MEM_SEQ_P2 | SRAM_SP | 4 | 2 | 2 |
| MEM_SEQ_P3 | SRAM_SP | 8 | 4 | 4 |
| MEM_SRAM_B0 | SRAM_SP | 8 | 6 | 5 |
| MEM_SRAM_B1 | SRAM_SP | 4 | 2 | 3 |
| MEM_SRAM_B2 | SRAM_SP | 4 | 3 | 2 |
| MEM_SRAM_B3 | SRAM_SP | 10 | 5 | 4 |
| MEM_SRAM_B4 | SRAM_SP | 4 | 2 | 4 |
| MEM_SRAM_B5 | SRAM_SP | 8 | 4 | 5 |
| MEM_SRAM_B6 | SRAM_SP | 8 | 6 | 5 |
| MEM_SRAM_B7 | SRAM_SP | 2 | 1 | 2 |

### Events per fault class

| Fault class | Tier | Simulator support | Events | Dies |
| --- | --- | --- | --- | --- |
| CFid | TIER_1_SIMULATOR_SUPPORTED | SUPPORTED_BY_SEQUENCE | 10 | 10 |
| DRDF | TIER_1_SIMULATOR_SUPPORTED | SUPPORTED_BY_SEQUENCE | 14 | 14 |
| RDF | TIER_1_SIMULATOR_SUPPORTED | SUPPORTED_BY_SEQUENCE | 14 | 12 |
| SAF | TIER_1_SIMULATOR_SUPPORTED | SUPPORTED_BY_SEQUENCE | 12 | 12 |
| TF | TIER_1_SIMULATOR_SUPPORTED | SUPPORTED_BY_SEQUENCE | 13 | 12 |
| WDF | TIER_1_SIMULATOR_SUPPORTED | SUPPORTED_BY_SEQUENCE | 10 | 10 |

## Output files

- `data/PMIC Dataset/generated/mbist_failure_events/mbist_failure_events.csv`
- `data/PMIC Dataset/generated/mbist_failure_events/mbist_failure_die_summary.csv`
- `data/PMIC Dataset/generated/mbist_failure_events/mbist_failure_memory_summary.csv`
- `data/PMIC Dataset/generated/mbist_failure_events/mbist_failure_fault_summary.csv`
- `data/PMIC Dataset/generated/mbist_failure_events/mbist_failure_dataset_documentation.md`

The validation script writes `mbist_failure_validation_report.md` in the same directory.
This dataset is not connected to the Fault Occurrence dashboard.
