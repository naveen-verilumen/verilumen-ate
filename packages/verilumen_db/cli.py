"""
CLI helpers for local DB bootstrap & inspection.

  python -m packages.verilumen_db.cli init
  python -m packages.verilumen_db.cli seed
  python -m packages.verilumen_db.cli reseed
  python -m packages.verilumen_db.cli backup
  python -m packages.verilumen_db.cli status
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow `python -m packages.verilumen_db.cli` from repo root
_PACKAGES = Path(__file__).resolve().parent.parent
if str(_PACKAGES) not in sys.path:
    sys.path.insert(0, str(_PACKAGES))


async def _init() -> None:
    from verilumen_db.session import init_db

    await init_db()
    print("OK: tables created (idempotent).")


async def _seed(*, force: bool = False) -> None:
    from sqlalchemy import delete

    from verilumen_db.models import (
        Die,
        DTLRecommendation,
        EquipmentAsset,
        EquipmentHealthHistory,
        KPIDefinition,
        KPIMeasurement,
        Lot,
        Site,
        Tester,
        TestFloorEvent,
        User,
        Wafer,
    )
    from verilumen_db.seed import seed_database_if_empty
    from verilumen_db.session import AsyncSessionLocal, init_db

    await init_db()
    async with AsyncSessionLocal() as session:
        if force:
            app_env = (os.environ.get("VERILUMEN_ENV") or os.environ.get("APP_ENV") or "development").strip().lower()
            if app_env in ("production", "prod", "staging") and os.environ.get("VERILUMEN_ALLOW_PROD_RESEED") != "1":
                raise RuntimeError(
                    "Refusing destructive reseed while VERILUMEN_ENV is production/staging. "
                    "Set VERILUMEN_ALLOW_PROD_RESEED=1 only for a verified non-customer staging DB."
                )
            # Dev-only wipe of seedable demo tables (preserves shmoo/retest agent outputs).
            for model in (
                Die,
                Wafer,
                Lot,
                KPIMeasurement,
                KPIDefinition,
                DTLRecommendation,
                TestFloorEvent,
                EquipmentHealthHistory,
                EquipmentAsset,
                Tester,
                User,
                Site,
            ):
                await session.execute(delete(model))
            await session.commit()
            print("Wiped seedable demo tables.")
        await seed_database_if_empty(session)
    print("OK: seed complete.")


def _backup(dest: str | None) -> None:
    from verilumen_db.session import DEFAULT_SQLITE_PATH, IS_SQLITE

    if not IS_SQLITE:
        raise RuntimeError(
            "SQLite online backup only applies when DATABASE_URL points to SQLite. "
            "For PostgreSQL, use `pg_dump --format=custom`."
        )
    src_path = Path(DEFAULT_SQLITE_PATH)
    if not src_path.is_file():
        raise FileNotFoundError(f"SQLite database not found: {src_path}")
    if dest:
        out_path = Path(dest).resolve()
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
        out_path = src_path.parent / "backups" / f"verilumen_ate_{ts}.db"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(src_path)) as src_conn, sqlite3.connect(str(out_path)) as dst_conn:
        src_conn.backup(dst_conn)
    print(f"OK: SQLite online WAL backup written to {out_path}")


def _status(agent_filter: str | None = None) -> None:
    from sqlalchemy import func, select
    from verilumen_db.ledger_models import Artifact, Chunk, Comparison, Dataset, Execution, RunFile, RunScope, Timing
    from verilumen_db.models import Die, DTLRecommendation, KPIDefinition, Lot, TestFloorEvent, Wafer
    from verilumen_db.records import catalog_summary, runs_for
    from verilumen_db.session import AsyncSessionLocal, mask_database_url, init_db
    from verilumen_db.timing import summary

    async def _gather() -> None:
        await init_db()
        print(f"Database URL: {mask_database_url()}")
        async with AsyncSessionLocal() as db:
            tables = (
                ("sites/lots/wafers", await db.scalar(select(func.count(Wafer.wafer_id)))),
                ("dies", await db.scalar(select(func.count(Die.die_uid)))),
                ("kpis", await db.scalar(select(func.count(KPIDefinition.kpi_id)))),
                ("dtl_recommendations", await db.scalar(select(func.count(DTLRecommendation.limit_id)))),
                ("test_floor_events", await db.scalar(select(func.count(TestFloorEvent.event_id)))),
                ("ate_artifacts", await db.scalar(select(func.count(Artifact.sha256)))),
                ("ate_artifact_chunks", await db.scalar(select(func.count(Chunk.sha256)))),
                ("ate_datasets", await db.scalar(select(func.count(Dataset.id)))),
                ("ate_executions", await db.scalar(select(func.count(Execution.id)))),
                ("ate_execution_files", await db.scalar(select(func.count(RunFile.run_id)))),
                ("ate_run_scopes", await db.scalar(select(func.count(RunScope.run_id)))),
                ("ate_comparisons", await db.scalar(select(func.count(Comparison.id)))),
                ("ate_timings", await db.scalar(select(func.count(Timing.comparison_id)))),
            )
            print("\n=== Table Counts ===")
            for name, cnt in tables:
                print(f"  {name:<22} {cnt}")

            from verilumen_db.crud import verified_fpy
            wafers = (await db.execute(select(Wafer.wafer_id, Wafer.lot_id, Wafer.tested_dies, Wafer.pass_dies, Wafer.fail_dies, Wafer.fpy_pct, Wafer.final_yield_pct))).all()
            if wafers:
                print("\n=== Wafers ===")
                for w in wafers:
                    fpy = verified_fpy(w)
                    fpy_label = f"{fpy}%" if fpy is not None else "unavailable"
                    print(f"  {w.wafer_id} ({w.lot_id}): tested={w.tested_dies}, pass={w.pass_dies}, fail={w.fail_dies}, FPY={fpy_label}, yield={w.final_yield_pct}%")

        print("\n=== Agent Catalog & Saved Runs ===")
        for row in await catalog_summary():
            if agent_filter and row["agent"] != agent_filter:
                continue
            print(f"  {row['agent']:<20} inputs={row['inputs']:<3} outputs={row['outputs']:<3} runs={row['runs']:<3} latest={row['latest']}")
            if row["runs"]:
                latest = (await runs_for(row["agent"], limit=1))[0]
                sample_keys = [f"{k}={latest['outputs'][k]}" for k in list(latest["outputs"])[:4]]
                print(f"    -> latest run {latest['id'][:10]} ({latest['origin']} · {latest['action']}): {', '.join(sample_keys)}")

        tto = await summary()
        if tto.get("choices"):
            print(f"\n=== Paired Timing Comparisons ({len(tto['choices'])}) ===")
            for ch in tto["choices"][:6]:
                print(f"  {ch['id'][:22]:<22} kind={ch['kind']:<9} label={ch['label']}")
            if tto.get("totals"):
                t = tto["totals"]
                print(f"  Selected totals: {t['baseline_ms']} ms -> {t['optimized_ms']} ms (saved {t['saved_ms']} ms / {t['saved_pct']}%, slots={t['slots']})")

    asyncio.run(_gather())


def main() -> int:
    parser = argparse.ArgumentParser(description="Verilumen ATE DB bootstrap")
    parser.add_argument("command", choices=("init", "seed", "reseed", "backup", "status"))
    parser.add_argument("--out", help="Destination .db path for `backup`", default=None)
    parser.add_argument("--agent", help="Optional agent filter for `status`", default=None)
    args = parser.parse_args()
    if args.command == "init":
        asyncio.run(_init())
    elif args.command == "seed":
        asyncio.run(_seed(force=False))
    elif args.command == "reseed":
        asyncio.run(_seed(force=True))
    elif args.command == "status":
        _status(args.agent)
    else:
        _backup(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
