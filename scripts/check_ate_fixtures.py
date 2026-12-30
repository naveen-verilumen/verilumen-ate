"""Reconcile fixture timings offline without opening the application's database."""
import asyncio
import os
from pathlib import Path
import sys

from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateIndex, CreateTable

if __name__ != "__main__":
    raise ImportError("Run this check in its own Python process")

os.environ.update(VERILUMEN_ENV="test", DATABASE_URL="sqlite+aiosqlite:///:memory:")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages"))
from verilumen_db import Base, init_db, engine, AsyncSessionLocal
from verilumen_db.catalog import AGENTS
from verilumen_db.records import record, save_bytes
from verilumen_db.timing import COLUMNS, parse_timing, commit_timing, summary
from verilumen_db.answers import database_answer


async def verify():
    tables = Base.metadata.sorted_tables
    for table in tables:
        str(CreateTable(table).compile(dialect=dialect()))
        for index in table.indexes:
            str(CreateIndex(index).compile(dialect=dialect()))
    print(f"PostgreSQL DDL compiled for {len(tables)} tables. No server contacted.")
    await init_db()
    for agent, block in [("dc_parametric", "dc_parametric"), ("mbist_optimizer", "mbist"), ("iddq_opt", "iddq")]:
        raw = dict(status="ok", block_id=block, baseline_ms=100, optimized_ms=83.2, saved_ms=16.8)
        await record(agent, "/api/tto/optimization", {}, raw, "demo")
        ans = await database_answer("Latest stored test time for "+agent.replace("_", " "), [agent])
        if ans["data"]["totals"]["saved_ms"] != 16.8 or ans["data"]["selected"]["kind"] != "demo":
            raise ValueError(f"{agent} demo pair mismatch")
        for invalid in (dict(saved_ms=99), dict(status="infeasible"), dict(optimized_ms=None)):
            rid = await record(agent, "fixture", {}, dict(raw, **invalid), "demo")
            if (await summary("model-"+rid))["totals"]:
                raise ValueError("Invalid timing pair counted")
    rows = [f"ABC,LOT-A,WFR-A,U1,1,{a},{a},25,10.125,measured" for a in AGENTS]
    content = ("\n".join([",".join(COLUMNS), *rows])+"\n").encode()
    dataset = await save_bytes("copilot", "serial.csv", content)
    for expected in (True, False):
        async with AsyncSessionLocal.begin() as db:
            cid, created = await commit_timing(db, parse_timing(content), dataset)
            if created != expected:
                raise ValueError("Unexpected import status")
    totals = (await summary(cid))["totals"]
    n = len(AGENTS)
    if totals != dict(slots=n, baseline_ms=25.0*n, optimized_ms=10.125*n, saved_ms=14.875*n, saved_pct=59.5):
        raise ValueError(f"Fixture mismatch {totals}")
    print("SQLite serial fixture and duplicate import passed", totals)
    await engine.dispose()


asyncio.run(verify())
