"""Schema definitions for M5 IG-XL Log Parser."""

from dataclasses import dataclass


class LogParseError(ValueError):
    """Raised when an IG-XL log is malformed or missing required fields."""


@dataclass(frozen=True)
class ParsedParametricResult:
    """Parsed parametric/DC test row."""

    test_number: int
    site: int
    test_name: str
    pin: str
    channel: str
    status: str


@dataclass(frozen=True)
class ParsedFailureEvidence:
    """Parsed cycle/vector/pin failure evidence."""

    cycle: int
    vector: int
    repeat: int
    pin_name: str
    channel: str
    expected: str
    actual: str
    pin_state: str


@dataclass(frozen=True)
class ParsedFailingPattern:
    """Parsed failing functional/scan pattern."""

    pattern_id: str
    test_number: int
    failure_evidence: tuple[ParsedFailureEvidence, ...]


@dataclass(frozen=True)
class ParsedDieLog:
    """Structured representation of one parsed IG-XL die log."""

    die_id: str
    site: int
    x: int
    y: int
    overall_result: str  # "PASS" | "FAIL"
    bin_num: int
    soft_bin: str
    total_execution_time_s: float
    parametric_results: tuple[ParsedParametricResult, ...]
    failing_patterns: tuple[ParsedFailingPattern, ...]
