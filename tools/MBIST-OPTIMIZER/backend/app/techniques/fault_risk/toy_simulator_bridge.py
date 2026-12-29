"""Stage 7A Simulator Bridge and Architectural Exposure Ledger.

Provides independent inspection of Stage 7A toy-simulator detection capabilities
and documents the qualification boundary against inventory memories.

In strict adherence to the Stage 7B Phase 1.7 contract:
- Zero multiplication of occurrence rates by simulator detection outcomes.
- Zero escape DPPM calculations.
- Purely independent informational demonstration on validated toy scope.
"""

from typing import List
from app.techniques.fault_risk.schemas import (
    ArchitecturalBoundaryItem,
    ArchitecturalExposureLedger,
    SimulatorScopeEvidence,
    ToyDetectionMatrixItem,
)


def get_toy_detection_matrix() -> List[ToyDetectionMatrixItem]:
    """Retrieve the Stage 7A deterministic detection matrix across toy configurations (N in {4, 8, 12, 16}, W=1, P=1)."""
    return [
        ToyDetectionMatrixItem(
            fault_type="SAF",
            mats_plus="Detected (100%)",
            march_c_minus="Detected (100%)",
            march_ss="Detected (100%)",
            description="Stuck-At Fault: cell stuck at 0 or 1. Sensitized by opposite-value write and detected by read.",
        ),
        ToyDetectionMatrixItem(
            fault_type="TF",
            mats_plus="Partially Supported (50%)",
            march_c_minus="Detected (100%)",
            march_ss="Detected (100%)",
            description="Transition Fault: cell fails 0->1 or 1->0 transition. MATS+ covers only 1 of 2 transitions depending on address ordering.",
        ),
        ToyDetectionMatrixItem(
            fault_type="RDF",
            mats_plus="Detected (100%)",
            march_c_minus="Detected (100%)",
            march_ss="Detected (100%)",
            description="Read Disturb Fault: reading cell causes state inversion. Detected during the read or next read.",
        ),
        ToyDetectionMatrixItem(
            fault_type="DRDF",
            mats_plus="Not Supported (0%)",
            march_c_minus="Not Supported (0%)",
            march_ss="Detected (100%)",
            description="Deceptive Read Disturb Fault: reading cell inverts state but returns correct value. Requires consecutive read (r, r) in March SS to detect.",
        ),
        ToyDetectionMatrixItem(
            fault_type="WDF",
            mats_plus="Partially Supported (50%)",
            march_c_minus="Partially Supported (50%)",
            march_ss="Detected (100%)",
            description="Write Disturb Fault: same-cell non-transition write. 0w0 detected by MATS+, March C-, March SS; 1w1 detected only by March SS.",
        ),
        ToyDetectionMatrixItem(
            fault_type="CFid",
            mats_plus="Partially Supported (37.5%)",
            march_c_minus="Detected (100%)",
            march_ss="Detected (100%)",
            description="Idempotent Coupling Fault: 2-cell coupling with 4 approved symbols. MATS+ detects exactly 3 of 8 configurations; March C- and SS detect 8 of 8.",
        ),
    ]


def get_architectural_exposure_ledger() -> ArchitecturalExposureLedger:
    """Retrieve the architectural qualification ledger comparing Stage 7A boundaries to SoC inventory."""
    boundaries = [
        ArchitecturalBoundaryItem(
            feature="Memory Word Count (N)",
            toy_simulator_scope="N in {4, 8, 12, 16}",
            inventory_reality="N in [256, 16384] (all >= 256 words)",
            status="Unsupported",
            impact_summary="0 of 1,143 SRAM instances qualify. Real memories exceed toy address bounds by 16x to 1,024x.",
        ),
        ArchitecturalBoundaryItem(
            feature="Data Word Width (W)",
            toy_simulator_scope="W = 1 bit (single bitcell)",
            inventory_reality="W in {32, 64, 128} bits",
            status="Unsupported",
            impact_summary="Word-oriented memory faults, bit-line coupling, and column multiplexing are not modeled in Stage 7A.",
        ),
        ArchitecturalBoundaryItem(
            feature="Port Architecture (P)",
            toy_simulator_scope="P = 1 port (single-port)",
            inventory_reality="P = 1 (914 SRAMs) and P = 2 (229 dual-port SRAMs)",
            status="Unsupported",
            impact_summary="Dual-port concurrent access, port interference, and cross-port read/write hazards are outside simulator scope.",
        ),
        ArchitecturalBoundaryItem(
            feature="Address Decoder Faults (ADF)",
            toy_simulator_scope="Rejected (UnsupportedFaultError)",
            inventory_reality="675 Process A events in datalog (6.6% share)",
            status="Unmodeled",
            impact_summary="Decoder faults occur in the synthetic datalog but are omitted from simulator coverage without penalty.",
        ),
        ArchitecturalBoundaryItem(
            feature="Inversion Coupling Faults (CFin)",
            toy_simulator_scope="Rejected (UnsupportedFaultError)",
            inventory_reality="888 Process A events in datalog (8.6% share)",
            status="Unmodeled",
            impact_summary="CFin faults occur in the synthetic datalog but are omitted from simulator coverage without penalty.",
        ),
        ArchitecturalBoundaryItem(
            feature="ROM Instances",
            toy_simulator_scope="Excluded",
            inventory_reality="57 ROM instances in inventory",
            status="Unsupported",
            impact_summary="ROMs are non-volatile and excluded from standard write-based MBIST algorithms.",
        ),
    ]

    return ArchitecturalExposureLedger(
        total_inventory_memories=1200,
        total_sram_memories=1143,
        qualifying_inventory_memories=0,
        qualifying_share_percent=0.0,
        boundaries=boundaries,
        unmodeled_fault_classes=["ADF (675 events)", "CFin (888 events)"],
        disclaimer=(
            "0 of 1,200 inventory memories meet Stage 7A toy simulator boundaries (N in {4, 8, 12, 16}, W=1, P=1). "
            "Simulator evidence does NOT provide full-scale inventory coverage or escape DPPM."
        ),
    )


def get_simulator_scope_evidence() -> SimulatorScopeEvidence:
    """Assemble Section C Stage 7A simulator evidence."""
    return SimulatorScopeEvidence(
        supported_memory_sizes=[4, 8, 12, 16],
        supported_word_width_bits=1,
        supported_ports=1,
        supported_algorithms=["MATS+", "March C-", "March SS"],
        detection_matrix=get_toy_detection_matrix(),
        architectural_ledger=get_architectural_exposure_ledger(),
        simulator_disclaimer=(
            "Stage 7A detection results are deterministic demonstrations on validated toy configurations. "
            "They are not evidence of full-scale inventory memory coverage."
        ),
    )
