"""Validator for M3 Synthetic ATE Execution results."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass(frozen=True)
class ExecutionValidationResult:
    """Summary of ATE execution result validation."""

    results_path: Path
    passed: bool
    total_dies: int
    execution_mode: str
    errors: tuple[str, ...]


def validate_execution_results(
    results_path: Path,
    expected_dies: int = 50,
    expected_patterns_per_die: int = 2000,
) -> ExecutionValidationResult:
    """Validate execution mode semantics, UNKNOWN handling, and evidence integrity."""
    data = json.loads(results_path.read_text(encoding="utf-8"))
    mode = data["execution_mode"]
    dies = data["dies"]
    errors: List[str] = []

    if len(dies) != expected_dies:
        errors.append(f"Expected {expected_dies} dies, found {len(dies)}")

    for die in dies:
        did = die["die_id"]
        pats = die["patterns"]
        if len(pats) != expected_patterns_per_die:
            errors.append(f"{did}: expected {expected_patterns_per_die} patterns, found {len(pats)}")

        seen_fail = False
        for p in pats:
            res = p["execution_result"]
            if res not in ("PASS", "FAIL", "UNKNOWN"):
                errors.append(f"{did}/{p['pattern_id']}: invalid result {res}")

            if mode == "CHARACTERIZATION" and res == "UNKNOWN":
                errors.append(f"{did}/{p['pattern_id']}: UNKNOWN not allowed in CHARACTERIZATION")

            if mode == "PRODUCTION":
                if seen_fail and res != "UNKNOWN":
                    errors.append(
                        f"{did}/{p['pattern_id']}: expected UNKNOWN after first failure, got {res}"
                    )
                if not seen_fail and res == "UNKNOWN":
                    errors.append(
                        f"{did}/{p['pattern_id']}: unexpected UNKNOWN before any failure"
                    )

            if res == "FAIL":
                seen_fail = True
                if not p["failure_evidence"]:
                    errors.append(f"{did}/{p['pattern_id']}: FAIL without failure_evidence")
            else:
                if p["failure_evidence"]:
                    errors.append(f"{did}/{p['pattern_id']}: {res} must not have failure_evidence")

    return ExecutionValidationResult(
        results_path=results_path,
        passed=len(errors) == 0,
        total_dies=len(dies),
        execution_mode=mode,
        errors=tuple(errors),
    )
