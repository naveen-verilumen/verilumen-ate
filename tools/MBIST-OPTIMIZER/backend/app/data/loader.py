from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from app.core.errors import DatasetLoadError
from app.data.schema import EXPECTED_COLUMNS, FILE_NAMES


@dataclass
class DatasetBundle:
    memories: pd.DataFrame
    dies: pd.DataFrame
    events: pd.DataFrame

    def frame(self, file_name: str) -> pd.DataFrame:
        return {
            "memories.csv": self.memories,
            "die_results.csv": self.dies,
            "fail_events.csv": self.events,
        }[file_name]


def load_bundle(data_dir: Path) -> DatasetBundle:
    frames: dict[str, pd.DataFrame] = {}
    for name in FILE_NAMES:
        path = data_dir / name
        if not path.is_file():
            raise DatasetLoadError(f"Required dataset file is missing: {name}")
        try:
            frames[name] = pd.read_csv(path)
        except pd.errors.EmptyDataError as exc:
            raise DatasetLoadError(f"{name} is empty.") from exc
        except pd.errors.ParserError as exc:
            raise DatasetLoadError(f"{name} could not be parsed as CSV.") from exc
        except OSError as exc:
            raise DatasetLoadError(f"{name} could not be read.") from exc
        missing = [col for col in EXPECTED_COLUMNS[name] if col not in frames[name].columns]
        if missing:
            raise DatasetLoadError(
                f"{name} is missing required columns: {', '.join(missing)}"
            )
    return DatasetBundle(
        memories=frames["memories.csv"],
        dies=frames["die_results.csv"],
        events=frames["fail_events.csv"],
    )


class DatasetRepository:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self._bundle: DatasetBundle | None = None

    def get(self) -> DatasetBundle:
        if self._bundle is None:
            self._bundle = load_bundle(self.data_dir)
        return self._bundle
