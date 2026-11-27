"""Stream one log into pattern observations and validation issues."""

from __future__ import annotations

from dataclasses import dataclass, field

from analysis.pattern_analyzer import PatternAccumulator, PatternRow, finalize_patterns
from ingestion.dataset_loader import DieLogRef
from ingestion.log_parser import (
    parse_header_field,
    parse_pattern_id,
    parse_record_header_line,
    parse_state_line,
)
from ingestion.validators import (
    describe_index,
    locate_slot,
    missing_ranges,
    state_issues,
    status_issues,
    validate_header,
)
from utils.config import DatasetContract
from utils.errors import Issue

_BANNER_TITLE = "AUTOMATIC TEST EQUIPMENT LOG"


@dataclass
class LogScanResult:
    lot_id: str
    die_id: str
    die_type: str
    path: str
    header: dict[str, str]
    pattern_rows: list[PatternRow]
    issues: list[Issue]
    issue_count: int
    records_accepted: int
    vector_fail_records: dict[int, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.issue_count == 0


class _IssueLog:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.issues: list[Issue] = []
        self.count = 0

    def add(self, issue: Issue) -> None:
        self.count += 1
        if len(self.issues) < self.limit:
            self.issues.append(issue)


@dataclass
class _Cursor:
    next_index: int = 0
    accepted: int = 0


def scan_log_file(ref: DieLogRef, contract: DatasetContract) -> LogScanResult:
    with ref.path.open("r", encoding="utf-8", buffering=1 << 20) as handle:
        return scan_log_lines(
            handle,
            lot_id=ref.lot_id,
            die_id=ref.die_id,
            die_type=ref.die_type,
            path=str(ref.path),
            contract=contract,
        )


def scan_log_text(
    text: str,
    *,
    lot_id: str,
    die_id: str,
    die_type: str,
    contract: DatasetContract,
    path: str = "",
) -> LogScanResult:
    return scan_log_lines(
        text.splitlines(),
        lot_id=lot_id,
        die_id=die_id,
        die_type=die_type,
        path=path,
        contract=contract,
    )


def scan_log_lines(
    lines,
    *,
    lot_id: str,
    die_id: str,
    die_type: str,
    contract: DatasetContract,
    path: str = "",
) -> LogScanResult:
    """Validate and aggregate a log in one forward pass.

    Source lines are never rewritten. A bad record is reported and is not
    reassigned to another pattern or cycle.
    """

    issues = _IssueLog(contract.max_issues_per_log)
    header: dict[str, str] = {}
    accumulators = [PatternAccumulator() for _ in range(contract.patterns_per_die + 1)]
    filled = bytearray(contract.records_per_log)
    vector_fail_records: dict[int, int] = {}
    cursor = _Cursor()
    pending = None
    in_body = False
    footer_seen = False

    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip()
        if footer_seen:
            if line:
                issues.add(
                    Issue(
                        code="UNEXPECTED_LINE",
                        message="Content found after the test-suite footer",
                        line=line_no,
                    )
                )
            continue

        if pending is not None:
            in_body = _consume_state_line(
                line,
                line_no,
                pending,
                issues,
                accumulators,
                filled,
                vector_fail_records,
                cursor,
                contract,
            ) or in_body
            pending = None
            continue

        if not line:
            continue
        if line == contract.footer_line:
            footer_seen = True
            continue
        if line.startswith("[message:"):
            issues.add(
                Issue(
                    code="MALFORMED_FOOTER",
                    message=f"Footer text does not match the expected test-suite line: {line}",
                    line=line_no,
                )
            )
            footer_seen = True
            continue
        if line.startswith("Pattern"):
            parsed = parse_record_header_line(line, line_no)
            if parsed is None:
                issues.add(
                    Issue(
                        code="MALFORMED_RECORD",
                        message=f"Pattern line could not be parsed: {line}",
                        line=line_no,
                    )
                )
                continue
            pending = parsed
            continue
        if line.startswith("ExpectedStateChar"):
            issues.add(
                Issue(
                    code="UNPAIRED_STATE",
                    message="State line has no preceding pattern line",
                    line=line_no,
                )
            )
            continue
        if in_body:
            issues.add(
                Issue(
                    code="UNEXPECTED_LINE",
                    message=f"Unexpected line in the compare-record body: {line}",
                    line=line_no,
                )
            )
            continue
        field = parse_header_field(line)
        if field is not None:
            key, value = field
            if key in header:
                issues.add(
                    Issue(
                        code="DUPLICATE_HEADER",
                        message=f"Header field {key} is repeated",
                        line=line_no,
                    )
                )
            else:
                header[key] = value
            continue
        if line == _BANNER_TITLE or set(line) <= {"="}:
            continue
        issues.add(
            Issue(
                code="UNEXPECTED_LINE",
                message=f"Unexpected preamble line: {line}",
                line=line_no,
            )
        )

    if pending is not None:
        issues.add(
            Issue(
                code="UNPAIRED_RECORD",
                message="Pattern line has no ExpectedStateChar line",
                line=pending.line,
            )
        )
    if not footer_seen:
        issues.add(Issue(code="MISSING_FOOTER", message="Log has no test-suite footer"))

    for issue in validate_header(
        header,
        lot_id=lot_id,
        die_id=die_id,
        die_type=die_type,
        contract=contract,
    ):
        issues.add(issue)

    if cursor.accepted != contract.records_per_log:
        for start, end in missing_ranges(filled):
            first = describe_index(start, contract)
            last = describe_index(end, contract)
            issues.add(
                Issue(
                    code="MISSING_RECORD",
                    message=(
                        f"Missing {end - start + 1} compare record(s) from pattern "
                        f"{first.pattern_id} vector {first.vector_id} cycle {first.cycle} "
                        f"through pattern {last.pattern_id} vector {last.vector_id} "
                        f"cycle {last.cycle}"
                    ),
                )
            )

    rows = finalize_patterns(
        accumulators,
        lot_id=lot_id,
        die_id=die_id,
        die_type=die_type,
        contract=contract,
    )
    for row in rows:
        if row.pass_records + row.fail_records != row.total_records:
            issues.add(
                Issue(
                    code="STATUS_ACCOUNTING",
                    message=(
                        f"Pattern {row.pattern_id} has {row.total_records} records but "
                        f"{row.pass_records} PASS and {row.fail_records} FAIL"
                    ),
                )
            )

    if issues.count > len(issues.issues):
        omitted = issues.count - len(issues.issues)
        issues.issues.append(
            Issue(
                code="ISSUE_TRUNCATED",
                message=f"{omitted} additional issue(s) were not stored",
            )
        )

    return LogScanResult(
        lot_id=lot_id,
        die_id=die_id,
        die_type=die_type,
        path=path,
        header=header,
        pattern_rows=rows,
        issues=list(issues.issues),
        issue_count=issues.count,
        records_accepted=cursor.accepted,
        vector_fail_records=vector_fail_records,
    )


def _consume_state_line(
    line: str,
    line_no: int,
    pending,
    issues: _IssueLog,
    accumulators: list[PatternAccumulator],
    filled: bytearray,
    vector_fail_records: dict[int, int],
    cursor: _Cursor,
    contract: DatasetContract,
) -> bool:
    """Consume the state line paired with ``pending``. Return True if a pair was read."""

    if not line:
        issues.add(
            Issue(
                code="UNPAIRED_RECORD",
                message="Blank line between a pattern line and its state line",
                line=line_no,
            )
        )
        return False
    parsed = parse_state_line(line, line_no)
    if parsed is None:
        issues.add(
            Issue(
                code="MALFORMED_STATE",
                message=f"Expected a state line after the pattern line, found: {line}",
                line=line_no,
            )
        )
        return False

    for issue in state_issues(parsed.expected_state, parsed.received_state, parsed.line, contract):
        issues.add(issue)
    for issue in status_issues(
        pending.status,
        parsed.expected_state,
        parsed.received_state,
        pending.line,
        contract,
    ):
        issues.add(issue)

    pattern_id = parse_pattern_id(pending.pattern_name, contract.pattern_prefix)
    if pattern_id is None:
        issues.add(
            Issue(
                code="MALFORMED_PATTERN",
                message=f"Pattern name {pending.pattern_name!r} is not a scan pattern id",
                line=pending.line,
            )
        )
        return True

    slot, problem = locate_slot(pattern_id, pending.vector_id, pending.cycle, contract)
    if problem == "OVERLAP":
        issues.add(
            Issue(
                code="OVERLAP_RECORD",
                message=(
                    f"Cycle {pending.cycle} does not belong to pattern {pattern_id} "
                    f"vector {pending.vector_id}"
                ),
                line=pending.line,
            )
        )
        return True
    if problem is not None or slot is None:
        issues.add(
            Issue(
                code=problem or "INVALID_CYCLE",
                message=(
                    f"Invalid compare location pattern {pattern_id} "
                    f"vector {pending.vector_id} cycle {pending.cycle}"
                ),
                line=pending.line,
            )
        )
        return True
    if filled[slot.index]:
        issues.add(
            Issue(
                code="DUPLICATE_RECORD",
                message=(
                    f"Duplicate compare record at pattern {pattern_id} "
                    f"vector {pending.vector_id} cycle {pending.cycle}"
                ),
                line=pending.line,
            )
        )
        return True
    if slot.index != cursor.next_index:
        if cursor.next_index < contract.records_per_log:
            expected = describe_index(cursor.next_index, contract)
            expected_text = (
                f"pattern {expected.pattern_id} vector {expected.vector_id} "
                f"cycle {expected.cycle}"
            )
        else:
            expected_text = "end of log"
        issues.add(
            Issue(
                code="CYCLE_SEQUENCE",
                message=(
                    f"Expected {expected_text}, found pattern {pattern_id} "
                    f"vector {pending.vector_id} cycle {pending.cycle}"
                ),
                line=pending.line,
            )
        )

    filled[slot.index] = 1
    cursor.accepted += 1
    if slot.index >= cursor.next_index:
        cursor.next_index = slot.index + 1
    accumulators[pattern_id].observe(
        status=pending.status,
        cycle=pending.cycle,
        vector_id=pending.vector_id,
        expected_state=parsed.expected_state,
        received_state=parsed.received_state,
    )
    if pending.status == "FAIL":
        vector_fail_records[pending.vector_id] = vector_fail_records.get(pending.vector_id, 0) + 1
    return True
