"""Index only provable subsets of existing runs. Never assign synthetic lot IDs."""
import asyncio
import csv
import io
import re
from collections import defaultdict

from sqlalchemy import select
from .catalog import insert_once, stream_file
from .ledger_models import Dataset, Execution, RunFile, RunScope, Timing
from .session import AsyncSessionLocal, init_db, engine
from .timing import totals


def valid(value):
    return (isinstance(value, str) and value.lower() not in {"all", "unknown", "none", "na", "null"}
            and re.fullmatch(r"[A-Za-z0-9_][\w.-]{0,63}", value, re.ASCII))


def run_scope(inputs, output):
    result = {}
    for key in ("lot_id", "wafer_id"):
        candidates = {obj.get(key) for obj in (inputs, output, output.get("meta"))
                      if isinstance(obj, dict) and valid(obj.get(key))}
        if len(candidates) > 1:
            return {}
        if candidates:
            result[key] = candidates.pop()
    if isinstance(output.get("records"), list):
        for key in ("lot_id", "wafer_id"):
            ids = {str(v) for row in output["records"] if isinstance(row, dict)
                   for k,v in row.items() if k.lower() == key and valid(v)}
            if len(ids) > 1 or (ids and key in result and result[key] not in ids):
                result.pop(key, None)
    return result


def yield_groups(file):
    groups = defaultdict(dict)
    for row in csv.DictReader(file, strict=True):
        if (row.get("record_status") != "VALID" or row.get("abort_flag") != "false"
                or row.get("part_class") != "PRODUCTION" or row.get("is_first_attempt") != "true"
                or row.get("attempt_number") != "1" or row.get("pass_fail") not in {"PASS", "FAIL"}):
            continue
        lot, wafer, die = (row.get(k) for k in ("lot_id", "wafer_id", "die_id"))
        if not all(map(valid, (lot, wafer, die))):
            return {}
        for key in ((lot, wafer), (lot, "")):
            if (wafer, die) in groups[key]:
                return {}  # ambiguous repeated die or multiple steps
            groups[key][wafer, die] = row["pass_fail"] == "PASS"
    return {key: dict(first_attempt_dies=len(rows), passed=sum(rows.values()),
                      failed=len(rows)-sum(rows.values()), fpy_pct=round(100*sum(rows.values())/len(rows), 4))
            for key, rows in groups.items()}


async def index_run(rid):
    async with AsyncSessionLocal() as db:
        run = await db.get(Execution, rid)
        if not run or run.wafer_id or run.action == "serial_test":
            return 0
        if run.agent == "retest":
            by_wafer = defaultdict(list)
            for unit, a, b in await db.execute(select(Timing.unit_id, Timing.baseline_ns, Timing.optimized_ns)
                    .where(Timing.run_id == rid, Timing.block == "retest_batch")):
                wafer, sep, _ = unit.partition("/")
                if not sep or not valid(wafer):
                    return 0
                by_wafer[run.lot_id or "", wafer].append((a, b))
            groups = {key: totals(sum(a for a, b in rows), sum(b for a, b in rows), len(rows))
                      for key, rows in by_wafer.items()}
        elif run.agent == "yield" and run.action.endswith("/dashboard") and not run.lot_id:
            ids = list(await db.scalars(select(Dataset.id).join(RunFile).where(
                RunFile.run_id == rid, RunFile.role == "input", Dataset.agent == "yield",
                Dataset.source.endswith("/die_attempts.csv", autoescape=True))))
            if len(ids) != 1:
                return 0
        else:
            return 0
    if run.agent == "yield":
        buf = io.BytesIO()
        async for chunk in stream_file(ids[0]):
            buf.write(chunk)
            if buf.tell() > 16*1024*1024:
                return 0
        buf.seek(0)
        groups = await asyncio.to_thread(yield_groups, io.TextIOWrapper(buf, encoding="utf-8-sig", newline=""))
    count = 0
    async with AsyncSessionLocal.begin() as db:
        for (lot, wafer), values in groups.items():
            count += int(await insert_once(db, RunScope, run_id=rid, lot_id=lot, wafer_id=wafer, outputs=values))
    return count


async def rebuild():
    await init_db()
    async with AsyncSessionLocal() as db:
        ids = list(await db.scalars(select(Execution.id).where(Execution.agent.in_(("yield", "retest")))))
    print("Verified subsets added:", sum([await index_run(rid) for rid in ids]))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(rebuild())
