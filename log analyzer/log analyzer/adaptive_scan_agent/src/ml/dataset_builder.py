"""Phase 2 ML dataset construction. Not implemented in Phase 1."""

from utils.errors import PhaseNotImplemented


class DatasetBuilder:
    """Builds supervised rows for P(pattern fails).

    The label is the raw observation. Features for that row must be known
    before the pattern executes.
    """

    def build(self) -> None:
        raise PhaseNotImplemented(2, "ML dataset builder")
