"""Canonical FastAPI application for the adaptive scan review API.

React talks only to this process. This process talks only to
AdaptivePatternAgent. There is one application factory: ``create_app``.
"""

from __future__ import annotations

from typing import Callable

from fastapi import FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.dashboard import CatalogBackend, load_evaluation_curve
from api.schemas import (
    CatalogResponse,
    ErrorBody,
    EvaluationCurveResponse,
    HealthResponse,
    ModelJustificationResponse,
    ObserveRequest,
    RecommendationViewResponse,
    SessionRequest,
    SessionResponse,
    SimulateResponse,
    StartNewDieRequest,
    StartSessionRequest,
)
from api.sessions import HistoryLoader, SessionNotFound, SessionStore
from rl_dqn.inference import MISSING_POLICY, dqn_payload, dqn_section, dqn_unavailable, load_dashboard_agent
from recommendation.policies import DEFAULT_DASHBOARD_POLICY, get_dashboard_policy
from recommendation.recommender import AdaptiveHistory

_ERROR_RESPONSES = {
    400: {"model": ErrorBody, "description": "The pattern or the PASS/FAIL result is not valid."},
    404: {"model": ErrorBody, "description": "The session or die was not found."},
    409: {"model": ErrorBody, "description": "The pattern was already executed, or no patterns remain."},
}


def create_app(
    history_for_die: HistoryLoader | None = None,
    catalog_lots: list[dict[str, object]] | None = None,
    evaluation_curve: dict[str, object] | None = None,
    pattern_count: int | None = None,
    history_for_new_die: HistoryLoader | None = None,
    dqn_agent: object | None = None,
    dqn_metadata: dict | None = None,
    dqn_ranker: Callable[..., dict] | None = None,
) -> FastAPI:
    """Build the review API. Inject ``history_for_die`` in tests to avoid a model fit."""
    backend = CatalogBackend()
    # Accessing a bound method builds a new object, so method identity cannot
    # tell whether the caller left the catalog loader unset.
    catalog_history = history_for_die is None
    if history_for_die is None:
        history_for_die = backend.history_for_die
    if history_for_new_die is None and catalog_history:
        history_for_new_die = backend.history_for_new_die
    if catalog_lots is None:
        catalog_lots = backend.lots()
    if pattern_count is None and catalog_history:
        pattern_count = backend.pattern_count()
    if pattern_count is None:
        pattern_count = _pattern_count_from_loader(history_for_die, catalog_lots)
    if evaluation_curve is None:
        evaluation_curve = load_evaluation_curve()
    store = SessionStore(history_for_die, history_for_new_die)
    dashboard_dqn = None
    dqn_load_error = None
    if dqn_ranker is None and dqn_agent is not None:
        dashboard_dqn = (dqn_agent, dqn_metadata or {})
    elif dqn_ranker is None:
        try:
            dashboard_dqn = load_dashboard_agent()
        except Exception as exc:
            dqn_load_error = str(exc)
    app = FastAPI(
        title="Adaptive Scan Pattern Agent",
        summary="Synthetic review API. The default session policy is ml_adaptive.",
        description=(
            "Local single-process API for AdaptivePatternAgent. "
            "ml_adaptive uses a random-forest prior plus Naive Bayes. "
            "frequency_adaptive uses historical structured-failure frequency plus the same update. "
            "Omitting policy selects ml_adaptive. "
            "This service does not execute hardware patterns and is not a production deployment. "
            "Session state stays in memory. Hidden future results are not accepted and are not returned."
        ),
        version="0.9.0",
    )

    from pathlib import Path as _SuitePath
    import sys as _suite_sys

    _packages = _SuitePath(__file__).resolve().parents[5] / "packages"
    if (_packages / "verilumen_db" / "capture.py").is_file():
        if str(_packages) not in _suite_sys.path:
            _suite_sys.path.insert(0, str(_packages))
        from verilumen_db.capture import Capture
        app.add_middleware(Capture, agent="log_analyzer")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5177",
            "http://localhost:5177",
            "http://127.0.0.1:3000",
            "http://localhost:3000",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def allow_dashboard_iframe(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000"
        )
        if "x-frame-options" in response.headers:
            del response.headers["x-frame-options"]
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc: RequestValidationError):
        for error in exc.errors():
            if error.get("type") == "extra_forbidden":
                return JSONResponse(
                    status_code=400,
                    content={"detail": "The request includes a field the API does not accept."},
                )
            if "result" in error.get("loc", ()):
                return JSONResponse(status_code=400, content={"detail": "Result must be PASS or FAIL."})
        return JSONResponse(status_code=422, content={"detail": "The request was not valid."})

    @app.get(
        "/api/health",
        response_model=HealthResponse,
        summary="Process check",
        description="Reports the agent and the synthetic review policy. This is not a production readiness claim.",
    )
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            agent="AdaptivePatternAgent",
            policy=DEFAULT_DASHBOARD_POLICY,
            mode="synthetic_review",
        )

    @app.get(
        "/api/catalog",
        response_model=CatalogResponse,
        summary="Lots, dies, and pattern ids",
        description="Returns catalog identifiers only. Structured labels and ground truth are not included.",
    )
    def catalog() -> CatalogResponse:
        return CatalogResponse.model_validate(
            {
                "pattern_count": pattern_count,
                "patterns": [{"pattern_id": pattern_id} for pattern_id in range(1, int(pattern_count) + 1)],
                "lots": catalog_lots,
            }
        )

    @app.get(
        "/api/evaluation/cumulative",
        response_model=EvaluationCurveResponse,
        summary="Saved evaluation curve",
        description=(
            "Returns the stored Phase 7 aggregate curve for the dashboard chart. "
            "The curve is evaluation data. It is not passed to the live agent."
        ),
    )
    def cumulative() -> EvaluationCurveResponse:
        return EvaluationCurveResponse.model_validate(evaluation_curve)

    @app.post(
        "/api/session/start",
        response_model=SessionResponse,
        responses={400: _ERROR_RESPONSES[400], 404: _ERROR_RESPONSES[404]},
        summary="Start an isolated die session",
        description=(
            "Creates a new AdaptivePatternAgent for one catalog die and calls the agent's start_new_die. "
            "Omitted policy uses ml_adaptive, the random-forest prior plus Naive Bayes. "
            "frequency_adaptive uses historical structured-failure frequency plus the same update. "
            "A second session does not share this die's observations."
        ),
    )
    def start_session(body: StartSessionRequest) -> SessionResponse:
        lot_id = body.lot_id.strip()
        die_id = body.die_id.strip()
        if not lot_id or not die_id:
            raise HTTPException(status_code=400, detail="Select a lot and a die.")
        policy = body.policy.strip()
        try:
            get_dashboard_policy(policy)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Policy must be ml_adaptive or frequency_adaptive.",
            ) from exc
        return SessionResponse.model_validate(_run(lambda: store.start(lot_id, die_id, policy)))

    @app.post(
        "/api/session/start-new-die",
        response_model=SessionResponse,
        responses={400: _ERROR_RESPONSES[400], 404: _ERROR_RESPONSES[404]},
        summary="Start an unseen die from a lot",
        description=(
            "Creates an AdaptivePatternAgent for a die that is not a catalog row. "
            "The lot selects historical context. The die id is only a session identity. "
            "No catalog die is held out, and no compare vector is loaded. "
            "The policy is ml_adaptive."
        ),
    )
    def start_new_die(body: StartNewDieRequest) -> SessionResponse:
        lot_id = body.lot_id.strip()
        if not lot_id:
            raise HTTPException(status_code=400, detail="Select a lot.")
        if body.policy.strip() != DEFAULT_DASHBOARD_POLICY:
            raise HTTPException(status_code=400, detail="A new die test uses ml_adaptive.")
        supplied = None if body.die_id is None else body.die_id.strip()
        return SessionResponse.model_validate(
            _run(lambda: store.start_new_die(lot_id, supplied or None, DEFAULT_DASHBOARD_POLICY))
        )

    @app.post(
        "/api/session/observe",
        response_model=SessionResponse,
        responses=_ERROR_RESPONSES,
        summary="Record one PASS or FAIL result",
        description=(
            "Validates the session, pattern, and result, then calls agent.observe and agent.recommend_next. "
            "Structured labels, future results, and ground truth are not accepted."
        ),
    )
    def observe(body: ObserveRequest) -> SessionResponse:
        if body.result not in {"PASS", "FAIL"}:
            raise HTTPException(status_code=400, detail="Result must be PASS or FAIL.")
        session = _session(store, body.session_id)
        return SessionResponse.model_validate(_run(lambda: session.observe(body.pattern_id, body.result)))

    @app.post(
        "/api/session/simulate",
        response_model=SimulateResponse,
        responses=_ERROR_RESPONSES,
        summary="SIMULATION ONLY",
        description=(
            "SIMULATION ONLY. The simulator reveals the generated PASS/FAIL result for the currently "
            "selected pattern, then the agent observes that one result and recommends the next pattern. "
            "Future results are not loaded into the agent. This endpoint does not execute hardware."
        ),
    )
    def simulate(body: SessionRequest) -> SimulateResponse:
        session = _session(store, body.session_id)
        payload = _run(session.simulate_selected)
        payload["simulation"] = "SIMULATION ONLY"
        return SimulateResponse.model_validate(payload)

    @app.get(
        "/api/session/state",
        response_model=SessionResponse,
        responses={404: _ERROR_RESPONSES[404]},
        summary="Read one session",
        description="Returns the observations recorded so far and the current recommendation. Hidden future results are omitted.",
    )
    def state(session_id: str = Query(description="Session id returned by POST /api/session/start.")) -> SessionResponse:
        return SessionResponse.model_validate(_run(_session(store, session_id).view))

    @app.get(
        "/api/session/rl-output",
        summary="DQN ranking for the current die",
        description=(
            "Ranks remaining patterns with the loaded DQN policy. "
            "It does not train, does not change the Random Forest recommendation, "
            "and does not accept hidden labels."
        ),
    )
    def rl_output(session_id: str = Query(description="Session id returned by POST /api/session/start.")):
        session = _session(store, session_id)
        try:
            payload = _run(session.view)
            ranking = payload.get("rf_ranking") or []
            rf_ids = [int(row["pattern_id"]) for row in ranking]
            revealed = list(payload.get("observations") or [])
            try:
                if dqn_ranker is not None:
                    dqn = dqn_ranker(session, payload)
                elif dqn_load_error:
                    dqn = dqn_unavailable(dqn_load_error, artifact_status="incompatible")
                elif dashboard_dqn is not None:
                    agent, metadata = dashboard_dqn
                    dqn = dqn_section(session.history, revealed, rf_ids, agent, metadata)
                else:
                    dqn = dqn_unavailable(MISSING_POLICY)
            except Exception as exc:
                dqn = dqn_unavailable(f"DQN ranking failed: {exc}")
            return dqn_payload(
                session_id=str(payload["session_id"]),
                lot_id=str(payload["lot_id"]),
                die_id=str(payload["die_id"]),
                pattern_count=int(payload["pattern_count"]),
                executed=[int(pattern_id) for pattern_id in payload.get("executed_patterns") or []],
                observations=revealed,
                dqn=dqn,
            )
        except HTTPException:
            raise
        except Exception:
            return dqn_payload(
                session_id=session_id,
                lot_id="",
                die_id="",
                pattern_count=0,
                executed=[],
                observations=[],
                dqn=dqn_unavailable("DQN ranking is unavailable."),
            )

    @app.get(
        "/api/session/recommendation",
        response_model=RecommendationViewResponse,
        responses={404: _ERROR_RESPONSES[404]},
        summary="Read the current recommendation",
        description="Returns the agent's current next pattern, score, rank, static score, and evidence.",
    )
    def recommendation(
        session_id: str = Query(description="Session id returned by POST /api/session/start."),
    ) -> RecommendationViewResponse:
        payload = _run(_session(store, session_id).view)
        current = payload["recommendation"]
        return RecommendationViewResponse(
            session_id=payload["session_id"],
            policy=str(payload["policy"]),
            policy_name=str(payload["policy_name"]),
            pattern_id=None if current is None else current["pattern_id"],
            adaptive_score=None if current is None else current["adaptive_score"],
            rank=None if current is None else current["rank"],
            static_score=None if current is None else current["static_score"],
            source=None if current is None else current["source"],
            executed_count=payload["executed_count"],
            remaining_count=payload["remaining_count"],
            explanation=payload["explanation"],
            recommendation=current,
            top_patterns=payload["top_patterns"],
        )

    @app.post(
        "/api/session/reset",
        response_model=SessionResponse,
        responses={404: _ERROR_RESPONSES[404]},
        summary="Reset one session",
        description=(
            "Replaces that session's agent state and calls start_new_die again on the same history. "
            "Other sessions are left unchanged. The next recommendation is the static prior."
        ),
    )
    def reset(body: SessionRequest) -> SessionResponse:
        session = _session(store, body.session_id)
        return SessionResponse.model_validate(_run(session.reset))

    @app.get(
        "/api/session/model-justification",
        response_model=ModelJustificationResponse,
        responses={400: _ERROR_RESPONSES[400], 404: _ERROR_RESPONSES[404]},
        summary="Audit and model justification for one pattern",
        description="Returns model configuration, input features, decision tree breakdown, and explanation for a pattern.",
    )
    def model_justification(
        session_id: str | None = Query(default=None, description="Session id returned by POST /api/session/start."),
        pattern_id: int = Query(description="Pattern id (1..200)"),
        lot_id: str | None = Query(default=None, description="Optional lot id if session is not started."),
    ) -> ModelJustificationResponse:
        from recommendation.rf_live import build_model_justification
        if session_id:
            session = _session(store, session_id)
            history = session.history
        else:
            target_lot = lot_id or (catalog_lots[0]["lot_id"] if catalog_lots else "LOT_1")
            dies = next((lot.get("dies") for lot in catalog_lots if lot.get("lot_id") == target_lot), None)
            target_die = dies[0] if dies else "DIE_04"
            history, _ = history_for_die(str(target_lot), str(target_die))

        return ModelJustificationResponse.model_validate(
            _run(lambda: build_model_justification(history, int(pattern_id)))
        )

    # Unified frontend: serve Vite build from this process (no :5177 Vite server).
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

        dist = _here.parents[2] / "frontend" / "dist"
        if mount_spa(app, dist, api_prefixes=("/api", "/docs", "/openapi.json", "/redoc", "/health")):
            print(f"[log_analyzer] SPA mounted from {dist}")
        else:
            print(f"[log_analyzer] SPA dist missing at {dist} — run: npm run build (frontend)")
    except Exception as exc:  # noqa: BLE001
        print(f"[log_analyzer] SPA mount skipped: {exc}")

    return app


def _session(store: SessionStore, session_id: str):
    try:
        return store.get(session_id)
    except SessionNotFound as exc:
        raise HTTPException(status_code=404, detail="Session not found.") from exc


def _run(action: Callable[[], dict[str, object]]) -> dict[str, object]:
    try:
        return action()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=_value_error_status(str(exc)), detail=_value_error_detail(str(exc))) from exc


def _value_error_status(message: str) -> int:
    if "PASS or FAIL" in message or "not a candidate" in message or message.startswith("pattern_id"):
        return 400
    return 409


def _value_error_detail(message: str) -> str:
    if message == "result must be PASS or FAIL":
        return "Result must be PASS or FAIL."
    if message == "no unexecuted patterns remain":
        return "No patterns remain."
    if "was already executed" in message:
        pattern_id = message.split()[1]
        return f"Pattern P{pattern_id} was already executed."
    if "is not a candidate" in message:
        return "That pattern is not on this die."
    if message.startswith("pattern_id"):
        return "Pattern id must be an integer."
    return message


def _pattern_count_from_loader(history_for_die: HistoryLoader, catalog_lots: list[dict[str, object]]) -> int:
    """Read the prior length from the injected history without starting a session."""
    if not catalog_lots:
        return 0
    lot = catalog_lots[0]
    dies = lot.get("dies") or []
    if not dies:
        return 0
    try:
        history, _compare = history_for_die(str(lot["lot_id"]), str(dies[0]))
    except Exception:
        return 0
    if not isinstance(history, AdaptiveHistory):
        return 0
    return int(history.prior.shape[0])
