"""
SQLAlchemy 2.0 Dialect-Agnostic Declarative Models
--------------------------------------------------
Compatible with SQLite (WAL mode) locally and PostgreSQL 16 in Cloud.
"""

from __future__ import annotations
import datetime
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class Base(DeclarativeBase):
    pass


# ─────────────────────────────────────────────────────────────────────────────
# 1. SITES & TESTERS (Equipment & Multi-Tenant Root)
# ─────────────────────────────────────────────────────────────────────────────

class Site(Base):
    __tablename__ = "sites"

    site_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    testers: Mapped[List[Tester]] = relationship("Tester", back_populates="site")
    lots: Mapped[List[Lot]] = relationship("Lot", back_populates="site")


class Tester(Base):
    __tablename__ = "testers"

    tester_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    site_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("sites.site_id"), nullable=False
    )
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    head_count: Mapped[int] = mapped_column(Integer, default=2)
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE")
    installed_at: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)

    site: Mapped[Site] = relationship("Site", back_populates="testers")
    assets: Mapped[List[EquipmentAsset]] = relationship(
        "EquipmentAsset", back_populates="tester"
    )


# ─────────────────────────────────────────────────────────────────────────────
# 2. WAFER MANUFACTURING HIERARCHY
# ─────────────────────────────────────────────────────────────────────────────

class Lot(Base):
    __tablename__ = "lots"

    lot_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    site_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("sites.site_id"), nullable=False
    )
    product_code: Mapped[str] = mapped_column(String(64), nullable=False)
    process_node: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="IN_TEST")
    target_yield_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    started_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    site: Mapped[Site] = relationship("Site", back_populates="lots")
    wafers: Mapped[List[Wafer]] = relationship(
        "Wafer", back_populates="lot", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("idx_lots_site_product", "site_id", "product_code", "started_at"),
    )


class Wafer(Base):
    __tablename__ = "wafers"

    wafer_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    lot_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("lots.lot_id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("sites.site_id"), nullable=False
    )
    wafer_number: Mapped[int] = mapped_column(Integer, default=1)
    diameter_mm: Mapped[int] = mapped_column(Integer, default=300)
    status: Mapped[str] = mapped_column(String(32), default="PROBING")
    caption: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    total_dies: Mapped[int] = mapped_column(Integer, default=0)
    tested_dies: Mapped[int] = mapped_column(Integer, default=0)
    pass_dies: Mapped[int] = mapped_column(Integer, default=0)
    fail_dies: Mapped[int] = mapped_column(Integer, default=0)
    retest_dies: Mapped[int] = mapped_column(Integer, default=0)
    reclass_dies: Mapped[int] = mapped_column(Integer, default=0)
    fpy_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    final_yield_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bin_summary: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    started_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    completed_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    lot: Mapped[Lot] = relationship("Lot", back_populates="wafers")
    dies: Mapped[List[Die]] = relationship(
        "Die", back_populates="wafer", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("idx_wafers_lot", "lot_id"),
        Index("idx_wafers_yield", "site_id", "final_yield_pct"),
    )


class Die(Base):
    __tablename__ = "dies"

    die_uid: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    wafer_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("wafers.wafer_id", ondelete="CASCADE"), nullable=False
    )
    lot_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(32), nullable=False)
    tester_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("testers.tester_id"), nullable=True
    )
    test_site_num: Mapped[int] = mapped_column(Integer, default=1)
    die_label: Mapped[str] = mapped_column(String(32), nullable=False)
    x_coord: Mapped[int] = mapped_column(Integer, nullable=False)
    y_coord: Mapped[int] = mapped_column(Integer, nullable=False)
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    hard_bin: Mapped[int] = mapped_column(Integer, default=1)
    soft_bin: Mapped[int] = mapped_column(Integer, default=1)
    fail_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    test_time_ms: Mapped[float] = mapped_column(Float, default=80.0)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, default=0.95)

    # Core parametric measurements promoted for fast indexing
    vdd_v: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fmax_ghz: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    iddq_ma: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temp_c: Mapped[Optional[float]] = mapped_column(Float, default=25.0)

    # Extended test points stored dialect-agnostically
    extended_params: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    tested_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    wafer: Mapped[Wafer] = relationship("Wafer", back_populates="dies")

    __table_args__ = (
        Index("idx_dies_wafer_xy", "wafer_id", "x_coord", "y_coord"),
        Index("idx_dies_wafer_fail_vdd", "wafer_id", "fail_code", "vdd_v"),
        Index("idx_dies_lot_fmax", "lot_id", "fmax_ghz"),
        Index("idx_dies_tester_site_res", "tester_id", "test_site_num", "result", "tested_at"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3. KPI METRICS & TIME-SERIES ENGINE
# ─────────────────────────────────────────────────────────────────────────────

class KPIDefinition(Base):
    __tablename__ = "kpi_definitions"

    kpi_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), default="")
    baseline_value: Mapped[float] = mapped_column(Float, default=0.0)
    target_value: Mapped[float] = mapped_column(Float, default=0.0)
    higher_is_better: Mapped[bool] = mapped_column(Boolean, default=True)
    owner_agent: Mapped[str] = mapped_column(String(64), default="dashboard")
    description: Mapped[str] = mapped_column(Text, default="")

    measurements: Mapped[List[KPIMeasurement]] = relationship(
        "KPIMeasurement", back_populates="definition", cascade="all, delete-orphan"
    )


class KPIMeasurement(Base):
    __tablename__ = "kpi_measurements"

    measurement_id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )
    kpi_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("kpi_definitions.kpi_id"), nullable=False
    )
    site_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("sites.site_id"), nullable=False
    )
    lot_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("lots.lot_id"), nullable=True
    )
    tester_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("testers.tester_id"), nullable=True
    )
    value: Mapped[float] = mapped_column(Float, nullable=False)
    previous_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    improvement_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    trend: Mapped[str] = mapped_column(String(16), default="up")
    status: Mapped[str] = mapped_column(String(24), default="on_track")
    spark: Mapped[List[float]] = mapped_column(JSON, default=list)
    recorded_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    definition: Mapped[KPIDefinition] = relationship(
        "KPIDefinition", back_populates="measurements"
    )

    __table_args__ = (
        Index("idx_kpi_lookup", "kpi_id", "site_id", "recorded_at"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# 4. AGENT MODULE TABLES: DTL, Retest AI, Shmoo, STIL, Yield Advisor
# ─────────────────────────────────────────────────────────────────────────────

class DTLRecommendation(Base):
    __tablename__ = "dtl_recommendations"

    limit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    site_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("sites.site_id"), nullable=False
    )
    tester_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("testers.tester_id"), nullable=True
    )
    lot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    parameter: Mapped[str] = mapped_column(String(64), nullable=False)
    test_name: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    previous_limit: Mapped[float] = mapped_column(Float, nullable=False)
    current_limit: Mapped[float] = mapped_column(Float, nullable=False)
    delta: Mapped[float] = mapped_column(Float, nullable=False)
    change_pct: Mapped[float] = mapped_column(Float, nullable=False)
    direction: Mapped[str] = mapped_column(String(16), default="tightened")
    cpk_current: Mapped[float] = mapped_column(Float, default=1.5)
    cpk_target: Mapped[float] = mapped_column(Float, default=1.5)
    confidence: Mapped[float] = mapped_column(Float, default=0.95)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="RECOMMENDED")
    approved_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        Index("idx_dtl_param_status", "parameter", "status", "created_at"),
    )


class DTLCPKHistory(Base):
    __tablename__ = "dtl_cpk_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    site_id: Mapped[str] = mapped_column(String(32), nullable=False)
    parameter: Mapped[str] = mapped_column(String(64), nullable=False)
    lot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    window_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    mean_val: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    std_dev: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    usl: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lsl: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cpk: Mapped[float] = mapped_column(Float, nullable=False)

    __table_args__ = (
        Index("idx_dtl_cpk_trend", "parameter", "site_id", "window_date"),
    )


class RetestDecision(Base):
    __tablename__ = "retest_decisions"

    decision_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    site_id: Mapped[str] = mapped_column(String(32), nullable=False)
    lot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    wafer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    die_uid: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    ate_site: Mapped[int] = mapped_column(Integer, default=1)
    fail_test: Mapped[str] = mapped_column(String(64), nullable=False)
    fail_bin: Mapped[int] = mapped_column(Integer, default=1)
    voltage_v: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    temperature_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    first_test_time_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    test_month: Mapped[str] = mapped_column(String(16), nullable=False)
    probability_pct: Mapped[float] = mapped_column(Float, nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    actual_outcome: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    cost_saved_usd: Mapped[float] = mapped_column(Float, default=0.0)
    top_drivers_shap: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    model_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("idx_retest_month_lot", "test_month", "lot_id", "decision"),
    )


class ShmooSession(Base):
    __tablename__ = "shmoo_sessions"

    session_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    site_id: Mapped[str] = mapped_column(String(32), nullable=False)
    lot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    wafer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    pattern_classification: Mapped[str] = mapped_column(String(64), default="Normal Shmoo")
    model_accuracy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cpk: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    boundary_params: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    roi_metrics: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    meta_info: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    raw_csv_artifact_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    plot_png_artifact_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    report_pdf_artifact_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    model_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class STILOptimizationRun(Base):
    __tablename__ = "stil_optimization_runs"

    run_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    site_id: Mapped[str] = mapped_column(String(32), nullable=False)
    program_name: Mapped[str] = mapped_column(String(128), nullable=False)
    stil_file_name: Mapped[str] = mapped_column(String(256), nullable=False)
    total_patterns: Mapped[int] = mapped_column(Integer, default=0)
    selected_patterns: Mapped[int] = mapped_column(Integer, default=0)
    compression_pct: Mapped[float] = mapped_column(Float, default=0.0)
    ram_saved_mb: Mapped[float] = mapped_column(Float, default=0.0)
    time_saved_ms: Mapped[float] = mapped_column(Float, default=0.0)
    setup_cycles: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    gbc_deskew_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    timing_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("idx_stil_runs_created", "site_id", "created_at"),
    )


class YieldAdvisorRun(Base):
    __tablename__ = "yield_advisor_runs"

    run_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    site_id: Mapped[str] = mapped_column(String(32), nullable=False)
    lot_id: Mapped[str] = mapped_column(String(64), nullable=False)
    wafer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    fpy_pct: Mapped[float] = mapped_column(Float, default=94.2)
    detector_signals: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    recommendations: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


# ─────────────────────────────────────────────────────────────────────────────
# 5. REAL-TIME TEST FLOOR EVENTS, PREDICTIVE MAINTENANCE, USERS & ARTIFACTS
# ─────────────────────────────────────────────────────────────────────────────

class TestFloorEvent(Base):
    __tablename__ = "test_floor_events"

    event_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    sequence_number: Mapped[int] = mapped_column(
        Integer, autoincrement=True, unique=True, index=True
    )
    site_id: Mapped[str] = mapped_column(String(32), default="SITE-01")
    tester_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    lot_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    wafer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    die_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    severity: Mapped[str] = mapped_column(String(16), default="INFO")
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(64), default="local-ate")
    source_agent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    acknowledged_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )

    __table_args__ = (
        Index("idx_events_sev_time", "severity", "created_at"),
        Index("idx_events_unacked", "site_id", "acknowledged", "created_at"),
    )


class EquipmentAsset(Base):
    __tablename__ = "equipment_assets"

    asset_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tester_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("testers.tester_id"), nullable=False
    )
    site_id: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    component_type: Mapped[str] = mapped_column(String(64), nullable=False)
    health_pct: Mapped[float] = mapped_column(Float, default=95.0)
    status: Mapped[str] = mapped_column(String(24), default="HEALTHY")
    rul_days: Mapped[int] = mapped_column(Integer, default=145)
    failure_probability: Mapped[float] = mapped_column(Float, default=0.04)
    confidence: Mapped[float] = mapped_column(Float, default=0.96)
    severity: Mapped[str] = mapped_column(String(16), default="LOW")
    recommended_action: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    tester: Mapped[Tester] = relationship("Tester", back_populates="assets")
    health_history: Mapped[List[EquipmentHealthHistory]] = relationship(
        "EquipmentHealthHistory", back_populates="asset", cascade="all, delete-orphan"
    )


class EquipmentHealthHistory(Base):
    __tablename__ = "equipment_health_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("equipment_assets.asset_id", ondelete="CASCADE"), nullable=False
    )
    recorded_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    health_pct: Mapped[float] = mapped_column(Float, nullable=False)
    failure_probability: Mapped[float] = mapped_column(Float, nullable=False)

    asset: Mapped[EquipmentAsset] = relationship(
        "EquipmentAsset", back_populates="health_history"
    )


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(128), unique=True, nullable=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    role: Mapped[str] = mapped_column(String(32), default="VIEWER")
    full_name: Mapped[Optional[str]] = mapped_column(String(128), default="ATE Test Engineer")
    default_site_id: Mapped[Optional[str]] = mapped_column(
        String(32), ForeignKey("sites.site_id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class MLModel(Base):
    __tablename__ = "ml_models"

    model_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    framework: Mapped[str] = mapped_column(String(32), default="LightGBM")
    hyperparameters: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    metrics: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    feature_importance: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    artifact_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    is_production: Mapped[bool] = mapped_column(Boolean, default=False)
    trained_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )


class FileArtifact(Base):
    __tablename__ = "file_artifacts"

    artifact_id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    site_id: Mapped[str] = mapped_column(String(32), default="SITE-01")
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(String(256), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    storage_backend: Mapped[str] = mapped_column(String(16), default="LOCAL_FS")
    storage_uri: Mapped[str] = mapped_column(Text, nullable=False)
    sha256_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow
    )
