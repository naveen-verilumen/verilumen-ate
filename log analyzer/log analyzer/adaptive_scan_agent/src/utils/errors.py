"""Explicit, non-repairing error types for scan-log analysis."""

from __future__ import annotations

from dataclasses import asdict, dataclass


class PhaseNotImplemented(NotImplementedError):
    """Raised when a later phase is called during Phase 1."""

    def __init__(self, phase: int, capability: str) -> None:
        self.phase = phase
        self.capability = capability
        super().__init__(
            f"{capability} belongs to Phase {phase} and is not implemented. "
            "Phase 1 only discovers, parses, validates, and aggregates scan logs."
        )


@dataclass(frozen=True)
class Issue:
    """One parsing or validation problem. Data is never rewritten to remove it."""

    code: str
    message: str
    line: int | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)
