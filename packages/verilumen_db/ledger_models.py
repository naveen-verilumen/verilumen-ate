"""Append-only evidence and tester event tables shared by the hub and companions."""
from datetime import datetime, timezone

from sqlalchemy import (BigInteger, CheckConstraint, DateTime, ForeignKey, Index,
                        Integer, JSON, LargeBinary, String, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from .models import Base


def now():
    return datetime.now(timezone.utc)


class Artifact(Base):
    __tablename__ = "ate_artifacts"
    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    profile: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Chunk(Base):
    __tablename__ = "ate_artifact_chunks"
    sha256: Mapped[str] = mapped_column(ForeignKey("ate_artifacts.sha256"), primary_key=True)
    ordinal: Mapped[int] = mapped_column(Integer, primary_key=True)
    zlib_data: Mapped[bytes] = mapped_column(LargeBinary)


class Dataset(Base):
    __tablename__ = "ate_datasets"
    __table_args__ = (UniqueConstraint("agent", "source", "sha256"), Index("ix_ate_source", "agent", "source"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent: Mapped[str] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(512))
    sha256: Mapped[str] = mapped_column(ForeignKey("ate_artifacts.sha256"), index=True)
    origin: Mapped[str] = mapped_column(String(24))
    role: Mapped[str] = mapped_column(String(16))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    mtime_ns: Mapped[int | None] = mapped_column(BigInteger)


class Execution(Base):
    __tablename__ = "ate_executions"
    __table_args__ = (Index("ix_ate_agent_run", "agent", "created_at"),
                      Index("ix_ate_scope", "lot_id", "wafer_id"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    agent: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(200))
    origin: Mapped[str] = mapped_column(String(24))
    lot_id: Mapped[str | None] = mapped_column(String(64))
    wafer_id: Mapped[str | None] = mapped_column(String(64))
    inputs: Mapped[dict] = mapped_column(JSON)
    outputs: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RunFile(Base):
    __tablename__ = "ate_execution_files"
    run_id: Mapped[str] = mapped_column(ForeignKey("ate_executions.id"), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("ate_datasets.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16), primary_key=True)


class Comparison(Base):
    """One immutable serial test plan execution, including all its contributing agents."""
    __tablename__ = "ate_comparisons"
    __table_args__ = (CheckConstraint("kind IN ('demo','estimated','measured')"),)
    id: Mapped[str] = mapped_column(String(96), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    label: Mapped[str] = mapped_column(String(120))
    lot_id: Mapped[str | None] = mapped_column(String(64))
    wafer_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class Timing(Base):
    """A physical serial slot may have one owner, even with multiple agents."""
    __tablename__ = "ate_timings"
    __table_args__ = (CheckConstraint("baseline_ns >= 0 AND optimized_ns >= 0 AND attempt >= 1"),)
    comparison_id: Mapped[str] = mapped_column(ForeignKey("ate_comparisons.id"), primary_key=True)
    unit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempt: Mapped[int] = mapped_column(Integer, primary_key=True)
    block: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("ate_executions.id"), index=True)
    baseline_ns: Mapped[int] = mapped_column(BigInteger)
    optimized_ns: Mapped[int] = mapped_column(BigInteger)


class RunScope(Base):
    """Verified subsets of a multi-wafer run. Empty lot denotes absent provenance."""
    __tablename__ = "ate_run_scopes"
    __table_args__ = (Index("ix_ate_run_scope", "lot_id", "wafer_id"),)
    run_id: Mapped[str] = mapped_column(ForeignKey("ate_executions.id"), primary_key=True)
    lot_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    wafer_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    outputs: Mapped[dict] = mapped_column(JSON)
