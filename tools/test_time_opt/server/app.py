"""FastAPI server for ATE Test Time & Vector Memory Optimization."""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from log_fail_analyzer import analyze_uploaded_files

WORKER = ROOT / "ate_live_worker.py"
DEFAULT_STIL = (
    Path(os.environ.get("USERPROFILE", "") or "")
    / "Downloads"
    / "Production_SCAN_stuck_at_1000pat.stil"
)
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _resolve_upload_dir() -> Path:
    tmp = os.environ.get("TEMP") or os.environ.get("TMP") or tempfile.gettempdir()
    upload_dir = Path(tmp) / "verilumen-tto-uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


UPLOAD_DIR = _resolve_upload_dir()
LOG_DIR = UPLOAD_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Active simulation worker handles keyed by jobId: (Popen, stdin Lock)
jobs: dict[str, tuple[subprocess.Popen[str], threading.Lock]] = {}
jobs_lock = threading.Lock()


def _resolve_python() -> str:
    for env_key in ("PYTHON", "VERILUMEN_PYTHON"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return val
    # Packaged layout: resources/suite/tools/test_time_opt -> resources/python/python.exe
    bundled = ROOT.parent.parent.parent / "python" / "python.exe"
    if bundled.is_file():
        return str(bundled)
    return sys.executable or "python"


def _demo_datasets_root() -> Path | None:
    env = os.environ.get("VERILUMEN_DEMO_DATASETS", "").strip()
    if env and Path(env).exists():
        return Path(env)
    for candidate in (
        ROOT.parent.parent / "demo_datasets",
        ROOT.parent.parent.parent / "demo_datasets",
    ):
        if candidate.exists():
            return candidate.resolve()
    return None


def _demo_stil_path() -> Path | None:
    root = _demo_datasets_root()
    if not root:
        return None
    stil = root / "test_time" / "pre test" / "Production_SCAN_stuck_at_1000pat.stil"
    return stil if stil.is_file() else None


def _demo_logs_dir() -> Path | None:
    root = _demo_datasets_root()
    if not root:
        return None
    log_dir = root / "test_time" / "post process" / "LOT_1_Center"
    return log_dir if log_dir.is_dir() else None


def _ensure_verilumen_packages() -> None:
    for parent in (ROOT, ROOT.parent, ROOT.parent.parent, ROOT.parent.parent.parent):
        pkg_dir = parent / "packages"
        if (pkg_dir / "verilumen_spa").is_dir():
            if str(pkg_dir) not in sys.path:
                sys.path.insert(0, str(pkg_dir))
            return


app = FastAPI(title="ATE Test Time & Vector Memory Optimizer API", version="2.0.0")

from pathlib import Path as _SuitePath
import sys as _suite_sys

_packages = _SuitePath(__file__).resolve().parents[3] / "packages"
if (_packages / "verilumen_db" / "capture.py").is_file():
    if str(_packages) not in _suite_sys.path:
        _suite_sys.path.insert(0, str(_packages))
    from verilumen_db.capture import Capture
    app.add_middleware(Capture, agent="test_time")

_ALLOWED_ORIGINS = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8008",
    "http://localhost:8008",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
] + [
    s.strip()
    for s in os.environ.get("VERILUMEN_CORS_ORIGINS", "").split(",")
    if s.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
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


@app.get("/health")
@app.get("/api/health")
def health():
    return {
        "ok": True,
        "status": "ok",
        "service": "test_time_opt",
        "defaultStilExists": DEFAULT_STIL.is_file(),
    }


def _sse_line(obj: dict[str, Any]) -> str:
    return f"data: {json.dumps(obj, separators=(',', ':'))}\n\n"


def _stream_worker(request: Request, stil_path: Path) -> StreamingResponse:
    async def _event_stream():
        if not stil_path.is_file():
            yield _sse_line({"type": "error", "message": f"STIL not found: {stil_path}"})
            return

        job_id = str(uuid.uuid4())
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()

        yield _sse_line({"type": "job", "jobId": job_id})
        yield _sse_line({"type": "status", "message": "Starting simulation worker…"})

        args = [
            _resolve_python(),
            str(WORKER),
            "--stil",
            str(stil_path),
            "--dropout",
            "0",
            "--budget-mb",
            "0",
            "--min-frac",
            "0.2",
            "--max-frac",
            "0.6",
            "--bits-per-pin",
            "2",
            "--period-ns",
            "100",
            "--max-patterns",
            "0",
            "--refresh-every",
            "25",
        ]
        env = {
            **os.environ,
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUNBUFFERED": "1",
        }
        popen_kwargs: dict[str, Any] = {
            "cwd": str(ROOT),
            "env": env,
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if sys.platform == "win32":
            popen_kwargs["creationflags"] = CREATE_NO_WINDOW

        try:
            proc = subprocess.Popen(args, **popen_kwargs)
        except Exception as exc:
            yield _sse_line({"type": "error", "message": str(exc)})
            return

        with jobs_lock:
            jobs[job_id] = (proc, threading.Lock())

        def _pump() -> None:
            def _read_stream(stream, kind: str) -> None:
                if stream is None:
                    return
                try:
                    for raw_line in iter(stream.readline, ""):
                        line = raw_line.strip()
                        if line:
                            loop.call_soon_threadsafe(queue.put_nowait, (kind, line))
                finally:
                    try:
                        stream.close()
                    except Exception:
                        pass

            t_out = threading.Thread(target=_read_stream, args=(proc.stdout, "stdout"), daemon=True)
            t_err = threading.Thread(target=_read_stream, args=(proc.stderr, "stderr"), daemon=True)
            t_out.start()
            t_err.start()
            t_out.join()
            t_err.join()
            code = proc.wait()
            loop.call_soon_threadsafe(queue.put_nowait, ("exit", code))

        threading.Thread(target=_pump, daemon=True).start()

        stderr_tail = ""
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    kind, payload = await asyncio.wait_for(queue.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    continue

                if kind == "stdout":
                    try:
                        yield _sse_line(json.loads(payload))
                    except json.JSONDecodeError:
                        yield _sse_line({"type": "log", "message": payload})
                elif kind == "stderr":
                    stderr_tail = f"{stderr_tail}{payload}\n"[-4000:]
                    yield _sse_line({"type": "log", "message": payload})
                elif kind == "exit":
                    if payload not in (0, None):
                        tail_lines = " ".join(stderr_tail.strip().splitlines()[-3:])
                        msg = (
                            f"Worker exited with code {payload}: {tail_lines}"
                            if tail_lines
                            else f"Worker exited with code {payload}"
                        )
                        yield _sse_line({"type": "error", "message": msg})
                    break
        finally:
            with jobs_lock:
                jobs.pop(job_id, None)
            if proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=2)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/seed")
async def seed_worker(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    job_id = body.get("jobId")
    if not job_id:
        return JSONResponse({"error": "jobId required"}, status_code=400)

    with jobs_lock:
        entry = jobs.get(str(job_id))
    if not entry:
        return JSONResponse(
            {"error": "Job not waiting for seed (expired or done)"}, status_code=404
        )

    proc, stdin_lock = entry
    if proc.stdin is None or proc.poll() is not None:
        return JSONResponse(
            {"error": "Job not waiting for seed (expired or done)"}, status_code=404
        )

    pattern_id = body.get("pattern_id")
    auto = bool(body.get("auto"))
    if auto:
        payload: dict[str, Any] = {"auto": True, "pattern_id": 0 if pattern_id is None else pattern_id}
    else:
        try:
            payload = {"pattern_id": int(pattern_id) if pattern_id is not None else 0}
        except (TypeError, ValueError):
            payload = {"pattern_id": 0}

    try:
        with stdin_lock:
            proc.stdin.write(json.dumps(payload) + "\n")
            proc.stdin.flush()
        return {"ok": True, **payload}
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=500)


@app.post("/api/simulate")
async def simulate_upload(request: Request, stil: UploadFile | None = File(None)):
    if stil is None or not (stil.filename or "").strip():
        return JSONResponse({"error": "Upload a STIL file"}, status_code=400)

    safe_name = Path(stil.filename or "upload.stil").name
    dest = UPLOAD_DIR / f"{int(time.time() * 1000)}_{safe_name}"
    with dest.open("wb") as fh:
        while True:
            chunk = await stil.read(1024 * 1024)
            if not chunk:
                break
            fh.write(chunk)

    return _stream_worker(request, dest)


@app.get("/api/simulate-default")
async def simulate_default(request: Request):
    return _stream_worker(request, DEFAULT_STIL)


@app.get("/api/demo/simulate")
async def demo_simulate(request: Request):
    stil = _demo_stil_path()
    if not stil:
        return JSONResponse(
            {"error": "Demo STIL not found (set VERILUMEN_DEMO_DATASETS)"},
            status_code=404,
        )
    return _stream_worker(request, stil)


@app.get("/api/demo/logs")
def demo_logs():
    log_dir = _demo_logs_dir()
    if not log_dir:
        return JSONResponse({"error": "Demo log folder not found"}, status_code=404)

    files: list[dict[str, str]] = []
    for p in sorted(log_dir.rglob("*")):
        if p.is_file():
            rel = f"LOT_1_Center/{p.relative_to(log_dir).as_posix()}"
            files.append({"rel": rel, "name": p.name})
    return {"files": files}


@app.get("/api/demo/logs/file")
def demo_logs_file(rel: str = Query("")):
    log_dir = _demo_logs_dir()
    rel_clean = rel.replace("\\", "/")
    if not log_dir or not rel_clean or ".." in rel_clean:
        return JSONResponse({"error": "Invalid demo log path"}, status_code=400)

    allowed_root = log_dir.parent.resolve()
    target = (allowed_root / rel_clean.lstrip("/")).resolve()
    if not target.is_relative_to(allowed_root) or not target.is_file():
        return JSONResponse({"error": "Demo log file not found"}, status_code=404)

    return PlainTextResponse(target.read_text(encoding="utf-8", errors="replace"))


@app.post("/api/analyze-fails")
async def analyze_fails(request: Request):
    try:
        async with request.form(max_files=5000, max_fields=10000) as form:
            uploaded = [
                val
                for key, val in form.multi_items()
                if key == "logs" and hasattr(val, "read") and hasattr(val, "filename")
            ]
            if not uploaded:
                return JSONResponse(
                    {"error": "Upload one or more log folders/files"}, status_code=400
                )

            try:
                relative_paths = json.loads(str(form.get("relative_paths") or "[]"))
                selected_ids = json.loads(str(form.get("selected_ids") or "[]"))
                discarded_ids = json.loads(str(form.get("discarded_ids") or "[]"))
            except json.JSONDecodeError:
                return JSONResponse(
                    {"error": "Invalid JSON in relative_paths / selected_ids / discarded_ids"},
                    status_code=400,
                )

            if not selected_ids and not discarded_ids:
                return JSONResponse(
                    {"error": "Run a live simulation first so kept/discarded pattern lists are available"},
                    status_code=400,
                )

            batch_id = f"{int(time.time() * 1000)}_{secrets.token_hex(4)}"
            batch_dir = (LOG_DIR / batch_id).resolve()
            batch_dir.mkdir(parents=True, exist_ok=True)

            file_pairs: list[tuple[str, Path]] = []
            for idx, item in enumerate(uploaded):
                rel = (
                    str(relative_paths[idx])
                    if idx < len(relative_paths) and relative_paths[idx]
                    else (item.filename or f"file_{idx}.log")
                )
                safe_rel = rel.replace("\\", "/").lstrip("/").replace("..", "_")
                dest = (batch_dir / safe_rel).resolve()
                if not dest.is_relative_to(batch_dir):
                    safe_rel = Path(safe_rel).name or f"file_{idx}.log"
                    dest = batch_dir / safe_rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                data = await item.read()
                dest.write_bytes(data)
                file_pairs.append((safe_rel, dest))

        result = await run_in_threadpool(
            analyze_uploaded_files, file_pairs, selected_ids, discarded_ids
        )
        return result
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=500)


_ensure_verilumen_packages()
try:
    from verilumen_spa import mount_spa

    mount_spa(app, ROOT / "client" / "dist")
except Exception as _spa_exc:
    print(f"[test_time_opt] SPA mount skipped: {_spa_exc}")


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("PORT", "8008"))
    print(f"ATE vector-memory FastAPI app on http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
