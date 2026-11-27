"""
CLI helpers for local DB bootstrap.

  python -m packages.verilumen_db.cli init
  python -m packages.verilumen_db.cli seed
  python -m packages.verilumen_db.cli reseed
"""

from __future__ import annotations

import argparse
import asyncio
import sys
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Verilumen ATE DB bootstrap")
    parser.add_argument("command", choices=("init", "seed", "reseed"))
    args = parser.parse_args()
    if args.command == "init":
        asyncio.run(_init())
    elif args.command == "seed":
        asyncio.run(_seed(force=False))
    else:
        asyncio.run(_seed(force=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
