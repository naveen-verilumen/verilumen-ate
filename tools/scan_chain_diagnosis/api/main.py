"""
Scan Diagnosis FastAPI shell.

Run from project root:
    python run.py   (127.0.0.1:8013)
"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from api.routers.diagnosis import router as diagnosis_router, tto_router  # noqa: E402

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Verify live diagnosis path on startup — fail loud in logs, not silent 960 fallback."""
    from api.adapters.diagnosis_service import validate_live_path

    result = validate_live_path()
    app.state.live_validation = result
    if result.get("ok"):
        log.info(
            "Live path OK: %s failures from %s logs (loader=%s)",
            result.get("failure_records"),
            result.get("log_file_count"),
            result.get("load_source"),
        )
    else:
        log.error("LIVE PATH VALIDATION FAILED: %s", result.get("errors"))
    yield


app = FastAPI(
    title="Scan Chain Diagnosis API",
    description="Thin FastAPI adapters over the existing Python diagnosis engine (algorithms unchanged).",
    version="1.0.0",
    lifespan=lifespan,
)

_packages = ROOT.parents[1] / "packages"
if (_packages / "verilumen_db" / "capture.py").is_file():
    if str(_packages) not in sys.path:
        sys.path.insert(0, str(_packages))
    from verilumen_db.capture import Capture
    app.add_middleware(Capture, agent="scan_chain_diagnosis")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
        "http://127.0.0.1:8013",
        "http://localhost:8013",
        "http://127.0.0.1:5182",
        "http://localhost:5182",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(diagnosis_router)
app.include_router(tto_router)


@app.middleware("http")
async def frame_ancestors(request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000"
    )
    return response


@app.get("/health")
def suite_health():
    """Suite liveness probe. Detailed engine status stays at /api/v1/health."""
    return {"status": "ok", "agent": "scan_chain_diagnosis"}


# Serve the built SPA after all API routes using the shared monorepo helper.
try:
    from packages.verilumen_spa.mount import ensure_packages_path, mount_spa
except ImportError:
    try:
        from verilumen_spa.mount import ensure_packages_path, mount_spa
    except ImportError:
        ensure_packages_path = None
        mount_spa = None

DIST = ROOT / "frontend" / "dist"
_mounted = False
if mount_spa is not None:
    if ensure_packages_path is not None:
        ensure_packages_path(Path(__file__).resolve())
    _mounted = mount_spa(app, DIST)
elif DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="spa")
    _mounted = True

if not _mounted:

    @app.get("/")
    def root():
        return {
            "service": "scan-chain-diagnosis-api",
            "docs": "/docs",
            "health": "/api/v1/health",
            "dashboard": "/api/v1/diagnosis/dashboard",
        }
