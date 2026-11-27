"""Stream one raw scan log and record only what the file shows.

No expected pattern count, vector count, cycle formula, or failure rule is
built in. Those quantities are measured and returned.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

RECORD_RE = re.compile(
    r"Pattern\s+name\s+\[(?P<name>[^\]]+)\]\s+"
    r"Site\s*\[\s*(?P<site>[^\]]*?)\s*\]\s+"
    r"Status\s*\[\s*(?P<status>[^\]]*?)\s*\]\s+"
    r"Cycle\s*\[\s*(?P<cycle>[^\]]*?)\s*\]\s+"
    r"Vector\s*\[\s*(?P<vector>[^\]]*?)\s*\]\s*$"
)
STATE_RE = re.compile(
    r"ExpectedStateChar\s*\[\s*(?P<expected>[^\]]*?)\s*\]\s+"
    r"ReceivedStateChar\s*\[\s*(?P<received>[^\]]*?)\s*\]\s*$"
)
HEADER_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)\s*:\s*(.*)$")
PATTERN_SUFFIX_RE = re.compile(r"^(?P<prefix>.*?)(?P<number>\d+)$")
MAX_ISSUES = 30


class _Vector:
    __slots__ = (
        "count",
        "min_cycle",
        "max_cycle",
        "previous_cycle",
        "contiguous_plus_one",
        "pass_count",
        "fail_count",
        "mismatch_count",
        "other_status_count",
    )

    def __init__(self) -> None:
        self.count = 0
        self.min_cycle: int | None = None
        self.max_cycle: int | None = None
        self.previous_cycle: int | None = None
        self.contiguous_plus_one = True
        self.pass_count = 0
        self.fail_count = 0
        self.mismatch_count = 0
        self.other_status_count = 0


class _Pattern:
    __slots__ = ("name", "vectors", "order_broken")

    def __init__(self, name: str) -> None:
        self.name = name
        self.vectors: dict[int, _Vector] = {}
        self.order_broken = False


def _empty_counts() -> dict[str, int]:
    return {}


def _bump(counter: dict[str, int], key: str, amount: int = 1) -> None:
    counter[key] = counter.get(key, 0) + amount


def scan_log(path: str | Path) -> dict:
    """Scan one log file. Does not write to the file."""
    log_path = Path(path)
    header: dict[str, str] = {}
    header_keys_order: list[str] = []
    title_lines: list[str] = []
    issues: list[str] = []
    issue_count = 0

    def add_issue(message: str) -> None:
        nonlocal issue_count
        issue_count += 1
        if len(issues) < MAX_ISSUES:
            issues.append(message)

    patterns: dict[int | str, _Pattern] = {}
    pattern_order: list[int | str] = []
    active_pattern: int | str | None = None
    pending: tuple[int, re.Match[str]] | None = None
    in_body = False
    footer_lines: list[str] = []
    digest = hashlib.md5()

    state_tokens: dict[str, int] = {}
    status_tokens: dict[str, int] = {}
    sites: dict[str, int] = {}
    pass_and_equal = 0
    pass_and_mismatch = 0
    fail_and_equal = 0
    fail_and_mismatch = 0
    other_status = 0
    compare_count = 0
    duplicate_slots = 0
    duplicate_cycles = 0
    seen_slots: set[int] = set()
    seen_cycles: set[int] = set()
    first_record = ""
    first_fail_record = ""
    nonstandard_names: list[str] = []
    line_count = 0
    blank_lines = 0

    with log_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for raw in handle:
            line_count += 1
            digest.update(raw.encode("utf-8", errors="replace"))
            line = raw.strip()
            if not line:
                blank_lines += 1
                continue

            if not in_body:
                if line.startswith("Pattern"):
                    in_body = True
                else:
                    if set(line) <= {"="} or line == "AUTOMATIC TEST EQUIPMENT LOG":
                        title_lines.append(line)
                        continue
                    match = HEADER_RE.match(line)
                    if match:
                        key = match.group(1)
                        if key not in header:
                            header_keys_order.append(key)
                        header[key] = match.group(2).strip()
                    else:
                        add_issue(f"line {line_count}: unrecognized header line")
                    continue

            if pending is not None:
                state_match = STATE_RE.match(line)
                header_line_no, record_match = pending
                pending = None
                if state_match is None:
                    add_issue(
                        f"line {line_count}: expected a state line after the pattern line "
                        f"on line {header_line_no}"
                    )
                    if line.startswith("Pattern"):
                        pending = _start_record(line, line_count, add_issue)
                    elif line.startswith("[message:"):
                        footer_lines.append(line)
                    else:
                        add_issue(f"line {line_count}: unrecognized line in the log body")
                    continue
                _consume(
                    record_match,
                    state_match,
                    header_line_no,
                    patterns,
                    pattern_order,
                    seen_slots,
                    seen_cycles,
                    state_tokens,
                    status_tokens,
                    sites,
                    add_issue,
                    nonstandard_names,
                )
                # The consume helper updates counters through the lists/dicts.
                # Local tallies are applied inside _consume via the mutable dicts
                # stored on the function attribute below.
                outcome = _consume.outcome  # type: ignore[attr-defined]
                compare_count += 1
                duplicate_slots += outcome["duplicate_slot"]
                duplicate_cycles += outcome["duplicate_cycle"]
                kind = outcome["kind"]
                if kind == "pass_equal":
                    pass_and_equal += 1
                elif kind == "pass_mismatch":
                    pass_and_mismatch += 1
                elif kind == "fail_equal":
                    fail_and_equal += 1
                elif kind == "fail_mismatch":
                    fail_and_mismatch += 1
                else:
                    other_status += 1
                if not first_record:
                    first_record = outcome["text"]
                if not first_fail_record and kind in {"fail_equal", "fail_mismatch", "other"}:
                    if outcome["status"] not in {"PASS"}:
                        first_fail_record = outcome["text"]
                active_pattern = outcome["pattern_key"]
                continue

            if line.startswith("Pattern"):
                pending = _start_record(line, line_count, add_issue)
                continue
            if line.startswith("[message:"):
                footer_lines.append(line)
                continue
            add_issue(f"line {line_count}: unrecognized line in the log body")

    if pending is not None:
        add_issue(f"line {pending[0]}: pattern line has no following state line")

    summary = _summarize_patterns(patterns, pattern_order, active_pattern)
    stat = log_path.stat()
    return {
        "path": str(log_path),
        "file_name": log_path.name,
        "parent_name": log_path.parent.name,
        "size_bytes": stat.st_size,
        "md5": digest.hexdigest(),
        "line_count": line_count,
        "blank_lines": blank_lines,
        "header": header,
        "header_keys": header_keys_order,
        "title_lines": title_lines[:6],
        "footer_lines": footer_lines,
        "issue_count": issue_count,
        "issues": issues,
        "compare_count": compare_count,
        "first_record": first_record,
        "first_fail_record": first_fail_record,
        "state_tokens": state_tokens,
        "status_tokens": status_tokens,
        "sites": sites,
        "pass_and_equal": pass_and_equal,
        "pass_and_mismatch": pass_and_mismatch,
        "fail_and_equal": fail_and_equal,
        "fail_and_mismatch": fail_and_mismatch,
        "other_status": other_status,
        "duplicate_slots": duplicate_slots,
        "duplicate_cycles": duplicate_cycles,
        "unique_cycle_count": len(seen_cycles),
        "unique_slot_count": len(seen_slots),
        "nonstandard_pattern_names": nonstandard_names[:20],
        "nonstandard_pattern_name_count": len(nonstandard_names),
        **summary,
    }


def _start_record(line: str, line_number: int, add_issue) -> tuple[int, re.Match[str]] | None:
    match = RECORD_RE.match(line)
    if match is None:
        add_issue(f"line {line_number}: malformed pattern line")
        return None
    return line_number, match


def _consume(
    record_match: re.Match[str],
    state_match: re.Match[str],
    line_number: int,
    patterns: dict[int | str, _Pattern],
    pattern_order: list[int | str],
    seen_slots: set[int],
    seen_cycles: set[int],
    state_tokens: dict[str, int],
    status_tokens: dict[str, int],
    sites: dict[str, int],
    add_issue,
    nonstandard_names: list[str],
) -> None:
    name = record_match.group("name").strip()
    site = record_match.group("site").strip()
    status = record_match.group("status").strip()
    cycle_text = record_match.group("cycle").strip()
    vector_text = record_match.group("vector").strip()
    expected = state_match.group("expected").strip()
    received = state_match.group("received").strip()
    _bump(state_tokens, expected)
    _bump(state_tokens, received)
    _bump(status_tokens, status)
    _bump(sites, site)

    suffix = PATTERN_SUFFIX_RE.match(name)
    pattern_key: int | str
    if suffix and suffix.group("number"):
        pattern_key = int(suffix.group("number"))
        if suffix.group("prefix") != "patterns.pat_scan_":
            nonstandard_names.append(name)
    else:
        pattern_key = name
        nonstandard_names.append(name)

    if not cycle_text.isdigit() or not vector_text.isdigit():
        add_issue(f"line {line_number}: cycle or vector is not an integer")
        _consume.outcome = {  # type: ignore[attr-defined]
            "kind": "other",
            "duplicate_slot": 0,
            "duplicate_cycle": 0,
            "text": "",
            "status": status,
            "pattern_key": pattern_key,
        }
        return

    cycle = int(cycle_text)
    vector_id = int(vector_text)
    pattern = patterns.get(pattern_key)
    if pattern is None:
        pattern = _Pattern(name)
        patterns[pattern_key] = pattern
        pattern_order.append(pattern_key)
    elif pattern_order and pattern_order[-1] != pattern_key:
        pattern.order_broken = True

    vector = pattern.vectors.get(vector_id)
    if vector is None:
        vector = _Vector()
        pattern.vectors[vector_id] = vector
    vector.count += 1
    if vector.min_cycle is None or cycle < vector.min_cycle:
        vector.min_cycle = cycle
    if vector.max_cycle is None or cycle > vector.max_cycle:
        vector.max_cycle = cycle
    if vector.previous_cycle is not None and cycle != vector.previous_cycle + 1:
        vector.contiguous_plus_one = False
    vector.previous_cycle = cycle

    mismatch = expected != received
    if mismatch:
        vector.mismatch_count += 1
    if status == "PASS" and not mismatch:
        kind = "pass_equal"
        vector.pass_count += 1
    elif status == "PASS" and mismatch:
        kind = "pass_mismatch"
        vector.pass_count += 1
    elif status == "FAIL" and mismatch:
        kind = "fail_mismatch"
        vector.fail_count += 1
    elif status == "FAIL" and not mismatch:
        kind = "fail_equal"
        vector.fail_count += 1
    else:
        kind = "other"
        vector.other_status_count += 1

    duplicate_slot = 0
    duplicate_cycle = 0
    if isinstance(pattern_key, int) and pattern_key < 1_000_000 and vector_id < 1_000_000:
        slot = (pattern_key << 40) | (vector_id << 32) | cycle
        if slot in seen_slots:
            duplicate_slot = 1
            add_issue(
                f"line {line_number}: duplicate compare slot "
                f"pattern {pattern_key} vector {vector_id} cycle {cycle}"
            )
        else:
            seen_slots.add(slot)
    if cycle in seen_cycles:
        duplicate_cycle = 1
    else:
        seen_cycles.add(cycle)

    text = (
        f"Pattern name [{name}] Site[{site}] Status[{status}] "
        f"Cycle[{cycle}] Vector[{vector_id}] | "
        f"ExpectedStateChar[{expected}] ReceivedStateChar[{received}]"
    )
    _consume.outcome = {  # type: ignore[attr-defined]
        "kind": kind,
        "duplicate_slot": duplicate_slot,
        "duplicate_cycle": duplicate_cycle,
        "text": text,
        "status": status,
        "pattern_key": pattern_key,
    }


def _summarize_patterns(
    patterns: dict[int | str, _Pattern],
    pattern_order: list[int | str],
    last_pattern: int | str | None,
) -> dict:
    numeric_ids = sorted(key for key in patterns if isinstance(key, int))
    non_numeric = sorted(str(key) for key in patterns if not isinstance(key, int))
    contiguous_ids = False
    missing_ids: list[int] = []
    if numeric_ids:
        expected = list(range(numeric_ids[0], numeric_ids[-1] + 1))
        missing_ids = [value for value in expected if value not in set(numeric_ids)]
        contiguous_ids = not missing_ids and not non_numeric

    records_per_vector: list[int] = []
    vector_ids: set[int] = set()
    vectors_per_pattern: list[int] = []
    failing_by_status: list[int] = []
    failing_by_mismatch: list[int] = []
    status_only: list[int] = []
    mismatch_only: list[int] = []
    vector_not_contiguous: list[str] = []
    vector_count_gaps: list[str] = []
    interleaved: list[int | str] = []
    pattern_spans: list[dict] = []

    for key in pattern_order:
        pattern = patterns[key]
        if pattern.order_broken:
            interleaved.append(key)
        ids = sorted(pattern.vectors)
        vector_ids.update(ids)
        vectors_per_pattern.append(len(ids))
        fail_records = 0
        mismatch_records = 0
        total_records = 0
        first_cycle = None
        last_cycle = None
        internal_gap = False
        previous_max = None
        for vector_id in ids:
            vector = pattern.vectors[vector_id]
            records_per_vector.append(vector.count)
            fail_records += vector.fail_count
            mismatch_records += vector.mismatch_count
            total_records += vector.count
            if vector.min_cycle is None or vector.max_cycle is None:
                continue
            if first_cycle is None or vector.min_cycle < first_cycle:
                first_cycle = vector.min_cycle
            if last_cycle is None or vector.max_cycle > last_cycle:
                last_cycle = vector.max_cycle
            span = vector.max_cycle - vector.min_cycle + 1
            if (not vector.contiguous_plus_one) or span != vector.count:
                vector_not_contiguous.append(f"{key}:{vector_id}")
            if previous_max is not None and vector.min_cycle != previous_max + 1:
                internal_gap = True
            previous_max = vector.max_cycle
        if isinstance(key, int):
            if fail_records > 0:
                failing_by_status.append(key)
            if mismatch_records > 0:
                failing_by_mismatch.append(key)
            if fail_records > 0 and mismatch_records == 0:
                status_only.append(key)
            if mismatch_records > 0 and fail_records == 0:
                mismatch_only.append(key)
        if ids:
            missing_vectors = [
                value for value in range(ids[0], ids[-1] + 1) if value not in pattern.vectors
            ]
            if missing_vectors:
                vector_count_gaps.append(f"{key}:{missing_vectors}")
        pattern_spans.append(
            {
                "pattern_id": key,
                "record_count": total_records,
                "vector_count": len(ids),
                "vector_ids_first": ids[0] if ids else None,
                "vector_ids_last": ids[-1] if ids else None,
                "first_cycle": first_cycle,
                "last_cycle": last_cycle,
                "internal_vector_cycle_gap": internal_gap,
                "fail_records": fail_records,
                "mismatch_records": mismatch_records,
            }
        )

    strides = []
    numeric_spans = [row for row in pattern_spans if isinstance(row["pattern_id"], int)]
    numeric_spans.sort(key=lambda row: row["pattern_id"])
    for previous, current in zip(numeric_spans, numeric_spans[1:]):
        if previous["first_cycle"] is None or current["first_cycle"] is None:
            continue
        strides.append(current["first_cycle"] - previous["first_cycle"])

    unique_strides = sorted(set(strides))
    record_counts = sorted(set(row["record_count"] for row in pattern_spans))
    vector_counts = sorted(set(vectors_per_pattern))
    per_vector_counts = sorted(set(records_per_vector))
    return {
        "pattern_ids": numeric_ids,
        "pattern_count": len(patterns),
        "pattern_ids_contiguous": contiguous_ids,
        "missing_pattern_ids": missing_ids,
        "non_numeric_pattern_names": non_numeric,
        "pattern_order_is_increasing_ids": pattern_order == numeric_ids,
        "interleaved_pattern_ids": interleaved,
        "last_pattern_seen": last_pattern,
        "vector_ids": sorted(vector_ids),
        "vector_count_min": min(vectors_per_pattern) if vectors_per_pattern else 0,
        "vector_count_max": max(vectors_per_pattern) if vectors_per_pattern else 0,
        "vector_counts_unique": vector_counts,
        "vector_id_gaps": vector_count_gaps,
        "records_per_vector_min": min(records_per_vector) if records_per_vector else 0,
        "records_per_vector_max": max(records_per_vector) if records_per_vector else 0,
        "records_per_vector_unique": per_vector_counts,
        "records_per_pattern_unique": record_counts,
        "vectors_not_contiguous": vector_not_contiguous[:30],
        "vectors_not_contiguous_count": len(vector_not_contiguous),
        "cycle_strides_between_consecutive_pattern_ids": unique_strides,
        "failing_pattern_ids_by_status": failing_by_status,
        "failing_pattern_ids_by_mismatch": failing_by_mismatch,
        "status_fail_without_mismatch": status_only,
        "mismatch_without_status_fail": mismatch_only,
        "pattern_spans": pattern_spans,
    }


_consume.outcome = {}  # type: ignore[attr-defined]
