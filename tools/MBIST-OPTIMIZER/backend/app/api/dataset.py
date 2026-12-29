import math

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException

from app.api.health import get_repository
from app.core.errors import DatasetLoadError
from app.data.loader import DatasetRepository
from app.schemas import DatasetSummary, MemoryInventoryRecord, TableSummary, ValidationReport
from app.services.quality_service import build_validation
from app.services.summary_service import build_dataset_summary, build_table_summary

router = APIRouter(prefix="/dataset", tags=["dataset"])


def _bundle(repository: DatasetRepository):
    try:
        return repository.get()
    except DatasetLoadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/summary", response_model=DatasetSummary)
def dataset_summary(repository: DatasetRepository = Depends(get_repository)) -> DatasetSummary:
    return build_dataset_summary(_bundle(repository))


@router.get("/validation", response_model=ValidationReport)
def dataset_validation(repository: DatasetRepository = Depends(get_repository)) -> ValidationReport:
    return build_validation(_bundle(repository))


def _optional_text(value: object) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    text = str(value).strip()
    return text or None


def _optional_int(value: object) -> int | None:
    number = _optional_float(value)
    if number is None or not number.is_integer():
        return None
    return int(number)


def _optional_float(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def memory_inventory_records(frame: pd.DataFrame) -> list[MemoryInventoryRecord]:
    """Project the loaded memories frame. Duplicate mem_id values keep the first row."""
    records: list[MemoryInventoryRecord] = []
    seen: set[str] = set()
    for row in frame.itertuples(index=False):
        mem_id = _optional_text(getattr(row, "mem_id", None))
        if mem_id is None or mem_id in seen:
            continue
        seen.add(mem_id)
        records.append(
            MemoryInventoryRecord(
                mem_id=mem_id,
                mem_type=_optional_text(getattr(row, "mem_type", None)),
                words=_optional_int(getattr(row, "words", None)),
                width_bits=_optional_int(getattr(row, "width_bits", None)),
                ports=_optional_int(getattr(row, "ports", None)),
                test_clock_mhz=_optional_float(getattr(row, "test_clock_mhz", None)),
            )
        )
    records.sort(key=lambda item: item.mem_id)
    return records


@router.get("/memories", response_model=list[MemoryInventoryRecord])
def memory_inventory(repository: DatasetRepository = Depends(get_repository)) -> list[MemoryInventoryRecord]:
    return memory_inventory_records(_bundle(repository).memories)


@router.get("/memories/summary", response_model=TableSummary)
def memories_summary(repository: DatasetRepository = Depends(get_repository)) -> TableSummary:
    return build_table_summary(_bundle(repository), "memories.csv")


@router.get("/dies/summary", response_model=TableSummary)
def dies_summary(repository: DatasetRepository = Depends(get_repository)) -> TableSummary:
    return build_table_summary(_bundle(repository), "die_results.csv")


@router.get("/fault-events/summary", response_model=TableSummary)
def fault_events_summary(repository: DatasetRepository = Depends(get_repository)) -> TableSummary:
    return build_table_summary(_bundle(repository), "fail_events.csv")
