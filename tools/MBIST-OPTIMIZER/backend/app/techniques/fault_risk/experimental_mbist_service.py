"""Build the experimental injected-event report.

The die datalog identifies MBIST-failing dies. This service does not copy a
memory, address, bit, or fault class from that datalog.
"""

from __future__ import annotations

import pandas as pd

from app.techniques.fault_risk.experimental_mbist_loader import (
    ExperimentalMbistDataError,
    ExperimentalMbistLoader,
)
from app.techniques.fault_risk.experimental_mbist_schemas import (
    ExperimentalDieRollup,
    ExperimentalFaultRollup,
    ExperimentalMbistEvent,
    ExperimentalMbistReport,
    ExperimentalMbistSummary,
    ExperimentalMemoryRollup,
)
from app.techniques.fault_risk.pmic_die_loader import PmicDieDataError, PmicDieLoader

PROVENANCE = "SYNTHETIC_INJECTED"
DETECTION_CLAIM = "NOT_A_DETECTION_RESULT"
EVENT_STATUS = "SYNTHETIC_FAIL"
SILICON_QUALIFICATION = "UNVERIFIED_SYNTHETIC_MODEL"

NOTICE = (
    "These rows are synthetic injected scenarios from the MBIST failure-event file. "
    "They are not silicon diagnoses. Injected event counts are not production fault frequencies. "
    "detection_claim remains NOT_A_DETECTION_RESULT."
)
COMPATIBILITY_NOTE = (
    "COMPATIBLE_1BIT_1PORT records a one-bit, single-port trace. "
    "It does not establish full 32-bit memory compatibility."
)
QUALIFICATION_NOTE = (
    "QUALIFIED_BASELINE is the march catalog status of the named algorithm in this injected scenario. "
    "It is not physical silicon qualification and it is not proof of fault detection."
)


def _required_text(row: dict[str, str], column: str, event_id: str) -> str:
    value = (row.get(column) or "").strip()
    if not value:
        raise ExperimentalMbistDataError(f"{event_id} is missing {column}.")
    return value


def _required_int(row: dict[str, str], column: str, event_id: str) -> int:
    text = _required_text(row, column, event_id)
    try:
        number = int(text)
    except ValueError as exc:
        raise ExperimentalMbistDataError(f"{event_id} has a non-integer {column}.") from exc
    return number


def _optional_int(row: dict[str, str], column: str, event_id: str) -> int | None:
    text = (row.get(column) or "").strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError as exc:
        raise ExperimentalMbistDataError(f"{event_id} has a non-integer {column}.") from exc


def _mbist_fail_ids(loader: PmicDieLoader) -> set[str]:
    try:
        frame = loader.load()
    except PmicDieDataError as exc:
        raise ExperimentalMbistDataError(str(exc)) from exc
    flag = pd.to_numeric(frame["MBIST fail"], errors="coerce")
    selected = frame.loc[flag == 1, "Die ID"]
    return {str(value).strip() for value in selected if str(value).strip()}


class ExperimentalMbistService:
    """Validate and return the injected event file."""

    def __init__(
        self,
        event_loader: ExperimentalMbistLoader | None = None,
        die_loader: PmicDieLoader | None = None,
    ) -> None:
        self._events = event_loader or ExperimentalMbistLoader()
        self._dies = die_loader or PmicDieLoader()

    def build_report(self) -> ExperimentalMbistReport:
        raw_rows = self._events.load_rows()
        allowed_dies = _mbist_fail_ids(self._dies)
        if not allowed_dies:
            raise ExperimentalMbistDataError("The die datalog has no MBIST-failing dies.")

        event_ids = [(_row_id(row)) for row in raw_rows]
        if any(not event_id for event_id in event_ids):
            raise ExperimentalMbistDataError("An event row has a blank event_id.")
        if len(set(event_ids)) != len(event_ids):
            raise ExperimentalMbistDataError("Event IDs are not unique.")

        events = [_event(row, allowed_dies) for row in raw_rows]
        versions = {item.dataset_version for item in events}
        seeds = {item.generation_seed for item in events}
        claims = {item.detection_claim for item in events}
        silicon = {item.physical_silicon_qualification for item in events}
        if len(versions) != 1 or len(seeds) != 1 or len(claims) != 1 or len(silicon) != 1:
            raise ExperimentalMbistDataError("Dataset version, seed, detection claim, or silicon qualification is not uniform.")

        summary = ExperimentalMbistSummary(
            injected_events=len(events),
            represented_dies=len({item.die_id for item in events}),
            represented_memories=len({item.memory_id for item in events}),
            represented_fault_classes=len({item.fault_class for item in events}),
        )
        return ExperimentalMbistReport(
            notice=NOTICE,
            compatibility_note=COMPATIBILITY_NOTE,
            qualification_note=QUALIFICATION_NOTE,
            dataset_version=events[0].dataset_version,
            generation_seed=events[0].generation_seed,
            provenance=PROVENANCE,
            detection_claim=DETECTION_CLAIM,
            physical_silicon_qualification=SILICON_QUALIFICATION,
            source_file=self._events.path.name,
            summary=summary,
            events=events,
            dies=_dies(events),
            memories=_memories(events),
            fault_classes=_faults(events),
        )


def _row_id(row: dict[str, str]) -> str:
    return (row.get("event_id") or "").strip()


def _event(row: dict[str, str], allowed_dies: set[str]) -> ExperimentalMbistEvent:
    event_id = _required_text(row, "event_id", "event")
    provenance = _required_text(row, "provenance", event_id)
    detection_claim = _required_text(row, "detection_claim", event_id)
    event_status = _required_text(row, "event_status", event_id)
    silicon = _required_text(row, "physical_silicon_qualification", event_id)
    die_id = _required_text(row, "die_id", event_id)
    if provenance != PROVENANCE:
        raise ExperimentalMbistDataError(f"{event_id} provenance is {provenance}.")
    if detection_claim != DETECTION_CLAIM:
        raise ExperimentalMbistDataError(f"{event_id} detection_claim is {detection_claim}.")
    if event_status != EVENT_STATUS:
        raise ExperimentalMbistDataError(f"{event_id} event_status is {event_status}.")
    if silicon != SILICON_QUALIFICATION:
        raise ExperimentalMbistDataError(f"{event_id} physical_silicon_qualification is {silicon}.")
    if die_id not in allowed_dies:
        raise ExperimentalMbistDataError(f"{event_id} die {die_id} is not an MBIST-failing source die.")
    return ExperimentalMbistEvent(
        event_id=event_id,
        dataset_version=_required_text(row, "dataset_version", event_id),
        die_id=die_id,
        lot_id=_required_text(row, "lot_id", event_id),
        wafer_id=_required_int(row, "wafer_id", event_id),
        site=_required_int(row, "site", event_id),
        source_die_x=_required_int(row, "source_die_x", event_id),
        source_die_y=_required_int(row, "source_die_y", event_id),
        original_result=_required_text(row, "original_result", event_id),
        original_first_fail=_required_text(row, "original_first_fail", event_id),
        original_blocks_failed=_required_int(row, "original_blocks_failed", event_id),
        original_mbist_fail=_required_int(row, "original_mbist_fail", event_id),
        memory_id=_required_text(row, "memory_id", event_id),
        memory_type=_required_text(row, "memory_type", event_id),
        bitcell=_required_text(row, "bitcell", event_id),
        words=_required_int(row, "words", event_id),
        word_width=_required_int(row, "word_width", event_id),
        ports=_required_int(row, "ports", event_id),
        fault_id=_required_text(row, "fault_id", event_id),
        fault_class=_required_text(row, "fault_class", event_id),
        fault_name=_required_text(row, "fault_name", event_id),
        fault_tier=_required_text(row, "fault_tier", event_id),
        simulator_primitive_support=_required_text(row, "simulator_primitive_support", event_id),
        memory_config_compatibility=_required_text(row, "memory_config_compatibility", event_id),
        physical_silicon_qualification=silicon,
        failure_address=_required_int(row, "failure_address", event_id),
        failing_bit=_required_int(row, "failing_bit", event_id),
        bit_location=_required_text(row, "bit_location", event_id),
        injected_aggressor_address=_optional_int(row, "injected_aggressor_address", event_id),
        march_algorithm=_required_text(row, "march_algorithm", event_id),
        march_algorithm_name=_required_text(row, "march_algorithm_name", event_id),
        march_qualification_status=_required_text(row, "march_qualification_status", event_id),
        march_operation=_required_text(row, "march_operation", event_id),
        march_element_index=_required_int(row, "march_element_index", event_id),
        expected_state=_required_int(row, "expected_state", event_id),
        observed_state=_required_int(row, "observed_state", event_id),
        event_status=event_status,
        detection_claim=detection_claim,
        provenance=provenance,
        generation_seed=_required_text(row, "generation_seed", event_id),
        source_relationship=_required_text(row, "source_relationship", event_id),
    )


def _dies(events: list[ExperimentalMbistEvent]) -> list[ExperimentalDieRollup]:
    grouped: dict[str, list[ExperimentalMbistEvent]] = {}
    for event in events:
        grouped.setdefault(event.die_id, []).append(event)
    rows: list[ExperimentalDieRollup] = []
    for die_id in sorted(grouped):
        group = grouped[die_id]
        first = group[0]
        rows.append(
            ExperimentalDieRollup(
                die_id=die_id,
                lot_id=first.lot_id,
                wafer_id=first.wafer_id,
                site=first.site,
                original_first_fail=first.original_first_fail,
                injected_event_count=len(group),
                distinct_memory_count=len({item.memory_id for item in group}),
                distinct_fault_class_count=len({item.fault_class for item in group}),
            )
        )
    return rows


def _memories(events: list[ExperimentalMbistEvent]) -> list[ExperimentalMemoryRollup]:
    grouped: dict[str, list[ExperimentalMbistEvent]] = {}
    for event in events:
        grouped.setdefault(event.memory_id, []).append(event)
    rows: list[ExperimentalMemoryRollup] = []
    for memory_id in sorted(grouped):
        group = grouped[memory_id]
        first = group[0]
        rows.append(
            ExperimentalMemoryRollup(
                memory_id=memory_id,
                memory_type=first.memory_type,
                words=first.words,
                word_width=first.word_width,
                ports=first.ports,
                injected_event_count=len(group),
                distinct_die_count=len({item.die_id for item in group}),
                distinct_fault_class_count=len({item.fault_class for item in group}),
            )
        )
    return rows


def _faults(events: list[ExperimentalMbistEvent]) -> list[ExperimentalFaultRollup]:
    grouped: dict[str, list[ExperimentalMbistEvent]] = {}
    for event in events:
        grouped.setdefault(event.fault_class, []).append(event)
    rows: list[ExperimentalFaultRollup] = []
    for fault_class in sorted(grouped):
        group = grouped[fault_class]
        first = group[0]
        rows.append(
            ExperimentalFaultRollup(
                fault_class=fault_class,
                fault_tier=first.fault_tier,
                simulator_primitive_support=first.simulator_primitive_support,
                injected_event_count=len(group),
                distinct_die_count=len({item.die_id for item in group}),
                distinct_memory_count=len({item.memory_id for item in group}),
            )
        )
    return rows
