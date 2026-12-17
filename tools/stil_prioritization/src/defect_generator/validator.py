"""Validator for M2 defect ground truth."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List

from .config import DefectGeneratorConfig


@dataclass(frozen=True)
class DefectValidationResult:
    """Summary of defect ground-truth validation."""

    ground_truth_path: Path
    passed: bool
    total_dies: int
    pass_dies: int
    fail_dies: int
    errors: tuple[str, ...]


def validate_defect_ground_truth(
    ground_truth_path: Path,
    config: DefectGeneratorConfig | None = None,
) -> DefectValidationResult:
    """Validate die counts, defect consistency, and pattern mapping."""
    cfg = config or DefectGeneratorConfig()
    data = json.loads(ground_truth_path.read_text(encoding="utf-8"))
    dies = data.get("dies", [])
    errors: List[str] = []

    pass_count = sum(1 for d in dies if d["expected_result"] == "PASS")
    fail_count = sum(1 for d in dies if d["expected_result"] == "FAIL")

    if len(dies) != cfg.total_dies:
        errors.append(f"Expected {cfg.total_dies} dies, found {len(dies)}")
    if pass_count != cfg.pass_dies:
        errors.append(f"Expected {cfg.pass_dies} PASS dies, found {pass_count}")
    if fail_count != cfg.fail_dies:
        errors.append(f"Expected {cfg.fail_dies} FAIL dies, found {fail_count}")

    for d in dies:
        did = d["die_id"]
        if d["expected_result"] == "PASS":
            if d["defect_types"] or d["affected_patterns"]:
                errors.append(f"{did}: PASS die must have no defects or affected patterns")
        elif d["expected_result"] == "FAIL":
            if not d["defect_types"]:
                errors.append(f"{did}: FAIL die must have at least one defect_type")
            if not d["affected_patterns"]:
                errors.append(f"{did}: FAIL die must have at least one affected_pattern")
            for ap in d["affected_patterns"]:
                if not ap["stil_file"].startswith("STIL_") or not ap["stil_file"].endswith(".stil"):
                    errors.append(f"{did}: invalid stil_file '{ap['stil_file']}'")
        else:
            errors.append(f"{did}: invalid expected_result '{d['expected_result']}'")

    return DefectValidationResult(
        ground_truth_path=ground_truth_path,
        passed=len(errors) == 0,
        total_dies=len(dies),
        pass_dies=pass_count,
        fail_dies=fail_count,
        errors=tuple(errors),
    )
