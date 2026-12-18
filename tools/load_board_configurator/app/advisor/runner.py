"""
M6.1 - function-level call of the original advisor.

The advisor (loadboard_advisor.advise) reads workbooks, so the engine's plan is written into a per-run
temporary folder, the advisor runs, and the folder is deleted afterwards. Nothing is left behind and no
path is returned to the caller. Formulas of the advisor are not touched.

run_advisor(...) -> brief dict (same as advise() returns)
Pass keep_outputs_dir to also keep LoadBoard_Brief.xlsx, brief.json and dash/*.csv.
"""
import os
import shutil
import tempfile

from app.advisor import loadboard_advisor as adv
from app.engine.workbooks import write_dataset_workbook, write_results_workbook


def run_advisor(pins, rails, spec, system, plan, board_xlsx, past_xlsx, scenario="B", keep_outputs_dir=None):
    tmp = tempfile.mkdtemp(prefix="lbc_run_")
    try:
        d, r = os.path.join(tmp, "dataset.xlsx"), os.path.join(tmp, "results.xlsx")
        write_dataset_workbook(d, pins, rails, spec, system)
        write_results_workbook(r, plan)
        out = os.path.join(tmp, "out")
        brief = adv.advise(d, r, board_xlsx, past_xlsx, out, scenario=scenario)
        if keep_outputs_dir:
            shutil.copytree(out, keep_outputs_dir, dirs_exist_ok=True)
        return brief
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
