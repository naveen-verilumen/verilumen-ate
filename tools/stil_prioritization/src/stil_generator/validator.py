"""Validation module for generated synthetic STIL files."""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import List, Set

from .config import StilGeneratorConfig

PATTERN_HEADER_RE = re.compile(r'^Pattern\s+"([^"]+)"\s+\{')
META_COMMENT_RE = re.compile(
    r"^\s*//\s*synthetic_type=(\S+)\s+global_index=(\d+)\s+vector_count=(\d+)\s+cycle_count=(\d+)"
)


@dataclass(frozen=True)
class ValidationResult:
    """Summary of synthetic STIL directory validation."""

    die_dir: Path
    passed: bool
    file_count: int
    total_patterns: int
    unique_patterns: int
    errors: tuple[str, ...]


def validate_die_stil_directory(
    die_dir: Path,
    config: StilGeneratorConfig | None = None,
) -> ValidationResult:
    """Validate counts, uniqueness, balanced distribution, and bounds for one die."""
    cfg = config or StilGeneratorConfig()
    errors: List[str] = []

    stil_files = sorted(die_dir.glob("STIL_*.stil"))
    if len(stil_files) != cfg.files_per_die:
        errors.append(f"Expected {cfg.files_per_die} STIL files, found {len(stil_files)}")

    seen_patterns: Set[str] = set()
    total_patterns = 0
    expected_per_type = cfg.patterns_per_file // len(cfg.pattern_types)
    type_ranges = {pt.name: pt.vector_range for pt in cfg.pattern_types}

    for stil_path in stil_files:
        lines = stil_path.read_text(encoding="utf-8").splitlines()
        file_patterns: List[str] = []
        file_types: Counter[str] = Counter()

        for idx, line in enumerate(lines):
            m_pat = PATTERN_HEADER_RE.match(line)
            if m_pat:
                pat_id = m_pat.group(1)
                file_patterns.append(pat_id)
                if pat_id in seen_patterns:
                    errors.append(f"Duplicate pattern ID '{pat_id}' in {stil_path.name}")
                seen_patterns.add(pat_id)

                if idx + 1 < len(lines):
                    m_meta = META_COMMENT_RE.match(lines[idx + 1])
                    if not m_meta:
                        errors.append(f"Missing metadata comment for '{pat_id}' in {stil_path.name}")
                    else:
                        ptype, _, vec_s, cyc_s = m_meta.groups()
                        vec, cyc = int(vec_s), int(cyc_s)
                        file_types[ptype] += 1
                        if ptype not in type_ranges:
                            errors.append(f"Unknown pattern type '{ptype}' for '{pat_id}'")
                        else:
                            vmin, vmax = type_ranges[ptype]
                            if not (vmin <= vec <= vmax):
                                errors.append(f"vector_count {vec} out of range [{vmin}, {vmax}] for '{pat_id}'")
                        if cyc < vec:
                            errors.append(f"cycle_count {cyc} < vector_count {vec} for '{pat_id}'")

        total_patterns += len(file_patterns)
        if len(file_patterns) != cfg.patterns_per_file:
            errors.append(
                f"{stil_path.name}: expected {cfg.patterns_per_file} patterns, found {len(file_patterns)}"
            )
        for pt in cfg.pattern_types:
            if file_types[pt.name] != expected_per_type:
                errors.append(
                    f"{stil_path.name}: expected {expected_per_type} of {pt.name}, found {file_types[pt.name]}"
                )

    if total_patterns != cfg.patterns_per_die:
        errors.append(f"Expected {cfg.patterns_per_die} total patterns, found {total_patterns}")

    return ValidationResult(
        die_dir=die_dir,
        passed=len(errors) == 0,
        file_count=len(stil_files),
        total_patterns=total_patterns,
        unique_patterns=len(seen_patterns),
        errors=tuple(errors),
    )
