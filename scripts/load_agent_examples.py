"""Optional local smoke run. Use real agent apps with bundled demo inputs only."""
from pathlib import Path
import asyncio
import importlib
import json
import os
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "test_time": ("tools/test_time_opt", "server.app", "/api/demo/simulate"),
    "ra_advisor": ("tools/ra_advisor", "api.main", "/api/simulate"),
    "stil_prioritization": ("tools/stil_prioritization", "dashboard_api.app", "/api/dies/summary"),
    "stil": ("still/still/dashboard", "server", "/api/analyze"),
    "load_board": ("tools/load_board_configurator", "app.main", "/api/demo"),
    "retest": ("tools/retest_reduction", "retest_ai.api.main", "/analysis/demo/load"),
    "shmoo": ("tools/shmoo_ml", "app", "/api/demo/load"),
    "yield": ("Yeild-Adivisor/Yeild-Adivisor-main", "yield_improvement.api.app", "/api/datasets"),
    "dtl": ("tools/dtl", "dtl_agent.api.app", "/api/v1/analysis/demo/load"),
    "log_analyzer": ("log analyzer/log analyzer/adaptive_scan_agent", "api.app", "/api/evaluation/cumulative"),
}


async def smoke(agent):
    import httpx

    folder, module, path = CASES[agent]
    os.chdir(ROOT / folder)
    sys.path[:0] = [str(ROOT / folder / "src"), str(ROOT / folder), str(ROOT / "packages"), str(ROOT)]
    os.environ["SHMOO_API_KEY"] = secrets.token_urlsafe(32)
    os.environ["VERILUMEN_DEMO_DATASETS"] = str(ROOT / "demo_datasets")
    os.environ["VERILUMEN_EXAMPLE_RUN"] = "1"
    mod = importlib.import_module(module)
    app = mod.app if hasattr(mod, "app") else mod.create_app()
    from verilumen_db.records import runs_for
    from verilumen_db import init_db
    await init_db()
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
            headers = {"X-API-Key": os.environ["SHMOO_API_KEY"]} if agent == "shmoo" else {}
            if agent == "stil":
                files = (await c.get("/api/files")).json()["files"]
                response = await c.get(path, params={"name": files[0]["name"]})
            elif agent == "yield":
                datasets = (await c.get(path)).json()["datasets"]
                response = await c.get(f"{path}/{datasets[0]['dataset_id']}/dashboard")
            elif agent in ("retest", "ra_advisor", "dtl"):
                response = await c.post(path, json={})
                if agent == "ra_advisor":
                    response = await c.post("/api/predict", json={"bitmap": response.json()["bitmap"]})
            else:
                response = await c.get(path, headers=headers)
            if agent == "dtl" and response.status_code == 202:
                session = response.json()
                if session["status"] != "completed":
                    raise RuntimeError("DTL job still pending")
                response = await c.get("/api/v1/analysis/three-month",
                                       params={"analysis_session_id": session["analysis_session_id"]})
            if response.status_code != 200:
                raise ValueError(f"{response.status_code} {response.text[:200]}")
            if agent == "test_time" and not any(
                    json.loads(line[5:]).get("type") == "done"
                    for line in response.text.splitlines() if line.startswith("data:")):
                raise ValueError(response.text[-300:])
            rows = await runs_for(agent, limit=1)
            if not rows:
                raise RuntimeError("Agent succeeded but no recorded result found")
            print(agent, rows[0]["action"], rows[0]["origin"], len(rows[0]["outputs"]), flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        asyncio.run(smoke(sys.argv[2]))
    else:
        failed = []
        for name in sys.argv[1:] or CASES:
            env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
            result = subprocess.run([sys.executable, "-B", __file__, "--child", name],
                                    capture_output=True, env=env, timeout=360)
            if result.returncode:
                print(name, result.stderr.decode(errors="replace")[-480:], flush=True)
                failed.append(name)
            else:
                print(result.stdout.decode(errors="replace").strip().splitlines()[-1], flush=True)
        sys.exit(int(bool(failed)))
