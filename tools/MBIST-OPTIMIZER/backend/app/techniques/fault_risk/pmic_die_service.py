"""MBIST-failing die report from the PMIC die datalog.

Only rows with MBIST fail equal to 1 are returned. Memory, address, bit, and
fault class are reported unavailable because those columns are not in the file.
"""

from __future__ import annotations

import math

import pandas as pd

from app.techniques.fault_risk.pmic_die_loader import (
    BLOCK_FAIL_COLUMNS,
    DEFAULT_DIE_MASTER_PATH,
    PmicDieLoader,
)
from app.techniques.fault_risk.pmic_die_schemas import (
    LotCount,
    MbistFailureRecord,
    MbistFailureReport,
    MbistFailureSummary,
)

SOURCE_NOTICE = (
    "Synthetic modeled ATE estimates from the PMIC die datalog. "
    "These values are not measured tester data. "
    "Rows are limited to dies whose MBIST fail flag is set. "
    "The file does not identify a failing memory, address, bit, or fault class."
)

UNAVAILABLE = "Unavailable"
DIAGNOSTIC_ABSENT = "Not present in source datalog"


def _text(value: object) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    text = str(value).strip()
    if text.lower() == "nan":
        return ""
    return text


def _number(value: object) -> float | None:
    number = pd.to_numeric(value, errors="coerce")
    if pd.isna(number):
        return None
    return float(number)


def _percent(count: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round(100.0 * count / total, 2)


def _flag_is_set(value: object) -> bool:
    return _number(value) == 1.0


def _other_blocks(row: pd.Series) -> list[str]:
    names: list[str] = []
    for column in BLOCK_FAIL_COLUMNS:
        if column in row.index and _flag_is_set(row[column]):
            names.append(column.removesuffix(" fail"))
    return names


class PmicDieOccurrenceService:
    """Build the MBIST-failure report from die_master.csv."""

    def __init__(self, loader: PmicDieLoader | None = None) -> None:
        self._loader = loader or PmicDieLoader(DEFAULT_DIE_MASTER_PATH)
        self._frame: pd.DataFrame | None = None

    def load_frame(self) -> pd.DataFrame:
        if self._frame is None:
            self._frame = self._loader.load()
        return self._frame

    def build_report(self) -> MbistFailureReport:
        frame = self.load_frame()
        mbist_value = frame["MBIST fail"].map(_number)
        selected = frame.loc[mbist_value == 1.0].copy()

        records = [_record(row) for _, row in selected.iterrows()]
        records.sort(key=lambda item: (item.lot, item.wafer, item.die_id))

        die_ids = {item.die_id for item in records}
        lots = sorted({item.lot for item in records})
        wafers = sorted({(item.lot, item.wafer) for item in records})
        sites = sorted({item.site for item in records})

        summary = MbistFailureSummary(
            source_file=self._loader.path.name,
            source_notice=SOURCE_NOTICE,
            mbist_failing_dies=len(die_ids),
            distinct_lots=len(lots),
            distinct_wafers=len(wafers),
            distinct_sites=len(sites),
            identified_failing_memories=0,
        )
        return MbistFailureReport(
            summary=summary,
            records=records,
            lots=_lot_counts(records),
        )


def _record(row: pd.Series) -> MbistFailureRecord:
    return MbistFailureRecord(
        die_id=_text(row["Die ID"]) or "(blank die id)",
        lot=_text(row["Lot"]) or "(blank lot)",
        wafer=_text(row["Wafer"]) or "(blank wafer)",
        site=_text(row["Site"]) or "(blank site)",
        x=_number(row["X"]),
        y=_number(row["Y"]),
        result=_text(row["Result"]) or "(blank result)",
        first_fail=_text(row["First fail"]) or "(no first-fail block)",
        blocks_failed=_text(row["Blocks failed"]) or "(blank)",
        mbist_time_ms=_text(row["MBIST time (ms)"]) or "(blank)",
        other_failing_blocks=_other_blocks(row),
        failing_memory=UNAVAILABLE,
        failure_address=UNAVAILABLE,
        failure_bit=UNAVAILABLE,
        fault_classification=UNAVAILABLE,
        memory_level_diagnostic=DIAGNOSTIC_ABSENT,
    )


def _lot_counts(records: list[MbistFailureRecord]) -> list[LotCount]:
    totals: dict[str, int] = {}
    for item in records:
        totals[item.lot] = totals.get(item.lot, 0) + 1
    total = len(records)
    rows = [
        LotCount(lot=lot, mbist_fail_count=count, share_percent=_percent(count, total))
        for lot, count in totals.items()
    ]
    rows.sort(key=lambda item: (-item.mbist_fail_count, item.lot))
    return rows
