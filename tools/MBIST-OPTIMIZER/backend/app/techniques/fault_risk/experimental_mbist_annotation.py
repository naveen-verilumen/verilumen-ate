"""Read-only lookup from injected fault ids to published Stage 3E traces.

This module does not call the fault simulator and does not score the injected
32-bit memories.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.techniques.fault_risk.experimental_mbist_schemas import (
    ExperimentalEventAnnotation,
    ExperimentalMbistAnnotationReport,
    Stage3eAlgorithmEvidence,
    Stage3eTraceRecord,
)
from app.techniques.fault_risk.experimental_mbist_service import ExperimentalMbistService

REPORT = "reports/technique2/stage3e_fault_detection_evaluation_report.md"
SIMULATOR = "backend/app/techniques/fault_simulation/simulator.py"
NOTICE = (
    "These results come from existing one-bit, single-port simulator traces. "
    "They are not simulations of the 32-bit catalog memories represented by the injected events."
)
DETECTION_CLAIM = "NOT_A_DETECTION_RESULT"
DETECTED = "DETECTED_IN_EXISTING_TRACE"
NOT_DETECTED = "NOT_DETECTED_IN_EXISTING_TRACE"
UNTRACED = "UNTRACED"
NO_EXACT_MAPPING = "NO_EXACT_MAPPING"


@dataclass(frozen=True)
class _Cell:
    status: str
    first_differing_read: str | None
    evidence_trace_id: str | None
    evidence_reference: str


def _detected(scenario: str, signature: str, step: int, operation: str) -> _Cell:
    return _Cell(
        DETECTED,
        f"step {step} {operation}",
        scenario,
        f"{REPORT}; {signature}",
    )


def _miss(scenario: str, algorithm: str, operations: int) -> _Cell:
    return _Cell(
        NOT_DETECTED,
        None,
        scenario,
        f"{REPORT}; {scenario}/{algorithm}/completed {operations} operations with no differing read",
    )


def _none(status: str, reference: str) -> _Cell:
    return _Cell(status, None, None, reference)


def _evidence(cell: _Cell) -> Stage3eAlgorithmEvidence:
    return Stage3eAlgorithmEvidence(
        status=cell.status,
        first_differing_read=cell.first_differing_read,
        evidence_trace_id=cell.evidence_trace_id,
        evidence_reference=cell.evidence_reference,
    )


# Published Stage 3E outcomes. Keys are the report's instance ids, not catalog fault ids.
_TRACES: dict[str, dict[str, _Cell]] = {
    "FI-SAF-1": {
        "scenario": "SCN-SAF-STUCK0",
        "fault_class": "SAF",
        "primitive": "stuck-at 0, address 0, 1 word",
        "MATS+": _detected("SCN-SAF-STUCK0", "SCN-SAF-STUCK0/MATS+/step-4/down(r1, w0)/a0/r1", 4, "r1"),
        "March C-": _detected("SCN-SAF-STUCK0", "SCN-SAF-STUCK0/March C-/step-4/up(r1, w0)/a0/r1", 4, "r1"),
        "March SS": _detected("SCN-SAF-STUCK0", "SCN-SAF-STUCK0/March SS/step-7/up(r1, r1, w1, r1, w0)/a0/r1", 7, "r1"),
    },
    "FI-SAF-2": {
        "scenario": "SCN-SAF-STUCK1",
        "fault_class": "SAF",
        "primitive": "stuck-at 1, address 0, 1 word",
        "MATS+": _detected("SCN-SAF-STUCK1", "SCN-SAF-STUCK1/MATS+/step-2/up(r0, w1)/a0/r0", 2, "r0"),
        "March C-": _detected("SCN-SAF-STUCK1", "SCN-SAF-STUCK1/March C-/step-2/up(r0, w1)/a0/r0", 2, "r0"),
        "March SS": _detected("SCN-SAF-STUCK1", "SCN-SAF-STUCK1/March SS/step-2/up(r0, r0, w0, r0, w1)/a0/r0", 2, "r0"),
    },
    "FI-TF-1": {
        "scenario": "SCN-TF-0W1",
        "fault_class": "TF",
        "primitive": "<0w1/0/−>, address 0, 1 word",
        "MATS+": _detected("SCN-TF-0W1", "SCN-TF-0W1/MATS+/step-4/down(r1, w0)/a0/r1", 4, "r1"),
        "March C-": _detected("SCN-TF-0W1", "SCN-TF-0W1/March C-/step-4/up(r1, w0)/a0/r1", 4, "r1"),
        "March SS": _detected("SCN-TF-0W1", "SCN-TF-0W1/March SS/step-7/up(r1, r1, w1, r1, w0)/a0/r1", 7, "r1"),
    },
    "FI-TF-2": {
        "scenario": "SCN-TF-1W0",
        "fault_class": "TF",
        "primitive": "<1w0/1/−>, address 0, 1 word",
        "MATS+": _miss("SCN-TF-1W0", "MATS+", 5),
        "March C-": _detected("SCN-TF-1W0", "SCN-TF-1W0/March C-/step-6/down(r0, w1)/a0/r0", 6, "r0"),
        "March SS": _detected("SCN-TF-1W0", "SCN-TF-1W0/March SS/step-12/down(r0, r0, w0, r0, w1)/a0/r0", 12, "r0"),
    },
    "FI-RDF-1": {
        "scenario": "SCN-RDF-R0",
        "fault_class": "RDF",
        "primitive": "<0r0/1/1>, address 0, 1 word",
        "MATS+": _detected("SCN-RDF-R0", "SCN-RDF-R0/MATS+/step-2/up(r0, w1)/a0/r0", 2, "r0"),
        "March C-": _detected("SCN-RDF-R0", "SCN-RDF-R0/March C-/step-2/up(r0, w1)/a0/r0", 2, "r0"),
        "March SS": _detected("SCN-RDF-R0", "SCN-RDF-R0/March SS/step-2/up(r0, r0, w0, r0, w1)/a0/r0", 2, "r0"),
    },
    "FI-RDF-2": {
        "scenario": "SCN-RDF-R1",
        "fault_class": "RDF",
        "primitive": "<1r1/0/0>, address 0, 1 word",
        "MATS+": _detected("SCN-RDF-R1", "SCN-RDF-R1/MATS+/step-4/down(r1, w0)/a0/r1", 4, "r1"),
        "March C-": _detected("SCN-RDF-R1", "SCN-RDF-R1/March C-/step-4/up(r1, w0)/a0/r1", 4, "r1"),
        "March SS": _detected("SCN-RDF-R1", "SCN-RDF-R1/March SS/step-7/up(r1, r1, w1, r1, w0)/a0/r1", 7, "r1"),
    },
    "FI-DRDF-1": {
        "scenario": "SCN-DRDF-R0R0",
        "fault_class": "DRDF",
        "primitive": "<0r0/1/0>, address 0, 1 word",
        "MATS+": _miss("SCN-DRDF-R0R0", "MATS+", 5),
        "March C-": _miss("SCN-DRDF-R0R0", "March C-", 10),
        "March SS": _detected("SCN-DRDF-R0R0", "SCN-DRDF-R0R0/March SS/step-3/up(r0, r0, w0, r0, w1)/a0/r0", 3, "r0"),
    },
    "FI-DRDF-2": {
        "scenario": "SCN-DRDF-R1R1",
        "fault_class": "DRDF",
        "primitive": "<1r1/0/1>, address 0, 1 word",
        "MATS+": _miss("SCN-DRDF-R1R1", "MATS+", 5),
        "March C-": _miss("SCN-DRDF-R1R1", "March C-", 10),
        "March SS": _detected("SCN-DRDF-R1R1", "SCN-DRDF-R1R1/March SS/step-8/up(r1, r1, w1, r1, w0)/a0/r1", 8, "r1"),
    },
    "FI-WDF-1": {
        "scenario": "SCN-WDF-W0",
        "fault_class": "WDF",
        "primitive": "<0w0/1/−>, same cell, address 0, 1 word",
        "MATS+": _miss("SCN-WDF-W0", "MATS+", 5),
        "March C-": _miss("SCN-WDF-W0", "March C-", 10),
        "March SS": _detected("SCN-WDF-W0", "SCN-WDF-W0/March SS/step-5/up(r0, r0, w0, r0, w1)/a0/r0", 5, "r0"),
    },
    "FI-WDF-2": {
        "scenario": "SCN-WDF-W1",
        "fault_class": "WDF",
        "primitive": "<1w1/0/−>, same cell, address 0, 1 word",
        "MATS+": _miss("SCN-WDF-W1", "MATS+", 5),
        "March C-": _miss("SCN-WDF-W1", "March C-", 10),
        "March SS": _detected("SCN-WDF-W1", "SCN-WDF-W1/March SS/step-10/up(r1, r1, w1, r1, w0)/a0/r1", 10, "r1"),
    },
    "FI-CFID-1": {
        "scenario": "SCN-CFID-0W1-A0-V1",
        "fault_class": "CFid",
        "primitive": "<0w1; 0/1/−>, aggressor 0, victim 1, 2 words",
        "MATS+": _detected("SCN-CFID-0W1-A0-V1", "SCN-CFID-0W1-A0-V1/MATS+/step-5/up(r0, w1)/a1/r0", 5, "r0"),
        "March C-": _detected("SCN-CFID-0W1-A0-V1", "SCN-CFID-0W1-A0-V1/March C-/step-5/up(r0, w1)/a1/r0", 5, "r0"),
        "March SS": _detected(
            "SCN-CFID-0W1-A0-V1",
            "SCN-CFID-0W1-A0-V1/March SS/step-8/up(r0, r0, w0, r0, w1)/a1/r0",
            8,
            "r0",
        ),
    },
    "FI-CFID-2": {
        "scenario": "SCN-CFID-0W1-A1-V0",
        "fault_class": "CFid",
        "primitive": "<0w1; 0/1/−>, aggressor 1, victim 0, 2 words",
        "MATS+": _miss("SCN-CFID-0W1-A1-V0", "MATS+", 10),
        "March C-": _detected(
            "SCN-CFID-0W1-A1-V0",
            "SCN-CFID-0W1-A1-V0/March C-/step-13/down(r0, w1)/a0/r0",
            13,
            "r0",
        ),
        "March SS": _none(
            UNTRACED,
            f"{REPORT}; March SS on FI-CFID-2 raised UntracedClaimError and has no detection status. {SIMULATOR}",
        ),
    },
}

_CFID_SYMBOL_REFUSAL = (
    f"{SIMULATOR}; full March execution of <0w1; 1/0/−> is refused. "
    f"{REPORT}; that symbol is not FI-CFID-1 or FI-CFID-2."
)
_CFID_ORDER_REF = (
    f"{REPORT}; FI-CFID-1 and FI-CFID-2 are two address orders of <0w1; 0/1/−>. "
    "March SS on FI-CFID-2 is UNTRACED. This catalog fault id does not select one order."
)

# Catalog fault_id -> one Stage 3E instance. CFid ids are omitted because neither
# catalog row is exactly one of those two address-order traces.
_EXACT_FAULT_IDS: dict[str, str] = {
    "FAULT_01_SAF_0": "FI-SAF-1",
    "FAULT_02_SAF_1": "FI-SAF-2",
    "FAULT_03_TF_0w1": "FI-TF-1",
    "FAULT_04_TF_1w0": "FI-TF-2",
    "FAULT_05_RDF_r0": "FI-RDF-1",
    "FAULT_06_RDF_r1": "FI-RDF-2",
    "FAULT_07_DRDF_r0r0": "FI-DRDF-1",
    "FAULT_08_DRDF_r1r1": "FI-DRDF-2",
    "FAULT_09_WDF_w0": "FI-WDF-1",
    "FAULT_10_WDF_w1": "FI-WDF-2",
}

_LIMITATIONS: dict[str, str] = {
    "FAULT_01_SAF_0": "Exact polarity match to FI-SAF-1, stuck-at 0 at address 0 on one word.",
    "FAULT_02_SAF_1": "Exact polarity match to FI-SAF-2, stuck-at 1 at address 0 on one word.",
    "FAULT_03_TF_0w1": "Exact polarity match to FI-TF-1, symbol <0w1/0/−> at address 0 on one word.",
    "FAULT_04_TF_1w0": "Exact polarity match to FI-TF-2, symbol <1w0/1/−> at address 0 on one word. MATS+ completed with no differing read.",
    "FAULT_05_RDF_r0": "Exact polarity match to FI-RDF-1, symbol <0r0/1/1> at address 0 on one word.",
    "FAULT_06_RDF_r1": "Exact polarity match to FI-RDF-2, symbol <1r1/0/0> at address 0 on one word.",
    "FAULT_07_DRDF_r0r0": "Exact polarity match to FI-DRDF-1, symbol <0r0/1/0> at address 0 on one word.",
    "FAULT_08_DRDF_r1r1": "Exact polarity match to FI-DRDF-2, symbol <1r1/0/1> at address 0 on one word.",
    "FAULT_09_WDF_w0": "Polarity match to the same-cell trace FI-WDF-1, symbol <0w0/1/−>. A neighbor write-disturb has no trace and is not included.",
    "FAULT_10_WDF_w1": "Polarity match to the same-cell trace FI-WDF-2, symbol <1w1/0/−>. A neighbor write-disturb has no trace and is not included.",
    "FAULT_11_CFid_0w1_a0_v1": (
        "Catalog behavior is an aggressor 0→1 write that forces victim 0 to 1, symbol <0w1; 0/1/−>. "
        "Stage 3E traced that symbol at aggressor 0/victim 1 and at aggressor 1/victim 0. "
        "The results differ, and March SS on the second order is UNTRACED. "
        "The id suffix a0_v1 is not treated as a selection of FI-CFID-1, because the catalog text defines the state change rather than those addresses."
    ),
    "FAULT_12_CFid_0w1_a1_v0": (
        "Catalog behavior is an aggressor 0→1 write that forces victim 1 to 0, symbol <0w1; 1/0/−>. "
        "Full March execution of that symbol is unavailable. "
        "This row is not scenario SCN-CFID-0W1-A1-V0. That scenario is the other symbol, <0w1; 0/1/−>, and its March SS result remains UNTRACED."
    ),
}


def _trace_records() -> list[Stage3eTraceRecord]:
    records: list[Stage3eTraceRecord] = []
    for instance_id, trace in _TRACES.items():
        records.append(
            Stage3eTraceRecord(
                stage3e_fault_id=instance_id,
                scenario_id=str(trace["scenario"]),
                fault_class=str(trace["fault_class"]),
                primitive=str(trace["primitive"]),
                march_c_minus=_evidence(trace["March C-"]),
                march_ss=_evidence(trace["March SS"]),
                mats_plus=_evidence(trace["MATS+"]),
            )
        )
    return records


def _from_trace(instance_id: str) -> tuple[_Cell, _Cell, _Cell]:
    trace = _TRACES[instance_id]
    return trace["March C-"], trace["March SS"], trace["MATS+"]


def _annotation_cells(fault_id: str) -> tuple[_Cell, _Cell, _Cell]:
    instance_id = _EXACT_FAULT_IDS.get(fault_id)
    if instance_id is not None:
        return _from_trace(instance_id)
    if fault_id == "FAULT_12_CFid_0w1_a1_v0":
        cell = _none(UNTRACED, _CFID_SYMBOL_REFUSAL)
        return cell, cell, cell
    if fault_id == "FAULT_11_CFid_0w1_a0_v1":
        cell = _none(NO_EXACT_MAPPING, _CFID_ORDER_REF)
        return cell, cell, cell
    cell = _none(NO_EXACT_MAPPING, f"{REPORT}; no Stage 3E instance has fault id {fault_id}.")
    return cell, cell, cell


class ExperimentalMbistAnnotationService:
    """Join injected events to the published Stage 3E table."""

    def __init__(self, events: ExperimentalMbistService | None = None) -> None:
        self._events = events or ExperimentalMbistService()

    def build_report(self) -> ExperimentalMbistAnnotationReport:
        source = self._events.build_report()
        annotations: list[ExperimentalEventAnnotation] = []
        for event in source.events:
            if event.detection_claim != DETECTION_CLAIM:
                raise ValueError(f"{event.event_id} does not keep {DETECTION_CLAIM}.")
            march_c, march_ss, mats = _annotation_cells(event.fault_id)
            specific = _LIMITATIONS.get(
                event.fault_id,
                "No Stage 3E instance matches this fault id and polarity.",
            )
            annotations.append(
                ExperimentalEventAnnotation(
                    event_id=event.event_id,
                    fault_id=event.fault_id,
                    fault_class=event.fault_class,
                    detection_claim=event.detection_claim,
                    march_c_minus_status=march_c.status,
                    march_ss_status=march_ss.status,
                    mats_plus_status=mats.status,
                    march_c_minus=_evidence(march_c),
                    march_ss=_evidence(march_ss),
                    mats_plus=_evidence(mats),
                    evidence_limitation=f"{NOTICE} {specific}",
                )
            )
        return ExperimentalMbistAnnotationReport(
            notice=NOTICE,
            evidence_source=REPORT,
            detection_claim=DETECTION_CLAIM,
            annotations=annotations,
            stage3e_traces=_trace_records(),
        )
