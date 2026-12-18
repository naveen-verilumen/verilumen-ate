"""M0.6 smoke test.

NOTE: this is a REBUILT subset of the prototype's tests A-M. The original run_validation.py was not in the
project, so these checks are re-derived from Validation_Report.md (expected values quoted there).
Covers: A (feasible 8 sites), B (12 requested), C (HSIO16 shortage), E (slots), F (analog),
I (advisor reproduces the supplied Brief), and a fidelity check on make_board_inputs.py.
"""
import os
import sys

import pandas as pd
import pytest

import lb_configurator as lc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "app", "data")
REF = os.path.join(ROOT, "reference")
DS, RES = os.path.join(DATA, "Tester_Dataset.xlsx"), os.path.join(DATA, "Tester_Results.xlsx")
BOARD, PAST = os.path.join(DATA, "05_Board_Inputs.xlsx"), os.path.join(DATA, "06_Past_Boards.xlsx")


@pytest.fixture(scope="module")
def base():
    return lc.load_dataset(DS)


def run(base, target, inventory=None, slots=32, advisor=False, out=None):
    cfg = lc.cfg_from_system(base["system"], BOARD, total_slots=slots, inventory=inventory)
    return lc.analyse(base["pins"], base["rails"], base["spec"], cfg, base["system"], target, BOARD, PAST, out,
                      use_advisor=advisor, scenario="I" if inventory is not None else "B")


def plenty(base, **over):
    # Installed mode puts every owned card into a slot, so "plentiful" must still fit the slot budget (8 x 7 types = 56 slots)
    inv = {t: 8 for t in base["spec"].index}
    inv.update(over)
    return inv


def test_A_feasible_8_sites(base):
    r = run(base, 8)
    assert r["status"] == "FEASIBLE"
    assert r["recommended"] == 8
    assert r["violations"] == []
    assert r["plan"]["slots_used"] == 26          # plan M3.5: 26 slots for 8 sites Target
    assert r["plan"]["utility_used"] == 16        # plan M3.4: 16 of 32


def test_B_high_site_request(base):
    r = run(base, 12)
    assert r["status"].startswith("PARTIAL")
    assert r["max_resource_sites"] == 9
    assert r["max_sites"] == 8                    # socket array 4x2
    assert r["recommended"] == 8
    first_fail = next(p for p in r["plans"] if not p["feasible"])
    assert first_fail["n"] == 10 and first_fail["limiting"] == ["Tester slots"]


def test_C_hsio16_shortage(base):
    r = run(base, 8, inventory=plenty(base, HSIO16=1), slots=128)
    assert r["max_resource_sites"] == 4           # 32 ch / 8 SerDes pins per site
    first_fail = next(p for p in r["plans"] if not p["feasible"])
    assert first_fail["limiting"] == ["HSIO16"]


def test_E_slot_shortage(base):
    r = run(base, 8, slots=20)
    assert r["max_resource_sites"] == 5
    first_fail = next(p for p in r["plans"] if not p["feasible"])
    assert first_fail["limiting"] == ["Tester slots"]


def test_F_analog_shortage(base):
    r = run(base, 8, inventory=plenty(base, AWG8=1), slots=128)
    assert r["max_resource_sites"] == 4           # 8 ch / 2 DAC pins per site
    first_fail = next(p for p in r["plans"] if not p["feasible"])
    assert first_fail["limiting"] == ["AWG8"]


def test_I_advisor_reproduces_supplied_brief(tmp_path):
    import loadboard_advisor as adv
    b = adv.advise(DS, RES, BOARD, PAST, str(tmp_path), scenario="B")
    assert b["layers"] == 24
    assert b["hs_laminate"] == "LOW-LOSS"
    assert b["worst_serdes_in_before"] == 15.3 and b["worst_serdes_in"] == 11.87
    assert round(b["ddr_max_mm"], 1) == 221.6 and round(b["ddr_skew_mm"], 1) == 71.6
    assert b["socket"] == "SKT-SHORT"
    assert round(b["total_current_a"], 1) == 51.4
    # route-level comparison against the supplied LoadBoard_Brief.xlsx
    mine = pd.read_excel(tmp_path / "LoadBoard_Brief.xlsx", sheet_name="Route_Estimates")
    ref = pd.read_excel(os.path.join(REF, "LoadBoard_Brief.xlsx"), sheet_name="Route_Estimates")
    assert len(mine) == len(ref) == 920
    assert (mine["len_mm"] - ref["len_mm"]).abs().max() < 0.06
    assert (mine["len_before_mm"] - ref["len_before_mm"]).abs().max() < 0.06
    assert len(list((tmp_path / "dash").glob("*.csv"))) == 9


def test_generator_matches_committed_inputs(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import make_board_inputs as mb
    mb.board_inputs(str(tmp_path / "05.xlsx"))
    mb.past_boards(str(tmp_path / "06.xlsx"))
    new05, old05 = pd.read_excel(tmp_path / "05.xlsx", sheet_name=None), pd.read_excel(BOARD, sheet_name=None)
    for sh, df in new05.items():
        # committed 05 has extra note columns and (Fab_Limits) a 7th row holding only a note fragment, no parameter:
        # compare the generator's columns only and ignore rows that are blank in those columns (finding logged for M1)
        old = old05[sh].iloc[:, :df.shape[1]].dropna(how="all").reset_index(drop=True)
        assert df.equals(old), f"05 sheet {sh} differs"
    new06 = pd.read_excel(tmp_path / "06.xlsx", sheet_name="Past_Boards")
    old06 = pd.read_excel(PAST, sheet_name="Past_Boards")
    pd.testing.assert_frame_equal(new06, old06)
