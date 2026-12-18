"""M1.4 check: the generator scripts reproduce the committed workbooks."""
import sys
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import regenerate_data as rg                                    # noqa: E402
from app.engine.workbook_compare import compare_workbooks       # noqa: E402

try:
    DATA = rg.find_data_dir()
    rg.find_script("make_board_inputs.py")
    SKIP = None
except SystemExit as e:
    SKIP = str(e)
pytestmark = pytest.mark.skipif(SKIP is not None, reason=str(SKIP))


def test_board_files_reproduce(tmp_path):
    res = rg.regenerate_board_files(DATA, tmp_path)
    assert res and all(d == [] for d in res.values()), res


def test_compare_detects_a_changed_value(tmp_path):
    rg.regenerate_board_files(DATA, tmp_path)
    wb = openpyxl.load_workbook(tmp_path / "05_Board_Inputs.xlsx")
    wb["Board"]["B2"] = 999
    wb.save(tmp_path / "05_Board_Inputs.xlsx")
    diffs = compare_workbooks(tmp_path / "05_Board_Inputs.xlsx", DATA / "05_Board_Inputs.xlsx")
    assert any("Board!B2" in d for d in diffs)


def test_script_exit_code_zero():
    assert rg.main([]) == 0
