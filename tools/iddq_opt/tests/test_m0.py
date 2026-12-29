from pathlib import Path
import pytest
from iddq_opt import config
from iddq_opt.loader import load_wafer_sort, summary

DATA = Path(__file__).resolve().parents[4] / "data" / "raw" / "Complex_PMIC_Synthetic_Test_Data.xlsx"


def test_phase_totals_match_guide():
    assert sum(config.BASELINE_MS.values()) == pytest.approx(260.0)
    for phase, total in {1: 94.1, 2: 58.1, 3: 49.1}.items():
        assert sum(config.PHASE_MS[phase].values()) == pytest.approx(total)


@pytest.mark.skipif(not DATA.exists(), reason="workbook only ships in the project zip")
def test_loader():
    s = summary(load_wafer_sort(DATA))
    assert s["dies"] == 2800 and s["wafers"] == 5 and s["duplicate_ecid"] == 0
