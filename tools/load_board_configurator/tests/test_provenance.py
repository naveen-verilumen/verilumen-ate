"""M1.3 check: every table in a response can say its category."""
from pathlib import Path

import pandas as pd
import pytest

from app.engine import provenance as pv

ROOT = Path(__file__).resolve().parents[1]
DATA = next((p for p in (ROOT / "app" / "data", ROOT / "data") if (p / "Tester_Dataset.xlsx").exists()), None)
pytestmark = pytest.mark.skipif(DATA is None, reason="data folder not found")


@pytest.fixture(scope="module")
def prov():
    return pv.Provenance.from_workbook(DATA / "Tester_Dataset.xlsx")


def cols(sheet, wb="Tester_Dataset.xlsx", header=0):
    return list(pd.read_excel(DATA / wb, sheet_name=sheet, header=header).columns)


def test_pins_mixed_a_and_b(prov):
    t = prov.for_sheet("Pins", cols("Pins"))
    assert t["columns"]["Pin_Name"] == "A" and t["columns"]["Data_Rate_Mbps"] == "B"
    assert t["category"] == "B"
    assert any("UTIL_RLY0/1" in n for n in t["notes"])        # synthetic utility pins are called out


def test_rails_instruments_system(prov):
    assert prov.for_sheet("Rails", cols("Rails"))["category"] == "A"
    assert prov.for_sheet("Instruments", cols("Instruments"))["category"] == "B"
    s = prov.for_sheet("System", cols("System"))
    assert s["columns"]["Parameter"] == "U" or s["category"] in ("A", "B")


def test_synthetic_and_wildcard(prov):
    assert prov.for_sheet("Installed_Inventory", ["Card_Type", "Count"])["category"] == "C"
    assert prov.for_sheet("PinMap_Installed", cols("PinMap_Installed", "Tester_Results.xlsx"))["category"] == "C"
    assert prov.for_sheet("RailMap_Target", cols("RailMap_Target", "Tester_Results.xlsx"))["category"] == "A/B"
    assert prov.for_sheet("PinMap_Target", cols("PinMap_Target", "Tester_Results.xlsx"))["category"] == "B"


def test_every_sheet_of_every_workbook_has_a_category():
    for wb in ("Tester_Dataset.xlsx", "Tester_Results.xlsx", "05_Board_Inputs.xlsx", "06_Past_Boards.xlsx"):
        tags = pv.tag_workbook(DATA / wb)
        assert tags, wb
        for name, t in tags.items():
            assert t["category"] in ("A", "A/B", "B", "C"), f"{wb}/{name} has no category"
            assert pv.badge(t) and t["source"] == "demo"


def test_builtin_rules_work_without_provenance_sheet(tmp_path):
    p = tmp_path / "x.xlsx"
    pd.DataFrame({"a": [1]}).to_excel(p, sheet_name="Pins", index=False)
    assert pv.Provenance.from_workbook(p).for_sheet("Instruments", ["Card_Type"])["category"] == "A"


def test_live_source_and_derived_and_bad_source(prov):
    df = pd.read_excel(DATA / "Tester_Dataset.xlsx", sheet_name="Pins")
    assert pv.tag_table("Pins", df, prov, "live")["category"] == "U"
    d = pv.derived_tag("Site_Sweep", ["A", "B", "C"])
    assert d["category"] == "C"
    assert pv.derived_tag("Power_Summary", ["A", "B"])["category"] == "B"
    with pytest.raises(ValueError):
        pv.tag_table("Pins", df, prov, "maybe")
