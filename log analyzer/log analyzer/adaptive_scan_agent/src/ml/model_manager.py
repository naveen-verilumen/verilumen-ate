"""Phase 3 model persistence. Not implemented in Phase 1."""

from pathlib import Path

from utils.errors import PhaseNotImplemented


class ModelManager:
    def save(self, path: Path) -> None:
        raise PhaseNotImplemented(3, "Model save")

    def load(self, path: Path) -> None:
        raise PhaseNotImplemented(3, "Model load")
