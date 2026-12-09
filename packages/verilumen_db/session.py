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
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .models import Base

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
    if "://" not in url or "@" not in url:
        return url
    scheme, rest = url.split("://", 1)
    creds, host_part = rest.rsplit("@", 1)
    user = creds.split(":", 1)[0] if ":" in creds else creds
    return f"{scheme}://{user}:***@{host_part}"


engine_kwargs = {"echo": False, "future": True}
if not IS_SQLITE:
    if APP_ENV in ("production", "prod") and "ssl" not in DATABASE_URL.lower():
        raise RuntimeError(
            "Production PostgreSQL DATABASE_URL must enforce TLS (e.g. ?ssl=require or ?sslmode=require). "
            f"Got: {mask_database_url(DATABASE_URL)}"
        )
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
