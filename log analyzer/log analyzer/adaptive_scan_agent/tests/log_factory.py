"""Small synthetic logs that follow the real compare-record layout."""

from __future__ import annotations

from ingestion.dataset_loader import expected_defect_type, expected_die_label, header_lot_id
from ingestion.validators import expected_cycle
from utils.config import DatasetContract


def mini_contract(**overrides) -> DatasetContract:
    values = dict(
        patterns_per_die=2,
        vectors_per_pattern=2,
        records_per_vector=3,
        cycle_stride=100,
        fail_die_failing_patterns=None,
    )
    values.update(overrides)
    return DatasetContract(**values)


def canonical_records(contract: DatasetContract, failures: set[tuple[int, int, int]] | None = None):
    failures = failures or set()
    records = []
    for pattern_id in range(1, contract.patterns_per_die + 1):
        for vector_id in range(1, contract.vectors_per_pattern + 1):
            for index in range(1, contract.records_per_vector + 1):
                cycle = expected_cycle(pattern_id, vector_id, index, contract)
                expected = "H" if index % 2 else "L"
                received = expected
                status = "PASS"
                if (pattern_id, vector_id, cycle) in failures:
                    received = "L" if expected == "H" else "H"
                    status = "FAIL"
                records.append(
                    {
                        "pattern_id": pattern_id,
                        "vector_id": vector_id,
                        "cycle": cycle,
                        "expected": expected,
                        "received": received,
                        "status": status,
                    }
                )
    return records


def render_record(record: dict, *, loose_whitespace: bool = False) -> str:
    if loose_whitespace:
        header = (
            f"Pattern   name   [patterns.pat_scan_{record['pattern_id']}]   "
            f"Site[ {1} ]   Status[ {record['status']} ]   "
            f"Cycle[ {record['cycle']} ]   Vector[ {record['vector_id']} ]"
        )
        state = (
            f"ExpectedStateChar[ {record['expected']} ]    "
            f"ReceivedStateChar[ {record['received']} ]"
        )
        return f"{header}\n{state}"
    header = (
        f"Pattern name [patterns.pat_scan_{record['pattern_id']}] Site[1] "
        f"Status[{record['status']}] Cycle[{record['cycle']}] Vector[{record['vector_id']}]"
    )
    state = (
        f"ExpectedStateChar[{record['expected']}] "
        f"ReceivedStateChar[{record['received']}]"
    )
    return f"{header}\n{state}"


def render_log(
    contract: DatasetContract,
    records: list[dict],
    *,
    lot_id: str = "LOT_1_Center",
    die_id: str = "DIE_01_GOOD",
    loose_whitespace: bool = False,
    footer: str | None = None,
) -> str:
    body = "\n".join(render_record(record, loose_whitespace=loose_whitespace) for record in records)
    footer_line = contract.footer_line if footer is None else footer
    return (
        "==============================================================\n"
        "                AUTOMATIC TEST EQUIPMENT LOG\n"
        "==============================================================\n"
        "\n"
        "TESTER_NAME        : ADVANTEST_V93000\n"
        f"LOT_ID             : {header_lot_id(lot_id)}\n"
        f"DEFECT_TYPE        : {expected_defect_type(lot_id)}\n"
        f"DIE_LABEL          : {expected_die_label(die_id)}\n"
        f"SHIFT_CYCLES       : {contract.records_per_vector}\n"
        f"SCAN_CHAINS        : {contract.vectors_per_pattern}\n"
        f"TOTAL_PATTERNS     : {contract.patterns_per_die}\n"
        "\n"
        f"{body}\n"
        f"{footer_line}\n"
    )
