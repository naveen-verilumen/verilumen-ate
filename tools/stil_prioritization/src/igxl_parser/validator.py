"""Validator comparing M5 parsed logs against M3 execution outputs."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List

from .schema import ParsedDieLog


@dataclass(frozen=True)
class ParserValidationResult:
    """Summary of parsed-log vs. M3 execution validation."""

    passed: bool
    dies_checked: int
    mismatches: tuple[str, ...]


def validate_parsed_against_execution(
    parsed_logs: List[ParsedDieLog],
    execution_results_path: Path,
) -> ParserValidationResult:
    """Verify parsed die results and failure evidence match M3 execution results."""
    exec_data = json.loads(execution_results_path.read_text(encoding="utf-8"))
    exec_by_id = {d["die_id"]: d for d in exec_data["dies"]}
    mismatches: List[str] = []

    if len(parsed_logs) != len(exec_by_id):
        mismatches.append(f"Die count mismatch: parsed={len(parsed_logs)}, exec={len(exec_by_id)}")

    for parsed in parsed_logs:
        if parsed.die_id not in exec_by_id:
            mismatches.append(f"Unknown die_id in parsed logs: {parsed.die_id}")
            continue

        expected_die = exec_by_id[parsed.die_id]
        if parsed.overall_result != expected_die["overall_result"]:
            mismatches.append(
                f"{parsed.die_id}: result mismatch parsed={parsed.overall_result} "
                f"vs exec={expected_die['overall_result']}"
            )

        expected_fails = [
            p for p in expected_die["patterns"] if p["execution_result"] == "FAIL"
        ]
        if len(parsed.failing_patterns) != len(expected_fails):
            mismatches.append(
                f"{parsed.die_id}: failing pattern count parsed={len(parsed.failing_patterns)} "
                f"vs exec={len(expected_fails)}"
            )
            continue

        for p_pat, e_pat in zip(parsed.failing_patterns, expected_fails):
            if p_pat.pattern_id != e_pat["pattern_id"]:
                mismatches.append(
                    f"{parsed.die_id}: pattern_id mismatch {p_pat.pattern_id} vs {e_pat['pattern_id']}"
                )
            if len(p_pat.failure_evidence) != len(e_pat["failure_evidence"]):
                mismatches.append(f"{parsed.die_id}/{p_pat.pattern_id}: evidence count mismatch")
                continue
            for p_ev, e_ev in zip(p_pat.failure_evidence, e_pat["failure_evidence"]):
                if (
                    p_ev.cycle != e_ev["cycle"]
                    or p_ev.vector != e_ev["vector"]
                    or p_ev.pin_name != e_ev["pin_name"]
                    or p_ev.expected != e_ev["expected"]
                    or p_ev.actual != e_ev["actual"]
                ):
                    mismatches.append(f"{parsed.die_id}/{p_pat.pattern_id}: evidence field mismatch")

    return ParserValidationResult(
        passed=len(mismatches) == 0,
        dies_checked=len(parsed_logs),
        mismatches=tuple(mismatches),
    )
