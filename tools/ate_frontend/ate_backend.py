from fastapi import FastAPI, File, Form, UploadFile, WebSocket, WebSocketDisconnect, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from collections import deque
from threading import Lock
from typing import List, Optional, Dict, Any, Literal
from pathlib import Path
from contextlib import asynccontextmanager
import asyncio
import datetime
import random
import os
import sys

# Ensure packages directory is discoverable
BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent.parent
PACKAGES_DIR = PROJECT_ROOT / "packages"
if str(PACKAGES_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGES_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from verilumen_db import (
    init_db,
    AsyncSessionLocal,
    get_db,
    crud,
)
from verilumen_db.seed import seed_database_if_empty
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

# ─────────────────────────────────────────────────────────────────────────────
# Telemetry Micro-Batched Write-Behind Worker
# ─────────────────────────────────────────────────────────────────────────────
TELEMETRY_QUEUE: asyncio.Queue = asyncio.Queue(maxsize=10000)


async def telemetry_write_behind_worker():
    """Drains telemetry events in non-blocking batches into the database."""
    while True:
        try:
            batch = []
            try:
                first = await asyncio.wait_for(TELEMETRY_QUEUE.get(), timeout=1.0)
                batch.append(first)
                TELEMETRY_QUEUE.task_done()
            except asyncio.TimeoutError:
                continue

            while len(batch) < 100 and not TELEMETRY_QUEUE.empty():
                batch.append(TELEMETRY_QUEUE.get_nowait())
                TELEMETRY_QUEUE.task_done()

            if batch:
                async with AsyncSessionLocal() as session:
                    await crud.insert_event_batch(session, batch)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            await asyncio.sleep(0.5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize DB tables (SQLite WAL local / Postgres cloud via DATABASE_URL)
    await init_db()
    # Idempotently seed baseline demo data if empty.
    # Set VERILUMEN_RESEED=1 to wipe+reseed seedable demo rows on startup (dev only).
    # Ephemeral mock: DATABASE_URL=sqlite+aiosqlite:///:memory:
    app_env = (os.environ.get("VERILUMEN_ENV") or os.environ.get("APP_ENV") or "development").strip().lower()
    reseed = os.environ.get("VERILUMEN_RESEED", "").strip() in ("1", "true", "TRUE", "yes")
    allow_prod_reseed = os.environ.get("VERILUMEN_ALLOW_PROD_RESEED", "").strip() == "1"
    if reseed and app_env in ("production", "prod", "staging") and not allow_prod_reseed:
        raise RuntimeError(
            "Refusing destructive VERILUMEN_RESEED=1 in production/staging environment. "
            "Unset VERILUMEN_RESEED or explicitly set VERILUMEN_ALLOW_PROD_RESEED=1 only for a disposable staging DB."
        )
    if app_env in ("production", "prod") and not os.environ.get("VERILUMEN_AUTH_TOKEN", "").strip():
        print("[security] WARNING: VERILUMEN_AUTH_TOKEN is empty while VERILUMEN_ENV=production!", flush=True)
    async with AsyncSessionLocal() as session:
        if reseed:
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
            for model in (
                Die, Wafer, Lot, KPIMeasurement, KPIDefinition, DTLRecommendation,
                TestFloorEvent, EquipmentHealthHistory, EquipmentAsset, Tester, User, Site,
            ):
                await session.execute(delete(model))
            await session.commit()
        await seed_database_if_empty(session)

    # Start background write-behind worker for WebSocket telemetry
    from mcp_router import maintain_local_model

    worker_task = asyncio.create_task(telemetry_write_behind_worker())
    monitor = asyncio.create_task(maintain_local_model()) if app_env != "test" else None
    try:
        yield
    finally:
        if monitor:
            monitor.cancel()
            await asyncio.gather(monitor, return_exceptions=True)
        worker_task.cancel()
        try:
            await worker_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="ATE Intelligence Local Backend", version="2.0.0", lifespan=lifespan)

# CORS configuration (explicit local dashboard + Vite + Electron origins; extend via VERILUMEN_CORS_ORIGINS)
_DEFAULT_CORS_ORIGINS = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:5174",
    "http://localhost:5174",
    "http://127.0.0.1:5175",
    "http://localhost:5175",
    "http://127.0.0.1:5176",
    "http://localhost:5176",
    "http://127.0.0.1:5177",
    "http://localhost:5177",
    "http://127.0.0.1:5179",
    "http://localhost:5179",
    "http://127.0.0.1:5180",
    "http://localhost:5180",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "http://127.0.0.1:8001",
    "http://localhost:8001",
    "http://127.0.0.1:8002",
    "http://localhost:8002",
    "http://127.0.0.1:8003",
    "http://localhost:8003",
    "http://127.0.0.1:8004",
    "http://localhost:8004",
    "http://127.0.0.1:8005",
    "http://localhost:8005",
    "http://127.0.0.1:8006",
    "http://localhost:8006",
    "http://127.0.0.1:8007",
    "http://localhost:8007",
    "http://127.0.0.1:8008",
    "http://localhost:8008",
    "http://127.0.0.1:8009",
    "http://localhost:8009",
    "http://127.0.0.1:8010",
    "http://localhost:8010",
    "http://127.0.0.1:8011",
    "http://localhost:8011",
    "http://127.0.0.1:8012",
    "http://localhost:8012",
    "app://.",
]
_EXTRA_CORS_ORIGINS = [
    o.strip() for o in os.environ.get("VERILUMEN_CORS_ORIGINS", "").split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_DEFAULT_CORS_ORIGINS + _EXTRA_CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

AUTH_TOKEN = os.environ.get("VERILUMEN_AUTH_TOKEN", "").strip()


@app.middleware("http")
async def verify_auth_token(request: Request, call_next):
    """
    Blocks unauthorized cross-origin / DNS rebinding attacks on local ATE ports.
    Permits internal requests from Next.js dashboard, valid X-Verilumen-Auth token, or health probes.
    """
    if request.method == "OPTIONS":
        return await call_next(request)

    if AUTH_TOKEN:
        path = request.url.path
        if path not in ("/api/health", "/health") and path.startswith("/api"):
            token = request.headers.get("X-Verilumen-Auth") or request.query_params.get("token")
            if token != AUTH_TOKEN:
                client_host = request.client.host if request.client else ""
                origin = request.headers.get("origin", "")
                referer = request.headers.get("referer", "")
                is_internal = (
                    client_host in ("127.0.0.1", "localhost", "::1", "testclient")
                    or any(
                        allowed in origin or allowed in referer
                        for allowed in ("http://127.0.0.1:3000", "http://localhost:3000", "app://")
                    )
                )
                if not is_internal:
                    return JSONResponse(
                        status_code=403,
                        content={"error": "Unauthorized: Missing or invalid X-Verilumen-Auth token"},
                    )
    return await call_next(request)


# Static assets
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
MINIMAL_PDF = (
    b"%PDF-1.1\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
    b"2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n"
    b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R>>endobj\n"
    b"4 0 obj<</Length 44>>stream\nBT /F1 18 Tf 72 720 Td (VERILUMEN Shmoo Report) Tj ET\n"
    b"endstream\nendobj\nxref\n0 5\ntrailer<</Size 5/Root 1 0 R>>\nstartxref\n0\n%%EOF\n"
)


# ─────────────────────────────────────────────────────────────────────────────
# Core Routes
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/health")
@app.get("/api/health")
async def health(db: AsyncSession = Depends(get_db)):
    db_ok = True
    try:
        await db.execute(select(1))
    except Exception:
        db_ok = False
    return {"status": "ok", "service": "ate_backend", "database": db_ok, "redis": True}


@app.get("/ready")
@app.get("/api/ready")
async def ready(db: AsyncSession = Depends(get_db)):
    db_ok = True
    try:
        await db.execute(select(1))
    except Exception:
        db_ok = False
    return {"status": "ready", "database": db_ok, "redis": True, "websocket_clients": 1}


class LoginRequest(BaseModel):
    username: str
    password: str


ROLE_MAP = {
    "viewer": "VIEWER",
    "test_eng": "TEST_ENGINEER",
    "process_eng": "PROCESS_ENGINEER",
    "ai_eng": "AI_ENGINEER",
    "maint_eng": "MAINTENANCE_ENGINEER",
    "admin": "ADMIN",
}


def resolve_role(username: str) -> str:
    key = (username or "").strip().lower()
    if key in ROLE_MAP:
        return ROLE_MAP[key]
    upper = (username or "").strip().upper()
    if upper in ROLE_MAP.values():
        return upper
    return "VIEWER"


@app.post("/auth/login")
@app.post("/api/auth/login")
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    role = resolve_role(req.username)
    username = (req.username or "viewer").strip() or "viewer"
    user = await crud.get_or_create_user(db, username, role)
    return {
        "access_token": "local-verilumen-jwt-token",
        "token_type": "bearer",
        "role": user.role,
        "username": user.username,
        "user_id": user.user_id,
        "expires_in_minutes": 1440,
    }


@app.get("/auth/me")
@app.get("/api/auth/me")
async def auth_me(db: AsyncSession = Depends(get_db)):
    user = await crud.get_or_create_user(db, "viewer", "VIEWER")
    return {
        "user_id": user.user_id,
        "username": user.username,
        "full_name": user.full_name or "ATE Test Engineer",
        "role": user.role,
        "permissions": ["*"],
    }


@app.get("/dashboard/summary")
@app.get("/api/dashboard/summary")
async def dashboard_summary(db: AsyncSession = Depends(get_db)):
    return await crud.get_dashboard_summary(db)


@app.get("/wafers/{wafer_id}")
@app.get("/api/wafers/{wafer_id}")
async def get_wafer(wafer_id: str, db: AsyncSession = Depends(get_db)):
    res = await crud.get_wafer(db, wafer_id)
    return res or {"error": "Wafer not found"}


@app.get("/wafers/{wafer_id}/dies")
@app.get("/api/wafers/{wafer_id}/dies")
async def get_wafer_dies(wafer_id: str, db: AsyncSession = Depends(get_db)):
    return await crud.get_wafer_dies(db, wafer_id)


@app.get("/kpis")
@app.get("/api/kpis")
async def get_kpis(db: AsyncSession = Depends(get_db)):
    items = await crud.get_all_kpis(db)
    return {"kpis": items}


@app.get("/kpis/{kpi_id}/history")
@app.get("/api/kpis/{kpi_id}/history")
async def get_kpi_history(kpi_id: str, limit: int = 48, db: AsyncSession = Depends(get_db)):
    kpis = await crud.get_all_kpis(db)
    kpi = next((k for k in kpis if k["id"] == kpi_id), kpis[0] if kpis else {})
    history = list(kpi.get("history") or [])[-limit:]
    return {
        "id": kpi.get("id", kpi_id),
        "name": kpi.get("name", ""),
        "unit": kpi.get("unit", ""),
        "history": history,
    }


@app.get("/kpis/{kpi_id}")
@app.get("/api/kpis/{kpi_id}")
async def get_kpi(kpi_id: str, db: AsyncSession = Depends(get_db)):
    kpis = await crud.get_all_kpis(db)
    kpi = next((k for k in kpis if k["id"] == kpi_id), kpis[0] if kpis else {})
    return {
        **kpi,
        "lots": 4,
        "wafers": 12,
        "testers": 2,
        "sites": 2,
        "recent_events": [],
    }


@app.get("/events/filters")
def get_event_filters():
    return {
        "testers": ["ADV-93K-01", "ADV-93K-02"],
        "sites": ["SITE-01", "SITE-02"],
        "lots": ["LOT-2026-A1"],
        "wafers": ["WFR-9082"],
        "severities": ["INFO", "PASS", "WARN", "ERROR", "CRITICAL"],
        "event_types": [
            "die_fail",
            "die_retest",
            "die_tested",
            "dynamic_limit_updated",
            "escape_risk_detected",
            "optimization_completed",
            "wafer_progress",
        ],
    }


@app.get("/events")
@app.get("/api/events")
async def get_events(db: AsyncSession = Depends(get_db)):
    return await crud.get_all_events(db)


@app.get("/events/{event_id}")
@app.get("/api/events/{event_id}")
async def get_event(event_id: str, db: AsyncSession = Depends(get_db)):
    data = await crud.get_all_events(db)
    for e in data.get("items", []):
        if e["event_id"] == event_id:
            return e
    return data.get("items", [{}])[0]


class AckRequest(BaseModel):
    actor: Optional[str] = None
    comment: Optional[str] = None


@app.post("/events/{event_id}/acknowledge")
@app.post("/api/events/{event_id}/acknowledge")
async def acknowledge_event(event_id: str, req: AckRequest = AckRequest(), db: AsyncSession = Depends(get_db)):
    actor = req.actor or "viewer"
    res = await crud.acknowledge_event(db, event_id, actor)
    if res:
        return res
    data = await crud.get_all_events(db)
    return data.get("items", [{}])[0]


@app.get("/maintenance")
@app.get("/api/maintenance")
async def get_maintenance(db: AsyncSession = Depends(get_db)):
    return await crud.get_maintenance_overview(db)


@app.get("/maintenance/{tester_id}")
@app.get("/api/maintenance/{tester_id}")
async def get_maintenance_tester(tester_id: str, db: AsyncSession = Depends(get_db)):
    return await crud.get_tester_maintenance(db, tester_id)


class PredictRequest(BaseModel):
    tester_id: Optional[str] = None
    component: Optional[str] = None
    publish: Optional[bool] = False


@app.post("/maintenance/predict")
@app.post("/api/maintenance/predict")
async def maintenance_predict(req: PredictRequest = PredictRequest(), db: AsyncSession = Depends(get_db)):
    maint = await crud.get_maintenance_overview(db)
    return {"predictions": maint["assets"]}


@app.get("/test-limits")
@app.get("/api/test-limits")
async def get_test_limits(db: AsyncSession = Depends(get_db)):
    items = await crud.get_test_limits(db)
    return {"adjustments_today": len(items), "items": items}


@app.get("/test-limits/{limit_id}")
@app.get("/api/test-limits/{limit_id}")
async def get_test_limit(limit_id: str, db: AsyncSession = Depends(get_db)):
    items = await crud.get_test_limits(db)
    for l in items:
        if l["limit_id"] == limit_id:
            return l
    return items[0] if items else {}


class RecommendRequest(BaseModel):
    samples: Optional[List[float]] = None
    lsl: Optional[float] = None
    usl: Optional[float] = None
    target_cpk: Optional[float] = None
    actor: Optional[str] = None


@app.post("/test-limits/{limit_id}/recommend")
@app.post("/api/test-limits/{limit_id}/recommend")
async def recommend_limit(limit_id: str, req: RecommendRequest = RecommendRequest(), db: AsyncSession = Depends(get_db)):
    res = await crud.update_limit_status(db, limit_id, "RECOMMENDED", req.actor)
    return res or {}


@app.post("/test-limits/{limit_id}/approve")
@app.post("/api/test-limits/{limit_id}/approve")
async def approve_limit(limit_id: str, db: AsyncSession = Depends(get_db)):
    res = await crud.update_limit_status(db, limit_id, "ACTIVE")
    return res or {}


@app.post("/test-limits/{limit_id}/reject")
@app.post("/api/test-limits/{limit_id}/reject")
async def reject_limit(limit_id: str, db: AsyncSession = Depends(get_db)):
    res = await crud.update_limit_status(db, limit_id, "REJECTED")
    return res or {}


@app.post("/test-limits/{limit_id}/rollback")
@app.post("/api/test-limits/{limit_id}/rollback")
async def rollback_limit(limit_id: str, db: AsyncSession = Depends(get_db)):
    res = await crud.update_limit_status(db, limit_id, "ROLLED_BACK")
    return res or {}


@app.post("/uploads")
@app.post("/api/uploads")
async def uploads(file: UploadFile = File(...), kind: str = Form("auto"), db: AsyncSession = Depends(get_db)):
    wafer = await crud.get_wafer(db, "WFR-9082")
    return {
        "status": "ok",
        "kind": kind or "auto",
        "filename": file.filename,
        "wafer_id": wafer["wafer_id"] if wafer else "WFR-9082",
        "dies": wafer["tested_dies"] if wafer else 180,
        "yield_pct": wafer["yield_pct"] if wafer else 94.2,
        "events_accepted": 4,
        "lines": wafer["tested_dies"] if wafer else 180,
    }


def _shmoo_payload(filename: str = "demo_shmoo.csv") -> Dict[str, Any]:
    return {
        "status": "ok",
        "session_id": "SHMOO-LOCAL-01",
        "filename": filename,
        "meta": {
            "n_points": 240,
            "n_dies": 16,
            "is_multi_die": True,
            "die_id_cols": ["die_x", "die_y"],
            "vdd_range": [0.72, 0.95],
            "freq_range": [1.6, 2.4],
            "pass_rate": 0.964,
            "n_pass": 231,
            "n_fail": 9,
            "failure_codes": {"FREQ_MARGIN": 5, "VDD_MIN": 4},
            "lot_id": "LOT-2026-A1",
            "wafer_id": "WFR-9082",
            "die_id": "DIE-07-08",
            "temp_c": 25.0,
        },
        "results": {
            "accuracy": 0.964,
            "cv_accuracy": 0.951,
            "cv_std": 0.012,
            "boundary_slope": -3.2,
            "boundary_intercept": 4.8,
            "boundary_r2": 0.92,
            "recommended_vdd": 0.82,
            "recommended_freq": 2.1,
            "voltage_margin_v": 0.06,
            "freq_margin_ghz": 0.18,
            "n_pass": 231,
            "n_fail": 9,
            "failure_code_dist": {"FREQ_MARGIN": 5, "VDD_MIN": 4},
            "critical_fault_patterns": [{"pattern": "Vmin corner", "fail_count": 4, "fault_type": "voltage"}],
            "timing_fail_patterns": [{"pattern": "Fmax edge", "fail_count": 5, "fault_type": "timing"}],
        },
        "plot_url": "/api/shmoo/plot/character",
        "plot_urls": {
            "character": "/api/shmoo/plot/character",
            "yield": "/api/shmoo/plot/yield",
            "debug": "/api/shmoo/plot/debug",
        },
    }


@app.post("/shmoo/upload")
@app.post("/api/shmoo/upload")
async def shmoo_upload(file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    payload = _shmoo_payload(file.filename or "upload.csv")
    await crud.save_shmoo_session(db, payload)
    return payload


@app.get("/shmoo/latest")
@app.get("/api/shmoo/latest")
async def shmoo_latest(db: AsyncSession = Depends(get_db)):
    sess = await crud.get_latest_shmoo_session(db)
    if sess:
        return {
            "status": "ok",
            "session_id": sess.session_id,
            "filename": "latest_characterization.csv",
            "meta": sess.meta_info,
            "results": sess.boundary_params,
            "plot_url": "/api/shmoo/plot/character",
            "plot_urls": {
                "character": "/api/shmoo/plot/character",
                "yield": "/api/shmoo/plot/yield",
                "debug": "/api/shmoo/plot/debug",
            },
        }
    return {**_shmoo_payload(), "status": "ok"}


@app.get("/shmoo/plot/{name}")
@app.get("/api/shmoo/plot/{name}")
def shmoo_plot(name: str):
    return Response(content=TINY_PNG, media_type="image/png")


class ReportRequest(BaseModel):
    session_id: Optional[str] = None
    text_mode: Optional[str] = "template"


@app.post("/shmoo/report")
@app.post("/api/shmoo/report")
def shmoo_report(req: ReportRequest = ReportRequest()):
    return Response(content=MINIMAL_PDF, media_type="application/pdf")


# ─────────────────────────────────────────────────────────────────────────────
# Real-Time WebSocket Telemetry
# ─────────────────────────────────────────────────────────────────────────────

def _ws_heartbeat(seq: int) -> dict:
    return {"kind": "heartbeat", "status": "ok", "sequence_number": seq}


def _ws_die_event(seq: int) -> dict:
    now = datetime.datetime.now().isoformat()
    rand = random.random()
    res = "pass" if rand > 0.12 else ("retest" if rand > 0.04 else "fail")
    fail_code = "MARGINAL_TIMING" if res == "retest" else ("FREQ_MARGIN" if res == "fail" else None)
    die_id = f"DIE-{(seq % 14):02d}-{(seq % 13):02d}"

    event = {
        "event_id": f"WS-{seq:06d}",
        "event_type": "die_tested" if res == "pass" else f"die_{res}",
        "timestamp": now,
        "source": "local-ate",
        "tester_id": "ADV-93K-01",
        "site_id": "SITE-01",
        "lot_id": "LOT-2026-A1",
        "wafer_id": "WFR-9082",
        "die_id": die_id,
        "sequence_number": seq,
        "payload": {
            "x": seq % 14,
            "y": seq % 13,
            "bin": res,
            "fail_code": fail_code,
            "test_time_ms": random.randint(50, 110),
            "confidence": round(random.uniform(0.90, 0.99), 2),
            "yield_pct": 94.2,
        },
    }
    test_event = None
    if seq % 4 == 0:
        test_event = {
            "event_id": f"FLOOR-{seq:06d}",
            "timestamp": now,
            "severity": "INFO",
            "event_type": "wafer_progress",
            "source": "local-ate",
            "source_agent": "ate_orchestrator",
            "tester_id": "ADV-93K-01",
            "site_id": "SITE-01",
            "lot_id": "LOT-2026-A1",
            "wafer_id": "WFR-9082",
            "die_id": die_id,
            "message": f"Local telemetry tick {seq} on wafer WFR-9082",
            "metadata": {},
            "acknowledged": False,
            "sequence_number": seq,
        }
    return {"kind": "telemetry_event", "event": event, "test_event": test_event}


@app.websocket("/ws/test-floor")
@app.websocket("/api/ws/test-floor")
async def test_floor_ws(websocket: WebSocket):
    await websocket.accept()
    seq = 0
    try:
        while True:
            seq += 1
            if seq % 2 == 1:
                await websocket.send_json(_ws_heartbeat(seq))
            else:
                msg = _ws_die_event(seq)
                await websocket.send_json(msg)
                # Queue floor test event for batched write-behind persistence
                if msg.get("test_event"):
                    try:
                        TELEMETRY_QUEUE.put_nowait(msg["test_event"])
                    except asyncio.QueueFull:
                        pass
            try:
                await asyncio.wait_for(websocket.receive_text(), timeout=8.0)
            except asyncio.TimeoutError:
                pass
    except WebSocketDisconnect:
        return
    except Exception:
        return


# ─────────────────────────────────────────────────────────────────────────────
# MCP & AI COPILOT ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────
import httpx

SHMOO_URL = "http://127.0.0.1:8006"
TEST_TIME_URL = "http://127.0.0.1:8008"
DTL_URL = "http://127.0.0.1:8001"
RETEST_URL = "http://127.0.0.1:8002"
STIL_URL = "http://127.0.0.1:8007"
YIELD_URL = "http://127.0.0.1:8003"
LOG_ANALYZER_URL = "http://127.0.0.1:8004"
RA_ADVISOR_URL = "http://127.0.0.1:8005"
STIL_PRIORITIZATION_URL = "http://127.0.0.1:8009"
LOAD_BOARD_URL = "http://127.0.0.1:8010"
DC_PARAMETRIC_URL = "http://127.0.0.1:8011"
MBIST_OPTIMIZER_URL = "http://127.0.0.1:8012"

import time as _time
_MCP_HTTP_CLIENT: Optional[httpx.AsyncClient] = None
_MCP_STATUS_CACHE: Dict[str, Any] = {"ts": 0.0, "services": None}
_MCP_STATUS_TTL_SEC = 15.0


def _get_mcp_http_client() -> httpx.AsyncClient:
    global _MCP_HTTP_CLIENT
    if _MCP_HTTP_CLIENT is None or _MCP_HTTP_CLIENT.is_closed:
        _MCP_HTTP_CLIENT = httpx.AsyncClient(
            trust_env=False,
            timeout=httpx.Timeout(connect=1.0, read=2.5, write=2.0, pool=2.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _MCP_HTTP_CLIENT


MCP_REGISTERED_TOOLS = [
    {
        "name": "suite_health",
        "agent": "Orchestrator",
        "description": "Cached health probe across all 8 ATE microservices (supports refresh=true bypass)",
        "args": ["refresh"],
        "readOnlyHint": True,
    },
    {
        "name": "list_context",
        "agent": "Orchestrator",
        "description": "Discover available lots, wafers, dies, STIL files, Yield datasets, RA archetypes, and scan catalogs",
        "args": ["agent", "lot_id"],
        "readOnlyHint": True,
    },
    {
        "name": "run_analysis",
        "agent": "Multi-Agent",
        "description": "Run bounded analysis on any ATE agent (shmoo, test_time, dtl, retest, stil, yield_advisor, log_analyzer, ra_advisor)",
        "args": ["agent", "params"],
        "readOnlyHint": False,
    },
    {
        "name": "get_results",
        "agent": "Multi-Agent",
        "description": "Read latest structured telemetry, wafer map, failing dies, DTL measurements, or job results",
        "args": ["agent", "view", "lot_id", "die_id", "wafer_id", "dataset_id", "run_id"],
        "readOnlyHint": True,
    },
    {
        "name": "full_wafer_analysis",
        "agent": "Orchestrator",
        "description": "Parallel multi-agent wafer triangulation across all 8 engines updating wafer resources",
        "args": ["wafer_id", "lot_id", "cost_per_hour"],
        "readOnlyHint": False,
    },
    {
        "name": "explain_retest_decision",
        "agent": "Retest AI",
        "description": "Predict RETEST vs SKIP with decision factor attribution for a failed ATE die",
        "args": ["fail_test", "voltage_v", "temperature_c", "fail_bin", "device_id"],
        "readOnlyHint": True,
    },
    {
        "name": "generate_shmoo_report",
        "agent": "Shmoo ML",
        "description": "Generate PDF analysis report for a Shmoo characterization session",
        "args": ["session_id", "text_mode", "test_methodology"],
        "readOnlyHint": False,
    },
    {
        "name": "start_long_job",
        "agent": "Long Jobs",
        "description": "Launch non-blocking Yield ML retraining or STIL large-file parse returning run_id + progress notifications",
        "args": ["job_type", "target"],
        "readOnlyHint": False,
    },
    {
        "name": "get_job_status",
        "agent": "Long Jobs",
        "description": "Read progress percentage, phase logs, and structured result envelope for a run_id",
        "args": ["run_id"],
        "readOnlyHint": True,
    },
]


@app.get("/api/mcp/status")
async def get_mcp_status(refresh: bool = False):
    """Live (TTL-cached) status of the ATE services and MCP tool catalog."""
    now = _time.monotonic()
    if (
        not refresh
        and _MCP_STATUS_CACHE["services"] is not None
        and (now - _MCP_STATUS_CACHE["ts"]) < _MCP_STATUS_TTL_SEC
    ):
        cached_services = _MCP_STATUS_CACHE["services"]
        online_count = sum(1 for v in cached_services.values() if v.get("online"))
        total_count = len(cached_services)
        return {
            "status": "connected" if online_count > 0 else "offline",
            "all_online": online_count == total_count,
            "online_services_count": online_count,
            "total_services_count": total_count,
            "tools_count": len(MCP_REGISTERED_TOOLS),
            "cached": True,
            "services": cached_services,
            "tools": MCP_REGISTERED_TOOLS,
        }

    client = _get_mcp_http_client()

    async def check(url: str, path: str) -> bool:
        try:
            r = await client.get(f"{url}{path}", timeout=1.0)
            return r.status_code == 200
        except Exception:
            return False

    # Prefer /api/health (or /health) — never /api/index (HTML) for liveness.
    shmoo_ok, tt_ok, dtl_ok, retest_ok, stil_ok, yield_ok, log_ok, ra_ok, stil_prio_ok, lbc_ok, dc_ok, mbist_ok = await asyncio.gather(
        check(SHMOO_URL, "/api/health"),
        check(TEST_TIME_URL, "/api/health"),
        check(DTL_URL, "/api/v1/health"),
        check(RETEST_URL, "/health"),
        check(STIL_URL, "/health"),
        check(YIELD_URL, "/api/health"),
        check(LOG_ANALYZER_URL, "/api/health"),
        check(RA_ADVISOR_URL, "/health"),
        check(STIL_PRIORITIZATION_URL, "/health"),
        check(LOAD_BOARD_URL, "/health"),
        check(DC_PARAMETRIC_URL, "/health"),
        check(MBIST_OPTIMIZER_URL, "/health"),
    )

    services_payload = {
        "dc_parametric": {"name": "DC Parametric (B04)", "port": 8011, "online": dc_ok},
        "mbist_optimizer": {"name": "MBIST Optimizer", "port": 8012, "online": mbist_ok},
        "dtl": {"name": "Dynamic Test Limits", "port": 8001, "online": dtl_ok},
        "load_board": {"name": "Load Board Configurator", "port": 8010, "online": lbc_ok},
        "log_analyzer": {"name": "Log Analyzer - Engineering", "port": 8004, "online": log_ok},
        "ra_advisor": {"name": "RA Advisor (BISR/BIRA)", "port": 8005, "online": ra_ok},
        "retest": {"name": "Retest Reduction AI", "port": 8002, "online": retest_ok},
        "shmoo": {"name": "Shmoo ML", "port": 8006, "online": shmoo_ok},
        "stil": {"name": "STIL Test Setup", "port": 8007, "online": stil_ok},
        "stil_prioritization": {"name": "Log Analyzer - Production", "port": 8009, "online": stil_prio_ok},
        "test_time": {"name": "Vector Memory Opt", "port": 8008, "online": tt_ok},
        "yield_advisor": {"name": "Yield Improvement Advisor", "port": 8003, "online": yield_ok},
    }
    _MCP_STATUS_CACHE["ts"] = now
    _MCP_STATUS_CACHE["services"] = services_payload
    online_count = sum(1 for v in services_payload.values() if v["online"])
    total_count = len(services_payload)

    return {
        "status": "connected" if online_count > 0 else "offline",
        "all_online": online_count == total_count,
        "online_services_count": online_count,
        "total_services_count": total_count,
        "tools_count": len(MCP_REGISTERED_TOOLS),
        "cached": False,
        "services": services_payload,
        "tools": MCP_REGISTERED_TOOLS,
    }


@app.get("/api/mcp/local-model")
async def get_local_model():
    from mcp_router import local_model_status
    return await local_model_status()


class CopilotContext(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    wafer_id: Optional[str] = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
    lot_id: Optional[str] = Field(None, max_length=64, pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


class CopilotQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=1500)
    context: Optional[CopilotContext] = None
    provider: Literal["local", "openai"] = "local"
    model: Optional[str] = Field(None, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")


class _RequestWindow:
    """Shared per process. The desktop proxy may map all callers to localhost."""

    def __init__(self, limit):
        self.limit = limit
        self.times = deque()
        self.lock = Lock()

    def admit(self):
        with self.lock:
            now = _time.monotonic()
            while self.times and now - self.times[0] >= 60:
                self.times.popleft()
            if len(self.times) >= self.limit:
                return False
            self.times.append(now)
            return True


_chat_window = _RequestWindow(20)
_tool_window = _RequestWindow(60)
_inference_slot = Lock()


def _busy():
    return JSONResponse(
        status_code=429, headers={"Retry-After": "60"},
        content={"reply": "Copilot is busy. Please retry shortly.", "mode": "busy", "ok": False},
    )


@app.post("/api/mcp/copilot")
async def copilot_chat(payload: CopilotQuery, request: Request):
    # The key belongs only to this request. Never persist it or use the dashboard auth token.
    api_key = request.headers.get("x-ate-model-key") if payload.provider == "openai" else None
    if payload.provider == "openai" and (
        not api_key or len(api_key) > 512 or not api_key.isascii() or not payload.model
    ):
        return JSONResponse(status_code=422, content={"mode": "unavailable",
                            "reply": "Enter the API key and model in MCP Config."})
    if not _chat_window.admit() or not _inference_slot.acquire(blocking=False):
        return _busy()
    try:
        from mcp_router import route_and_execute

        context = payload.context or CopilotContext()
        return await route_and_execute(
            payload.query, health_reader=get_mcp_status,
            wafer_id=context.wafer_id, lot_id=context.lot_id,
            provider=payload.provider, model=payload.model, api_key=api_key,
        )
    except Exception:
        # Never include model payloads, environment values or SQL errors in responses.
        return {"reply": "Copilot could not retrieve a result.", "mode": "unavailable",
                "data": None, "tools_called": [], "engine_used": None}
    finally:
        _inference_slot.release()


class HealthArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    refresh: bool = False


class JobArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    run_id: str = Field(max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")


class CatalogArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    agent: str = Field("all", max_length=32, pattern=r"^[a-z_]+$")
    lot_id: str = Field("", max_length=64, pattern=r"^[A-Za-z0-9_.-]*$")


# The local HTTP dashboard has a smaller surface than a trusted stdio MCP client.
_HTTP_READS = {"suite_health": HealthArgs, "get_job_status": JobArgs, "list_context": CatalogArgs}


@app.post("/api/mcp/tools/{tool_name}")
async def mcp_tool_proxy(tool_name: str, request: Request):
    schema = _HTTP_READS.get(tool_name)
    if schema is None:
        return JSONResponse({"ok": False, "error": "Tool unavailable over HTTP"}, status_code=403)
    if not _tool_window.admit():
        return _busy()
    try:
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > 4096:
                return JSONResponse({"ok": False, "error": "Payload too large"}, status_code=413)
            raw.extend(chunk)
        args = schema.model_validate_json(bytes(raw))
    except ValueError:
        return JSONResponse({"ok": False, "error": "Invalid tool arguments"}, status_code=422)
    try:
        import mcp_server as ms

        if tool_name == "suite_health":
            result = await ms._probe_all_health(refresh=args.refresh)
        elif tool_name == "list_context":
            if args.agent != "all" and args.agent not in ms.AGENTS:
                return JSONResponse({"ok": False, "error": "Invalid agent"}, status_code=422)
            result = await ms.list_context(agent=args.agent, lot_id=args.lot_id)
        elif tool_name == "get_job_status":
            result = await ms.get_job_status(run_id=args.run_id)
        else:
            return JSONResponse({"ok": False}, status_code=403)
        payload = getattr(result, "structured_content", None)
        if payload is None:
            payload = result.model_dump(mode="json") if hasattr(result, "model_dump") else result
        return {"ok": True, "tool": tool_name, "result": payload}
    except Exception:
        return JSONResponse({"ok": False, "error": "MCP read failed"}, status_code=503)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
