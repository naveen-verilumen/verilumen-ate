"""Hub API for typed dataset and tester timing access."""
import asyncio
from pathlib import Path
from urllib.parse import quote
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from .catalog import AGENTS, TYPES, stream_file
from .ledger_models import Artifact, Dataset
from .records import catalog_summary, datasets_for, runs_for, save_bytes
from .session import AsyncSessionLocal
from .timing import commit_timing, parse_timing, summary

router = APIRouter(prefix="/api/evidence")


def check_agent(agent):
    if agent not in (*AGENTS, "copilot"):
        raise HTTPException(404, "Unknown ATE agent")
    return agent


@router.get("/agents")
async def agents():
    return await catalog_summary()


@router.get("/datasets/{agent}")
async def datasets(agent: str, offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200)):
    return await datasets_for(check_agent(agent), offset, limit)


@router.get("/runs/{agent}")
async def runs(agent: str, lot_id: str | None = None, wafer_id: str | None = None, run_id: str | None = None):
    return await runs_for(check_agent(agent), lot_id, wafer_id, run_id=run_id)


@router.get("/files/{dataset_id}")
async def read_file(dataset_id: str):
    async with AsyncSessionLocal() as db:
        dataset = await db.get(Dataset, dataset_id)
        if dataset is None:
            raise HTTPException(404, "Unknown dataset")
        info = await db.get(Artifact, dataset.sha256)
        ext = Path(dataset.source).suffix.lower()
        name = Path(dataset.source).name if ext in TYPES else dataset_id + ".bin"
        return StreamingResponse(stream_file(dataset_id), media_type="application/octet-stream",
                                 headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(name, safe=""),
                                          "Cache-Control": "private, no-store", "ETag": f'"{dataset.sha256}"',
                                          "Content-Length": str(info.size_bytes), "X-Content-Type-Options": "nosniff"})


@router.get("/tto")
async def tto(comparison_id: str | None = None, lot_id: str | None = None, wafer_id: str | None = None):
    return await summary(comparison_id, lot_id=lot_id, wafer_id=wafer_id)


@router.get("/inspect")
async def inspect_file(dataset_id: str | None = None, filename: str | None = None, agent: str | None = None):
    from .file_inspector import inspect_dataset
    if not dataset_id and not filename:
        raise HTTPException(422, "Provide dataset_id or filename")
    result = await inspect_dataset(dataset_id=dataset_id, filename=filename, agent=agent)
    if result is None:
        raise HTTPException(404, "No matching file found in evidence catalog")
    return result


@router.post("/tto")
async def import_timing(file: UploadFile = File(...)):
    data = await file.read(12_000_001)
    if len(data) > 12_000_000:
        raise HTTPException(413, "Timing CSV exceeds 12 MB")
    try:
        parsed = await asyncio.to_thread(parse_timing, data)
        async with AsyncSessionLocal.begin() as db:
            key = await save_bytes("test_time", "serial-events.csv", data, "upload", transaction=db)
            cid, created = await commit_timing(db, parsed, key)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return {"id": cid, "created": created, "dataset_id": key}
