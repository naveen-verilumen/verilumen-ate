"""
M1.4 - Cell-by-cell workbook comparison used to prove that regeneration scripts reproduce the committed files.

compare_workbooks(generated, committed) checks that everything the script WROTE is also in the committed file with
the same value.  Extra sheets/columns/cells in the committed file (for example hand-added note columns or a
Provenance sheet) are allowed.  Numbers match to 1e-9; text ignores leading/trailing spaces.
"""
from __future__ import annotations

import math
from typing import Iterable, List

from openpyxl import load_workbook


def _same(a, b) -> bool:
    if a in (None, "") and b in (None, ""):
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
    return str(a).strip() == str(b).strip()


def compare_workbooks(generated, committed, ignore_sheets: Iterable[str] = ("Provenance",),
                      skip_columns: Iterable[str] = (), max_diffs: int = 50) -> List[str]:
    """Return a list of readable differences; an empty list means the committed file reproduces the generated one."""
    skip = set(skip_columns)
    diffs: List[str] = []
    g = load_workbook(str(generated), data_only=True)
    c = load_workbook(str(committed), data_only=True)
    for sh in g.sheetnames:
        if sh in set(ignore_sheets):
            continue
        if sh not in c.sheetnames:
            diffs.append(f"sheet '{sh}' is missing from the committed file")
            continue
        wg, wc = g[sh], c[sh]
        skipped_cols = {cell.column for cell in wg[1] if cell.value in skip}
        for row in wg.iter_rows():
            for cell in row:
                if cell.value in (None, "") or cell.column in skipped_cols:
                    continue
                other = wc.cell(row=cell.row, column=cell.column).value
                if not _same(cell.value, other):
                    diffs.append(f"{sh}!{cell.coordinate}: generated {cell.value!r}, committed {other!r}")
                    if len(diffs) >= max_diffs:
                        diffs.append("... more differences not shown")
                        return diffs
    return diffs
