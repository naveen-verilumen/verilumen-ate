"""Expected schema used as validation checks. API counts are computed from the files."""

FILE_NAMES = ("memories.csv", "die_results.csv", "fail_events.csv")

EXPECTED_ROWS = {
    "memories.csv": 1200,
    "die_results.csv": 76080,
    "fail_events.csv": 10467,
}

MEMORIES_COLUMNS = [
    "mem_id",
    "mem_type",
    "bitcell",
    "words",
    "width_bits",
    "total_bits",
    "ports",
    "test_clock_mhz",
    "test_power_mw",
    "x_mm",
    "y_mm",
    "power_domain",
    "irdrop_zone",
    "controller_id",
    "has_repair",
    "spare_rows",
    "spare_cols",
    "march_ss_cycles",
    "march_ss_time_us",
]

DIE_COLUMNS = [
    "die_id",
    "lot_id",
    "wafer_id",
    "die_x",
    "die_y",
    "radial_pos",
    "ro_speed_mhz",
    "leakage_na",
    "iddq_ua",
    "bitcell_vmin_mv",
    "scan_pass",
    "march_failing_mems",
    "early_mats_fails",
    "repaired_rows",
    "repaired_cols",
    "retention_fail",
    "dynamic_fault_fail",
    "vmin_corner_only_fail",
    "unrepairable",
    "neighbor_fail_cnt",
    "final_bin",
    "t_march_ms",
    "t_retention_ms",
    "t_repair_ms",
    "t_setup_readout_ms",
    "t_total_baseline_ms",
]

EVENT_COLUMNS = [
    "die_id",
    "mem_id",
    "mem_type",
    "bitcell",
    "fault_type",
    "cheapest_detecting_algo",
    "detect_background",
    "detect_corner",
    "det_MATSplus",
    "det_MarchCm",
    "det_MarchCm_RD",
    "det_MarchLR",
    "det_MarchSS",
]

EXPECTED_COLUMNS = {
    "memories.csv": MEMORIES_COLUMNS,
    "die_results.csv": DIE_COLUMNS,
    "fail_events.csv": EVENT_COLUMNS,
}

COLUMN_DESCRIPTIONS = {
    "mem_id": "Memory instance identifier. Unique in memories.csv.",
    "mem_type": "Memory class: SRAM_SP, SRAM_DP, RF_2P, or ROM.",
    "bitcell": "Bitcell flavour on the inventory: HD, HC, or ROM.",
    "words": "Address count N used by the March SS cycle formula.",
    "width_bits": "Word width in bits. It does not enter the March SS cycle formula.",
    "total_bits": "words multiplied by width_bits.",
    "ports": "Port count. SRAM_SP and ROM are 1; SRAM_DP and RF_2P are 2.",
    "test_clock_mhz": "MBIST test clock in MHz, as stored on the inventory.",
    "test_power_mw": "Modeled test power in milliwatts. No session measurement is stored.",
    "x_mm": "Floorplan X on the die, in millimetres. Not a wafer coordinate.",
    "y_mm": "Floorplan Y on the die, in millimetres. Not a wafer coordinate.",
    "power_domain": "Power-domain label assigned on the inventory.",
    "irdrop_zone": "IR-drop zone label. Zone limits are not stored.",
    "controller_id": "Assigned MBIST controller. This is a fixed map, not a search result.",
    "has_repair": "Whether the memory instance is marked as having redundancy.",
    "spare_rows": "Spare-row count on that memory. A design attribute, not a die result.",
    "spare_cols": "Spare-column count on that memory. A design attribute, not a die result.",
    "march_ss_cycles": "Derived March SS cycle count: 22 × words × 2 × ports.",
    "march_ss_time_us": "Derived March SS time in microseconds: cycles divided by test_clock_mhz.",
    "die_id": "Die identifier. Unique in die_results.csv. Global across lots.",
    "lot_id": "Lot identifier. Twenty lots are expected in this file.",
    "wafer_id": "Wafer identifier. It embeds the lot id, so it is unique across lots.",
    "die_x": "Integer wafer-map X. A different frame from memory floorplan millimetres.",
    "die_y": "Integer wafer-map Y.",
    "radial_pos": "Normalized radial wafer position. 0 at the centre, 1 at the edge.",
    "ro_speed_mhz": "Ring-oscillator speed in MHz. A synthetic parametric.",
    "leakage_na": "Leakage column, name implies nanoamps. Highly correlated with iddq_ua.",
    "iddq_ua": "IDDQ column, name implies microamps. Near-duplicate of leakage_na.",
    "bitcell_vmin_mv": "Bitcell Vmin column, name implies millivolts.",
    "scan_pass": "Scan test result on the die.",
    "march_failing_mems": "Count of memories the generator treats as failing full March.",
    "early_mats_fails": "Count from the short MATS+ view. Never larger than march_failing_mems in this file.",
    "repaired_rows": "Die-level repaired-row count. Not a per-memory spare allocation, and not known to be a pre-test feature.",
    "repaired_cols": "Die-level repaired-column count. Same grain and timing caution as repaired_rows.",
    "neighbor_fail_cnt": "Count of the eight neighbouring dice on the same wafer with an early fail or a scan fail.",
    "retention_fail": "Synthetic ground-truth flag for a retention failure.",
    "dynamic_fault_fail": "Synthetic ground-truth flag for a dynamic fault.",
    "vmin_corner_only_fail": "Synthetic ground-truth flag for a failure that appears only at a Vmin corner.",
    "unrepairable": "Synthetic ground-truth flag. The die cannot be repaired.",
    "final_bin": "Exclusive bin derived by a fixed priority across the flags. Concurrent flags are hidden.",
    "t_march_ms": "Die-level baseline March time in milliseconds. Formula-generated, not a tester measurement.",
    "t_retention_ms": "Die-level baseline retention time in milliseconds. Formula-generated.",
    "t_repair_ms": "Die-level baseline repair time in milliseconds. A function of march_failing_mems.",
    "t_setup_readout_ms": "Die-level setup and readout time in milliseconds. Formula-generated.",
    "t_total_baseline_ms": "Sum of the four die-level baseline components, in milliseconds.",
    "fault_type": "Fault name on one event: SAF, TF, ADF, CFid, CFin, RDF, DRDF, or WDF. March RAW is absent.",
    "cheapest_detecting_algo": "Detecting algorithm with the smallest documented operation count.",
    "detect_background": "Data background recorded on the event. Not a March element trace.",
    "detect_corner": "Corner recorded on the event. The die table has no corner column.",
    "det_MATSplus": "Whether MATS+ is marked as detecting this event.",
    "det_MarchCm": "Whether March C- is marked as detecting this event. The column spelling drops the hyphen.",
    "det_MarchCm_RD": "Whether March C- plus a read-disturb element is marked as detecting this event.",
    "det_MarchLR": "Whether March LR is marked as detecting this event.",
    "det_MarchSS": "Whether March SS is marked as detecting this event. The generator forces this true.",
}

TABLE_DESCRIPTIONS = {
    "memories.csv": "One row is one memory instance on a single generated SoC.",
    "die_results.csv": "One row is one die on one wafer, with parametrics, labels, and baseline time.",
    "fail_events.csv": "One row is one synthetic fault event, not a fail bitmap or a March element trace.",
}

DETECTION_COLUMNS = [
    ("det_MATSplus", "MATS+"),
    ("det_MarchCm", "March C-"),
    ("det_MarchLR", "March LR"),
    ("det_MarchCm_RD", "March C- + RD"),
    ("det_MarchSS", "March SS"),
]

# Documented in the dataset generator. Not stored as CSV columns.
DOCUMENTED_ALGO_N = {
    "MATS+": 5,
    "March C-": 10,
    "March LR": 14,
    "March C- + RD": 15,
    "March SS": 22,
}

DIE_TIME_COLUMNS = [
    "t_march_ms",
    "t_retention_ms",
    "t_repair_ms",
    "t_setup_readout_ms",
]
