"""
Database Engine & Async Session Factory
---------------------------------------
Supports SQLite 3.45+ (WAL mode) locally and PostgreSQL 16 in Cloud.
"""

from __future__ import annotations
import os
from pathlib import Path
from typing import AsyncGenerator
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .models import Base
from . import ledger_models  # noqa: F401 - register evidence tables for create_all

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if os.environ.get("VERILUMEN_PACKAGED", "").strip() == "1":
    _data_root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Verilumen - ATE"
    _data_root.mkdir(parents=True, exist_ok=True)
    DEFAULT_SQLITE_PATH = (_data_root / "verilumen_ate.db").as_posix()
else:
    DEFAULT_SQLITE_PATH = (ROOT_DIR / "verilumen_ate.db").as_posix()
DEFAULT_DATABASE_URL = f"sqlite+aiosqlite:///{DEFAULT_SQLITE_PATH}"

DATABASE_URL = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL).strip()
IS_SQLITE = DATABASE_URL.startswith("sqlite")
APP_ENV = (os.environ.get("VERILUMEN_ENV") or os.environ.get("APP_ENV") or "development").strip().lower()


def mask_database_url(url: str = DATABASE_URL) -> str:
    """Redact credentials when formatting DATABASE_URL for diagnostics or logs."""
    try:
        return make_url(url).set(query={}).render_as_string(hide_password=True)
    except Exception:
        return "<invalid database URL>"


engine_kwargs = {"echo": False, "future": True, "hide_parameters": True}
if not IS_SQLITE:
    connection = make_url(DATABASE_URL)
    if APP_ENV in ("production", "prod") and connection.query.get("ssl", connection.query.get("sslmode")) not in ("require", "verify-ca", "verify-full"):
        raise RuntimeError(
            "Production PostgreSQL DATABASE_URL must enforce TLS (e.g. ?ssl=require or ?sslmode=require). "
            f"Got: {mask_database_url(DATABASE_URL)}"
        )
    if connection.drivername == "postgresql+asyncpg" and "sslmode" in connection.query:
        query = dict(connection.query)
        mode = query.pop("sslmode")
        query.setdefault("ssl", mode)
        DATABASE_URL = connection.set(query=query).render_as_string(hide_password=False)
    # Cloud PostgreSQL pooling (Neon / Supabase / AWS RDS with PgBouncer)
    engine_kwargs.update(
        {
            "pool_size": 20,
            "max_overflow": 10,
            "pool_pre_ping": True,
        }
    )

engine = create_async_engine(DATABASE_URL, **engine_kwargs)

if IS_SQLITE:
    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        # Enable Write-Ahead Logging for high concurrency
        cursor.execute("PRAGMA journal_mode=WAL;")
        # NORMAL synchronous is 5x faster than FULL and safe with WAL
        cursor.execute("PRAGMA synchronous=NORMAL;")
        # Wait up to 5000ms for busy write locks instead of immediately failing
        cursor.execute("PRAGMA busy_timeout=5000;")
        # Enforce foreign key constraints
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI / asynchronous dependency yielding a clean database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db() -> None:
    """Idempotently create all relational tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
