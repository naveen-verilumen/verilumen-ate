"""Load the PMIC die datalog used by the Fault Occurrence page."""

from pathlib import Path

import pandas as pd

from app.core.config import PROJECT_ROOT

DEFAULT_DIE_MASTER_PATH = PROJECT_ROOT / "data" / "PMIC Dataset" / "generated" / "die_master.csv"

REQUIRED_COLUMNS = (
    "Die ID",
    "Lot",
    "Wafer",
    "X",
    "Y",
    "Site",
    "MBIST fail",
    "MBIST time (ms)",
    "Result",
    "First fail",
    "Blocks failed",
)

BLOCK_FAIL_COLUMNS = (
    "Continuity fail",
    "Leakage fail",
    "IDDQ fail",
    "DC parametric fail",
    "Scan ATPG fail",
    "Func @Vmin fail",
    "Func @Vmax fail",
    "PLL lock fail",
    "ADC linearity fail",
    "Trim / fuse fail",
    "Fmax search fail",
)


class PmicDieDataError(Exception):
    """The PMIC die datalog is missing or does not have the columns this report reads."""


class PmicDieLoader:
    """Read die_master.csv. This loader does not open the synthetic inventory files."""

    def __init__(self, path: Path | str = DEFAULT_DIE_MASTER_PATH) -> None:
        self.path = Path(path)

    def load(self) -> pd.DataFrame:
        if not self.path.is_file():
            raise PmicDieDataError(f"PMIC die datalog was not found at {self.path}.")
        try:
            frame = pd.read_csv(self.path)
        except pd.errors.EmptyDataError as exc:
            raise PmicDieDataError(f"{self.path.name} is empty.") from exc
        except (OSError, pd.errors.ParserError) as exc:
            raise PmicDieDataError(f"{self.path.name} could not be read.") from exc
        if frame.empty:
            raise PmicDieDataError(f"{self.path.name} has no die rows.")
        missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
        if missing:
            raise PmicDieDataError(
                f"{self.path.name} is missing required columns: {', '.join(missing)}."
            )
        return frame
