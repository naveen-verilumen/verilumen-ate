"""FastAPI microservice for the DC Parametric (B04) TTO-Block Agent.

Handbook rules enforced:
- Loopback-first binding (127.0.0.1 only, never 0.0.0.0 or debug=True)
- Explicit CORS allowlist (127.0.0.1:3000 / localhost:3000)
- CSP frame-ancestors header for Central Hub iframe embedding
- Deterministic JSON responses on /health, /api/metrics, /api/tto/optimization, /api/analyze
"""

from __future__ import annotations

import logging
import math
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator
import uvicorn

from dc_parametric.features import (
    PHASE1_WAVEFORM_END_IDX,
    generate_batch_template_csv,
    parse_and_validate_batch_csv,
)
from dc_parametric.predictor import B04Predictor

logger = logging.getLogger(__name__)

ALLOWED_ORIGINS = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
]
MAX_BATCH_CSV_BYTES = 10 * 1024 * 1024  # 10 MB upload cap

app = FastAPI(title="Verilumen DC Parametric (B04) TTO Agent", version="1.1.0")

import sys as _suite_sys
_packages = Path(__file__).resolve().parents[2] / "packages"
if (_packages / "verilumen_db" / "capture.py").is_file():
    if str(_packages) not in _suite_sys.path:
        _suite_sys.path.insert(0, str(_packages))
    from verilumen_db.capture import Capture
    app.add_middleware(Capture, agent="dc_parametric")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.middleware("http")
async def add_csp_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000"
    )
    return response


try:
    predictor = B04Predictor()
except Exception as exc:  # pragma: no cover - defensive startup guard
    logger.warning("Falling back to offline predictor: %s", exc)
    predictor = B04Predictor(model_path=Path("__missing__.joblib"), metrics_path=Path("__missing__.json"))


def _validate_voltage_list(values: list[float], field_name: str) -> list[float]:
    for idx, v in enumerate(values):
        if not math.isfinite(v):
            raise ValueError(f"{field_name}[{idx}] must be a finite number")
        if v < -2.0 or v > 10.0:
            raise ValueError(f"{field_name}[{idx}]={v} out of valid voltage range (-2.0 to 10.0 V)")
    return values


class WaveformAnalyzeRequest(BaseModel):
    test_type: Literal["VOH", "VOL", "LDO"]
    waveform_points_v: list[float] = Field(..., min_length=10, max_length=20)
    pin_id: str = "DOUT0"
    pin_group: str = "A"
    tester_id: str = "ATE01"
    probe_card_id: str = "PC-A"
    load_setpoint_ma: float = Field(default=8.0, ge=0.0, le=200.0, allow_inf_nan=False)
    actual_load_ma: float | None = Field(default=None, ge=0.0, le=200.0, allow_inf_nan=False)
    supply_v: float = Field(default=3.3, ge=1.0, le=5.5, allow_inf_nan=False)
    r_norm: float = Field(default=0.5, ge=0.0, le=1.2, allow_inf_nan=False)
    contact_res_ohm: float = Field(default=0.45, ge=0.0, le=10.0, allow_inf_nan=False)
    cont_worst_v: float = Field(default=-0.62, ge=-5.0, le=5.0, allow_inf_nan=False)
    vref_trim_mv: float = Field(default=1200.0, ge=0.0, le=3000.0, allow_inf_nan=False)
    ldo1_vout_ll_v: float = Field(default=1.80, ge=0.0, le=5.5, allow_inf_nan=False)
    measured_settled_v: float | None = Field(default=None, ge=-2.0, le=10.0, allow_inf_nan=False)
    datasheet_light_load_cmos_limit: bool = True

    @field_validator("waveform_points_v")
    @classmethod
    def check_waveform_values(cls, v: list[float]) -> list[float]:
        return _validate_voltage_list(v, "waveform_points_v")

    @model_validator(mode="after")
    def check_min_points_for_test_type(self) -> "WaveformAnalyzeRequest":
        required = PHASE1_WAVEFORM_END_IDX[self.test_type]
        if len(self.waveform_points_v) < required:
            raise ValueError(
                f"{self.test_type} requires at least {required} waveform points "
                f"(got {len(self.waveform_points_v)})"
            )
        return self


class ThresholdAnalyzeRequest(BaseModel):
    pin_id: str = "DOUT0"
    vt_fall_v: float | None = Field(default=None, ge=0.0, le=5.5, allow_inf_nan=False)
    vt_rise_v: float | None = Field(default=None, ge=0.0, le=5.5, allow_inf_nan=False)
    pass_at_0v99: bool | None = None
    pass_at_2v31: bool | None = None


class GroundBounceAnalyzeRequest(BaseModel):
    raw_samples_v: list[float] = Field(..., min_length=4, max_length=4)
    pin_id: str = "DOUT0"
    pin_group: str = "A"
    tester_id: str = "ATE01"
    handler_prober_id: str = "PRB01"
    probe_card_id: str = "PC-A"
    load_setpoint_ma: float = Field(default=8.0, ge=0.0, le=200.0, allow_inf_nan=False)
    actual_load_ma: float | None = Field(default=None, ge=0.0, le=200.0, allow_inf_nan=False)
    supply_v: float = Field(default=3.3, ge=1.0, le=5.5, allow_inf_nan=False)
    r_norm: float = Field(default=0.5, ge=0.0, le=1.2, allow_inf_nan=False)
    contact_res_ohm: float = Field(default=0.45, ge=0.0, le=10.0, allow_inf_nan=False)
    site: int = Field(default=1, ge=1, le=16)
    retest_flag: int = Field(default=0, ge=0, le=1)
    retest_count: int = Field(default=0, ge=0, le=10)
    cont_worst_v: float = Field(default=-0.62, ge=-5.0, le=5.0, allow_inf_nan=False)
    psw_leak_na: float = Field(default=25.0, ge=0.0, le=1e6, allow_inf_nan=False)
    iq_shdn_ua: float = Field(default=0.47, ge=0.0, le=1e4, allow_inf_nan=False)
    iddq_ua: float = Field(default=50.0, ge=0.0, le=1e5, allow_inf_nan=False)
    iddq_nnr_sigma: float = Field(default=1.5, ge=-20.0, le=20.0, allow_inf_nan=False)
    vref_trim_mv: float = Field(default=1200.0, ge=0.0, le=3000.0, allow_inf_nan=False)
    ldo1_vout_ll_v: float = Field(default=1.80, ge=0.0, le=5.5, allow_inf_nan=False)

    @field_validator("raw_samples_v")
    @classmethod
    def check_sample_values(cls, v: list[float]) -> list[float]:
        return _validate_voltage_list(v, "raw_samples_v")


class AnalyzeRequest(BaseModel):
    mode: Literal["waveform", "ground_bounce", "threshold"] = "waveform"
    waveform: WaveformAnalyzeRequest | None = None
    ground_bounce: GroundBounceAnalyzeRequest | None = None
    threshold: ThresholdAnalyzeRequest | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "agent": "dc_parametric", "model_source": predictor.source}


@app.get("/api/metrics")
def get_metrics() -> dict:
    """Read artifacts/metrics.json fresh on every request (no caching)."""
    try:
        return predictor.read_metrics_fresh()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Unable to read metrics.json: {exc}") from exc


@app.get("/api/tto/optimization")
def get_tto_optimization() -> dict:
    return predictor.get_tto_summary()


@app.get("/api/batch/template")
def get_batch_template() -> Response:
    csv_content = generate_batch_template_csv()
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="b04_batch_template.csv"'},
    )


@app.post("/api/batch/analyze")
async def batch_analyze(file: UploadFile = File(...)) -> dict:
    raw_bytes = await file.read(MAX_BATCH_CSV_BYTES + 1)
    if len(raw_bytes) > MAX_BATCH_CSV_BYTES:
        raise HTTPException(
            status_code=413,
            detail={
                "errors": [
                    f"Uploaded CSV exceeds maximum allowed size of {MAX_BATCH_CSV_BYTES // (1024 * 1024)} MB."
                ]
            },
        )
    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400, detail={"errors": [f"Invalid UTF-8 CSV file: {exc}"]}
        ) from exc

    parsed_rows, errors = parse_and_validate_batch_csv(csv_text)
    if errors:
        raise HTTPException(status_code=422, detail={"errors": errors})

    return predictor.analyze_batch(parsed_rows)


@app.post("/api/analyze")
def analyze(req: AnalyzeRequest) -> dict:
    try:
        if req.mode == "waveform":
            if req.waveform is None:
                raise HTTPException(status_code=422, detail="Missing 'waveform' payload for mode='waveform'.")
            return predictor.analyze_waveform(req.waveform.model_dump())
        if req.mode == "ground_bounce":
            if req.ground_bounce is None:
                raise HTTPException(
                    status_code=422, detail="Missing 'ground_bounce' payload for mode='ground_bounce'."
                )
            return predictor.analyze_ground_bounce(req.ground_bounce.model_dump())
        if req.mode == "threshold":
            if req.threshold is None:
                raise HTTPException(
                    status_code=422, detail="Missing 'threshold' payload for mode='threshold'."
                )
            return predictor.analyze_threshold(req.threshold.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise HTTPException(status_code=422, detail=f"Unsupported mode: {req.mode!r}")


try:
    from packages.verilumen_spa.mount import ensure_packages_path, mount_spa
except ImportError:
    try:
        from verilumen_spa.mount import ensure_packages_path, mount_spa
    except ImportError:
        ensure_packages_path = None
        mount_spa = None

_dist_dir = Path(__file__).resolve().parent / "frontend" / "dist"
if mount_spa is not None:
    if ensure_packages_path is not None:
        ensure_packages_path(Path(__file__).resolve())
    mount_spa(app, _dist_dir)
elif (_dist_dir / "index.html").is_file():
    _assets_dir = _dist_dir / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="spa_assets")

    @app.get("/", include_in_schema=False)
    async def _standalone_root():
        return FileResponse(_dist_dir / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def _standalone_fallback(full_path: str):
        path = "/" + full_path.lstrip("/")
        for prefix in ("/api", "/docs", "/openapi.json", "/redoc", "/health"):
            if path == prefix or path.startswith(prefix + "/"):
                raise HTTPException(status_code=404, detail="Not found")
        candidate = _dist_dir / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_dist_dir / "index.html")


if __name__ == "__main__":
    port = int(os.environ.get("DC_PARAMETRIC_PORT", "8011"))
    uvicorn.run(app, host="127.0.0.1", port=port)
