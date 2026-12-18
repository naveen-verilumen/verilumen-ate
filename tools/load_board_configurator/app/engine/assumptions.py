"""
M1.5 - Editable assumptions.

The Instruments table (channels, speeds, DPS currents) is the single place where tester capacities are assumed.
Workflow:  export_assumptions() -> edit the Excel copy -> load_assumptions() -> apply_assumptions() -> run.
Changing a value there changes the maximum site count (see max_sites()).  Nothing is written back to the
committed workbooks.
"""
from __future__ import annotations

from dataclasses import replace
from typing import List, Optional, Tuple

import pandas as pd

from .data_loader import TesterDataset, _lb
from .schema_validator import Problem, ERROR, WARNING, has_errors

EDITABLE = ["Channels_per_Card", "Max_Rate_Mbps", "Ch_Max_Current_A", "Ch_Max_Voltage_V", "Max_IO_V"]   # category B
STRUCTURAL = ["Slots_per_Card", "Resource_Class"]                                                         # category A / fixed
SHEET = "Instruments"
FILE = "assumptions"


def export_assumptions(ds: TesterDataset, out_path) -> str:
    """Write an editable copy: sheet 'Instruments' (edit this) and a short 'README' sheet."""
    spec = ds.spec.reset_index()
    readme = pd.DataFrame({"How to use": [
        "Edit only the Instruments sheet. Keep every Card_Type row and every column name.",
        "Safe to change (engineering assumptions): " + ", ".join(EDITABLE) + ".",
        "Change with care (source-verified in the Brief): " + ", ".join(STRUCTURAL) + ".",
        "Blank cells are allowed where the card has no such property (for example no speed on DPS cards).",
        "Then load the file with load_assumptions(). These are assumptions, not V93000 manufacturer specifications."]})
    with pd.ExcelWriter(str(out_path), engine="openpyxl") as w:
        spec.to_excel(w, sheet_name=SHEET, index=False)
        readme.to_excel(w, sheet_name="README", index=False)
    return str(out_path)


def load_assumptions(edited_path, base_spec: pd.DataFrame) -> Tuple[Optional[pd.DataFrame], List[Problem]]:
    """Read a user-edited copy.  Returns (spec, problems).  spec is None when any ERROR is found."""
    name = str(edited_path).replace("\\", "/").split("/")[-1]
    probs: List[Problem] = []
    try:
        df = pd.read_excel(str(edited_path), sheet_name=SHEET)
    except Exception as e:
        return None, [Problem(ERROR, name, SHEET, "", f"Cannot read sheet '{SHEET}' ({type(e).__name__}).")]
    df = df.loc[:, [c for c in df.columns if not str(c).startswith("Unnamed")]]
    need = ["Card_Type"] + STRUCTURAL + EDITABLE
    for c in need:
        if c not in df.columns:
            probs.append(Problem(ERROR, name, SHEET, c, f"Column '{c}' is missing."))
    if probs:
        return None, probs
    types_new, types_old = list(df["Card_Type"].astype(str)), list(base_spec.index)
    if df["Card_Type"].duplicated().any():
        probs.append(Problem(ERROR, name, SHEET, "Card_Type", "Duplicate Card_Type rows."))
    for t in types_old:
        if t not in types_new:
            probs.append(Problem(ERROR, name, SHEET, "Card_Type", f"Card type '{t}' was removed."))
    for t in types_new:
        if t not in types_old:
            probs.append(Problem(ERROR, name, SHEET, "Card_Type", f"Unknown card type '{t}' (not in the base table)."))
    for c in ["Slots_per_Card", "Channels_per_Card"]:
        for t, v in zip(df["Card_Type"], pd.to_numeric(df[c], errors="coerce")):
            if pd.isna(v) or v <= 0 or v != int(v):
                probs.append(Problem(ERROR, name, SHEET, c, f"{t}: {c} must be a whole number above 0."))
    for c in ["Max_Rate_Mbps", "Ch_Max_Current_A", "Ch_Max_Voltage_V", "Max_IO_V"]:
        raw = df[c]
        num = pd.to_numeric(raw, errors="coerce")
        for t, r, v in zip(df["Card_Type"], raw, num):
            if pd.isna(v) and not pd.isna(r):
                probs.append(Problem(ERROR, name, SHEET, c, f"{t}: {c} is not a number ('{r}')."))
            elif not pd.isna(v) and v <= 0:
                probs.append(Problem(ERROR, name, SHEET, c, f"{t}: {c} must be above 0."))
    if has_errors(probs):
        return None, probs
    spec = df.set_index("Card_Type").reindex(types_old)
    for c in ["Slots_per_Card", "Channels_per_Card"]:
        spec[c] = spec[c].astype(int)
    for c in STRUCTURAL:
        if not spec[c].equals(base_spec[c]):
            probs.append(Problem(WARNING, name, SHEET, c, f"'{c}' differs from the source-verified base table."))
    return spec[list(base_spec.columns)], probs


def apply_assumptions(ds: TesterDataset, spec: pd.DataFrame) -> TesterDataset:
    """Return a copy of the dataset that uses the edited capacity table."""
    return replace(ds, spec=spec)


def changed_values(base_spec: pd.DataFrame, new_spec: pd.DataFrame) -> pd.DataFrame:
    """List every edited cell: Card_Type, Column, Old, New."""
    rows = []
    for t in base_spec.index:
        for c in base_spec.columns:
            a, b = base_spec.loc[t, c], new_spec.loc[t, c]
            if not (pd.isna(a) and pd.isna(b)) and a != b:
                rows.append(dict(Card_Type=t, Column=c, Old=a, New=b))
    return pd.DataFrame(rows, columns=["Card_Type", "Column", "Old", "New"])


def max_sites(ds: TesterDataset, cfg: dict, spec: Optional[pd.DataFrame] = None, n_max: int = 16) -> int:
    """Largest site count the capacity table allows (resource limit only, before the socket-array limit)."""
    pins, _ = _lb.analyse_pins(ds.pins)
    _, ok = _lb.sweep(pins, ds.rails, spec if spec is not None else ds.spec, cfg, n_max)
    return ok
