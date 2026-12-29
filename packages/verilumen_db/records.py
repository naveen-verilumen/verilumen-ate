"""Shared reads and immutable analysis snapshots. No chat messages or authentication data."""
import asyncio
import json
import math
from pathlib import Path
import re
import tempfile

from sqlalchemy import distinct, func, select
from .catalog import AGENTS, ingest, identity, insert_once
from .ledger_models import Artifact, Dataset, Execution, RunFile
from .session import AsyncSessionLocal
from .timing import model_pair
from .scopes import index_run, run_scope
from .ledger_models import RunScope

PRIVATE = re.compile(r"token|secret|password|credential|api.?key|authorization|cookie|prompt|chat.history", re.I)


def safe(obj):
    if isinstance(obj, dict):
        return {k: safe(v) for k, v in obj.items() if not PRIVATE.search(k)}
    if isinstance(obj, list):
        return [safe(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, str) and re.search(r"(?i)(?:bearer\s+\S+|sk-[\w-]{12,}|(?:password|api.key|token|secret)\s*[=:]\s*\S+)", obj):
        return "[redacted]"
    return obj


def metrics(obj, prefix="", depth=0):
    if depth > 5 or not isinstance(obj, dict):
        return
    for key, value in obj.items():
        if not re.fullmatch(r"[a-zA-Z_][\w-]{0,60}", key) or PRIVATE.search(key):
            continue
        name = prefix + key
        if type(value) in (float, int, bool):
            yield name, value
        elif isinstance(value, dict):
            yield from metrics(value, name+".", depth+1)
        elif isinstance(value, list):
            yield name+"_count", len(value)
        elif isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", value):
            if key in ("session_id", "analysis_session_id", "model", "model_version", "decision", "status", "algorithm",
                       "action", "ml_recommendation", "result", "classification", "die_id"):
                yield name, value


async def save_bytes(agent, name, content, origin="upload", role="input", transaction=None):
    name = Path(name.replace("\\", "/")).name
    if not name or len(name) > 160 or re.search(r"[\x00-\x1f\x7f]", name):
        raise ValueError("Invalid filename")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / ("payload" + Path(name).suffix.lower())
        await asyncio.to_thread(path.write_bytes, content)
        return await ingest(agent, path, f"{origin}/{role}/{name}", origin, role, verify=True,
                            transaction=transaction)


async def record(agent, action, inputs, output, origin, datasets=()):
    if agent not in AGENTS or not isinstance(output, dict) or output.get("error"):
        raise ValueError("Expected a successful agent result")
    inputs, output = safe(inputs), safe(output)
    dataset_ids = sorted(set(datasets))
    rid = identity(agent, action, inputs, output, origin, dataset_ids)
    values = dict(metrics(output))
    async with AsyncSessionLocal() as db:
        existing = await db.get(Execution, rid)
        if existing:
            await model_pair(db, rid, agent, values, origin, output)
            await db.commit()
    if existing:
        if agent in ("yield", "retest"):
            await index_run(rid)
        return rid
    scope = run_scope(inputs, output)
    encoded = json.dumps(output, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    out = await save_bytes(agent, "result.json", encoded, origin, "output")
    if len(json.dumps(inputs)) > 16384:
        dataset_ids.append(await save_bytes(agent, "request.json", json.dumps(inputs).encode(), origin))
        inputs = dict(metrics(inputs))
    async with AsyncSessionLocal.begin() as db:
        if await insert_once(db, Execution, id=rid, agent=agent, action=action[:200], origin=origin,
                             inputs=inputs, outputs=values, **scope):
            for key in set(dataset_ids):
                db.add(RunFile(run_id=rid, dataset_id=key, role="input"))
            db.add(RunFile(run_id=rid, dataset_id=out, role="output"))
            await model_pair(db, rid, agent, values, origin, output)
    if agent in ("yield", "retest"):
        await index_run(rid)
    return rid


async def catalog_summary():
    async with AsyncSessionLocal() as db:
        rows = await db.execute(select(Dataset.agent, Dataset.role, func.count(distinct(Dataset.sha256)))
                                .group_by(Dataset.agent, Dataset.role))
        counts = {(a, r): n for a, r, n in rows}
        runs = await db.execute(select(Execution.agent, func.count(), func.max(Execution.created_at))
                                .group_by(Execution.agent))
        last = {a: (n, at.isoformat()) for a, n, at in runs}
        ranked = select(Execution.id, func.row_number().over(partition_by=Execution.agent,
                       order_by=(Execution.created_at.desc(), Execution.id)).label("position")).subquery()
        latest = {r.agent: r for r in await db.scalars(select(Execution).join(ranked, ranked.c.id==Execution.id)
                  .where(ranked.c.position == 1))}
        return [dict(agent=a, origin=latest[a].origin if a in latest else None,
                     latest_id=latest[a].id if a in latest else None,
                     lot_id=latest[a].lot_id if a in latest else None,
                     wafer_id=latest[a].wafer_id if a in latest else None, inputs=counts.get((a, "input"), 0), outputs=counts.get((a, "output"), 0),
                     runs=last.get(a, (0, None))[0], latest=last.get(a, (0, None))[1]) for a in AGENTS]


async def datasets_for(agent, offset=0, limit=100):
    async with AsyncSessionLocal() as db:
        rows = await db.execute(select(Dataset, Artifact).join(Artifact).where(
            Dataset.agent == agent).order_by(Dataset.imported_at.desc(), Dataset.id).offset(offset).limit(limit))
        return [dict(id=d.id, name=Path(d.source).name, origin=d.origin, role=d.role,
                     sha256=d.sha256, size_bytes=a.size_bytes, profile=a.profile) for d, a in rows]


def reportable(run):
    # The Shmoo ROI calculator assumes a fixed pattern reduction.
    # Keep it in the original file, outside the metrics used by Copilot.
    if run.agent == "shmoo":
        return {k: v for k, v in run.outputs.items() if not k.startswith("optimizations.")}
    return run.outputs


async def runs_for(agent, lot_id=None, wafer_id=None, limit=10, run_id=None):
    stmt = select(Execution).where(Execution.agent == agent)
    for value, col in ((lot_id, Execution.lot_id), (wafer_id, Execution.wafer_id), (run_id, Execution.id)):
        if value:
            stmt = stmt.where(col == value)
    async with AsyncSessionLocal() as db:
        runs = list(await db.scalars(stmt.order_by(Execution.created_at.desc(), Execution.id).limit(limit)))
        subset_results = []
        if (lot_id or wafer_id) and agent in ("yield", "retest"):
            slices = select(Execution, RunScope).join(RunScope).where(Execution.agent == agent,
                RunScope.wafer_id == (wafer_id or ""))
            if lot_id:
                slices = slices.where(RunScope.lot_id == lot_id)
            if run_id:
                slices = slices.where(Execution.id == run_id)
            rows = (await db.execute(slices.order_by(Execution.created_at.desc(), Execution.id)
                                     .limit(limit))).all()
            if not lot_id and not run_id and any(x.lot_id for _, x in rows):
                return []  # wafer identifiers can repeat across lots
            subset_results = [dict(id=r.id, agent=r.agent, action=r.action, origin=r.origin, inputs={},
                         outputs=x.outputs, lot_id=x.lot_id or None, wafer_id=x.wafer_id or None,
                         created_at=r.created_at.isoformat(), files=[], subset=True) for r, x in rows]
        files = list(await db.scalars(select(RunFile).where(RunFile.run_id.in_([r.id for r in runs]))))
        results = [dict(id=r.id, agent=r.agent, action=r.action, origin=r.origin, inputs=r.inputs,
                     outputs=reportable(r), lot_id=r.lot_id, wafer_id=r.wafer_id, created_at=r.created_at.isoformat(),
                     files=[dict(role=f.role, id=f.dataset_id) for f in files if f.run_id == r.id]) for r in runs]
        return sorted(results + subset_results, key=lambda row: row["created_at"], reverse=True)[:limit]
