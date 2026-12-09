"""
CLI helpers for local DB bootstrap.

  python -m packages.verilumen_db.cli init
  python -m packages.verilumen_db.cli seed
  python -m packages.verilumen_db.cli reseed
  python -m packages.verilumen_db.cli backup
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Verilumen ATE DB bootstrap")
    parser.add_argument("command", choices=("init", "seed", "reseed", "backup"))
    parser.add_argument("--out", help="Destination .db path for `backup`", default=None)
    args = parser.parse_args()
    if args.command == "init":
        asyncio.run(_init())
    elif args.command == "seed":
        asyncio.run(_seed(force=False))
    elif args.command == "reseed":
        asyncio.run(_seed(force=True))
    else:
        _backup(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
