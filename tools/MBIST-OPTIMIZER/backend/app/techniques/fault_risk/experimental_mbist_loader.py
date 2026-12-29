"""Load the controlled synthetic MBIST failure-event file."""

from __future__ import annotations

import csv
from pathlib import Path

from app.core.config import PROJECT_ROOT

DEFAULT_EVENT_PATH = (
    PROJECT_ROOT
    / "data"
    / "PMIC Dataset"
    / "generated"
    / "mbist_failure_events"
    / "mbist_failure_events.csv"
)

EVENT_COLUMNS = (
    "event_id",
    "dataset_version",
    "die_id",
    "lot_id",
    "wafer_id",
    "site",
    "source_die_x",
    "source_die_y",
    "original_result",
    "original_first_fail",
    "original_blocks_failed",
    "original_mbist_fail",
    "memory_id",
    "memory_type",
    "bitcell",
    "words",
    "word_width",
    "ports",
    "fault_id",
    "fault_class",
    "fault_name",
    "fault_tier",
    "simulator_primitive_support",
    "memory_config_compatibility",
    "physical_silicon_qualification",
    "failure_address",
    "failing_bit",
    "bit_location",
    "injected_aggressor_address",
    "march_algorithm",
    "march_algorithm_name",
    "march_qualification_status",
    "march_operation",
    "march_element_index",
    "expected_state",
    "observed_state",
    "event_status",
    "detection_claim",
    "provenance",
    "generation_seed",
    "source_relationship",
)


class ExperimentalMbistDataError(Exception):
    """The injected event file failed an integrity check."""


class ExperimentalMbistLoader:
    """Read mbist_failure_events.csv. This loader does not write the file."""

    def __init__(self, path: Path | str = DEFAULT_EVENT_PATH) -> None:
        self.path = Path(path)

    def load_rows(self) -> list[dict[str, str]]:
        if not self.path.is_file():
            raise ExperimentalMbistDataError(f"Injected event file was not found at {self.path}.")
        try:
            with self.path.open(encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                fieldnames = list(reader.fieldnames or [])
                rows = list(reader)
        except OSError as exc:
            raise ExperimentalMbistDataError(f"{self.path.name} could not be read.") from exc
        missing = [column for column in EVENT_COLUMNS if column not in fieldnames]
        if missing:
            raise ExperimentalMbistDataError(
                f"{self.path.name} is missing required columns: {', '.join(missing)}."
            )
        if not rows:
            raise ExperimentalMbistDataError(f"{self.path.name} has no event rows.")
        return rows
