"""Record completed computations only, including the final Vector Memory SSE event."""
import json
import logging
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory, SpooledTemporaryFile

from starlette.requests import Request
from starlette.datastructures import UploadFile
from sqlalchemy import select

from .catalog import ingest
from .ledger_models import Dataset
from .records import record
from .session import AsyncSessionLocal, init_db

log = logging.getLogger("verilumen.ledger")
PATHS = {
    "dc_parametric": r"/api/(tto/optimization|batch/analyze|analyze)",
    "mbist_optimizer": r"/api/(tto/optimization|scheduling/pmic/(optimize|recommend|comparison|schedules/[\w-]+|cycle-power/analyze)|dashboard/overview|fault-risk/[\w/-]+)",
    "scan_chain_diagnosis": r"/api/(tto/optimization|v1/diagnosis/(dashboard|export))",
    "iddq_opt": r"/api/(tto/optimization|analyze|compare)",
    "shmoo": r"/api/(upload|demo/load)",
    "test_time": r"/api/(simulate|demo/simulate|simulate-default|analyze-fails)",
    "dtl": r"/api/v1/(analysis|recommendations)(/.*)?",
    "retest": r"(/api)?/(predict(/single-with-shap|/batch)?|analysis/.*|cost-impact)",
    "stil": r"/api/(analyze|analyze-upload|optimize|compare|explain-setup|review)",
    "yield": r"/api/datasets/[^/]+/(dashboard|recommendations|wafer-map|parametric-analysis)",
    "log_analyzer": r"/api/(evaluation/cumulative|session/(start|start-new-die|recommendation|observe|simulate|rl-output))",
    "ra_advisor": r"(/api)?/(predict|evaluate|simulate)",
    "stil_prioritization": r"/api/(rankings/(stil|patterns|defect-count)|dies/summary)",
    "load_board": r"/api/(analyze|demo|pinlist/validate|jobs/[\w-]+)",
}
DEMO_INPUTS = {
    ("dc_parametric", "/api/tto/optimization"): "tools/dc_parametric/artifacts/metrics.json",
    ("mbist_optimizer", "/api/tto/optimization"): "tools/MBIST-OPTIMIZER/data/PMIC Dataset/generated/",
    ("scan_chain_diagnosis", "/api/tto/optimization"): "tools/scan_chain_diagnosis/data/",
    ("scan_chain_diagnosis", "/api/v1/diagnosis/dashboard"): "tools/scan_chain_diagnosis/data/",
    ("iddq_opt", "/api/tto/optimization"): "tools/iddq_opt/demo/",
    ("test_time", "/api/demo/simulate"): "demo_datasets/test_time/",
    ("shmoo", "/api/demo/load"): "demo_datasets/shmoo/",
    ("retest", "/api/analysis/demo/load"): "demo_datasets/retest/",
    ("retest", "/analysis/demo/load"): "demo_datasets/retest/",
    ("dtl", "/api/v1/analysis/demo/load"): "demo_datasets/dtl/",
    ("log_analyzer", "/api/evaluation/cumulative"): "log analyzer/log analyzer/adaptive_scan_agent/reports/",
    ("load_board", "/api/demo"): "tools/load_board_configurator/app/data/",
}


async def inputs_for(scope, spool, agent):
    spool.seek(0)

    async def receive():
        buf = spool.read(1024*1024)
        return {"type": "http.request", "body": buf, "more_body": bool(buf)}

    req = Request(scope, receive)
    params = dict(req.query_params)
    ids = []
    content = req.headers.get("content-type", "")
    if "application/json" in content:
        raw = spool.read()
        if raw:
            obj = json.loads(raw)
            params.update(obj if isinstance(obj, dict) else {"items": obj})
    elif "form" in content:
        async with req.form() as fields:
            for key, value in fields.multi_items():
                if isinstance(value, UploadFile):
                    name = Path((value.filename or "upload.bin").replace("\\", "/")).name
                    with TemporaryDirectory() as directory:
                        suffix = Path(name).suffix.lower()
                        path = Path(directory) / ("upload" + suffix)
                        with path.open("wb") as out:
                            while chunk := await value.read(1024*1024):
                                out.write(chunk)
                        ids.append(await ingest(agent, path, "upload/input/"+name, "upload", verify=True))
                else:
                    try:
                        params[key] = json.loads(value)
                    except ValueError:
                        params[key] = value
    path = scope["path"]
    prefix = DEMO_INPUTS.get((agent, path))
    if agent == "stil" and path == "/api/analyze-upload":
        from .records import save_bytes
        name = Path(params.get("name", "upload.stil")).name
        ids.append(await save_bytes(agent, name, spool.read()))
    if agent == "stil" and path == "/api/analyze" and params.get("name"):
        prefix = "still/still/" + Path(params["name"]).name
    if agent == "yield":
        prefix = "Yeild-Adivisor/Yeild-Adivisor-main/data/synthetic/"
    if agent == "stil_prioritization":
        prefix = "tools/stil_prioritization/dataset/"
    if prefix:
        async with AsyncSessionLocal() as db:
            stmt = select(Dataset).where(Dataset.agent == agent,
                Dataset.source.startswith(prefix, autoescape=True)).order_by(Dataset.imported_at.desc())
            linked = set()
            for dataset in await db.scalars(stmt):
                if dataset.source in linked:
                    continue
                if agent == "mbist_optimizer" and dataset.source not in (
                    prefix+"memory_catalog.csv", prefix+"power_profiles.csv"
                ):
                    continue
                if agent == "yield" and path.split("/")[3] not in Path(dataset.source).parts:
                    continue
                if agent == "log_analyzer" and not dataset.source.endswith("results.json"):
                    continue
                if agent == "dtl" and not dataset.source.endswith(".zip"):
                    continue
                if agent == "retest" and "Pre_Retest" not in dataset.source:
                    continue
                if agent == "stil_prioritization" and not dataset.source.endswith(".json"):
                    continue
                linked.add(dataset.source)
                ids.append(dataset.id)
    return params, ids


class Capture:
    def __init__(self, app, agent):
        self.app, self.agent, self.ready = app, agent, False

    async def __call__(self, scope, receive, send):
        if os.environ.get("PYTEST_CURRENT_TEST") and not os.environ.get("DATABASE_URL"):
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if (scope["type"] != "http" or scope["method"] not in {"GET", "POST"} or
                not re.fullmatch(PATHS[self.agent], path)):
            return await self.app(scope, receive, send)
        with SpooledTemporaryFile(max_size=1024*1024) as request_body:
            response = bytearray()
            active = stream = False

            async def read():
                event = await receive()
                if event["type"] == "http.request":
                    request_body.write(event.get("body", b""))
                return event

            async def persist(obj):
                if isinstance(obj, list):
                    obj = {"items": obj}
                if not isinstance(obj, dict) or obj.get("error") or obj.get("status") in ("failed", "error"):
                    return
                if not self.ready:
                    await init_db()
                    self.ready = True
                args, ids = await inputs_for(scope, request_body, self.agent)
                demo = (os.environ.get("VERILUMEN_EXAMPLE_RUN") == "1" or any(key in path for key in ("/demo", "month12", "historical-validation"))
                        or self.agent in ("stil_prioritization", "yield", "mbist_optimizer", "scan_chain_diagnosis")
                        or (self.agent == "dc_parametric" and path == "/api/tto/optimization")
                        or (self.agent == "iddq_opt" and (obj.get("source") == "demo" or path == "/api/tto/optimization" and obj.get("source") != "live"))
                        or (self.agent == "stil" and path == "/api/analyze" and ids)
                        or (self.agent == "ra_advisor" and not path.endswith("/predict")))
                origin = "demo" if demo else ("upload" if ids and scope["method"] == "POST" else "agent")
                await record(self.agent, path, args, obj, origin, ids)

            async def write(event):
                nonlocal active, stream
                if event["type"] == "http.response.start":
                    ct = dict(event.get("headers", [])).get(b"content-type", b"")
                    stream = b"event-stream" in ct
                    active = event["status"] in (200, 202) and (stream or b"json" in ct)
                elif active and event["type"] == "http.response.body":
                    try:
                        response.extend(event.get("body", b""))
                        if len(response) > 32 * 1024 * 1024:
                            raise ValueError("Agent response exceeds capture limit")
                        if stream:
                            lines = response.split(b"\n")
                            response[:] = lines.pop()
                            if not event.get("more_body"):
                                lines.append(bytes(response))
                            for line in lines:
                                if line.startswith(b"data:"):
                                    msg = json.loads(line[5:])
                                    if msg.get("type") == "done":
                                        await persist(msg)
                                        active = False
                        elif not event.get("more_body"):
                            await persist(json.loads(response))
                    except Exception as exc:
                        active = False
                        log.error("No result stored for %s (%s)", self.agent, type(exc).__name__)
                await send(event)

            await self.app(scope, read, write)
