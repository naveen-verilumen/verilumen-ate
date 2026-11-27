"""Validation rules for geometry, states, cycles, and dataset inventory."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from ingestion.dataset_loader import (
    DieLogRef,
    expected_defect_type,
    expected_die_label,
    header_lot_id,
)
from utils.config import DatasetContract
from utils.errors import Issue


@dataclass(frozen=True)
class Slot:
    index: int
    pattern_id: int
    vector_id: int
    cycle: int


def expected_cycle(
    pattern_id: int,
    vector_id: int,
    index_in_vector: int,
    contract: DatasetContract,
) -> int:
    return (
        (pattern_id - 1) * contract.cycle_stride
        + (vector_id - 1) * contract.records_per_vector
        + index_in_vector
    )


def describe_index(index: int, contract: DatasetContract) -> Slot:
    span = contract.records_per_pattern
    pattern_id = index // span + 1
    offset = index % span
    vector_id = offset // contract.records_per_vector + 1
    local = offset % contract.records_per_vector + 1
    return Slot(
        index=index,
        pattern_id=pattern_id,
        vector_id=vector_id,
        cycle=expected_cycle(pattern_id, vector_id, local, contract),
    )


def locate_slot(
    pattern_id: int,
    vector_id: int,
    cycle: int,
    contract: DatasetContract,
) -> tuple[Slot | None, str | None]:
    """Map a declared compare record onto its canonical slot.

    ``OVERLAP`` means the cycle falls inside a real pattern/vector block,
    but the declared pattern or vector is a different block.
    """

    if pattern_id < 1 or pattern_id > contract.patterns_per_die:
        return None, "INVALID_PATTERN"
    if vector_id < 1 or vector_id > contract.vectors_per_pattern:
        return None, "INVALID_VECTOR"
    if cycle < 1:
        return None, "INVALID_CYCLE"

    span = contract.records_per_pattern
    zero_based = cycle - 1
    block = zero_based // contract.cycle_stride
    offset = zero_based % contract.cycle_stride
    owner_pattern = block + 1
    in_block = offset < span and 1 <= owner_pattern <= contract.patterns_per_die
    if not in_block or owner_pattern != pattern_id:
        if in_block:
            return None, "OVERLAP"
        return None, "INVALID_CYCLE"

    owner_vector = offset // contract.records_per_vector + 1
    if owner_vector != vector_id:
        return None, "OVERLAP"
    return (
        Slot(index=block * span + offset, pattern_id=pattern_id, vector_id=vector_id, cycle=cycle),
        None,
    )


def state_issues(expected: str, received: str, line: int, contract: DatasetContract) -> list[Issue]:
    issues: list[Issue] = []
    allowed = set(contract.allowed_states)
    if expected not in allowed or received not in allowed:
        issues.append(
            Issue(
                code="ILLEGAL_STATE",
                message=(
                    f"States must be {'/'.join(contract.allowed_states)}; "
                    f"found expected={expected!r} received={received!r}"
                ),
                line=line,
            )
        )
    return issues


def status_issues(
    status: str,
    expected: str,
    received: str,
    line: int,
    contract: DatasetContract,
) -> list[Issue]:
    issues: list[Issue] = []
    if status not in contract.allowed_statuses:
        issues.append(
            Issue(
                code="ILLEGAL_STATUS",
                message=(
                    f"Status must be {'/'.join(contract.allowed_statuses)}; found {status!r}"
                ),
                line=line,
            )
        )
        return issues
    states_known = expected in contract.allowed_states and received in contract.allowed_states
    if not states_known:
        return issues
    matches = expected == received
    if status == "PASS" and not matches:
        issues.append(
            Issue(
                code="STATUS_STATE_MISMATCH",
                message=(
                    f"Status PASS requires expected == received; "
                    f"found {expected}->{received}"
                ),
                line=line,
            )
        )
    elif status == "FAIL" and matches:
        issues.append(
            Issue(
                code="STATUS_STATE_MISMATCH",
                message=(
                    f"Status FAIL requires expected != received; "
                    f"found {expected}->{received}"
                ),
                line=line,
            )
        )
    return issues


def validate_header(
    header: dict[str, str],
    *,
    lot_id: str,
    die_id: str,
    die_type: str,
    contract: DatasetContract,
) -> list[Issue]:
    issues: list[Issue] = []
    required = {
        "LOT_ID": header_lot_id(lot_id),
        "DEFECT_TYPE": expected_defect_type(lot_id),
        "DIE_LABEL": expected_die_label(die_id),
        "TOTAL_PATTERNS": str(contract.patterns_per_die),
        "SCAN_CHAINS": str(contract.vectors_per_pattern),
        "SHIFT_CYCLES": str(contract.records_per_vector),
    }
    for key, expected in required.items():
        actual = header.get(key)
        if actual is None:
            issues.append(Issue(code="MISSING_HEADER", message=f"Header field {key} is missing"))
        elif actual != expected:
            issues.append(
                Issue(
                    code="HEADER_MISMATCH",
                    message=f"Header {key} is {actual!r}; filename/geometry expects {expected!r}",
                )
            )
    if die_type not in {"GOOD", "FAIL"}:
        issues.append(Issue(code="INVALID_DIE_TYPE", message=f"Die type {die_type!r} is not GOOD or FAIL"))
    return issues


def missing_ranges(filled: bytearray) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    start: int | None = None
    for index, bit in enumerate(filled):
        if bit == 0 and start is None:
            start = index
        elif bit != 0 and start is not None:
            ranges.append((start, index - 1))
            start = None
    if start is not None:
        ranges.append((start, len(filled) - 1))
    return ranges


def validate_inventory(refs: list[DieLogRef], contract: DatasetContract) -> list[Issue]:
    issues: list[Issue] = []
    by_lot: dict[str, list[DieLogRef]] = defaultdict(list)
    for ref in refs:
        by_lot[ref.lot_id].append(ref)

    if contract.expected_lots is not None and len(by_lot) != contract.expected_lots:
        issues.append(
            Issue(
                code="LOT_COUNT",
                message=f"Found {len(by_lot)} lots; expected {contract.expected_lots}",
            )
        )
    if contract.expected_dies is not None and len(refs) != contract.expected_dies:
        issues.append(
            Issue(
                code="DIE_COUNT",
                message=f"Found {len(refs)} dies; expected {contract.expected_dies}",
            )
        )
    good = sum(1 for ref in refs if ref.die_type == "GOOD")
    fail = sum(1 for ref in refs if ref.die_type == "FAIL")
    if contract.expected_good_dies is not None and good != contract.expected_good_dies:
        issues.append(
            Issue(
                code="GOOD_DIE_COUNT",
                message=f"Found {good} GOOD dies; expected {contract.expected_good_dies}",
            )
        )
    if contract.expected_fail_dies is not None and fail != contract.expected_fail_dies:
        issues.append(
            Issue(
                code="FAIL_DIE_COUNT",
                message=f"Found {fail} FAIL dies; expected {contract.expected_fail_dies}",
            )
        )
    if contract.expected_lot_names:
        found = tuple(sorted(by_lot))
        expected = tuple(sorted(contract.expected_lot_names))
        if found != expected:
            issues.append(
                Issue(
                    code="LOT_NAMES",
                    message=f"Lot names {found} do not match the expected inventory {expected}",
                )
            )
    for lot_id, dies in sorted(by_lot.items()):
        if contract.dies_per_lot is not None and len(dies) != contract.dies_per_lot:
            issues.append(
                Issue(
                    code="DIES_PER_LOT",
                    message=f"{lot_id} has {len(dies)} dies; expected {contract.dies_per_lot}",
                )
            )
        good_in_lot = sum(1 for die in dies if die.die_type == "GOOD")
        fail_in_lot = sum(1 for die in dies if die.die_type == "FAIL")
        if contract.good_dies_per_lot is not None and good_in_lot != contract.good_dies_per_lot:
            issues.append(
                Issue(
                    code="GOOD_DIES_PER_LOT",
                    message=(
                        f"{lot_id} has {good_in_lot} GOOD dies; "
                        f"expected {contract.good_dies_per_lot}"
                    ),
                )
            )
        if contract.fail_dies_per_lot is not None and fail_in_lot != contract.fail_dies_per_lot:
            issues.append(
                Issue(
                    code="FAIL_DIES_PER_LOT",
                    message=(
                        f"{lot_id} has {fail_in_lot} FAIL dies; "
                        f"expected {contract.fail_dies_per_lot}"
                    ),
                )
            )
    return issues


def validate_fail_die(
    *,
    lot_id: str,
    die_id: str,
    die_type: str,
    failing_pattern_count: int,
    contract: DatasetContract,
) -> list[Issue]:
    if die_type != "FAIL" or contract.fail_die_failing_patterns is None:
        return []
    expected = contract.fail_die_failing_patterns
    non_failing = contract.patterns_per_die - failing_pattern_count
    if failing_pattern_count != expected:
        return [
            Issue(
                code="FAIL_DIE_PATTERN_COUNT",
                message=(
                    f"{lot_id}/{die_id} has {failing_pattern_count} failing patterns "
                    f"and {non_failing} non-failing patterns; "
                    f"expected {expected} failing and "
                    f"{contract.non_failing_patterns_on_fail_die} non-failing"
                ),
            )
        ]
    return []
