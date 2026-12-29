"""M1 - versioned card-spec catalog: loads, reproduces today's numbers, validates, serves the API."""
import io, os
from pathlib import Path

import openpyxl
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.catalog import CatalogError, DEFAULT_PROFILE, load_catalog, validate_catalog_bytes
from app.catalog.schema import CARD_COLUMNS, LEGACY_COLS
from app.catalog.tdc_adapter import LocalCatalogAdapter, TdcMcpAdapter
from app.main import app

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "app" / "data"
client = TestClient(app)


@pytest.fixture(scope="module")
def cat():
    return load_catalog()


def _edited(fn):
    """Bytes of the catalog workbook after fn(workbook) changed it."""
    wb = openpyxl.load_workbook(DATA / "card_catalog_v1.xlsx")
    fn(wb)
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


def _col(ws, name):
    return [c.value for c in ws[1]].index(name) + 1


def _row_of(ws, card, profile="default"):
    pc, cc = _col(ws, "Profile"), _col(ws, "Card_Type")
    return next(r for r in range(2, ws.max_row + 1) if ws.cell(r, pc).value == profile and ws.cell(r, cc).value == card)


# ---- acceptance 1: the old table is reproduced
def test_default_profile_reproduces_old_instruments_table(cat):
    old = pd.read_excel(DATA / "Tester_Dataset.xlsx", sheet_name="Instruments").set_index("Card_Type")
    new = cat.spec(DEFAULT_PROFILE)
    assert list(new.columns[:len(old.columns)]) == list(old.columns)
    pd.testing.assert_frame_equal(new[list(old.columns)], old, check_dtype=False)
    assert cat.inventory() == {"DIG200": 2, "DIG1G6": 5, "HSIO16": 1, "DGT16": 1, "AWG8": 1, "DPS_HC": 4, "DPS_LC": 2}


def test_todays_numbers_unchanged_through_the_api():
    j = client.post("/api/analyze", json={"use_advisor": False}).json()
    assert (j["status"], j["recommended"], j["max_resource_sites"], j["max_sites"]) == ("FEASIBLE", 8, 9, 8)
    assert j["cards"] and sum(int(c["Slots"]) for c in j["cards"]) == 26
    i = client.post("/api/analyze", json={"use_advisor": False, "scenario": "installed"}).json()
    assert i["recommended"] == 4 and i["max_resource_sites"] == 4


def test_defaults_still_list_seven_cards_and_expose_catalog_info():
    j = client.get("/api/config/defaults").json()
    assert len(j["cards"]) == 7 and j["catalog"]["profile"] == "default" and "exa_scale_reference" in j["catalog"]["profiles"]
    assert j["card_strategies"] == ["cheapest_first", "spare_first", "fewest_slots"]
    assert j["installed_inventory"]["HSIO16"] == 1


# ---- acceptance 3: every non-C row has a Source_ID that exists
def test_every_non_c_row_has_a_known_source(cat):
    ids = set(cat.sources.Source_ID)
    for r in cat.cards.itertuples():
        assert r.Confidence in ("A", "B", "C")
        if r.Confidence != "C":
            assert r.Source_ID and r.Source_ID in ids, r.Card_Type
    assert set(cat.field_sources.Source_ID) <= ids


def test_reference_profile_keeps_published_facts_and_marks_assumptions(cat):
    s = cat.spec("exa_scale_reference")
    assert s.loc["PS5000", "Channels_per_Card"] == 256 and s.loc["PS5000", "Max_Rate_Mbps"] == 5000
    assert s.loc["XHC32", "Channels_per_Card"] == 32 and s.loc["XHC32", "Card_Max_Current_A"] == 640 and bool(s.loc["XHC32", "Unlimited_Gang"])
    assert s.loc["XHC32", "Ch_Max_Current_A"] == 20            # derived 640 / 32, recorded as B
    assert bool(s.loc["XPS256", "Unlimited_Gang"])
    fs = cat.field_sources[cat.field_sources.Profile == "exa_scale_reference"]
    conf = lambda ct, f: fs[(fs.Card_Type == ct) & (fs.Field == f)].Confidence.iloc[0]
    assert conf("XHC32", "Ch_Max_Current_A") == "B"
    assert conf("PS5000", "Max_Rate_Mbps") == "A"
    assert conf("PS5000", "IO_V_Max") == "B"     # the I/O level range is NOT published


def test_adapter_reads_locally_and_tdc_adapter_is_a_stub(cat):
    a = LocalCatalogAdapter(cat)
    assert a.fetch_spec("PS5000", "exa_scale_reference")["Channels_per_Card"] == 256
    assert a.fetch_spec("DIG200")["Max_Rate_Mbps"] == 200
    with pytest.raises(KeyError):
        a.fetch_spec("NOPE")
    with pytest.raises(NotImplementedError):
        TdcMcpAdapter().fetch_spec("PS5000")


# ---- acceptance 2: invalid rows -> 422 naming sheet, row and field
def test_valid_catalog_passes_validation_route():
    r = client.post("/api/catalog/validate", files={"file": ("c.xlsx", (DATA / "card_catalog_v1.xlsx").read_bytes(), "application/octet-stream")})
    assert r.status_code == 200 and r.json()["valid"] and r.json()["cards"] == 15


def test_422_names_sheet_row_and_field():
    def bad(wb):
        ws = wb["Cards"]; r = _row_of(ws, "DIG200")
        ws.cell(r, _col(ws, "Channels_per_Card")).value = 0
        ws.cell(r, _col(ws, "IO_V_Min")).value = 9
    r = client.post("/api/catalog/validate", files={"file": ("c.xlsx", _edited(bad), "application/octet-stream")})
    j = r.json()
    assert r.status_code == 422 and j["problems"]
    keys = {(p["sheet"], p["field"]) for p in j["problems"]}
    assert ("Cards", "Channels_per_Card") in keys and ("Cards", "IO_V_Min") in keys
    assert all(p["row"] == 2 for p in j["problems"] if p["field"] == "Channels_per_Card")
    assert "Channels_per_Card" in j["detail"] or "IO_V_Min" in j["detail"]


@pytest.mark.parametrize("mutate,field", [
    (lambda ws, r: ws.cell(r, _col(ws, "Source_ID")).__setattr__("value", None), "Source_ID"),
    (lambda ws, r: ws.cell(r, _col(ws, "Source_ID")).__setattr__("value", "SRC_NOPE"), "Source_ID"),
    (lambda ws, r: ws.cell(r, _col(ws, "Confidence")).__setattr__("value", "Z"), "Confidence"),
    (lambda ws, r: ws.cell(r, _col(ws, "Family")).__setattr__("value", "WIDGET"), "Family"),
    (lambda ws, r: ws.cell(r, _col(ws, "Max_Rate_Mbps")).__setattr__("value", -5), "Max_Rate_Mbps"),
    (lambda ws, r: ws.cell(r, _col(ws, "Slots_per_Card")).__setattr__("value", 1.5), "Slots_per_Card"),
])
def test_each_rule_reports_its_field(mutate, field):
    def bad(wb):
        ws = wb["Cards"]; mutate(ws, _row_of(ws, "DIG200"))
    p = validate_catalog_bytes(_edited(bad))
    assert any(x["field"] == field and x["sheet"] == "Cards" and x["row"] == 2 for x in p), p


def test_duplicates_and_dps_gang_rules_rejected():
    def bad(wb):
        ws = wb["Cards"]; r = _row_of(ws, "DPS_LC")
        ws.cell(r, _col(ws, "Gang_Max_Channels")).value = None
        ws.append([ws.cell(2, c).value for c in range(1, ws.max_column + 1)])              # duplicate DIG200 row
    p = validate_catalog_bytes(_edited(bad))
    assert any(x["field"] == "Gang_Max_Channels" for x in p) and any("duplicate card" in x["message"] for x in p)


def test_missing_sheet_and_garbage_files():
    def bad(wb): del wb["Sources"]
    assert any(x["sheet"] == "Sources" for x in validate_catalog_bytes(_edited(bad)))
    assert client.post("/api/catalog/validate", files={"file": ("c.xlsx", b"not excel", "application/octet-stream")}).status_code == 400
    assert client.post("/api/catalog/validate", files={"file": ("c.csv", b"a,b", "text/csv")}).status_code == 415
    with pytest.raises(CatalogError):
        from app.catalog.loader import Catalog
        Catalog({"Cards": [], "Sources": [], "Profiles": []})


def test_catalog_route_and_profile_selection():
    j = client.get("/api/catalog").json()
    assert j["profile"] == "default" and len(j["cards"]) == 7 and j["catalog_version"] == "1.0" and set(j["confidence_levels"]) == {"A", "B", "C"}
    x = client.get("/api/catalog", params={"profile": "exa_scale_reference"}).json()
    assert {c["Card_Type"] for c in x["cards"]} >= {"PS5000", "XHC32", "XPS256", "PS_MLS"}
    assert {s["Source_ID"] for s in x["sources"]} >= {"SRC_ADV_2020", "SRC_ADV_2024"}
    assert client.get("/api/catalog", params={"profile": "nope"}).status_code == 404
    assert client.get("/api/catalog", params={"profile": "bad profile!"}).status_code == 422


def test_reference_profile_runs_through_analyze():
    j = client.post("/api/analyze", json={"use_advisor": False, "catalog_profile": "exa_scale_reference"}).json()
    assert j["catalog_profile"] == "exa_scale_reference" and j["status"] == "FEASIBLE"
    assert client.post("/api/analyze", json={"catalog_profile": "nope"}).status_code == 422
