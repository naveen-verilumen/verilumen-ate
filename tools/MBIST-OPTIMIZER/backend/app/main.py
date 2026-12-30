import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    dashboard,
    dataset,
    experimental_mbist_events,
    health,
    memory_profile,
    pmic_cycle_power,
    pmic_die_occurrence,
    pmic_scheduling,
    techniques,
    tto,
)
from app.core.config import PROJECT_ROOT
from app.core.errors import DatasetLoadError
from app.core.service import AGENT_ID, CSP, HOST, ServiceConfig, load_service_config
from app.core.spa import mount_frontend

logger = logging.getLogger(__name__)

SHUTDOWN_GRACE_S = 2.0


def create_app(config: ServiceConfig | None = None) -> FastAPI:
    config = config or load_service_config()
    legacy_engine = None
    if not config.suite_mode:
        # Training, model registry, and constraint edits write to disk, so suite mode omits them.
        from app.api import fault_risk, scheduling_constraints, scheduling_engine

        legacy_engine = scheduling_engine.get_engine()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if legacy_engine is not None:
            legacy_engine.startup()
        try:
            yield
        finally:
            if legacy_engine is not None and not await asyncio.to_thread(legacy_engine.shutdown, SHUTDOWN_GRACE_S):
                logger.warning("Legacy training was still running when the service shut down.")
            tto.clear_cache()

    app = FastAPI(
        title="MBIST Optimizer",
        summary="Synthetic MBIST API. Technique 1 can simulate inventory schedules. It does not claim production test-time reduction.",
        version="0.1.0",
        lifespan=lifespan,
    )
    import sys as _suite_sys
    _packages = PROJECT_ROOT.parents[1] / "packages"
    if (_packages / "verilumen_db" / "capture.py").is_file():
        if str(_packages) not in _suite_sys.path:
            _suite_sys.path.insert(0, str(_packages))
        from verilumen_db.capture import Capture
        app.add_middleware(Capture, agent="mbist_optimizer")

    app.state.service = config
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"] if config.suite_mode else ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(DatasetLoadError)
    def dataset_error(_request, exc: DatasetLoadError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.get("/health", tags=["health"])
    def service_health() -> dict[str, str]:
        return {"status": "ok", "agent": AGENT_ID}

    routers = [
        health.router,
        memory_profile.router,
        dataset.router,
        dashboard.router,
        techniques.router,
    ]
    if not config.suite_mode:
        routers += [scheduling_constraints.router, scheduling_engine.router]
    routers += [pmic_scheduling.router, pmic_cycle_power.router]
    if not config.suite_mode:
        routers.append(fault_risk.router)
    routers += [pmic_die_occurrence.router, experimental_mbist_events.router, tto.router]
    for router in routers:
        app.include_router(router, prefix="/api")

    mount_frontend(app, PROJECT_ROOT)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=HOST,
        port=app.state.service.launch_port(),
        timeout_graceful_shutdown=int(SHUTDOWN_GRACE_S),
    )
