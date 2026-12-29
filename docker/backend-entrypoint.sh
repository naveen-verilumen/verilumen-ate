#!/bin/sh
set -eu

if [ -n "${DATABASE_URL:-}" ] && echo "$DATABASE_URL" | grep -qi "^postgresql"; then
  echo "[entrypoint] Waiting for PostgreSQL..."
  python - <<'PY'
import asyncio, os, sys
from sqlalchemy.engine import make_url
import asyncpg

raw = os.environ["DATABASE_URL"]
url = make_url(raw)
host = url.host or "postgres"
port = url.port or 5432
user = url.username or "verilumen"
password = url.password or ""
database = url.database or "verilumen_ate"

async def wait():
    for attempt in range(1, 31):
        try:
            conn = await asyncpg.connect(host=host, port=port, user=user, password=password, database=database, timeout=3)
            await conn.close()
            print(f"[entrypoint] PostgreSQL reachable at {host}:{port}/{database}")
            return
        except Exception as exc:
            print(f"[entrypoint] Waiting for DB ({attempt}/30): {type(exc).__name__}")
            await asyncio.sleep(1.5)
    sys.exit("PostgreSQL did not become ready in time")

asyncio.run(wait())
PY
fi

echo "[entrypoint] Initializing & seeding database schema..."
python -m packages.verilumen_db.cli init
python -m packages.verilumen_db.cli seed

echo "[entrypoint] Starting Verilumen unified backend on ${VERILUMEN_BIND_HOST:-0.0.0.0}:8000..."
exec python -m uvicorn unified_backend:app --host "${VERILUMEN_BIND_HOST:-0.0.0.0}" --port 8000
