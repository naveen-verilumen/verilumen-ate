"""FastAPI web server for the STIL test-setup dashboard."""

from __future__ import annotations

import json
import mimetypes
import os
import sys
import urllib.parse
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cuda_job import cuda_info
from ltd_gbc import save_reviews, train_gbc
from optimize_setup import explain_many, optimize_many
from stil_setup import analyze_stil, compare_reports
from sys_stats import HwRecorder, system_util

STIL_DIR = Path(os.environ.get("STIL_DIR", str(ROOT.parent)))
STATIC = ROOT / "static"
HOST = os.environ.get("HOST", "127.0.0.1").strip() or "127.0.0.1"
PORT = int(os.environ.get("PORT", "8007"))

_NO_STORE = {"Cache-Control": "no-store"}


def _resolve_vl_ui_dir() -> Path | None:
    env_dir = os.environ.get("VERILUMEN_UI_DIR")
    candidates = [
        Path(env_dir) if env_dir else None,
        ROOT.parent.parent.parent / "packages" / "verilumen_ui",
        ROOT.parent.parent / "packages" / "verilumen_ui",
        ROOT.parent / "packages" / "verilumen_ui",
    ]
    for cand in candidates:
        if cand is not None and cand.is_dir():
            return cand.resolve()
    return None


VL_UI_DIR = _resolve_vl_ui_dir()


def list_stil_files() -> list[dict]:
    files = []
    for p in sorted(STIL_DIR.glob("*.stil")):
        files.append(
            {
                "name": p.name,
                "size_bytes": p.stat().st_size,
                "mtime": int(p.stat().st_mtime),
            }
        )
    return files


def _collect_stil_items(req: dict[str, Any]) -> list[dict[str, Any]]:
    """Build normalized path/raw-text items for optimize_many and explain_many."""
    items: list[dict[str, Any]] = []
    stil_root = STIL_DIR.resolve()
    for name in req.get("names") or []:
        path = (stil_root / Path(str(name)).name).resolve()
        if path.is_relative_to(stil_root) and path.is_file():
            items.append({"path": path})
    for item in req.get("uploads") or []:
        if not isinstance(item, dict):
            continue
        items.append(
            {
                "path": Path(str(item.get("name") or "upload.stil")),
                "text": str(item.get("text") or ""),
            }
        )
    return items


async def _parse_json_object(request: Request) -> tuple[dict[str, Any] | None, JSONResponse | None]:
    raw = await request.body()
    try:
        parsed = json.loads(raw.decode("utf-8") or "{}") if raw else {}
    except json.JSONDecodeError:
        return None, JSONResponse({"error": "invalid JSON"}, status_code=400)
    if not isinstance(parsed, dict):
        return {}, None
    return parsed, None


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    STATIC.mkdir(exist_ok=True)
    try:
        import torch

        if torch.cuda.is_available():
            torch.zeros(1, device="cuda")
            print(f"CUDA: {torch.cuda.get_device_name(0)}")
        else:
            print("CUDA: not available")
    except Exception as exc:
        print(f"CUDA init failed: {exc}")
    yield


app = FastAPI(title="STIL Test-Setup Optimizer API", version="2.0.0", lifespan=_lifespan)

from pathlib import Path as _SuitePath
import sys as _suite_sys

_packages = _SuitePath(__file__).resolve().parents[3] / "packages"
if (_packages / "verilumen_db" / "capture.py").is_file():
    if str(_packages) not in _suite_sys.path:
        _suite_sys.path.insert(0, str(_packages))
    from verilumen_db.capture import Capture
    app.add_middleware(Capture, agent="stil")

_DEFAULT_ORIGINS = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:8007",
    "http://localhost:8007",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
]
_EXTRA_ORIGINS = [
    o.strip() for o in os.environ.get("VERILUMEN_CORS_ORIGINS", "").split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_DEFAULT_ORIGINS + _EXTRA_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def allow_dashboard_iframe(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000"
    )
    if "x-frame-options" in response.headers:
        del response.headers["x-frame-options"]
    return response


@app.get("/vl-ui/{rel_path:path}")
def serve_verilumen_ui(rel_path: str):
    if VL_UI_DIR is None:
        return JSONResponse({"error": "not found"}, status_code=404)
    rel = urllib.parse.unquote(rel_path).lstrip("/\\")
    target = (VL_UI_DIR / rel).resolve()
    if not target.is_relative_to(VL_UI_DIR):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    if not target.is_file():
        return JSONResponse({"error": "not found"}, status_code=404)

    ctype, _ = mimetypes.guess_type(str(target))
    if target.suffix == ".woff2":
        ctype = "font/woff2"
    elif target.suffix == ".css":
        ctype = "text/css; charset=utf-8"
    return FileResponse(
        str(target),
        media_type=ctype or "application/octet-stream",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/health")
@app.get("/api/health")
def health():
    return JSONResponse(
        {"ok": True, "status": "ok", "service": "stil_setup", "version": "2.0.0"},
        headers=_NO_STORE,
    )


@app.get("/api/files")
def api_files():
    return JSONResponse(
        {"files": list_stil_files(), "folder": str(STIL_DIR)},
        headers=_NO_STORE,
    )


@app.get("/api/hw")
def api_hw():
    return JSONResponse(system_util(), headers=_NO_STORE)


@app.get("/api/analyze")
def api_analyze(name: str = Query("")):
    stil_root = STIL_DIR.resolve()
    path = (stil_root / Path(name).name).resolve()
    if not path.is_relative_to(stil_root) or not path.is_file():
        return JSONResponse({"error": f"STIL not found: {name}"}, status_code=404, headers=_NO_STORE)
    return JSONResponse(analyze_stil(path), headers=_NO_STORE)


@app.post("/api/analyze-upload")
async def api_analyze_upload(request: Request, name: str = Query("upload.stil")):
    raw = await request.body()
    text = raw.decode("utf-8", errors="replace")
    result = await run_in_threadpool(analyze_stil, Path(name), text)
    return JSONResponse(result, headers=_NO_STORE)


@app.post("/api/compare")
async def api_compare(request: Request):
    req, err = await _parse_json_object(request)
    if err is not None:
        return err

    def _run():
        stil_root = STIL_DIR.resolve()
        with HwRecorder() as rec:
            reports = []
            for name in req.get("names") or []:
                path = (stil_root / Path(str(name)).name).resolve()
                if path.is_relative_to(stil_root) and path.is_file():
                    reports.append(analyze_stil(path))
            for item in req.get("uploads") or []:
                if isinstance(item, dict):
                    reports.append(
                        analyze_stil(
                            Path(str(item.get("name") or "upload.stil")),
                            raw=str(item.get("text") or ""),
                        )
                    )
            compare = compare_reports(reports)
        return {
            "reports": reports,
            "compare": compare,
            "cuda": cuda_info(),
            "hw_peak": rec.snapshot(),
        }

    payload = await run_in_threadpool(_run)
    return JSONResponse(payload, headers=_NO_STORE)


@app.post("/api/optimize")
async def api_optimize(request: Request):
    req, err = await _parse_json_object(request)
    if err is not None:
        return err

    def _run():
        items = _collect_stil_items(req)
        with HwRecorder() as rec:
            payload = optimize_many(items, req.get("reviews") or {})
        payload["hw_peak"] = rec.snapshot()
        return payload

    payload = await run_in_threadpool(_run)
    return JSONResponse(payload, headers=_NO_STORE)


@app.post("/api/explain-setup")
async def api_explain_setup(request: Request):
    req, err = await _parse_json_object(request)
    if err is not None:
        return err

    items = _collect_stil_items(req)
    payload = await run_in_threadpool(explain_many, items)
    return JSONResponse(payload, headers=_NO_STORE)


@app.post("/api/review")
async def api_review(request: Request):
    req, err = await _parse_json_object(request)
    if err is not None:
        return err

    def _run():
        items = req.get("items") or []
        with HwRecorder() as rec:
            n = save_reviews(items)
            status = train_gbc()
        return {"saved": n, "model": status, "hw_peak": rec.snapshot()}

    payload = await run_in_threadpool(_run)
    return JSONResponse(payload, headers=_NO_STORE)


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
def api_unknown(rest: str):
    return JSONResponse({"error": "unknown endpoint"}, status_code=404, headers=_NO_STORE)


STATIC.mkdir(exist_ok=True)
app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")


def main() -> None:
    import uvicorn

    display_host = "localhost" if HOST in ("0.0.0.0", "") else HOST
    print(f"STIL setup dashboard (FastAPI): http://{display_host}:{PORT} (or http://127.0.0.1:{PORT})")
    print(f"Reading STILs from: {STIL_DIR}")
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
