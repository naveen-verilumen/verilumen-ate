"""Validator for M4 Synthetic IG-XL Datalogs."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass(frozen=True)
class LogValidationResult:
    """Summary of generated IG-XL log directory validation."""

    log_dir: Path
    passed: bool
    log_count: int
    errors: tuple[str, ...]


def validate_log_directory(
    log_dir: Path,
    execution_results_path: Path,
) -> LogValidationResult:
    """Validate log counts, result consistency, and failure evidence."""
    exec_data = json.loads(execution_results_path.read_text(encoding="utf-8"))
    dies = exec_data["dies"]
    errors: List[str] = []

    log_files = sorted(log_dir.glob("DIE_*.log"))
    if len(log_files) != len(dies):
        errors.append(f"Expected {len(dies)} log files, found {len(log_files)}")

    for die_exec in dies:
        did = die_exec["die_id"]
        log_path = log_dir / f"{did}.log"
        if not log_path.exists():
            errors.append(f"Missing log file: {log_path.name}")
            continue

        text = log_path.read_text(encoding="utf-8")
        if "Datalog report" not in text:
            errors.append(f"{log_path.name}: missing Datalog report header")
        if f"Result: {die_exec['overall_result']}" not in text:
            errors.append(f"{log_path.name}: missing Result: {die_exec['overall_result']}")

        # Ensure no hidden defect ground truth leaked
        for forbidden in ("defect_types", "affected_patterns", "STUCK_AT", "MULTIPLE"):
            if forbidden in text:
                errors.append(f"{log_path.name}: leaked ground-truth token '{forbidden}'")

        failing_pats = [p for p in die_exec["patterns"] if p["execution_result"] == "FAIL"]
        for pat in failing_pats:
            if f"Pattern:  {pat['pattern_id']}.pat" not in text:
                errors.append(f"{log_path.name}: missing failing pattern {pat['pattern_id']}")

    return LogValidationResult(
        log_dir=log_dir,
        passed=len(errors) == 0,
        log_count=len(log_files),
        errors=tuple(errors),
    )
