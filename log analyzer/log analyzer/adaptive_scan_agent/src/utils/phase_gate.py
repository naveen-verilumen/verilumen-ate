"""Stops later-phase behavior from running during Phase 1."""


class PhaseNotImplementedError(NotImplementedError):
    """Raised when a later phase is invoked before it is implemented."""

    def __init__(self, phase: int, capability: str) -> None:
        self.phase = phase
        self.capability = capability
        super().__init__(
            f"{capability} belongs to Phase {phase} and is not implemented. "
            "Phase 1 only discovers, parses, validates, and aggregates scan logs."
        )
