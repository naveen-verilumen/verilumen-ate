from __future__ import annotations

import math

import numpy as np
import pandas as pd

from app.core.config import SYNTHETIC_NOTICE
from app.data.checks import duplicate_die_memory, json_number
from app.data.loader import DatasetBundle
from app.data.schema import COLUMN_DESCRIPTIONS, DETECTION_COLUMNS, TABLE_DESCRIPTIONS
from app.schemas import (
    CategoryCount,
    ChartPoint,
    ChartSpec,
    ColumnInfo,
    DatasetSummary,
    FileOverview,
    KeyCheck,
    NumericSummary,
    TableSummary,
)
from app.services.quality_service import build_validation


def _safe(value: object) -> object:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def _numeric(series: pd.Series) -> NumericSummary | None:
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        return None
    clean = series.dropna().astype(float)
    if clean.empty:
        return None
    return NumericSummary(
        count=int(clean.shape[0]),
        mean=json_number(clean.mean(), 4),
        std=json_number(clean.std(ddof=1) if len(clean) > 1 else 0.0, 4),
        minimum=json_number(clean.min(), 4),
        median=json_number(clean.median(), 4),
        maximum=json_number(clean.max(), 4),
    )


def _categories(series: pd.Series, limit: int = 16) -> list[CategoryCount] | None:
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        return None
    if series.nunique(dropna=False) > limit:
        return None
    counts = series.astype(str).value_counts(dropna=False)
    return [CategoryCount(name=str(name), count=int(count)) for name, count in counts.items()]


def _columns(frame: pd.DataFrame) -> list[ColumnInfo]:
    info: list[ColumnInfo] = []
    for name in frame.columns:
        series = frame[name]
        info.append(
            ColumnInfo(
                name=str(name),
                dtype=str(series.dtype),
                missing=int(series.isna().sum()),
                unique=int(series.nunique(dropna=False)),
                description=COLUMN_DESCRIPTIONS.get(str(name), "No description is recorded for this column."),
                numeric=_numeric(series),
                categories=_categories(series),
            )
        )
    return info


def _points_from_counts(counts: pd.Series, order: list[str] | None = None) -> list[ChartPoint]:
    items = [(str(name), float(value)) for name, value in counts.items()]
    if order:
        rank = {name: index for index, name in enumerate(order)}
        items.sort(key=lambda item: (rank.get(item[0], len(order)), item[0]))
    return [ChartPoint(name=name, value=value) for name, value in items]


def _chart(chart_id: str, title: str, unit: str, note: str, points: list[ChartPoint]) -> ChartSpec:
    return ChartSpec(id=chart_id, title=title, unit=unit, note=note, points=points)


def _sample(frame: pd.DataFrame, rows: int = 5) -> list[dict[str, object]]:
    records = frame.head(rows).to_dict(orient="records")
    return [{str(key): _safe(value) for key, value in row.items()} for row in records]


def _file_overview(file_name: str, frame: pd.DataFrame) -> FileOverview:
    return FileOverview(
        file_name=file_name,
        row_count=int(len(frame)),
        column_count=int(frame.shape[1]),
        missing_cells=int(frame.isna().sum().sum()),
        duplicate_rows=int(frame.duplicated().sum()),
        description=TABLE_DESCRIPTIONS[file_name],
    )


def build_dataset_summary(bundle: DatasetBundle) -> DatasetSummary:
    validation = build_validation(bundle)
    return DatasetSummary(
        synthetic_notice=SYNTHETIC_NOTICE,
        validation_status=validation.status,
        files=[
            _file_overview("memories.csv", bundle.memories),
            _file_overview("die_results.csv", bundle.dies),
            _file_overview("fail_events.csv", bundle.events),
        ],
    )


def _memory_keys(memories: pd.DataFrame) -> list[KeyCheck]:
    dups = int(memories["mem_id"].duplicated().sum())
    return [
        KeyCheck(
            name="mem_id",
            status="pass" if dups == 0 else "fail",
            detail=f"{memories['mem_id'].nunique()} unique values, {dups} duplicates.",
        )
    ]


def _die_keys(dies: pd.DataFrame) -> list[KeyCheck]:
    die_dups = int(dies["die_id"].duplicated().sum())
    spatial = int(dies.duplicated(["wafer_id", "die_x", "die_y"]).sum())
    lot_spatial = int(dies.duplicated(["lot_id", "die_x", "die_y"]).sum())
    return [
        KeyCheck(
            name="die_id",
            status="pass" if die_dups == 0 else "fail",
            detail=f"{dies['die_id'].nunique()} unique values, {die_dups} duplicates.",
        ),
        KeyCheck(
            name="(wafer_id, die_x, die_y)",
            status="pass" if spatial == 0 else "fail",
            detail=f"{spatial} duplicate physical keys.",
        ),
        KeyCheck(
            name="(lot_id, die_x, die_y)",
            status="warn",
            detail=(
                f"{lot_spatial} extra rows share lot and coordinates. "
                "The same site repeats on each wafer of the lot, so this is not a primary key."
            ),
        ),
    ]


def _event_keys(bundle: DatasetBundle) -> list[KeyCheck]:
    events, dies, memories = bundle.events, bundle.dies, bundle.memories
    repeated_keys, repeated_rows, labels = duplicate_die_memory(events)
    orphan_dies = int((~events["die_id"].isin(set(dies["die_id"]))).sum())
    orphan_mems = int((~events["mem_id"].isin(set(memories["mem_id"]))).sum())
    return [
        KeyCheck(
            name="(die_id, mem_id)",
            status="warn" if repeated_keys else "pass",
            detail=(
                f"{repeated_keys} keys repeat ({repeated_rows} rows). Records are not merged. "
                + "; ".join(labels)
            ),
        ),
        KeyCheck(
            name="die_id → die_results.die_id",
            status="pass" if orphan_dies == 0 else "fail",
            detail=f"{orphan_dies} orphan event rows.",
        ),
        KeyCheck(
            name="mem_id → memories.mem_id",
            status="pass" if orphan_mems == 0 else "fail",
            detail=f"{orphan_mems} orphan event rows.",
        ),
    ]


def _memory_notes(memories: pd.DataFrame) -> list[str]:
    return [
        f"{int(memories['controller_id'].nunique())} distinct controller_id values.",
        f"Sum of total_bits is {int(memories['total_bits'].sum()):,}.",
        f"Serial sum of march_ss_time_us is {float(memories['march_ss_time_us'].sum()):,.2f} µs "
        f"({float(memories['march_ss_time_us'].sum()) / 1000:,.3f} ms).",
        "x_mm and y_mm are die floorplan coordinates. They do not join to die_x and die_y.",
    ]


def _die_notes(dies: pd.DataFrame) -> list[str]:
    wafer_sizes = dies.groupby("wafer_id").size()
    size_text = (
        f"Each of {dies['wafer_id'].nunique()} wafers has {int(wafer_sizes.iloc[0])} dies."
        if wafer_sizes.nunique() == 1
        else f"Dies per wafer take {wafer_sizes.nunique()} different values."
    )
    return [
        f"{dies['lot_id'].nunique()} lots and {dies['wafer_id'].nunique()} wafers.",
        size_text,
        "Baseline time columns are formula-generated. They are not measured tester times.",
        "repaired_rows and repaired_cols are die-level counts and are not a safe pre-test feature.",
    ]


def _event_notes(bundle: DatasetBundle) -> list[str]:
    events = bundle.events
    true_ss = int(events["det_MarchSS"].sum())
    return [
        f"det_MarchSS is true on {true_ss} of {len(events)} rows.",
        "Rows are fault events. They are not fail bitmaps, failing addresses, or March element traces.",
        "March RAW does not appear in fault_type.",
        "Retention and Vmin-corner die labels do not always have a matching event row.",
    ]


def _memory_distributions(memories: pd.DataFrame) -> list[ChartSpec]:
    return [
        _chart(
            "mem-type",
            "Memory type",
            "memories",
            "Count of memory instances by mem_type.",
            _points_from_counts(memories["mem_type"].value_counts(), ["SRAM_SP", "SRAM_DP", "RF_2P", "ROM"]),
        ),
        _chart(
            "bitcell",
            "Bitcell",
            "memories",
            "Count of memory instances by bitcell.",
            _points_from_counts(memories["bitcell"].value_counts()),
        ),
        _chart(
            "power-domain",
            "Power domain",
            "memories",
            "Inventory membership. No power limit is stored per domain.",
            _points_from_counts(memories["power_domain"].value_counts().sort_index()),
        ),
        _chart(
            "clock",
            "Test clock",
            "memories",
            "test_clock_mhz value counts.",
            _points_from_counts(memories["test_clock_mhz"].value_counts().sort_index()),
        ),
    ]


def _die_distributions(dies: pd.DataFrame) -> list[ChartSpec]:
    return [
        _chart(
            "final-bin",
            "Final bin",
            "dies",
            "Exclusive final_bin. Concurrent failure flags are not visible here.",
            _points_from_counts(dies["final_bin"].value_counts()),
        ),
        _chart(
            "lot",
            "Dies per lot",
            "dies",
            "Computed from lot_id.",
            _points_from_counts(dies["lot_id"].value_counts().sort_index()),
        ),
    ]


def _event_distributions(events: pd.DataFrame) -> list[ChartSpec]:
    detection = []
    for column, label in DETECTION_COLUMNS:
        detection.append(ChartPoint(name=label, value=round(float(events[column].mean()) * 100, 2)))
    return [
        _chart(
            "fault-type",
            "Fault type",
            "events",
            "Event rows by fault_type. This is not a bitmap.",
            _points_from_counts(events["fault_type"].value_counts()),
        ),
        _chart(
            "detection",
            "Detection flag rate",
            "percent of events",
            "Share of event rows with each detection flag true. March SS is forced true in the generator.",
            detection,
        ),
        _chart(
            "cheapest",
            "Cheapest detecting algorithm",
            "events",
            "Value counts of cheapest_detecting_algo. This is not a pruning recommendation.",
            _points_from_counts(events["cheapest_detecting_algo"].value_counts()),
        ),
    ]


def build_table_summary(bundle: DatasetBundle, file_name: str) -> TableSummary:
    frame = bundle.frame(file_name)
    keys = {
        "memories.csv": _memory_keys,
        "die_results.csv": _die_keys,
        "fail_events.csv": lambda _frame: _event_keys(bundle),
    }[file_name]
    notes = {
        "memories.csv": _memory_notes,
        "die_results.csv": _die_notes,
        "fail_events.csv": lambda _frame: _event_notes(bundle),
    }[file_name]
    distributions = {
        "memories.csv": _memory_distributions,
        "die_results.csv": _die_distributions,
        "fail_events.csv": _event_distributions,
    }[file_name]
    key_frame = frame if file_name != "fail_events.csv" else frame
    return TableSummary(
        file_name=file_name,
        description=TABLE_DESCRIPTIONS[file_name],
        synthetic_notice=SYNTHETIC_NOTICE,
        row_count=int(len(frame)),
        column_count=int(frame.shape[1]),
        missing_cells=int(frame.isna().sum().sum()),
        duplicate_rows=int(frame.duplicated().sum()),
        columns=_columns(frame),
        distributions=distributions(key_frame),
        keys=keys(key_frame),
        notes=notes(key_frame),
        sample_rows=_sample(frame),
    )
