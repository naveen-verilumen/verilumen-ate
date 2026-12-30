"""IDDQ optimizer API. Run from tools/iddq_opt: python -m server.app"""
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from iddq_opt import config as C
from iddq_opt import compare, hardware, quality, session

ROOT = Path(__file__).resolve().parents[1]
HUB = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:8014",
    "http://localhost:8014",
    "http://127.0.0.1:5183",
    "http://localhost:5183",
]
EXTRA = [o.strip() for o in os.getenv("VERILUMEN_CORS_ORIGINS", "").split(",") if o.strip() and o.strip() != "*"]
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

@asynccontextmanager
async def lifespan(app):
    session.load_demo()  # the screens open with demo data; an upload replaces it
    app.state.demo = True
    yield


app = FastAPI(title="IDDQ Optimizer", lifespan=lifespan)

_packages = ROOT.parents[1] / "packages"
if (_packages / "verilumen_db" / "capture.py").is_file():
    if str(_packages) not in sys.path:
        sys.path.insert(0, str(_packages))
    from verilumen_db.capture import Capture
    app.add_middleware(Capture, agent="iddq_opt")

app.add_middleware(CORSMiddleware, allow_origins=HUB + EXTRA, allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "frame-ancestors 'self' " + " ".join(HUB)
    return response


def need(key: str, what: str):
    value = session.active.get(key)
    if value is None:
        raise HTTPException(404, f"No {what} uploaded. Upload your data file first.")
    return value


# Offline fallback required by the onboarding handbook (5.1): planning figures from the problem statement.
DEMO_MS = {1: 94.1, 2: 58.1, 3: 49.1}
DEMO_PPM = {1: 0.0, 2: 3.3, 3: 3.3}  # 4 of 48 unique fails per 1.2M units


def metrics(phase: int = 3) -> dict:
    loaded = session.active.get("vectors") is not None and session.active.get("curves") is not None
    live = loaded and not session.active.get("demo")
    if loaded:
        c = compare_targets(phase)
        ms, kept = c["calculated_ms"], c["kept_pct"]
        rows = session.active.get("rows") or []
        lost = compare.fail_values(session.active["vectors"], phase)
        ppm = round((100 - kept) / 100 * lost.get("old", 0) / max(len(rows), 1) * 1e6, 1)
    else:
        ms, kept, ppm = DEMO_MS[phase], None, DEMO_PPM[phase]
    return {"status": "ok", "source": "live" if live else "demo", "block_id": C.BLOCK_ID, "phase": phase,
            "baseline_ms": 260.0, "optimized_ms": ms, "saved_ms": round(260.0 - ms, 1), "escape_risk_ppm": ppm,
            "fails_kept_pct": kept}


@app.get("/health")
def health():
    return {"status": "ok", "agent": C.AGENT_ID}


@app.get("/api/tto/optimization")
def optimization():
    return metrics()


class AnalyzeParams(BaseModel):
    phase: int = Field(3, ge=1, le=3)
    delta_limit_ua: float = Field(C.DELTA_LIMIT_UA, ge=0.5, le=3.0)


@app.post("/api/analyze")
def analyze(p: AnalyzeParams):
    out = metrics(p.phase)
    rows = session.active.get("rows") or []
    judged = [r for r in rows if r["delta_ua"] is not None]
    out["delta"] = {"limit_ua": p.delta_limit_ua, "fails": sum(r["delta_ua"] > p.delta_limit_ua for r in judged)}
    return out


@app.get("/api/validation")
def validation():
    need("name", "data")
    return quality.run(session.active["sheets"])


@app.get("/api/dies")
def dies(q: str = "", failed: bool = False, limit: int = 50):
    rows = need("rows", "die readings")
    hit = [r for r in rows if q.lower() in r["ecid"].lower() and (not failed or r["result"] == "Fail")]
    return [{"ECID": r["ecid"], "delta_ua": r["delta_ua"], "new_fail": r["result"] == "Fail", "result": r["result"],
             "defect_type": r["reason"]} for r in hit[:max(1, min(limit, 500))]]


@app.get("/api/settle")
def settle_dies():
    return sorted(need("curves", "settle curves").ecid.unique().tolist())


@app.get("/api/settle/{ecid}")
def settle_curve(ecid: str):
    u = need("curves", "settle curves")
    c = u[u.ecid == ecid].sort_values("t_ms")
    if c.empty:
        raise HTTPException(404, "No curve for this die")
    return c.to_dict("records")


@app.get("/api/dies/{ecid}/vectors")
def die_vectors(ecid: str):
    u = need("vectors", "vector readings")
    v = u[u.ecid == ecid]
    if v.empty:
        raise HTTPException(404, "Unknown die")
    values = pd.to_numeric(v.iddq_ua, errors="coerce")
    settle = pd.to_numeric(v.settle_ms, errors="coerce") if "settle_ms" in v else [None] * len(v)
    return [{"vector_id": i, "iddq_ua": None if pd.isna(x) else float(x), "settle_ms": None if pd.isna(t) else float(t)}
            for i, x, t in zip(v.vector_id, values, settle)]


@app.get("/api/delta-histogram")
def delta_histogram():
    rows = need("rows", "die readings")
    delta = pd.Series([r["delta_ua"] for r in rows if r["delta_ua"] is not None], dtype=float).clip(upper=2.0)
    counts = pd.cut(delta, [i / 10 for i in range(21)], include_lowest=True).value_counts(sort=False)
    return [{"ua": f"{i.right:.1f}", "dies": int(n)} for i, n in counts.items()]


@app.post("/api/upload")
async def upload_file(request: Request, name: str, add: bool = False, delta_limit_ua: float = C.DELTA_LIMIT_UA):
    """The request body is the file itself. It is screened in memory and not saved."""
    if not 0.5 <= delta_limit_ua <= 3.0:
        raise HTTPException(422, "Delta limit must be between 0.5 and 3.0")
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "File is larger than 20 MB")
    try:
        return session.load(bytes(raw), name, delta_limit_ua, add)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception:
        raise HTTPException(400, "The file could not be read. Check that it is a valid CSV or Excel file.")


@app.get("/api/source")
def current_source():
    return session.source()


@app.delete("/api/upload")
def reset_upload():
    session.active.clear()
    if getattr(getattr(app, "state", None), "demo", False):
        session.load_demo()
    return session.source()


@app.get("/api/compare")
def compare_targets(phase: int = 3):
    if phase not in (1, 2, 3):
        raise HTTPException(422, "phase must be 1, 2 or 3")
    v, c = need("vectors", "vector readings"), need("curves", "settle curves")
    out = compare.compare(phase, v, c, session.active["name"], session.active["name"])
    t = session.active.get("sheets", {}).get("timing")
    row = None if t is None else t[t.phase == phase]
    if row is not None and len(row):  # measured tester times replace the guide's time budget
        parts = [round(float(row[k].mean()), 1) for k in ("entry_ms", "base_ms", "coverage_ms")]
        total = round(sum(parts), 1)
        out.update(parts_ms=parts, calculated_ms=total, hours=round((260 - total) / 1000 * 48e6 / 8 / 3600), timing_measured=True)
    return out


@app.get("/api/tests")
def tests():
    name = session.active.get("name")
    sheets = session.active.get("sheets", {})
    sources = session.active.get("sources", {})
    used = {"I1": "mode_register", "I6": "mode_register", "I3": "coverage", "I7": "open_socket", "T1": "settle_curves",
            "T2": "repeats", "T3": "timing", "T6": "timing", "A/B": "ab_split"}
    items = hardware.analyse(sheets)
    for item in items:
        key = used.get(item["id"], "die_vectors")
        item["source"] = "" if item["status"] == "No data" else sources.get(key, name)
    return {"file": name, "items": items}


@app.get("/api/template")
def template():
    return Response(hardware.template(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": "attachment; filename=hardware_data_template.xlsx"})


# Built screen, mounted after all /api routes
if len(ROOT.parents) > 1:
    sys.path.append(str(ROOT.parents[1] / "packages"))
try:
    from verilumen_spa.mount import mount_spa

    mount_spa(app, ROOT / "frontend" / "dist")
except ImportError:
    pass  # outside the repository: API only

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=C.PORT)
