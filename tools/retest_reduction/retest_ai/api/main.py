import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routes import router
from ..models.service import MLService

app = FastAPI(
    title="ATE Retest-Benefit Prediction AI",
    description="Option B Supervised ML API for predicting P(RETEST_BENEFICIAL) in semiconductor ATE testing.",
    version="1.0.0"
)

_RETEST_ORIGINS = [
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:3001",
    "http://localhost:3001",
    "http://127.0.0.1:5175",
    "http://localhost:5175",
    "http://127.0.0.1:8002",
    "http://localhost:8002",
] + [o.strip() for o in os.environ.get("VERILUMEN_CORS_ORIGINS", "").split(",") if o.strip()]

# Enable CORS for local suite origins only
app.add_middleware(
    CORSMiddleware,
    allow_origins=_RETEST_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# Include API routes (bare + /api so Vite can proxy /api → this service)
app.include_router(router)
app.include_router(router, prefix="/api")


@app.middleware("http")
async def allow_dashboard_iframe(request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000"
    )
    if "x-frame-options" in response.headers:
        del response.headers["x-frame-options"]
    return response

@app.on_event("startup")
def startup_event():
    """Initializes the ML model artifacts on application startup."""
    print("Initializing Shared ML Service for FastAPI...")
    MLService.get_instance()
    print("Shared ML Service initialized successfully.")


# Unified frontend: serve Vite build from this process (no :5175 Vite server).
try:
    import sys as _sys
    from pathlib import Path as _Path

    _here = _Path(__file__).resolve()
    for _p in _here.parents:
        _pkg = _p / "packages"
        if (_pkg / "verilumen_spa").is_dir():
            if str(_pkg) not in _sys.path:
                _sys.path.insert(0, str(_pkg))
            break
    from verilumen_spa import mount_spa

    _dist = _here.parents[2] / "frontend" / "dist"
    if mount_spa(app, _dist, api_prefixes=("/api", "/docs", "/openapi.json", "/redoc", "/health")):
        print(f"[retest] SPA mounted from {_dist}")
    else:
        print(f"[retest] SPA dist missing at {_dist} — run: npm run build (frontend)")
except Exception as _exc:  # noqa: BLE001
    print(f"[retest] SPA mount skipped: {_exc}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
