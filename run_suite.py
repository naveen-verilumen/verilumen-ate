import atexit
import os
import sys
import subprocess
import time
import webbrowser
import signal
import socket
import shutil

# psutil is strongly recommended on Windows so npm/node child trees are killed
# (shell=True / CREATE_NEW_PROCESS_GROUP orphans are otherwise common).
try:
    import psutil
except ImportError:
    psutil = None
    print(
        "[run_suite] WARNING: psutil not installed — child cleanup may leave "
        "orphans on Windows. Install with: pip install psutil"
    )

processes = []  # list[subprocess.Popen]
_cleaned = False


SUITE_LOGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".suite_logs")
os.makedirs(SUITE_LOGS, exist_ok=True)
SERVICE_PORTS = [3000, 8000, 8001, 8002, 8003, 8004, 8005, 8006, 8007, 8008, 8009, 8010, 8011, 8012, 8013, 8014]


def _npm_cmd() -> str:
    """Resolve npm executable without requiring shell=True on Windows."""
    for name in ("npm.cmd", "npm.exe", "npm"):
        found = shutil.which(name)
        if found:
            return found
    return "npm.cmd" if os.name == "nt" else "npm"


def _popen(cmd, *, cwd=None, env=None, shell=False, name="proc"):
    """Spawn a tracked child process with Windows-safe flags and file logging."""
    log_path = os.path.join(SUITE_LOGS, f"{name}.log")
    log_file = open(log_path, "a", encoding="utf-8", errors="replace")
    kwargs = {
        "cwd": cwd,
        "env": env,
        "shell": shell,
        "stdout": log_file,
        "stderr": log_file,
    }
    if os.name == "nt" and not shell:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    proc = subprocess.Popen(cmd, **kwargs)
    processes.append(proc)
    return proc


def _run_npm(args, *, cwd=None, env=None, name="npm"):
    """Run npm safely across platforms, quoting Windows paths with spaces."""
    npm = _npm_cmd()
    if os.name == "nt":
        quoted = f'"{npm}"' if " " in npm else npm
        cmd_str = f"{quoted} " + " ".join(args)
        return _popen(cmd_str, cwd=cwd, env=env, shell=True, name=name)
    return _popen([npm] + args, cwd=cwd, env=env, name=name)


def free_stale_ports(ports):
    """Ensure no stale zombie processes hold our suite ports before startup."""
    if psutil is None:
        return
    current_pid = os.getpid()
    try:
        conns = psutil.net_connections(kind="inet")
    except Exception:
        return
    freed = set()
    for conn in conns:
        if conn.status == psutil.CONN_LISTEN and conn.laddr and conn.laddr.port in ports:
            pid = conn.pid
            if pid and pid != current_pid and pid not in freed:
                freed.add(pid)
                try:
                    p = psutil.Process(pid)
                    print(f"[run_suite] Freeing port {conn.laddr.port} from stale PID {pid} ({p.name()})…")
                    _terminate_tree(pid)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
    if freed:
        time.sleep(1.0)


def _terminate_tree(pid: int, grace_sec: float = 2.0) -> None:
    """Terminate a process and all descendants; force-kill after grace period."""
    if psutil is None:
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
        return
    try:
        parent = psutil.Process(pid)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return
    children = parent.children(recursive=True)
    for child in children:
        try:
            child.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    try:
        parent.terminate()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    _, alive = psutil.wait_procs([parent, *children], timeout=grace_sec)
    for leftover in alive:
        try:
            leftover.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass


def cleanup(sig=None, frame=None):
    global _cleaned
    if _cleaned:
        return
    _cleaned = True
    print("\nShutting down all dashboard suite services...")
    for p in list(processes):
        try:
            if p.poll() is None:
                _terminate_tree(p.pid)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
    processes.clear()
    print("Cleanup complete. Goodbye!")
    if sig is not None:
        sys.exit(0)


def wait_for_port(port, host="127.0.0.1", timeout=15):
    start_t = time.time()
    while time.time() - start_t < timeout:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except (OSError, ConnectionRefusedError):
            time.sleep(0.5)
    return False


# Register cleanup for Ctrl+C, SIGTERM, and normal interpreter exit
signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)
atexit.register(cleanup)

def main():
    root = os.path.dirname(os.path.abspath(__file__))
    # Default ON: one Python process hosts hub + agent listeners on original ports.
    # Set VERILUMEN_UNIFIED=0 for classic multi-process backends.
    unified = os.environ.get("VERILUMEN_UNIFIED", "1").strip().lower() not in (
        "0", "false", "no", "off",
    )

    print("=" * 60)
    print("          VERILUMEN SEMICONDUCTOR DASHBOARD SUITE")
    print("=" * 60)
    print(
        "Mode: UNIFIED single-process backends (VERILUMEN_UNIFIED=1)"
        if unified
        else "Mode: CLASSIC multi-process backends (VERILUMEN_UNIFIED=0)"
    )

    # Free any zombie processes holding our ports from interrupted previous runs
    free_stale_ports(SERVICE_PORTS)

    shmoo_api_key = os.environ.get("SHMOO_API_KEY", "").strip()
    try:
        from verilumen_secrets import get_shmoo_api_key, sync_mcp_config_files
        from pathlib import Path as _Path

        shmoo_api_key = get_shmoo_api_key(create_if_missing=True)
        sync_mcp_config_files(_Path(root), shmoo_api_key, python_exe=sys.executable)
    except Exception as exc:
        print(f"[secrets] Warning initializing Credential Manager token: {exc}")

    import secrets
    hub_token = os.environ.get("VERILUMEN_AUTH_TOKEN", "").strip() or secrets.token_urlsafe(32)
    service_env = {
        **os.environ,
        "VERILUMEN_AUTH_TOKEN": hub_token,
        "VERILUMEN_AUDIT_DIR": str(SUITE_LOGS),
        **({"SHMOO_API_KEY": shmoo_api_key} if shmoo_api_key else {}),
        "VERILUMEN_UNIFIED": "1" if unified else "0",
    }
    npm = _npm_cmd()

    shmoo_dir = os.path.join(root, "tools", "shmoo_ml")
    dtl_dir = os.path.join(root, "tools", "dtl")
    retest_dir = os.path.join(root, "tools", "retest_reduction")
    still_dir = os.path.join(root, "still", "still", "dashboard")
    yield_dir = os.path.join(root, "Yeild-Adivisor", "Yeild-Adivisor-main")
    log_analyzer_dir = os.path.join(root, "log analyzer", "log analyzer", "adaptive_scan_agent")
    ra_dir = os.path.join(root, "tools", "ra_advisor")
    ate_frontend_dir = os.path.join(root, "tools", "ate_frontend")
    test_time_dir = os.path.join(root, "tools", "test_time_opt")
    stil_prio_dir = os.path.join(root, "tools", "stil_prioritization")
    lbc_dir = os.path.join(root, "tools", "load_board_configurator")
    dc_dir = os.path.join(root, "tools", "dc_parametric")
    mbist_dir = os.path.join(root, "tools", "MBIST-OPTIMIZER")
    scd_dir = os.path.join(root, "tools", "scan_chain_diagnosis")
    iddq_dir = os.path.join(root, "tools", "iddq_opt")

    if unified:
        # Fresh clones don't track dist/ (gitignored); build any missing agent SPA once.
        spa_targets = [
            (test_time_dir, os.path.join(test_time_dir, "client"), os.path.join(test_time_dir, "client", "dist", "index.html"), "test_time_opt"),
            (os.path.join(dtl_dir, "frontend"), os.path.join(dtl_dir, "frontend"), os.path.join(dtl_dir, "frontend", "dist", "index.html"), "dtl"),
            (os.path.join(retest_dir, "frontend"), os.path.join(retest_dir, "frontend"), os.path.join(retest_dir, "frontend", "dist", "index.html"), "retest"),
            (os.path.join(yield_dir, "frontend"), os.path.join(yield_dir, "frontend"), os.path.join(yield_dir, "frontend", "dist", "index.html"), "yield"),
            (os.path.join(log_analyzer_dir, "frontend"), os.path.join(log_analyzer_dir, "frontend"), os.path.join(log_analyzer_dir, "frontend", "dist", "index.html"), "log_analyzer"),
            (os.path.join(ra_dir, "frontend"), os.path.join(ra_dir, "frontend"), os.path.join(ra_dir, "frontend", "dist", "index.html"), "ra_advisor"),
            (os.path.join(stil_prio_dir, "frontend"), os.path.join(stil_prio_dir, "frontend"), os.path.join(stil_prio_dir, "frontend", "dist", "index.html"), "stil_prioritization"),
            (os.path.join(lbc_dir, "frontend"), os.path.join(lbc_dir, "frontend"), os.path.join(lbc_dir, "frontend", "dist", "index.html"), "load_board_configurator"),
            (os.path.join(dc_dir, "frontend"), os.path.join(dc_dir, "frontend"), os.path.join(dc_dir, "frontend", "dist", "index.html"), "dc_parametric"),
            (os.path.join(mbist_dir, "frontend"), os.path.join(mbist_dir, "frontend"), os.path.join(mbist_dir, "frontend", "dist", "index.html"), "mbist_optimizer"),
            (os.path.join(scd_dir, "frontend"), os.path.join(scd_dir, "frontend"), os.path.join(scd_dir, "frontend", "dist", "index.html"), "scan_chain_diagnosis"),
            (os.path.join(iddq_dir, "frontend"), os.path.join(iddq_dir, "frontend"), os.path.join(iddq_dir, "frontend", "dist", "index.html"), "iddq_opt"),
        ]
        for build_cwd, install_cwd, dist_index, label in spa_targets:
            if os.path.isdir(build_cwd) and not os.path.isfile(dist_index):
                print(f"[unified-ui] Building missing SPA dist for {label}...")
                if not os.path.exists(os.path.join(install_cwd, "node_modules")):
                    subprocess.run([npm, "install"], cwd=install_cwd, check=False)
                if build_cwd != install_cwd and not os.path.exists(os.path.join(build_cwd, "node_modules")):
                    subprocess.run([npm, "install"], cwd=build_cwd, check=False)
                subprocess.run([npm, "run", "build"], cwd=build_cwd, check=False)

        print("\n[unified] Starting unified_backend on http://127.0.0.1:8000")
        print("          (companions: :8001 :8002 :8003 :8004 :8005 :8006 :8007 :8008 :8009 :8010 :8011 :8012 :8013 :8014)")
        try:
            _popen(
                [
                    sys.executable, "-m", "uvicorn", "unified_backend:app",
                    "--host", "127.0.0.1", "--port", "8000",
                ],
                cwd=root,
                env=service_env,
                name="unified_backend",
            )
        except Exception as e:
            print(f"Failed to start unified_backend: {e}")
    else:
        print("\n[1] Starting Shmoo ML FastAPI app on http://127.0.0.1:8006 ...")
        try:
            _popen([sys.executable, "run.py"], cwd=shmoo_dir, env=service_env, name="shmoo")
        except Exception as e:
            print(f"Failed to start Shmoo ML: {e}")

    # Test Time: in unified mode, supervised by unified_backend; in classic mode, start here
    if not unified:
        print("[2] Starting Test Time Opt (FastAPI :8008 + Vite :5173)...")
        try:
            if not os.path.exists(os.path.join(test_time_dir, "node_modules")):
                print("Installing node_modules for test_time_opt...")
                subprocess.run([npm, "install"], cwd=test_time_dir, check=False)
                subprocess.run([npm, "install", "--prefix", "client"], cwd=test_time_dir, check=False)
            _run_npm(["run", "dev"], cwd=test_time_dir, name="test_time")
        except Exception as e:
            print(f"Failed to start Test Time Opt: {e}")

    # ATE Next.js — the user-facing frontend process
    print("[3] Starting ATE Frontend Next.js hub on http://127.0.0.1:3000 ...")
    try:
        if not os.path.exists(os.path.join(ate_frontend_dir, "node_modules")):
            print("Installing node_modules for ate_frontend...")
            subprocess.run([npm, "install"], cwd=ate_frontend_dir, check=False)

        env_path = os.path.join(ate_frontend_dir, ".env.local")
        with open(env_path, "w") as f:
            f.write("NEXT_PUBLIC_API_BASE_URL=/api\n")
            f.write("API_PROXY_TARGET=http://127.0.0.1:8000\n")
            f.write("NEXT_PUBLIC_WS_URL=ws://127.0.0.1:8000/ws/test-floor\n")
            f.write("NEXT_PUBLIC_KPI_M_BIST_SHMOO_URL=http://127.0.0.1:8006\n")
            f.write("NEXT_PUBLIC_KPI_TEST_TIME_URL=http://127.0.0.1:8008\n")
            f.write("NEXT_PUBLIC_KPI_RETEST_URL=http://127.0.0.1:8002\n")
            f.write("NEXT_PUBLIC_KPI_DTL_URL=http://127.0.0.1:8001/three-month\n")
            f.write("NEXT_PUBLIC_KPI_LOG_ANALYZER_URL=http://127.0.0.1:8004\n")
            f.write("NEXT_PUBLIC_KPI_YIELD_URL=http://127.0.0.1:8003\n")
            f.write("NEXT_PUBLIC_KPI_STIL_PRIORITIZATION_URL=http://127.0.0.1:8009\n")
            f.write("NEXT_PUBLIC_KPI_LOAD_BOARD_URL=http://127.0.0.1:8010\n")
            f.write("NEXT_PUBLIC_KPI_DC_PARAMETRIC_URL=http://127.0.0.1:8011\n")
            f.write("NEXT_PUBLIC_KPI_MBIST_OPTIMIZER_URL=http://127.0.0.1:8012\n")
            f.write("NEXT_PUBLIC_KPI_SCAN_CHAIN_DIAGNOSIS_URL=http://127.0.0.1:8013\n")
            f.write("NEXT_PUBLIC_KPI_IDDQ_OPT_URL=http://127.0.0.1:8014\n")
            f.write("NEXT_PUBLIC_OFFLINE=1\n")

        if not unified:
            print("  -> Starting ATE Intelligence Local Backend on http://127.0.0.1:8000 ...")
            _popen([sys.executable, "ate_backend.py"], cwd=ate_frontend_dir, env=service_env, name="ate_backend")
        next_dev_dir = os.path.join(ate_frontend_dir, ".next-dev")
        if os.path.isdir(next_dev_dir):
            shutil.rmtree(next_dev_dir, ignore_errors=True)
        _run_npm(["run", "dev", "--", "--hostname", "127.0.0.1"], cwd=ate_frontend_dir,
                 env={**os.environ, "VERILUMEN_AUTH_TOKEN": hub_token}, name="frontend")
    except Exception as e:
        print(f"Failed to start ATE Frontend: {e}")

    if not unified:
        print("[4] Starting Dynamic Test Limits (DTL) Backend on http://127.0.0.1:8001 ...")
        try:
            dtl_env = {**service_env, "PYTHONPATH": os.path.join(dtl_dir, "src")}
            _popen(
                [sys.executable, "-m", "uvicorn", "dtl_agent.api.app:create_app", "--factory",
                 "--host", "127.0.0.1", "--port", "8001"],
                cwd=dtl_dir,
                env=dtl_env,
            )
        except Exception as e:
            print(f"Failed to start DTL Backend: {e}")

        dtl_frontend_dir = os.path.join(dtl_dir, "frontend")
        print("[5] Starting DTL React UI on http://127.0.0.1:5174 ...")
        try:
            if not os.path.exists(os.path.join(dtl_frontend_dir, "node_modules")):
                print("Installing node_modules for DTL frontend...")
                subprocess.run([npm, "install"], cwd=dtl_frontend_dir, check=False)
            _popen([npm, "run", "dev", "--", "--port", "5174"], cwd=dtl_frontend_dir)
        except Exception as e:
            print(f"Failed to start DTL Frontend: {e}")

        print("[6] Starting Retest AI Backend on http://127.0.0.1:8002 ...")
        try:
            retest_env = {**service_env, "PYTHONPATH": retest_dir}
            _popen(
                [sys.executable, "-m", "uvicorn", "retest_ai.api.main:app",
                 "--host", "127.0.0.1", "--port", "8002"],
                cwd=retest_dir,
                env=retest_env,
            )
        except Exception as e:
            print(f"Failed to start Retest AI Backend: {e}")

        retest_frontend_dir = os.path.join(retest_dir, "frontend")
        print("[7] Starting Retest AI React UI on http://127.0.0.1:5175 ...")
        try:
            if not os.path.exists(os.path.join(retest_frontend_dir, "node_modules")):
                print("Installing node_modules for Retest AI frontend...")
                subprocess.run([npm, "install"], cwd=retest_frontend_dir, check=False)
            _popen([npm, "run", "dev", "--", "--port", "5175"], cwd=retest_frontend_dir)
        except Exception as e:
            print(f"Failed to start Retest AI Frontend: {e}")

        print("[8] Starting STIL Test Setup Dashboard (FastAPI) on http://127.0.0.1:8007 ...")
        try:
            _popen([sys.executable, "server.py"], cwd=still_dir)
        except Exception as e:
            print(f"Failed to start STIL Test Setup Dashboard: {e}")

        print("[9] Starting Yield Improvement Advisor Backend on http://127.0.0.1:8003 ...")
        try:
            yield_env = {**service_env, "PYTHONPATH": os.path.join(yield_dir, "src")}
            _popen(
                [sys.executable, "-m", "uvicorn", "yield_improvement.api.app:create_app", "--factory",
                 "--host", "127.0.0.1", "--port", "8003"],
                cwd=yield_dir,
                env=yield_env,
            )
        except Exception as e:
            print(f"Failed to start Yield Advisor Backend: {e}")

        yield_fe_dir = os.path.join(yield_dir, "frontend")
        print("[10] Starting Yield Advisor React UI on http://127.0.0.1:5176 ...")
        try:
            if not os.path.exists(os.path.join(yield_fe_dir, "node_modules")):
                print("Installing node_modules for Yield Advisor frontend...")
                subprocess.run([npm, "install"], cwd=yield_fe_dir, check=False)
            _popen([npm, "run", "dev", "--", "--port", "5176"], cwd=yield_fe_dir)
        except Exception as e:
            print(f"Failed to start Yield Advisor Frontend: {e}")

        if os.path.isdir(log_analyzer_dir):
            print("[11] Starting Log Analyzer Backend on http://127.0.0.1:8004 ...")
            try:
                log_env = {**service_env, "PYTHONPATH": os.path.join(log_analyzer_dir, "src")}
                _popen(
                    [sys.executable, "-m", "uvicorn", "api.app:create_app", "--factory",
                     "--host", "127.0.0.1", "--port", "8004"],
                    cwd=log_analyzer_dir,
                    env=log_env,
                )
            except Exception as e:
                print(f"Failed to start Log Analyzer Backend: {e}")

            log_fe_dir = os.path.join(log_analyzer_dir, "frontend")
            print("[12] Starting Log Analyzer React UI on http://127.0.0.1:5177 ...")
            try:
                if not os.path.exists(os.path.join(log_fe_dir, "node_modules")):
                    print("Installing node_modules for Log Analyzer frontend...")
                    subprocess.run([npm, "install"], cwd=log_fe_dir, check=False)
                _popen(
                    [npm, "run", "dev", "--", "--port", "5177", "--host", "127.0.0.1"],
                    cwd=log_fe_dir,
                )
            except Exception as e:
                print(f"Failed to start Log Analyzer Frontend: {e}")

        if os.path.isdir(ra_dir):
            print("\nStarting RA Advisor on http://127.0.0.1:8005 ...")
            try:
                ra_env = {**service_env, "PYTHONPATH": ra_dir}
                _popen(
                    [sys.executable, "-m", "uvicorn", "api.main:app",
                     "--host", "127.0.0.1", "--port", "8005"],
                    cwd=ra_dir,
                    env=ra_env,
                )
            except Exception as e:
                print(f"Failed to start RA Advisor: {e}")

        if os.path.isdir(stil_prio_dir):
            print("[13] Starting STIL File Prioritization Backend on http://127.0.0.1:8009 ...")
            try:
                sp_env = {
                    **service_env,
                    "STIL_PRIORITIZATION_PORT": "8009",
                    "PYTHONPATH": os.path.join(stil_prio_dir, "src") + os.pathsep + os.path.join(root, "packages"),
                }
                _popen(
                    [sys.executable, "-m", "uvicorn", "dashboard_api.app:app",
                     "--host", "127.0.0.1", "--port", "8009"],
                    cwd=stil_prio_dir,
                    env=sp_env,
                    name="stil_prioritization",
                )
            except Exception as e:
                print(f"Failed to start STIL File Prioritization Backend: {e}")

            sp_fe_dir = os.path.join(stil_prio_dir, "frontend")
            if os.path.isdir(sp_fe_dir):
                print("[14] Starting STIL File Prioritization React UI on http://127.0.0.1:5179 ...")
                try:
                    if not os.path.exists(os.path.join(sp_fe_dir, "node_modules")):
                        print("Installing node_modules for STIL Prioritization frontend...")
                        subprocess.run([npm, "install"], cwd=sp_fe_dir, check=False)
                    _popen(
                        [npm, "run", "dev", "--", "--port", "5179", "--host", "127.0.0.1"],
                        cwd=sp_fe_dir,
                    )
                except Exception as e:
                    print(f"Failed to start STIL File Prioritization Frontend: {e}")

        if os.path.isdir(lbc_dir):
            print("[15] Starting Load Board Configurator Backend on http://127.0.0.1:8010 ...")
            try:
                lbc_env = {
                    **service_env,
                    "LBC_PORT": "8010",
                    "PYTHONPATH": lbc_dir + os.pathsep + os.path.join(root, "packages"),
                }
                _popen(
                    [sys.executable, "-m", "uvicorn", "app.main:app",
                     "--host", "127.0.0.1", "--port", "8010"],
                    cwd=lbc_dir,
                    env=lbc_env,
                    name="load_board",
                )
            except Exception as e:
                print(f"Failed to start Load Board Configurator Backend: {e}")

            lbc_fe_dir = os.path.join(lbc_dir, "frontend")
            if os.path.isdir(lbc_fe_dir):
                print("[16] Starting Load Board Configurator React UI on http://127.0.0.1:5180 ...")
                try:
                    if not os.path.exists(os.path.join(lbc_fe_dir, "node_modules")):
                        print("Installing node_modules for Load Board Configurator frontend...")
                        subprocess.run([npm, "install"], cwd=lbc_fe_dir, check=False)
                    _popen(
                        [npm, "run", "dev", "--", "--port", "5180", "--host", "127.0.0.1"],
                        cwd=lbc_fe_dir,
                    )
                except Exception as e:
                    print(f"Failed to start Load Board Configurator Frontend: {e}")

        if os.path.isdir(dc_dir):
            print("[17] Starting DC Parametric (B04) Backend on http://127.0.0.1:8011 ...")
            try:
                dc_env = {
                    **service_env,
                    "DC_PARAMETRIC_PORT": "8011",
                    "PYTHONPATH": os.path.join(root, "tools") + os.pathsep + os.path.join(root, "packages"),
                }
                _popen(
                    [sys.executable, "-m", "uvicorn", "dc_parametric.app:app",
                     "--host", "127.0.0.1", "--port", "8011"],
                    cwd=dc_dir,
                    env=dc_env,
                    name="dc_parametric",
                )
            except Exception as e:
                print(f"Failed to start DC Parametric Backend: {e}")

            dc_fe_dir = os.path.join(dc_dir, "frontend")
            if os.path.isdir(dc_fe_dir):
                print("[18] Starting DC Parametric React UI on http://127.0.0.1:5181 ...")
                try:
                    if not os.path.exists(os.path.join(dc_fe_dir, "node_modules")):
                        print("Installing node_modules for DC Parametric frontend...")
                        subprocess.run([npm, "install"], cwd=dc_fe_dir, check=False)
                    _popen(
                        [npm, "run", "dev", "--", "--port", "5181", "--host", "127.0.0.1"],
                        cwd=dc_fe_dir,
                    )
                except Exception as e:
                    print(f"Failed to start DC Parametric Frontend: {e}")

        mbist_backend_dir = os.path.join(mbist_dir, "backend")
        if os.path.isfile(os.path.join(mbist_backend_dir, "app", "main.py")):
            print("[18] Starting MBIST Optimizer on http://127.0.0.1:8012 ...")
            try:
                mbist_venv_py = os.path.join(
                    mbist_backend_dir, ".venv", "Scripts" if os.name == "nt" else "bin", "python.exe" if os.name == "nt" else "python"
                )
                mbist_py = mbist_venv_py if os.path.isfile(mbist_venv_py) else sys.executable
                mbist_env = {
                    **service_env,
                    "MBIST_SUITE_MODE": "1",
                    "MBIST_PORT": "8012",
                    "PYTHONPATH": mbist_backend_dir + os.pathsep + os.path.join(root, "packages"),
                }
                _popen(
                    [mbist_py, "-m", "uvicorn", "app.main:app",
                     "--host", "127.0.0.1", "--port", "8012"],
                    cwd=mbist_backend_dir,
                    env=mbist_env,
                    name="mbist_optimizer",
                )
            except Exception as e:
                print(f"Failed to start MBIST Optimizer: {e}")

        if os.path.isfile(os.path.join(scd_dir, "api", "main.py")):
            print("[19] Starting Scan Chain Diagnosis Backend on http://127.0.0.1:8013 ...")
            try:
                scd_env = {
                    **service_env,
                    "SCDA_PORT": "8013",
                    "PYTHONPATH": scd_dir + os.pathsep + os.path.join(scd_dir, "src") + os.pathsep + os.path.join(root, "packages"),
                }
                _popen(
                    [sys.executable, "-m", "uvicorn", "api.main:app",
                     "--host", "127.0.0.1", "--port", "8013"],
                    cwd=scd_dir,
                    env=scd_env,
                    name="scan_chain_diagnosis",
                )
            except Exception as e:
                print(f"Failed to start Scan Chain Diagnosis Backend: {e}")

            scd_fe_dir = os.path.join(scd_dir, "frontend")
            if os.path.isdir(scd_fe_dir):
                print("[20] Starting Scan Chain Diagnosis React UI on http://127.0.0.1:5182 ...")
                try:
                    if not os.path.exists(os.path.join(scd_fe_dir, "node_modules")):
                        print("Installing node_modules for Scan Chain Diagnosis frontend...")
                        subprocess.run([npm, "install"], cwd=scd_fe_dir, check=False)
                    _popen(
                        [npm, "run", "dev", "--", "--port", "5182", "--host", "127.0.0.1"],
                        cwd=scd_fe_dir,
                    )
                except Exception as e:
                    print(f"Failed to start Scan Chain Diagnosis Frontend: {e}")

        if os.path.isfile(os.path.join(iddq_dir, "server", "app.py")):
            print("[21] Starting IDDQ Optimizer Backend on http://127.0.0.1:8014 ...")
            try:
                iddq_env = {
                    **service_env,
                    "IDDQ_PORT": "8014",
                    "PYTHONPATH": iddq_dir + os.pathsep + os.path.join(root, "packages"),
                }
                _popen(
                    [sys.executable, "-m", "uvicorn", "server.app:app",
                     "--host", "127.0.0.1", "--port", "8014"],
                    cwd=iddq_dir,
                    env=iddq_env,
                    name="iddq_opt",
                )
            except Exception as e:
                print(f"Failed to start IDDQ Optimizer Backend: {e}")

            iddq_fe_dir = os.path.join(iddq_dir, "frontend")
            if os.path.isdir(iddq_fe_dir):
                print("[22] Starting IDDQ Optimizer React UI on http://127.0.0.1:5183 ...")
                try:
                    if not os.path.exists(os.path.join(iddq_fe_dir, "node_modules")):
                        print("Installing node_modules for IDDQ Optimizer frontend...")
                        subprocess.run([npm, "install"], cwd=iddq_fe_dir, check=False)
                    _popen(
                        [npm, "run", "dev", "--", "--port", "5183", "--host", "127.0.0.1"],
                        cwd=iddq_fe_dir,
                    )
                except Exception as e:
                    print(f"Failed to start IDDQ Optimizer Frontend: {e}")
    else:
        print("[unified-ui] Skipping Vite :5173–5183 — agent SPAs served from FastAPI dist")

    print("\nWarming up servers and checking ports...")
    wait_for_port(8000, timeout=30 if unified else 15)
    wait_for_port(3000, timeout=30)
    if unified:
        wait_for_port(8001, timeout=20)
        wait_for_port(8002, timeout=20)
        wait_for_port(8007, timeout=20)
        wait_for_port(8003, timeout=20)
        wait_for_port(8004, timeout=20)
        wait_for_port(8005, timeout=30)
        wait_for_port(8008, timeout=20)
        wait_for_port(8006, timeout=15)
        wait_for_port(8009, timeout=20)
        wait_for_port(8010, timeout=20)
        wait_for_port(8011, timeout=20)
        wait_for_port(8012, timeout=20)
        wait_for_port(8013, timeout=20)
        wait_for_port(8014, timeout=20)
    else:
        wait_for_port(5174, timeout=15)
        wait_for_port(5175, timeout=15)
        wait_for_port(8007, timeout=20)
        wait_for_port(8003, timeout=20)
        wait_for_port(5176, timeout=15)
        wait_for_port(8004, timeout=20)
        wait_for_port(5177, timeout=15)
        wait_for_port(8005, timeout=30)
        wait_for_port(8008, timeout=20)
        wait_for_port(8006, timeout=15)
        wait_for_port(8009, timeout=20)
        wait_for_port(5179, timeout=15)
        wait_for_port(8010, timeout=20)
        wait_for_port(8011, timeout=20)
        wait_for_port(5180, timeout=15)
        wait_for_port(8011, timeout=20)
        wait_for_port(5181, timeout=15)
        wait_for_port(8012, timeout=20)
        wait_for_port(8013, timeout=20)
        wait_for_port(5182, timeout=15)
        wait_for_port(8014, timeout=20)
        wait_for_port(5183, timeout=15)

    print("\nOpening the central dashboard (agents open in-app from KPI cards):")
    print("  -> http://127.0.0.1:3000")
    if unified:
        print("  -> Unified status: http://127.0.0.1:8000/api/unified/status")
    webbrowser.open("http://127.0.0.1:3000")

    print("\nSuite is running. Press Ctrl+C to stop all services.")

    while True:
        try:
            time.sleep(1)
        except KeyboardInterrupt:
            cleanup()

if __name__ == "__main__":
    main()
