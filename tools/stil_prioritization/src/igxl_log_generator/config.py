"""Configuration for M4 Synthetic IG-XL Datalog Generator."""

from dataclasses import dataclass


@dataclass(frozen=True)
class IgxlLogConfig:
    """Configurable IG-XL-style datalog rendering settings."""

    job: str = "SYNTH_SOC_PROD_REV2_X4"
    lot: str = "SYNTH_LOT_01"
    wafer: str = "01"
    operator: str = "SYNTH_OP_402"
    start_time: str = "02-Dec-2026 07:12:12"
    tester: str = "SYNTH_UltraFLEX_04"
    igxl_ver: str = "10.40.02_uflx"
    functional_test_number: int = 3060
    functional_test_name: str = "Synth_Scan_Transition_003 (Functional/Scan)"
    # Configurable bin codes (unverified placeholders for PASS)
    pass_bin: int = 1
    pass_soft_bin: str = "100 - PASS"
    fail_bin: int = 6
    fail_soft_bin: str = "503 - SCAN_TRANSITION_FAIL"
