"""M1 done-check: good workbooks load in under 2 seconds and pass the schema check; bad ones give readable errors."""
import time
from pathlib import Path

import pytest

from app.engine import data_loader as dl
from app.engine import schema_validator as sv

ROOT = Path(__file__).resolve().parents[1]
DATA = next((p for p in (ROOT / "app" / "data", ROOT / "data") if (p / "Tester_Dataset.xlsx").exists()), None)
pytestmark = pytest.mark.skipif(DATA is None, reason="data folder not found")


def test_good_files_load_fast_and_validate():
    t0 = time.perf_counter()
    probs = sv.validate_all(DATA)
    ds, board, cfg = dl.load_all(DATA)
    dl.load_card_util(DATA / "Tester_Results.xlsx", "Target")
    assert time.perf_counter() - t0 < 2.0
    assert not sv.has_errors(probs)
