"""M2 checks: demo list passes with no errors; bad list is rejected with every defect named; optional columns work;
the new module behaves exactly like the legacy functions; uploads are handled safely."""
import io
import sys
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd
import pytest

from app.engine import pins as P

try:
    from app.engine import lb_configurator_legacy as LEG
except ImportError:                                   # flat prototype layout
    import lb_configurator as LEG

ROOT = Path(__file__).resolve().parents[1]
DATA = next((p for p in (ROOT / "app" / "data", ROOT / "data") if (p / "Tester_Dataset.xlsx").exists()), None)
pytestmark = pytest.mark.skipif(DATA is None, reason="data folder not found")


# ----------------------------------------------------------------------------- fixtures
@pytest.fixture(scope="module")
def raw_pins():
    return pd.read_excel(DATA / "Tester_Dataset.xlsx", sheet_name="Pins")


@pytest.fixture(scope="module")
def rails():
    return pd.read_excel(DATA / "Tester_Dataset.xlsx", sheet_name="Rails")


def bad_pins(raw):
    """The four injected defects of validation test G (+ the unknown-type one)."""
    d = raw.copy()
    d = pd.concat([d, d[d.Pin_Name == "ADC_IN0"]], ignore_index=True)            # duplicate pin
    d.loc[d.Pin_Name == "DDR_CK_P", "Pin_Type"] = "BANANA"                       # unknown type
    d.loc[d.Pin_Name == "DDR_DQ8", "Data_Rate_Mbps"] = np.nan                    # missing rate
    d = d[d.Pin_Name != "SERDES_TX0_N"]                                           # orphan differential pin
    return d


def xlsx_bytes(pins, rails=None, pins_sheet="Pins"):
    b = io.BytesIO()
    with pd.ExcelWriter(b, engine="openpyxl") as w:
        pins.to_excel(w, sheet_name=pins_sheet, index=False)
        if rails is not None:
            rails.to_excel(w, sheet_name="Rails", index=False)
    return b.getvalue()


def csv_bytes(df):
    return df.to_csv(index=False).encode()


# ----------------------------------------------------------------------------- M2.4 / done-check: demo list
def test_demo_list_passes_with_no_errors(raw_pins):
    df, issues = P.analyse_pins(raw_pins)
    assert not [i for i in issues if i["level"] == "ERROR"]
    s = P.pin_summary(df)
    assert s["total"] == 110 and s["max_rate_mbps"] == 8000
    assert s["diff_pairs"] == 8 and s["diff_pairs_by_group"] == {"SERDES": 4, "DDR": 3, "REFCLK": 1}
    assert s["by_type"]["UTILITY"] == 2 and s["by_group"]["DDR"] == 34 and s["by_group"]["SERDES"] == 8
    assert s["unconnected"] == 0 and s["peak_current_pins"] == 0


# ----------------------------------------------------------------------------- M2.2: bad list names every defect
def test_bad_list_rejected_with_every_defect_named(raw_pins):
    _, issues = P.analyse_pins(bad_pins(raw_pins))
    text = " | ".join(f"{i['pin']}: {i['issue']}" for i in issues if i["level"] == "ERROR")
    assert "ADC_IN0: Duplicate pin definition" in text
    assert "DDR_CK_P: Unknown Pin_Type 'BANANA'" in text
    assert "DDR_DQ8: Missing Data_Rate_Mbps" in text
    assert "SERDES_TX0_P: Differential pin has no partner" in text


@pytest.mark.parametrize("drop", ["Pin_Name", "Pin_Type"])
def test_missing_required_column(raw_pins, drop):
    _, issues = P.analyse_pins(raw_pins.drop(columns=[drop]))
    assert issues[0]["level"] == "ERROR" and drop in issues[0]["issue"]


def test_other_rules(raw_pins):
    d = raw_pins.copy()
    d["Data_Rate_Mbps"] = d["Data_Rate_Mbps"].astype(object)
    d.loc[d.Pin_Name == "GPIO0", "Data_Rate_Mbps"] = -5
    d.loc[d.Pin_Name == "GPIO1", "Data_Rate_Mbps"] = "fast"
    d.loc[d.Pin_Name == "GPIO2", "Voltage_V"] = np.nan
    d.loc[3, "Pin_Name"] = None
    _, issues = P.analyse_pins(d)
    msgs = [(i["level"], i["issue"]) for i in issues]
    assert ("ERROR", "Negative data rate") in msgs
    assert any("non-numeric" in m for _, m in msgs)
    assert any(l == "WARNING" and "Voltage_V missing" in m for l, m in msgs)
    assert any("Missing Pin_Name" in m for _, m in msgs)


# ----------------------------------------------------------------------------- same behaviour as legacy
def test_identical_to_legacy_on_demo_and_bad(raw_pins):
    for raw in (raw_pins, bad_pins(raw_pins)):
        new_df, new_issues = P.analyse_pins(raw)
        old_df, old_issues = LEG.analyse_pins(raw)
        assert new_issues == old_issues
        pd.testing.assert_frame_equal(new_df, old_df)
        ns, os_ = P.pin_summary(new_df), LEG.pin_summary(old_df)
        assert {k: ns[k] for k in os_} == os_


# ----------------------------------------------------------------------------- M2.3 optional columns
def test_optional_columns_accepted_and_old_files_still_work(raw_pins):
    d = raw_pins.copy()
    d["Peak_Current_A"] = np.nan
    d.loc[d.Pin_Name.str.startswith("SERDES"), "Peak_Current_A"] = 0.02
    d["Connected"] = "Y"
    df, issues = P.analyse_pins(d)
    assert not [i for i in issues if i["level"] == "ERROR"]
    assert any("Peak_Current_A given for 8 of 110" in i["issue"] for i in issues)
    s = P.pin_summary(df)
    assert s["peak_current_pins"] == 8 and "8 of 110" in s["coverage_note"]
    assert "No Connected column" in P.pin_summary(P.analyse_pins(raw_pins)[0])["coverage_note"]


def test_unconnected_pins_skip_mapping(raw_pins):
    d = raw_pins.copy()
    d["Connected"] = "Y"
    d.loc[d.Pin_Name.isin(["GPIO0", "GPIO1", "SCAN_IN0"]), "Connected"] = "n"      # lower case accepted
    df, issues = P.analyse_pins(d)
    assert not [i for i in issues if i["level"] == "ERROR"]
    mp = P.mapping_pins(df)
    assert len(df) == 110 and len(mp) == 107 and "GPIO0" not in set(mp.Pin_Name)
    assert P.pin_summary(df)["unconnected"] == 3
    assert P.mapping_pins(P.analyse_pins(raw_pins)[0]).shape[0] == 110


def test_unconnected_pins_really_not_planned(raw_pins, rails):
    d = raw_pins.copy()
    d["Connected"] = "Y"
    d.loc[d.Pin_Name.isin(["GPIO0", "GPIO1"]), "Connected"] = "N"
    df, _ = P.analyse_pins(d)
    ds = LEG.load_dataset(str(DATA / "Tester_Dataset.xlsx"))
    cfg = LEG.cfg_from_system(ds["system"], str(DATA / "05_Board_Inputs.xlsx"))
    pl = LEG.plan(P.mapping_pins(df), ds["rails"], ds["spec"], cfg, 1)
    if "pinmap" in pl:                                  # full engine returns the pin map
        assert not {"GPIO0", "GPIO1"} & set(pl["pinmap"].Pin_Name)
        assert len(pl["pinmap"]) == 106                # 108 signal pins - 2


def test_bad_optional_values(raw_pins):
    d = raw_pins.copy()
    d["Connected"] = "Y"; d.loc[0, "Connected"] = "maybe"; d.loc[1, "Connected"] = ""
    d["Peak_Current_A"] = pd.Series([0.1] * len(d), dtype=object); d.loc[2, "Peak_Current_A"] = -1; d.loc[3, "Peak_Current_A"] = "x"
    _, issues = P.analyse_pins(d)
    msgs = [(i["level"], i["issue"]) for i in issues]
    assert any("Connected must be Y or N" in m for _, m in msgs)
    assert any("blank Connected" in m for _, m in msgs)
    assert ("ERROR", "Negative Peak_Current_A") in msgs
    assert any("not a number" in m for _, m in msgs)


def test_half_connected_pair_is_an_error(raw_pins):
    d = raw_pins.copy()
    d["Connected"] = "Y"
    d.loc[d.Pin_Name == "SERDES_TX0_P", "Connected"] = "N"
    _, issues = P.analyse_pins(d)
    assert any(i["level"] == "ERROR" and "half connected" in i["issue"] for i in issues)


# ----------------------------------------------------------------------------- M2.1 safe reading
def test_wrong_file_type_rejected(tmp_path):
    for name in ("pins.txt", "pins.xls", "pins.xlsm", "pins.pkl", "pins"):
        r = P.read_pinlist(b"Pin_Name,Pin_Type\nA,DIG_IN\n", name)
        assert not r.ok and "Only .xlsx and .csv" in r.issues[0]["issue"], name


def test_xlsx_and_csv_roundtrip(raw_pins, rails, tmp_path):
    r = P.read_pinlist(xlsx_bytes(raw_pins, rails), "demo.xlsx")
    assert r.ok and len(r.pins) == 110 and len(r.rails) == 7
    r2 = P.read_pinlist(csv_bytes(raw_pins), "DEMO.CSV")
    assert r2.ok and len(r2.pins) == 110 and r2.rails is None
    f = tmp_path / "p.xlsx"; f.write_bytes(xlsx_bytes(raw_pins))
    assert P.read_pinlist(f).ok                                  # path input works too


def test_full_pipeline_demo_and_bad(raw_pins, rails):
    ok = P.analyse_pinlist(xlsx_bytes(raw_pins, rails), "demo.xlsx")
    assert ok.ok and len(ok.mapping_pins) == 110 and ok.summary["total"] == 110 and list(ok.issues.columns) == ["level", "pin", "issue"]
    bad = P.analyse_pinlist(csv_bytes(bad_pins(raw_pins)), "bad.csv")
    assert not bad.ok and bad.mapping_pins is None and (bad.issues.level == "ERROR").sum() >= 4


def test_size_cap_and_empty_and_fake_files(raw_pins):
    big = b"Pin_Name,Pin_Type\n" + b"A,DIG_IN\n" * (P.MAX_BYTES // 8)
    assert "larger than" in P.read_pinlist(big, "big.csv").issues[0]["issue"]
    assert "larger than" in P.read_pinlist(csv_bytes(raw_pins), "x.csv", max_bytes=100).issues[0]["issue"]
    assert "empty" in P.read_pinlist(b"", "e.csv").issues[0]["issue"]
    assert "not a valid .xlsx" in P.read_pinlist(b"just text pretending", "fake.xlsx").issues[0]["issue"]
    assert "not a valid .xlsx" in P.read_pinlist(b"PK\x03\x04garbage", "fake2.xlsx").issues[0]["issue"]
    assert "text CSV" in P.read_pinlist(b"a,b\n\x00\x01", "bin.csv").issues[0]["issue"]


def test_errors_never_echo_paths(tmp_path):
    secret = tmp_path / "secret_folder_name" / "x.txt"
    r = P.read_pinlist(secret)
    assert "secret_folder_name" not in str(r.issues)
    r = P.read_pinlist(b"x", "C:/Users/me/private/pins.docx")
    assert "private" not in str(r.issues)


def test_sheet_name_handling(raw_pins):
    one = P.read_pinlist(xlsx_bytes(raw_pins, pins_sheet="Sheet1"), "a.xlsx")
    assert one.ok and any("only sheet was used" in i["issue"] for i in one.issues)
    wb = openpyxl.Workbook(); wb.active.title = "A"; wb.create_sheet("B")
    b = io.BytesIO(); wb.save(b)
    assert "no sheet named 'Pins'" in P.read_pinlist(b.getvalue(), "m.xlsx").issues[0]["issue"]


def test_semicolon_csv_and_whitespace_normalised(raw_pins):
    t = raw_pins.copy()
    t["Pin_Name"] = "  " + t["Pin_Name"] + " "
    t["Pin_Type"] = t["Pin_Type"].str.lower()
    r = P.analyse_pinlist(t.to_csv(index=False, sep=";").encode(), "semi.csv")
    assert r.ok and r.pins.Pin_Name.iloc[0] == raw_pins.Pin_Name.iloc[0]
    assert set(r.pins.Pin_Type) <= P.VALID_TYPES
