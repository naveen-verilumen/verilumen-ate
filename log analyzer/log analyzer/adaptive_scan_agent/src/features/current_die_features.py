"""Phase 5 current-die evidence. The adaptive loop is not implemented."""

from dataclasses import dataclass, field

from utils.errors import PhaseNotImplemented


@dataclass
class PatternObservation:
    """Result revealed after a pattern is executed on the die under test."""

    pattern_id: int
    pattern_failed: int
    failing_vector_ids: tuple[int, ...] = ()
    hl_mismatch_count: int = 0
    lh_mismatch_count: int = 0


@dataclass
class CurrentDieState:
    """Evidence collected while the current die is being tested.

    Phase 5 must store executed patterns here. Scoring of the remaining
    patterns has to be able to change after each observation. Dropping an
    executed pattern from a frozen ranking does not satisfy that requirement.
    """

    executed: dict[int, PatternObservation] = field(default_factory=dict)

    def observe(self, observation: PatternObservation) -> None:
        raise PhaseNotImplemented(5, "Current-die state update")
