"""M1.5 check: changing a value in the editable table changes the maximum site count."""
from pathlib import Path

import openpyxl
import pytest

from app.engine import assumptions as asm
from app.engine import data_loader as dl

ROOT = Path(__file__).resolve().parents[1]
DATA = next((p for p in (ROOT / "app" / "data", ROOT / "data") if (p / "Tester_Dataset.xlsx").exists()), None)
pytestmark = pytest.mark.skipif(DATA is None, reason="data folder not found")


@pytest.fixture(scope="module")
def setup():
    ds, board, cfg = dl.load_all(DATA, installed_scenario=True)
    return ds, cfg


def _edit(path, card, column, value):
    wb = openpyxl.load_workbook(path)
    ws = wb["Instruments"]
    head = {c.value: c.column for c in ws[1]}
    for r in range(2, ws.max_row + 1):
        if ws.cell(r, head["Card_Type"]).value == card:
            ws.cell(r, head[column]).value = value
    wb.save(path)


def test_roundtrip_is_identical(setup, tmp_path):
    ds, _ = setup
    p = asm.export_assumptions(ds, tmp_path / "a.xlsx")
    spec, probs = asm.load_assumptions(p, ds.spec)
    assert probs == [] and spec.equals(ds.spec) or (spec.fillna(-1) == ds.spec.fillna(-1)).all().all()


def test_edit_changes_max_site_count(setup, tmp_path):
    ds, cfg = setup
    base = asm.max_sites(ds, cfg)
    assert base == 4                                   # Installed scenario, as in the validation report
    p = asm.export_assumptions(ds, tmp_path / "a.xlsx")
    _edit(p, "HSIO16", "Channels_per_Card", 16)        # half the high-speed channels
    spec, probs = asm.load_assumptions(p, ds.spec)
    assert not probs and spec is not None
    ds2 = asm.apply_assumptions(ds, spec)
    assert asm.max_sites(ds2, cfg) < base
    ch = asm.changed_values(ds.spec, spec)
    assert list(ch.Card_Type) == ["HSIO16"] and ch.iloc[0].Old == 32 and ch.iloc[0].New == 16
    assert ds.spec.loc["HSIO16", "Channels_per_Card"] == 32   # original untouched


@pytest.mark.parametrize("card,col,val,msg", [
    ("HSIO16", "Channels_per_Card", -5, "whole number above 0"),
    ("HSIO16", "Max_Rate_Mbps", "fast", "not a number"),
    ("DIG200", "Max_IO_V", 0, "above 0"),
])
def test_bad_edits_are_rejected_with_a_message(setup, tmp_path, card, col, val, msg):
    ds, _ = setup
    p = asm.export_assumptions(ds, tmp_path / "a.xlsx")
    _edit(p, card, col, val)
    spec, probs = asm.load_assumptions(p, ds.spec)
    assert spec is None and any(msg in x.message for x in probs)


def test_unknown_or_missing_card_and_bad_file(setup, tmp_path):
    ds, _ = setup
    p = asm.export_assumptions(ds, tmp_path / "a.xlsx")
    _edit(p, "DGT16", "Card_Type", "NEWCARD")
    spec, probs = asm.load_assumptions(p, ds.spec)
    assert spec is None and any("NEWCARD" in x.message for x in probs) and any("DGT16" in x.message for x in probs)
    (tmp_path / "junk.xlsx").write_bytes(b"nope")
    assert asm.load_assumptions(tmp_path / "junk.xlsx", ds.spec)[0] is None
