"""
Verilumen ATE — Unified backend (hub + supervised companions)
=============================================================
One entrypoint starts:

  :8000  ATE hub (ate_backend) + MCP / Copilot   ← this process
  :8001  DTL FastAPI + SPA                       ← child process
  :8002  Retest FastAPI + SPA                    ← child process
  :8003  Yield FastAPI + SPA                     ← child process
  :8004  Log Analyzer FastAPI + SPA              ← child process
  :8005  RA Advisor FastAPI + SPA                ← child process
  :8006  Shmoo ML FastAPI                        ← child process
  :8007  STIL setup FastAPI                      ← child process
  :8008  Test Time Opt FastAPI + SPA             ← child process
  :8009  STIL File Prioritization FastAPI + SPA  ← child process
  :8010  Load Board Configurator FastAPI + SPA   ← child process
  :8011  DC Parametric (B04) FastAPI + SPA       ← child process
  :8012  MBIST Optimizer FastAPI + SPA           ← child process
  :8013  Scan Chain Diagnosis FastAPI + SPA      ← child process
  :8014  IDDQ Optimizer FastAPI + SPA            ← child process

Companions are **subprocesses** (not in-process threads). Loading every ML stack
into one Python address space exhausted Windows pagefile on this machine and
blocked the hub event loop — breaking /api/mcp/*.

Usage
-----
  set VERILUMEN_UNIFIED=1
  python run_suite.py

  # hub + companions only:
  python -m uvicorn unified_backend:app --host 127.0.0.1 --port 8000

Classic multi-process (run_suite spawns backends itself):
  set VERILUMEN_UNIFIED=0
"""

from __future__ import annotations

import asyncio
import atexit
import os
import shutil
import signal
import socket
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
LOGS_DIR = ROOT / ".suite_logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

_PATHS = [
    ROOT,
    ROOT / "packages",
    ROOT / "tools" / "ate_frontend",
]
for p in _PATHS:
    s = str(p)
    if p.is_dir() and s not in sys.path:
        sys.path.insert(0, s)

import ate_backend as _ate  # noqa: E402

app = _ate.app
_ate_lifespan = _ate.lifespan

_child_procs: List[subprocess.Popen] = []
_child_map: Dict[str, subprocess.Popen] = {}
_companion_status: Dict[str, Any] = {}
_specs_registry: List[Tuple[str, int, List[str], Path, dict]] = []
_cleaned = False


def _mark(name: str, port: int, ok: bool, detail: str = "") -> None:
    _companion_status[name] = {"port": port, "online": ok, "detail": detail}
    tag = "OK" if ok else "FAIL"
    print(f"[unified] {tag} {name} :{port} {detail}".rstrip(), flush=True)


def _is_port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.4)
            return s.connect_ex((host, port)) == 0
    except Exception:
        return False


def _popen(cmd: List[str], *, cwd: Path, env: Optional[dict] = None, name: str = "child") -> subprocess.Popen:
    log_path = LOGS_DIR / f"{name}.log"
    log_file = open(log_path, "a", encoding="utf-8", errors="replace")
    kwargs: Dict[str, Any] = {
        "cwd": str(cwd),
        "env": env or os.environ.copy(),
        "stdout": log_file,
        "stderr": log_file,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    proc = subprocess.Popen(cmd, **kwargs)
    _child_procs.append(proc)
    return proc


def _terminate_children() -> None:
    global _cleaned
    if _cleaned:
        return
    _cleaned = True
    for proc in list(_child_procs):
        try:
            if proc.poll() is None:
                if os.name == "nt":
                    proc.send_signal(signal.CTRL_BREAK_EVENT)  # type: ignore[attr-defined]
                else:
                    proc.terminate()
        except Exception:
            pass
    for proc in list(_child_procs):
        try:
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    _child_procs.clear()
    _child_map.clear()


atexit.register(_terminate_children)


def _spawn_companion(name: str, port: int, cmd: List[str], cwd: Path, env: dict) -> None:
    if not cwd.is_dir():
        _mark(name, port, False, f"cwd missing: {cwd}")
        return
    if _is_port_open(port):
        _mark(name, port, True, "port already active")
        return
    try:
        proc = _popen(cmd, cwd=cwd, env=env, name=name)
        _child_map[name] = proc
        _mark(name, port, True, f"pid={proc.pid}")
    except Exception as exc:
        _mark(name, port, False, str(exc))


def _start_all_companions() -> None:
    """Spawn each agent as its own process — keeps hub/MCP memory & event loop free."""
    global _specs_registry
    py = sys.executable
    node_exe = shutil.which("node") or "node"
    bind_host = os.environ.get("VERILUMEN_BIND_HOST", "127.0.0.1").strip() or "127.0.0.1"
    base_env = os.environ.copy()
    base_env["VERILUMEN_UNIFIED"] = "1"
    base_env["HOST"] = bind_host

    specs = [
        (
            "shmoo",
            8006,
            [py, "run.py"],
            ROOT / "tools" / "shmoo_ml",
            {**base_env, "PORT": "8006", "PYTHONPATH": str(ROOT / "tools" / "shmoo_ml" / "src")},
        ),
        (
            "dtl",
            8001,
            [
                py, "-m", "uvicorn", "dtl_agent.api.app:create_app", "--factory",
                "--host", bind_host, "--port", "8001",
            ],
            ROOT / "tools" / "dtl",
            {**base_env, "PYTHONPATH": str(ROOT / "tools" / "dtl" / "src") + os.pathsep + str(ROOT / "packages")},
        ),
        (
            "retest",
            8002,
            [
                py, "-m", "uvicorn", "retest_ai.api.main:app",
                "--host", bind_host, "--port", "8002",
            ],
            ROOT / "tools" / "retest_reduction",
            {**base_env, "PYTHONPATH": str(ROOT / "tools" / "retest_reduction") + os.pathsep + str(ROOT / "packages")},
        ),
        (
            "yield",
            8003,
            [
                py, "-m", "uvicorn", "yield_improvement.api.app:create_app", "--factory",
                "--host", bind_host, "--port", "8003",
            ],
            ROOT / "Yeild-Adivisor" / "Yeild-Adivisor-main",
            {
                **base_env,
                "PYTHONPATH": str(ROOT / "Yeild-Adivisor" / "Yeild-Adivisor-main" / "src")
                + os.pathsep
                + str(ROOT / "packages"),
            },
        ),
        (
            "log_analyzer",
            8004,
            [
                py, "-m", "uvicorn", "api.app:create_app", "--factory",
                "--host", bind_host, "--port", "8004",
            ],
            ROOT / "log analyzer" / "log analyzer" / "adaptive_scan_agent",
            {
                **base_env,
                "PYTHONPATH": str(
                    ROOT / "log analyzer" / "log analyzer" / "adaptive_scan_agent" / "src"
                )
                + os.pathsep
                + str(ROOT / "packages"),
            },
        ),
        (
            "ra_advisor",
            8005,
            [
                py, "-m", "uvicorn", "api.main:app",
                "--host", bind_host, "--port", "8005",
            ],
            ROOT / "tools" / "ra_advisor",
            {**base_env, "PYTHONPATH": str(ROOT / "tools" / "ra_advisor")},
        ),
        (
            "stil",
            8007,
            [py, "server.py"],
            ROOT / "still" / "still" / "dashboard",
            {**base_env, "PORT": "8007"},
        ),
    ]

    tto_server = ROOT / "tools" / "test_time_opt" / "server" / "app.py"
    if tto_server.is_file():
        specs.append((
            "test_time",
            8008,
            [
                py, "-m", "uvicorn", "server.app:app",
                "--host", bind_host, "--port", "8008",
            ],
            ROOT / "tools" / "test_time_opt",
            {
                **base_env,
                "PORT": "8008",
                "PYTHON": py,
                "PYTHONPATH": str(ROOT / "tools" / "test_time_opt") + os.pathsep + str(ROOT / "packages"),
            },
        ))

    stil_prio_dir = ROOT / "tools" / "stil_prioritization"
    if (stil_prio_dir / "src" / "dashboard_api" / "app.py").is_file():
        specs.append((
            "stil_prioritization",
            8009,
            [
                py, "-m", "uvicorn", "dashboard_api.app:app",
                "--host", bind_host, "--port", "8009",
            ],
            stil_prio_dir,
            {
                **base_env,
                "STIL_PRIORITIZATION_PORT": "8009",
                "PYTHONPATH": str(stil_prio_dir / "src") + os.pathsep + str(ROOT / "packages"),
            },
        ))

    lbc_dir = ROOT / "tools" / "load_board_configurator"
    if (lbc_dir / "app" / "main.py").is_file():
        specs.append((
            "load_board",
            8010,
            [
                py, "-m", "uvicorn", "app.main:app",
                "--host", bind_host, "--port", "8010",
            ],
            lbc_dir,
            {
                **base_env,
                "LBC_PORT": "8010",
                "PYTHONPATH": str(lbc_dir) + os.pathsep + str(ROOT / "packages"),
            },
        ))

    dc_dir = ROOT / "tools" / "dc_parametric"
    if (dc_dir / "app.py").is_file():
        specs.append((
            "dc_parametric",
            8011,
            [
                py, "-m", "uvicorn", "dc_parametric.app:app",
                "--host", "127.0.0.1", "--port", "8011",
            ],
            dc_dir,
            {
                **base_env,
                "DC_PARAMETRIC_PORT": "8011",
                "PYTHONPATH": str(ROOT / "tools") + os.pathsep + str(ROOT / "packages"),
            },
        ))

    mbist_backend_dir = ROOT / "tools" / "MBIST-OPTIMIZER" / "backend"
    if (mbist_backend_dir / "app" / "main.py").is_file():
        mbist_venv_py = (
            mbist_backend_dir / ".venv" / "Scripts" / "python.exe"
            if os.name == "nt"
            else mbist_backend_dir / ".venv" / "bin" / "python"
        )
        mbist_py = str(mbist_venv_py) if mbist_venv_py.is_file() else py
        specs.append((
            "mbist_optimizer",
            8012,
            [
                mbist_py, "-m", "uvicorn", "app.main:app",
                "--host", "127.0.0.1", "--port", "8012",
            ],
            mbist_backend_dir,
            {
                **base_env,
                "MBIST_SUITE_MODE": "1",
                "MBIST_PORT": "8012",
                "PYTHONPATH": str(mbist_backend_dir) + os.pathsep + str(ROOT / "packages"),
            },
        ))

    scd_dir = ROOT / "tools" / "scan_chain_diagnosis"
    if (scd_dir / "api" / "main.py").is_file():
        specs.append((
            "scan_chain_diagnosis",
            8013,
            [
                py, "-m", "uvicorn", "api.main:app",
                "--host", "127.0.0.1", "--port", "8013",
            ],
            scd_dir,
            {
                **base_env,
                "SCDA_PORT": "8013",
                "PYTHONPATH": str(scd_dir) + os.pathsep + str(scd_dir / "src") + os.pathsep + str(ROOT / "packages"),
            },
        ))

    iddq_dir = ROOT / "tools" / "iddq_opt"
    if (iddq_dir / "server" / "app.py").is_file():
        specs.append((
            "iddq_opt",
            8014,
            [
                py, "-m", "uvicorn", "server.app:app",
                "--host", bind_host, "--port", "8014",
            ],
            iddq_dir,
            {
                **base_env,
                "IDDQ_PORT": "8014",
                "PYTHONPATH": str(iddq_dir) + os.pathsep + str(ROOT / "packages"),
            },
        ))

    _specs_registry = specs

    for name, port, cmd, cwd, env in specs:
        _spawn_companion(name, port, cmd, cwd, env)


async def _supervise_companions() -> None:
    """Auto-recover any dead companion processes every 5 seconds."""
    while True:
        try:
            await asyncio.sleep(5.0)
            for name, port, cmd, cwd, env in _specs_registry:
                proc = _child_map.get(name)
                if proc is not None and proc.poll() is not None:
                    # Child process exited; try to resurrect if port not held
                    if not _is_port_open(port):
                        print(f"[unified] Companion '{name}' (:{port}) exited (code {proc.returncode}). Auto-recovering…", flush=True)
                        _spawn_companion(name, port, cmd, cwd, env)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            print(f"[unified] Supervisor check warning: {exc}", flush=True)


@asynccontextmanager
async def _unified_lifespan(application):
    supervisor_task = None
    async with _ate_lifespan(application):
        if os.environ.get("VERILUMEN_UNIFIED", "1").strip().lower() not in (
            "0",
            "false",
            "no",
            "off",
        ):
            print("[unified] Spawning companion agent processes…", flush=True)
            await asyncio.to_thread(_start_all_companions)
            await asyncio.sleep(2.0)
            supervisor_task = asyncio.create_task(_supervise_companions())
        try:
            yield
        finally:
            print("[unified] Stopping companion processes…", flush=True)
            if supervisor_task:
                supervisor_task.cancel()
                try:
                    await supervisor_task
                except asyncio.CancelledError:
                    pass
            await asyncio.to_thread(_terminate_children)


app.router.lifespan_context = _unified_lifespan


@app.get("/api/unified/status")
async def unified_status():
    live = 0
    for name, meta in _companion_status.items():
        proc = _child_map.get(name)
        if proc is not None:
            ret = proc.poll()
            if ret is None:
                meta["online"] = True
                meta["detail"] = f"pid={proc.pid}"
                live += 1
            else:
                meta["online"] = False
                meta["detail"] = f"crashed (exit_code={ret})"
        elif _is_port_open(meta.get("port", 0)):
            meta["online"] = True
            live += 1
    return {
        "status": "online",
        "mode": "unified_hub_plus_subprocess_companions",
        "hub": "ate_backend:8000",
        "companions": _companion_status,
        "companions_online": live,
        "companions_total": len(_companion_status),
        "children": len(_child_procs),
        "hint": "Hub stays lean; agents are supervised child processes. Auto-recovers on crash.",
    }


@app.post("/api/unified/restart/{companion_name}")
async def restart_companion(companion_name: str):
    matched = [s for s in _specs_registry if s[0] == companion_name]
    if not matched:
        return {"ok": False, "error": f"Unknown companion '{companion_name}'"}
    name, port, cmd, cwd, env = matched[0]
    proc = _child_map.get(name)
    if proc and proc.poll() is None:
        try:
            proc.kill()
        except Exception:
            pass
    _spawn_companion(name, port, cmd, cwd, env)
    return {"ok": True, "restarted": name, "port": port}


if __name__ == "__main__":
    import uvicorn

    os.environ.setdefault("VERILUMEN_UNIFIED", "1")
    _bind_host = os.environ.get("VERILUMEN_BIND_HOST", "127.0.0.1").strip() or "127.0.0.1"
    uvicorn.run("unified_backend:app", host=_bind_host, port=8000, reload=False)
