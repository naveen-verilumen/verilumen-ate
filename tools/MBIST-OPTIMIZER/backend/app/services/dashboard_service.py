import numpy as np

from app.core.config import SYNTHETIC_NOTICE
from app.data.checks import json_number
from app.data.loader import DatasetBundle
from app.data.schema import DIE_TIME_COLUMNS
from app.schemas import ChartPoint, ChartSpec, DashboardOverview, TimeQuantity
from app.services.quality_service import build_validation


def _chart(chart_id: str, title: str, unit: str, note: str, points: list[ChartPoint]) -> ChartSpec:
    return ChartSpec(id=chart_id, title=title, unit=unit, note=note, points=points)


def _ordered_counts(series, order: list[str] | None = None) -> list[ChartPoint]:
    counts = series.astype(str).value_counts()
    if order:
        names = [name for name in order if name in counts.index]
        names.extend(name for name in counts.index if name not in names)
    else:
        names = list(counts.sort_index().index)
    return [ChartPoint(name=name, value=float(counts[name])) for name in names]


def _march_time_chart(memories) -> ChartSpec:
    column = "march_ss_time_us"
    if column not in memories.columns or len(memories) == 0:
        return _chart(
            "march-ss-time",
            "March SS time",
            "memories",
            "Per-memory march_ss_time_us. This is not a die baseline and not a schedule.",
            [],
        )
    milliseconds = memories[column].astype(float) / 1000.0
    counts, edges = np.histogram(milliseconds.to_numpy(), bins=10)
    points: list[ChartPoint] = []
    for count, left, right in zip(counts, edges[:-1], edges[1:]):
        points.append(ChartPoint(name=f"{left:.3f}–{right:.3f}", value=float(count)))
    return ChartSpec(
        id="march-ss-time",
        title="March SS time",
        unit="memories",
        note="Histogram of per-memory march_ss_time_us, in milliseconds. Not a die baseline and not a schedule.",
        points=points,
        average=json_number(float(milliseconds.mean()), 3),
        median=json_number(float(milliseconds.median()), 3),
        maximum=json_number(float(milliseconds.max()), 3),
    )


def _capacity_histogram(values) -> list[ChartPoint]:
    counts, edges = np.histogram(values.to_numpy(), bins=8)
    points: list[ChartPoint] = []
    for count, left, right in zip(counts, edges[:-1], edges[1:]):
        points.append(ChartPoint(name=f"{int(left):,}–{int(right):,}", value=float(count)))
    return points


def build_overview(bundle: DatasetBundle) -> DashboardOverview:
    memories, dies, events = bundle.memories, bundle.dies, bundle.events
    validation = build_validation(bundle)
    serial_ms = float(memories["march_ss_time_us"].sum()) / 1000.0
    component_means = [(name, float(dies[name].mean())) for name in DIE_TIME_COLUMNS]
    return DashboardOverview(
        synthetic_notice=SYNTHETIC_NOTICE,
        memory_count=int(len(memories)),
        die_count=int(len(dies)),
        fault_event_count=int(len(events)),
        lot_count=int(dies["lot_id"].nunique()),
        wafer_count=int(dies["wafer_id"].nunique()),
        controller_count=int(memories["controller_id"].nunique()),
        validation_status=validation.status,
        validation_warnings=validation.warnings,
        validation_failures=validation.failures,
        attention=[item.name for item in validation.checks if item.status != "pass"],
        optimization_executed=False,
        time_quantities=[
            TimeQuantity(
                id="inventory-serial-march",
                label="Inventory March SS, serial sum",
                description=(
                    "Sum of memories.march_ss_time_us, converted from microseconds to milliseconds. "
                    "This is one memory after another, with no schedule applied."
                ),
                value=json_number(serial_ms, 3),
                unit="ms",
            ),
            TimeQuantity(
                id="die-mean-march",
                label="Die baseline March, mean",
                description=(
                    "Mean of die_results.t_march_ms. This column is formula-generated and is a "
                    "different quantity from the inventory March SS time."
                ),
                value=json_number(dies["t_march_ms"].mean(), 3),
                unit="ms",
            ),
            TimeQuantity(
                id="die-mean-total",
                label="Die baseline total, mean",
                description="Mean of t_total_baseline_ms, the sum of the four die-level components.",
                value=json_number(dies["t_total_baseline_ms"].mean(), 3),
                unit="ms",
            ),
        ],
        distributions=[
            _chart(
                "memory-type",
                "Memory type",
                "memories",
                "Instances in memories.csv.",
                _ordered_counts(memories["mem_type"], ["SRAM_SP", "SRAM_DP", "RF_2P", "ROM"]),
            ),
            _chart(
                "capacity",
                "Memory capacity",
                "memories",
                "Histogram of total_bits. Bin edges are computed from this file.",
                _capacity_histogram(memories["total_bits"]),
            ),
            _chart(
                "controller",
                "Controller assignment",
                "memories",
                "Memories per controller_id. This is the stored assignment, not a new grouping.",
                _ordered_counts(memories["controller_id"]),
            ),
            _chart(
                "lot",
                "Lot population",
                "dies",
                "Dies per lot_id.",
                _ordered_counts(dies["lot_id"]),
            ),
            _chart(
                "fault-type",
                "Fault type",
                "events",
                "Rows in fail_events.csv. These are fault events, not bitmaps.",
                [ChartPoint(name=str(name), value=float(count)) for name, count in events["fault_type"].value_counts().items()],
            ),
            _march_time_chart(memories),
            _chart(
                "die-time",
                "Die baseline time breakdown",
                "ms (mean)",
                "Mean of each formula-generated die-level component. Not inventory March SS time.",
                [ChartPoint(name=name, value=json_number(value, 3)) for name, value in component_means],
            ),
        ],
        limitations=[
            "All three tables are synthetic. None of these figures are ATE measurements.",
            "No schedule, March pruning, risk model, or repair optimization has been run.",
            "Inventory March SS time and die-level baseline time must stay in separate accounts.",
            "det_MarchSS is true on every fault event, so it cannot prove March SS coverage.",
            "No power cap or IR-drop limit is stored. None is invented here.",
        ],
    )
