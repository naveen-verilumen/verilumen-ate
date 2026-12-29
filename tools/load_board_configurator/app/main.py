"""V93000 Load Board Configurator - FastAPI agent (M9).  Run: python -m app.main   (binds 127.0.0.1 only)"""
import os, re
from typing import Optional

from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask

from app import config, service
from app.schemas import AnalyzeRequest
from app.service import ApiError

app = FastAPI(title="Load Board Configurator", version="0.9.0")

from pathlib import Path as _SuitePath
import sys as _suite_sys

_packages = _SuitePath(__file__).resolve().parents[3] / "packages"
if (_packages / "verilumen_db" / "capture.py").is_file():
    if str(_packages) not in _suite_sys.path:
        _suite_sys.path.insert(0, str(_packages))
    from verilumen_db.capture import Capture
    app.add_middleware(Capture, agent="load_board")
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"], allow_credentials=False)

_ID = re.compile(r"^[0-9a-f]{16}$")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = config.CSP
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.exception_handler(ApiError)
async def api_error(_, e: ApiError):
    return JSONResponse({"detail": e.msg}, status_code=e.status)


@app.exception_handler(Exception)
async def any_error(_, e: Exception):
    return JSONResponse({"detail": "Internal error"}, status_code=500)      # no trace, no paths


def _check_id(x):
    if not _ID.match(x):
        raise ApiError(422, "Malformed id")
    return x


@app.get("/health")
def health():
    return {"status": "ok", "agent": config.AGENT_ID}


@app.get("/api/tto/optimization")
def tto():
    """PLACEHOLDER until M11 (needs the TTO owner's decision on the time mapping)."""
    return {"status": "not_implemented", "source": "demo", "block_id": config.AGENT_ID, "baseline_ms": None,
            "optimized_ms": None, "saved_ms": None, "escape_risk_ppm": 0,
            "note": "M11 pending: time mapping and escape_risk_ppm are decisions for the TTO block owner."}


@app.get("/api/config/defaults")
def config_defaults():
    return service.defaults()


@app.post("/api/pinlist/validate")
async def pinlist_validate(file: UploadFile = File(...)):
    data = await file.read(config.MAX_UPLOAD_BYTES + 1)
    return service.validate_upload(file.filename, data)


@app.post("/api/analyze")
def analyze(req: AnalyzeRequest):
    return service.run_analysis(req)


@app.get("/api/demo")
def demo():
    return service.run_analysis(AnalyzeRequest())


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    return service.get_job(_check_id(job_id))


@app.get("/api/pinmap/{run_id}")
def pinmap(run_id: str, site: Optional[str] = Query(None, pattern=r"^S\d{1,2}$"), card: Optional[str] = Query(None, max_length=32, pattern=r"^[A-Za-z0-9_]+$"),
           page: int = Query(1, ge=1, le=100000), page_size: int = Query(100, ge=1, le=500)):
    return service.pinmap_page(_check_id(run_id), site, card, page, page_size)


@app.get("/api/report/{run_id}")
def report(run_id: str):
    path = service.build_report_file(_check_id(run_id))
    return FileResponse(path, filename="LoadBoard_Configurator_Report.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        background=BackgroundTask(os.remove, path))


# M9.5: the SPA mount must come after every /api/* route.
service.try_mount_spa(app)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT)
