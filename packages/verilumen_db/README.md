# verilumen_db — Dual-Mode Relational Core

Dialect-agnostic SQLAlchemy 2.0 models powering the ATE dashboard backend.

| Mode | Engine | How to enable |
|------|--------|---------------|
| Local / Electron | SQLite 3.45+ WAL | Default (`verilumen_ate.db` at repo root) |
| Demo / mock | In-memory SQLite | `DATABASE_URL=sqlite+aiosqlite:///:memory:` |
| Cloud | PostgreSQL 16 + asyncpg | `DATABASE_URL=postgresql+asyncpg://...` |

## Init / migrate / seed

Schema is created idempotently via `Base.metadata.create_all` (no Alembic required for v1).

```powershell
cd C:\Users\navee\ate-app-main
pip install sqlalchemy aiosqlite
# Optional: copy .env.example → .env and set DATABASE_URL

$env:PYTHONPATH = "packages"
python -m verilumen_db init     # create tables
python -m verilumen_db seed     # seed if empty
python -m verilumen_db reseed   # wipe seedable demo rows + reseed (DEV ONLY - blocked in production)
python -m verilumen_db backup   # safe online SQLite WAL backup into backups/
```

Or just start the ATE backend — it calls `init_db()` + `seed_database_if_empty()` on lifespan:

```powershell
cd tools\ate_frontend
python ate_backend.py
```

Inspect locally with [DB Browser for SQLite](https://sqlitebrowser.org/) → open `verilumen_ate.db`.

## Package layout

| File | Role |
|------|------|
| `models.py` | Declarative tables (sites → lots → wafers → dies, KPIs, agents, artifacts) |
| `session.py` | Async engine, WAL pragmas, `get_db`, `init_db` |
| `crud.py` | Dashboard query helpers |
| `seed.py` | Idempotent demo data (wafer map, KPIs, DTL, events) |
| `cli.py` | Init / seed / reseed entrypoint |
| `../migrations/` | Optional plain-SQL snapshot for fresher onboarding |

## Architecture mapping

Matches `database_architecture_and_workflows_19-11.md`: sites, testers, lots, wafers, dies, KPI definitions/measurements, DTL, retest decisions, shmoo sessions, STIL runs, yield runs, test-floor events, equipment, ML models, file artifacts.

## Production & Security Controls

- **PostgreSQL + TLS required in production:** Set `VERILUMEN_ENV=production` and `DATABASE_URL=postgresql+asyncpg://app_rw:***@db.internal:5432/verilumen_ate?ssl=require`. When `VERILUMEN_ENV=production`, `session.py` rejects Postgres URLs missing `ssl`/`sslmode`. Do **not** rely on SQLite WAL across multi-host servers.
- **Least-privilege DB roles:** Use separate Postgres roles — `verilumen_migrator` (DDL only during release migrations), `verilumen_app` (`SELECT/INSERT/UPDATE/DELETE` on application tables, no DDL), and `verilumen_ro` (analytics/BI read-only).
- **Destructive reseed protection:** Both `ate_backend.py` (`VERILUMEN_RESEED=1`) and `verilumen_db.cli reseed` refuse to wipe demo tables when `VERILUMEN_ENV` is `production` or `staging`.
- **Safe backups:** Use `python -m verilumen_db backup` for WAL-safe SQLite snapshots (do not copy `.db` raw while WAL is active without checkpoint/backup) and automated encrypted `pg_dump` / cloud snapshots in production; keep `backups/` outside Git (`*.db` is gitignored).
- **Never commit data or credentials:** `.env`, `*.db`, `*.db-wal`, `*.db-shm` are blocked by `.gitignore` and `scripts/pre_push_check.py`. Secrets stay in env vars or Windows Credential Manager (`verilumen_secrets.py`), not in the DB.
- **Credential masking:** Always format connection strings in logs via `mask_database_url()`.
