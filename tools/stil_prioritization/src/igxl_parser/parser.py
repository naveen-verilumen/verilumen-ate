"""IG-XL Datalog Parser (M5)."""

import re
from pathlib import Path
from typing import List, Optional

from .schema import (
    LogParseError,
    ParsedDieLog,
    ParsedFailureEvidence,
    ParsedFailingPattern,
    ParsedParametricResult,
)

SITE_RE = re.compile(r"^Site:\s*(\d+)\s+X:\s*(-?\d+)\s+Y:\s*(-?\d+)")
PARAM_RE = re.compile(
    r"^(\d{4})\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+.*?\s+(PASS|FAIL)\s*$"
)
FUNC_TEST_RE = re.compile(r"^(\d+)\s+(\d+)\s+.*?\b(PASS|FAIL)\s*$")
PATTERN_RE = re.compile(r"^Pattern:\s*(\S+)\.pat\s*$")
CYCLE_RE = re.compile(r"^Cycle:\s*(\d+)\s+Vector:\s*(\d+)\s+Repeat:\s*(\d+)\s*$")
PIN_FAIL_RE = re.compile(r"^(\S+)\s+(\S+)\s+([HLXZ])\s+([HLXZ])\s+(FAIL|PASS)\s*$")
SUMMARY_RE = re.compile(
    r"^Site:\s*(\d+)\s+Bin:\s*(\d+)\s+\(SoftBin:\s*([^)]+)\)\s+Result:\s*(PASS|FAIL)\s*$"
)
TIME_RE = re.compile(r"^Total Execution Time:\s*([\d.]+)\s*s\s*$")


class IgxlLogParser:
    """Parses IG-XL-style .log files without accessing ground truth."""

    def parse_file(self, log_path: Path) -> ParsedDieLog:
        lines = log_path.read_text(encoding="utf-8").splitlines()
        if not lines or "Datalog report" not in lines[0]:
            raise LogParseError(f"{log_path.name}: missing 'Datalog report' header")

        die_id = log_path.stem
        site: Optional[int] = None
        x: Optional[int] = None
        y: Optional[int] = None
        overall_result: Optional[str] = None
        bin_num: Optional[int] = None
        soft_bin: Optional[str] = None
        exec_time: Optional[float] = None

        parametric: List[ParsedParametricResult] = []
        failing_patterns: List[ParsedFailingPattern] = []

        current_test_num: Optional[int] = None
        current_pattern_id: Optional[str] = None
        current_evidence: List[ParsedFailureEvidence] = []
        pending_cycle: Optional[tuple[int, int, int]] = None

        def _flush_pattern() -> None:
            nonlocal current_pattern_id, current_evidence
            if current_pattern_id is not None:
                failing_patterns.append(
                    ParsedFailingPattern(
                        pattern_id=current_pattern_id,
                        test_number=current_test_num or 0,
                        failure_evidence=tuple(current_evidence),
                    )
                )
                current_pattern_id = None
                current_evidence = []

        for line in lines:
            if m := SITE_RE.match(line):
                site, x, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            elif m := PARAM_RE.match(line):
                parametric.append(
                    ParsedParametricResult(
                        test_number=int(m.group(1)),
                        site=int(m.group(2)),
                        test_name=m.group(3),
                        pin=m.group(4),
                        channel=m.group(5),
                        status=m.group(6),
                    )
                )
            elif m := FUNC_TEST_RE.match(line):
                current_test_num = int(m.group(1))
            elif m := PATTERN_RE.match(line):
                _flush_pattern()
                current_pattern_id = m.group(1)
            elif m := CYCLE_RE.match(line):
                pending_cycle = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            elif m := PIN_FAIL_RE.match(line):
                if pending_cycle is None:
                    raise LogParseError(f"{log_path.name}: pin failure without Cycle/Vector header")
                cyc, vec, rep = pending_cycle
                current_evidence.append(
                    ParsedFailureEvidence(
                        cycle=cyc,
                        vector=vec,
                        repeat=rep,
                        pin_name=m.group(1),
                        channel=m.group(2),
                        expected=m.group(3),
                        actual=m.group(4),
                        pin_state=m.group(5),
                    )
                )
            elif m := SUMMARY_RE.match(line):
                _flush_pattern()
                bin_num = int(m.group(2))
                soft_bin = m.group(3).strip()
                overall_result = m.group(4)
            elif m := TIME_RE.match(line):
                exec_time = float(m.group(1))

        _flush_pattern()

        if site is None or x is None or y is None:
            raise LogParseError(f"{log_path.name}: missing Site/X/Y header")
        if overall_result is None or bin_num is None or soft_bin is None:
            raise LogParseError(f"{log_path.name}: missing Site Bin/Result summary")
        if exec_time is None:
            raise LogParseError(f"{log_path.name}: missing Total Execution Time")

        return ParsedDieLog(
            die_id=die_id,
            site=site,
            x=x,
            y=y,
            overall_result=overall_result,
            bin_num=bin_num,
            soft_bin=soft_bin,
            total_execution_time_s=exec_time,
            parametric_results=tuple(parametric),
            failing_patterns=tuple(failing_patterns),
        )

    def parse_directory(self, log_dir: Path) -> List[ParsedDieLog]:
        """Batch parse all DIE_*.log files in a directory."""
        log_files = sorted(log_dir.glob("DIE_*.log"))
        return [self.parse_file(p) for p in log_files]
