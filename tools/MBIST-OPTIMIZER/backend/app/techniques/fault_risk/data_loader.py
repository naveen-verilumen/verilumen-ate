"""Data loader for Technique 2 Stage 7B Bayesian Fault Risk evaluation.

Loads memories.csv, die_results.csv, and fail_events.csv, enforces domain constraints
and fail-closed validations, and separates Process A (standard March) and Process B
(retention/bake) events.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Union
import pandas as pd

from app.techniques.fault_risk.schemas import FaultRiskValidationError

REQUIRED_COLUMNS = {
    "memories.csv": ["mem_id", "mem_type", "bitcell", "total_bits"],
    "die_results.csv": [
        "die_id",
        "lot_id",
        "wafer_id",
        "march_failing_mems",
        "dynamic_fault_fail",
    ],
    "fail_events.csv": ["die_id", "mem_id", "bitcell", "fault_type"],
}

EXPECTED_TOTAL_DIES = 76080
EXPECTED_TOTAL_MEMORIES = 1200
EXPECTED_SRAM_MEMORIES = 1143
EXPECTED_ROM_MEMORIES = 57
EXPECTED_PROCESS_A_EVENTS = 10272
EXPECTED_PROCESS_B_EVENTS = 195
EXPECTED_TOTAL_EVENTS = 10467


@dataclass
class FaultRiskDatasetBundle:
    """Dataset bundle containing validated dataframes for fault risk evaluation."""

    memories: pd.DataFrame
    dies: pd.DataFrame
    events: pd.DataFrame
    sram_memories: pd.DataFrame
    process_a_events: pd.DataFrame
    process_b_events: pd.DataFrame


class FaultRiskDataLoader:
    """Loads and validates CSV datasets for Bayesian fault-risk modelling."""

    def __init__(self, data_dir: Union[str, Path]) -> None:
        self.data_dir = Path(data_dir)

    def load_data(self) -> FaultRiskDatasetBundle:
        """Load and strictly validate all three datasets.

        Raises:
            FaultRiskValidationError: If any file is missing, empty, malformed,
            contains unexpected row counts, or violates domain rules (e.g. ROM fail events).
        """
        frames: dict[str, pd.DataFrame] = {}

        for filename in ["memories.csv", "die_results.csv", "fail_events.csv"]:
            filepath = self.data_dir / filename
            if not filepath.is_file():
                raise FaultRiskValidationError(
                    f"Required dataset file is missing: {filename} at {filepath}"
                )
            try:
                df = pd.read_csv(filepath)
            except pd.errors.EmptyDataError as exc:
                raise FaultRiskValidationError(f"{filename} is empty.") from exc
            except Exception as exc:
                raise FaultRiskValidationError(
                    f"Could not read or parse {filename}: {exc}"
                ) from exc

            # Validate required columns
            missing_cols = [c for c in REQUIRED_COLUMNS[filename] if c not in df.columns]
            if missing_cols:
                raise FaultRiskValidationError(
                    f"{filename} is missing required columns: {', '.join(missing_cols)}"
                )

            frames[filename] = df

        memories = frames["memories.csv"]
        dies = frames["die_results.csv"]
        events = frames["fail_events.csv"]

        # 1. Validate dataset counts
        if len(dies) != EXPECTED_TOTAL_DIES:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_TOTAL_DIES} dies, but found {len(dies)}."
            )

        if len(memories) != EXPECTED_TOTAL_MEMORIES:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_TOTAL_MEMORIES} memories, but found {len(memories)}."
            )

        rom_mask = memories["mem_type"] == "ROM"
        rom_mems = memories[rom_mask]
        sram_mems = memories[~rom_mask].copy()

        if len(rom_mems) != EXPECTED_ROM_MEMORIES:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_ROM_MEMORIES} ROM memories, but found {len(rom_mems)}."
            )
        if len(sram_mems) != EXPECTED_SRAM_MEMORIES:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_SRAM_MEMORIES} SRAM memories, but found {len(sram_mems)}."
            )

        if len(events) != EXPECTED_TOTAL_EVENTS:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_TOTAL_EVENTS} total events, but found {len(events)}."
            )

        # 2. Check for excluded ROM fail events
        rom_ids = set(rom_mems["mem_id"])
        rom_fail_events = events[
            (events["mem_id"].isin(rom_ids)) | (events.get("mem_type") == "ROM")
        ]
        if len(rom_fail_events) > 0:
            raise FaultRiskValidationError(
                f"Fail events detected on excluded ROM memories: {len(rom_fail_events)} events found."
            )

        # 3. Check die-level event sums
        total_march_fails = int(dies["march_failing_mems"].sum())
        total_dyn_fails = int(dies["dynamic_fault_fail"].sum())

        if total_march_fails != EXPECTED_PROCESS_A_EVENTS:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_PROCESS_A_EVENTS} March failing memory events in die_results, "
                f"got {total_march_fails}."
            )

        if total_dyn_fails != EXPECTED_PROCESS_B_EVENTS:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_PROCESS_B_EVENTS} dynamic fault fails in die_results, "
                f"got {total_dyn_fails}."
            )

        # 4. Determine Process A vs Process B event membership
        # Check if a reliable source identifier is already available in fail_events.csv
        if "event_source" in events.columns:
            # Reliable source identifier available: classify independently of row order
            process_a_events = events[events["event_source"] == "standard"].copy()
            process_b_events = events[events["event_source"] == "retention_bake"].copy()
        else:
            # Positional reconstruction is necessary.
            # To prevent silent misclassification, rigorously verify:
            # (a) Event grouping consistency: events must be grouped contiguously by die_id
            unique_event_dies = events["die_id"].drop_duplicates().tolist()
            contiguous_groups = int((events["die_id"] != events["die_id"].shift()).sum())
            if contiguous_groups != len(unique_event_dies):
                raise FaultRiskValidationError(
                    "Event rows are not contiguously grouped by die_id. "
                    "Positional reconstruction requires ordered event records."
                )

            # (b) Die ordering consistency: failing dies in die_results must match fail_events order
            failing_dies_in_order = dies[
                (dies["march_failing_mems"] > 0) | (dies["dynamic_fault_fail"])
            ]["die_id"].tolist()
            if failing_dies_in_order != unique_event_dies:
                raise FaultRiskValidationError(
                    "Die ordering mismatch between die_results and fail_events. "
                    "Positional reconstruction requires identical die ordering."
                )

            # (c) Per-die Process A and Process B event counts and assignment
            die_lookup = dies.set_index("die_id")[
                ["march_failing_mems", "dynamic_fault_fail"]
            ].to_dict("index")

            proc_a_indices: list[int] = []
            proc_b_indices: list[int] = []
            cur_idx = 0

            # Preserve die grouping order
            event_counts_per_die = events["die_id"].value_counts(sort=False)
            for die_id, n_actual_events in event_counts_per_die.items():
                die_info = die_lookup.get(die_id)
                if die_info is None:
                    raise FaultRiskValidationError(
                        f"Die {die_id} in fail_events is not found in die_results."
                    )
                k = int(die_info["march_failing_mems"])
                dyn = int(die_info["dynamic_fault_fail"])
                expected_n = k + dyn
                if n_actual_events != expected_n:
                    raise FaultRiskValidationError(
                        f"Die {die_id} has {n_actual_events} fail events, but die_results specifies {expected_n}."
                    )

                for j in range(expected_n):
                    if j == k:  # Process B dynamic event
                        proc_b_indices.append(cur_idx)
                    else:  # Process A standard March event
                        proc_a_indices.append(cur_idx)
                    cur_idx += 1

            if cur_idx != len(events):
                raise FaultRiskValidationError(
                    f"Die event tally mismatch: dies imply {cur_idx} events, "
                    f"but fail_events has {len(events)} rows."
                )

            process_a_events = events.iloc[proc_a_indices].copy()
            process_b_events = events.iloc[proc_b_indices].copy()

            process_a_events["event_source"] = "standard"
            process_b_events["event_source"] = "retention_bake"

        if len(process_a_events) != EXPECTED_PROCESS_A_EVENTS:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_PROCESS_A_EVENTS} Process A events, partitioned {len(process_a_events)}."
            )

        if len(process_b_events) != EXPECTED_PROCESS_B_EVENTS:
            raise FaultRiskValidationError(
                f"Expected {EXPECTED_PROCESS_B_EVENTS} Process B events, partitioned {len(process_b_events)}."
            )

        return FaultRiskDatasetBundle(
            memories=memories,
            dies=dies,
            events=events,
            sram_memories=sram_mems,
            process_a_events=process_a_events,
            process_b_events=process_b_events,
        )
