from pathlib import Path

import pytest

from iddq_opt import hardware

DATASET = Path(__file__).resolve().parents[3] / "IDDQ_Dataset.xlsx"


@pytest.fixture(scope="session")
def raw():
    if not DATASET.exists():
        pytest.skip("IDDQ_Dataset.xlsx not found")
    return DATASET.read_bytes()


@pytest.fixture(scope="session")
def sheets(raw):
    return hardware.read_sheets(raw, DATASET.name)
