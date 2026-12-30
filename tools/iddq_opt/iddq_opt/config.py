"""Targets and assumptions from the IDDQ optimization guide. These are planning values, not measurements."""
import os

AGENT_ID = "iddq_opt"
BLOCK_ID = "iddq"  # B03
PORT = int(os.environ.get("IDDQ_PORT", "8014"))  # Avoid :8011 (DC Parametric) in suite mode
BASELINE_MS = {"mode_check": 0.0, "entry": 40.0, "base_vectors": 80.0, "coverage_vectors": 140.0}
PHASE_MS = {
    1: {"mode_check": 0.1, "entry": 12.0, "base_vectors": 28.0, "coverage_vectors": 54.0},
    2: {"mode_check": 0.1, "entry": 12.0, "base_vectors": 28.0, "coverage_vectors": 18.0},
    3: {"mode_check": 0.1, "entry": 3.0, "base_vectors": 28.0, "coverage_vectors": 18.0},
}
ABS_LIMIT_UA = 15.0
DELTA_LIMIT_UA = 1.0
SETTLE_SAMPLE_MS = 0.5
SETTLE_AGREE_NA = 20.0
SETTLE_CAP_MS = 20.0
READING_MS = 1.0
READINGS_PER_VECTOR = 4
NOISE_1_READING_NA = 50.0
TEMP_C = 25.0
ESCAPE_RISK_NOTE = "About 4 of 48 unique fails per 1.2M units lost by re-selection (estimate)"
