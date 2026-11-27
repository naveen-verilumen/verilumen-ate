"""Parse scan-log lines. Malformed text is reported, never repaired."""

from __future__ import annotations

import re
from dataclasses import dataclass

from utils.errors import Issue

RECORD_HEADER_RE = re.compile(
    r"^Pattern\s+name\s+\[(?P<pattern_name>[^\]]+)\]\s+"
    r"Site\s*\[\s*(?P<site>\d+)\s*\]\s+"
    r"Status\s*\[\s*(?P<status>[^\]]*?)\s*\]\s+"
    r"Cycle\s*\[\s*(?P<cycle>\d+)\s*\]\s+"
    r"Vector\s*\[\s*(?P<vector>\d+)\s*\]\s*$"
)
STATE_RE = re.compile(
    r"^ExpectedStateChar\s*\[\s*(?P<expected>[^\]]*?)\s*\]\s+"
    r"ReceivedStateChar\s*\[\s*(?P<received>[^\]]*?)\s*\]\s*$"
)
HEADER_KV_RE = re.compile(r"^(?P<key>[A-Z][A-Z0-9_]*)\s*:\s*(?P<value>.*\S)\s*$")
BANNER_TITLE = "AUTOMATIC TEST EQUIPMENT LOG"


@dataclass(frozen=True)
class RecordHeader:
    pattern_name: str
    site: int
    status: str
    cycle: int
    vector_id: int
    line: int


@dataclass(frozen=True)
class StatePair:
    expected_state: str
    received_state: str
    line: int


@dataclass(frozen=True)
class CompareRecord:
    pattern_name: str
    pattern_id: int | None
    site: int
    status: str
    cycle: int
    vector_id: int
    expected_state: str
    received_state: str
    header_line: int
    state_line: int


def parse_pattern_id(pattern_name: str, pattern_prefix: str) -> int | None:
    if not pattern_name.startswith(pattern_prefix):
        return None
    suffix = pattern_name[len(pattern_prefix) :]
    if not suffix.isdigit() or suffix == "":
        return None
    return int(suffix)


def parse_record_header_line(line: str, line_no: int) -> RecordHeader | None:
    match = RECORD_HEADER_RE.match(line.strip())
    if match is None:
        return None
    return RecordHeader(
        pattern_name=match.group("pattern_name").strip(),
        site=int(match.group("site")),
        status=match.group("status").strip(),
        cycle=int(match.group("cycle")),
        vector_id=int(match.group("vector")),
        line=line_no,
    )


def parse_state_line(line: str, line_no: int) -> StatePair | None:
    match = STATE_RE.match(line.strip())
    if match is None:
        return None
    return StatePair(
        expected_state=match.group("expected").strip(),
        received_state=match.group("received").strip(),
        line=line_no,
    )


def parse_header_field(line: str) -> tuple[str, str] | None:
    match = HEADER_KV_RE.match(line.strip())
    if match is None:
        return None
    return match.group("key"), match.group("value").strip()


def _is_banner(line: str) -> bool:
    return line == BANNER_TITLE or set(line) <= {"="}


@dataclass
class _ParseState:
    header: dict[str, str]
    issues: list[Issue]
    records: list[CompareRecord]
    footer_seen: bool = False
    pending: RecordHeader | None = None
    in_body: bool = False


def parse_log_text(
    text: str,
    *,
    pattern_prefix: str,
    footer_line: str,
) -> tuple[dict[str, str], list[CompareRecord], list[Issue]]:
    """Parse a full log into compare records.

    Used by tests and by callers that need the record stream. The production
    scanner uses the same line parsers but does not retain every record.
    """

    state = _ParseState(header={}, issues=[], records=[])
    for line_no, raw in enumerate(text.splitlines(), start=1):
        _consume_line(
            state,
            raw,
            line_no,
            pattern_prefix=pattern_prefix,
            footer_line=footer_line,
        )
    if state.pending is not None:
        state.issues.append(
            Issue(
                code="UNPAIRED_RECORD",
                message="Pattern line has no ExpectedStateChar line",
                line=state.pending.line,
            )
        )
    if not state.footer_seen:
        state.issues.append(
            Issue(code="MISSING_FOOTER", message="Log has no test-suite footer")
        )
    return state.header, state.records, state.issues


def _consume_line(
    state: _ParseState,
    raw: str,
    line_no: int,
    *,
    pattern_prefix: str,
    footer_line: str,
) -> None:
    line = raw.strip()
    if state.footer_seen:
        if line:
            state.issues.append(
                Issue(
                    code="UNEXPECTED_LINE",
                    message="Content found after the test-suite footer",
                    line=line_no,
                )
            )
        return

    if state.pending is not None:
        if not line:
            state.issues.append(
                Issue(
                    code="UNPAIRED_RECORD",
                    message="Blank line between a pattern line and its state line",
                    line=line_no,
                )
            )
            state.pending = None
            return
        parsed = parse_state_line(line, line_no)
        if parsed is None:
            state.issues.append(
                Issue(
                    code="MALFORMED_STATE",
                    message=f"Expected a state line after the pattern line, found: {line}",
                    line=line_no,
                )
            )
            state.pending = None
            return
        header = state.pending
        state.records.append(
            CompareRecord(
                pattern_name=header.pattern_name,
                pattern_id=parse_pattern_id(header.pattern_name, pattern_prefix),
                site=header.site,
                status=header.status,
                cycle=header.cycle,
                vector_id=header.vector_id,
                expected_state=parsed.expected_state,
                received_state=parsed.received_state,
                header_line=header.line,
                state_line=parsed.line,
            )
        )
        state.pending = None
        state.in_body = True
        return

    if not line:
        return
    if line == footer_line:
        state.footer_seen = True
        return
    if line.startswith("[message:"):
        state.issues.append(
            Issue(
                code="MALFORMED_FOOTER",
                message=f"Footer text does not match the expected test-suite line: {line}",
                line=line_no,
            )
        )
        state.footer_seen = True
        return
    if line.startswith("Pattern"):
        header = parse_record_header_line(line, line_no)
        if header is None:
            state.issues.append(
                Issue(
                    code="MALFORMED_RECORD",
                    message=f"Pattern line could not be parsed: {line}",
                    line=line_no,
                )
            )
            return
        state.pending = header
        return
    if line.startswith("ExpectedStateChar"):
        state.issues.append(
            Issue(
                code="UNPAIRED_STATE",
                message="State line has no preceding pattern line",
                line=line_no,
            )
        )
        return
    if state.in_body:
        state.issues.append(
            Issue(
                code="UNEXPECTED_LINE",
                message=f"Unexpected line in the compare-record body: {line}",
                line=line_no,
            )
        )
        return
    field = parse_header_field(line)
    if field is not None:
        key, value = field
        if key in state.header:
            state.issues.append(
                Issue(
                    code="DUPLICATE_HEADER",
                    message=f"Header field {key} is repeated",
                    line=line_no,
                )
            )
            return
        state.header[key] = value
        return
    if _is_banner(line):
        return
    state.issues.append(
        Issue(
            code="UNEXPECTED_LINE",
            message=f"Unexpected preamble line: {line}",
            line=line_no,
        )
    )
