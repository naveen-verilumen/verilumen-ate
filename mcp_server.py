"""
Verilumen ATE Intelligence — FastMCP 4.1.8 Server
=================================================
Unified Model Context Protocol (MCP) server exposing all 8 Automated Test
Equipment (ATE) microservices through 9 orthogonal, schema-validated tools,
live subscribable MCP resources, 10 grounded engineering scenario prompts,
non-blocking long-job progress notifications, and OS keyring secret management.

Microservices:
  - shmoo         -> http://127.0.0.1:8006  (FastAPI)
  - test_time     -> http://127.0.0.1:8008  (FastAPI)
  - dtl           -> http://127.0.0.1:8001  (FastAPI)
  - retest        -> http://127.0.0.1:8002  (FastAPI)
  - stil          -> http://127.0.0.1:8007  (FastAPI)
  - yield_advisor -> http://127.0.0.1:8003  (FastAPI)
  - log_analyzer  -> http://127.0.0.1:8004  (FastAPI)
  - ra_advisor    -> http://127.0.0.1:8005  (FastAPI)
"""

from __future__ import annotations

import logging
import os
import sys

# Strict stdout hygiene BEFORE third-party imports: stdio transport owns fd 1.
if sys.platform == "win32":
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
    force=__name__ == "__main__",
)
logging.captureWarnings(True)
logger = logging.getLogger("verilumen.mcp")

import asyncio
import contextlib
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Awaitable, Callable, Dict, List, Literal, Optional

import httpx
import mcp.types as mt
from fastmcp import Context, FastMCP
from fastmcp.tools import ToolResult
from mcp.server.subscriptions import (
    InMemorySubscriptionBus,
    ListenHandler,
    ResourceUpdated,
)
from mcp.types import TextContent, ToolAnnotations
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mcp_jobs import JobManager
from mcp_prompts import register_prompts
from mcp_schemas import (
    AgentAnalysisEnvelope,
    AgentName,
    AgentResultsEnvelope,
    ContextCatalogEnvelope,
    FullWaferAnalysisEnvelope,
    JobStatusEnvelope,
    RetestDriver,
    RetestExplanationEnvelope,
    RunAnalysisParams,
    ServiceHealthItem,
    ShmooReportEnvelope,
    SuiteHealthEnvelope,
)
from verilumen_secrets import get_shmoo_api_key

# ─────────────────────────────────────────────────────────────────────────────
# Service Topology & Resilience Configuration
# ─────────────────────────────────────────────────────────────────────────────

SERVICE_REGISTRY: Dict[str, tuple[str, str]] = {
    "shmoo": ("http://127.0.0.1:8006", "/api/health"),
    "test_time": ("http://127.0.0.1:8008", "/api/health"),
    "dtl": ("http://127.0.0.1:8001", "/api/v1/health"),
    "retest": ("http://127.0.0.1:8002", "/health"),
    "stil": ("http://127.0.0.1:8007", "/health"),
    "yield_advisor": ("http://127.0.0.1:8003", "/api/health"),
    "log_analyzer": ("http://127.0.0.1:8004", "/api/health"),
    "ra_advisor": ("http://127.0.0.1:8005", "/health"),
}
SERVICE_PORTS: Dict[str, int] = {
    "shmoo": 8006,
    "test_time": 8008,
    "dtl": 8001,
    "retest": 8002,
    "stil": 8007,
    "yield_advisor": 8003,
    "log_analyzer": 8004,
    "ra_advisor": 8005,
    "stil_prioritization": 8009,
    "load_board": 8010,
    "dc_parametric": 8011,
    "mbist_optimizer": 8012,
    "scan_chain_diagnosis": 8013,
    "iddq_opt": 8014,
}
AGENTS: tuple[str, ...] = tuple(SERVICE_REGISTRY.keys())
# These additional services provide health endpoints but no run_analysis handler.
HEALTH_REGISTRY = {
    **SERVICE_REGISTRY,
    "stil_prioritization": ("http://127.0.0.1:8009", "/health"),
    "load_board": ("http://127.0.0.1:8010", "/health"),
    "dc_parametric": ("http://127.0.0.1:8011", "/health"),
    "mbist_optimizer": ("http://127.0.0.1:8012", "/health"),
    "scan_chain_diagnosis": ("http://127.0.0.1:8013", "/health"),
    "iddq_opt": ("http://127.0.0.1:8014", "/health"),
}
HEALTH_CACHE_TTL_SEC = 15.0

_READ_ONLY = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)
_COMPUTE_NON_IDEMPOTENT = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=False,
    openWorldHint=False,
)
_COMPUTE_IDEMPOTENT = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

# Runtime state (per-server-process caches + subscriptions)
_http_clients: Dict[int, httpx.AsyncClient] = {}
_health_cache: Dict[str, Any] = {"ts": 0.0, "services": None}
_health_lock: Optional[asyncio.Lock] = None
_health_lock_loop: Optional[int] = None

_latest_results: Dict[str, Dict[str, Any]] = {}

_SUBSCRIPTION_BUS = InMemorySubscriptionBus()
_LEGACY_SUBSCRIPTIONS: Dict[Any, set[str]] = {}


def _get_http_client() -> httpx.AsyncClient:
    """Return one shared timeout-bounded httpx.AsyncClient per running event loop."""
    loop_id = id(asyncio.get_running_loop())
    client = _http_clients.get(loop_id)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            trust_env=False,
            timeout=httpx.Timeout(connect=3.0, read=30.0, write=15.0, pool=5.0),
            limits=httpx.Limits(max_connections=40, max_keepalive_connections=16),
        )
        _http_clients[loop_id] = client
    return client


def _get_health_lock() -> asyncio.Lock:
    global _health_lock, _health_lock_loop
    loop_id = id(asyncio.get_running_loop())
    if _health_lock is None or _health_lock_loop != loop_id:
        _health_lock = asyncio.Lock()
        _health_lock_loop = loop_id
    return _health_lock


def _shmoo_headers() -> Dict[str, str]:
    try:
        key = get_shmoo_api_key(create_if_missing=True)
        return {"X-API-Key": key}
    except Exception as exc:
        logger.warning("Shmoo credential unavailable")
        return {}


def _envelope_result(envelope: BaseModel) -> ToolResult:
    """Return concise text summary alongside schema-validated structured JSON."""
    summary = getattr(envelope, "summary", "") or envelope.__class__.__name__
    return ToolResult(
        content=[TextContent(type="text", text=summary)],
        structured_content=envelope.model_dump(mode="json"),
    )


async def _notify_resource_updated(uri: str) -> None:
    """Publish resource update events to both modern listen streams and legacy subscribers."""
    await _SUBSCRIPTION_BUS.publish(ResourceUpdated(uri=uri))
    for session, uris in list(_LEGACY_SUBSCRIPTIONS.items()):
        if uri in uris:
            try:
                await session.send_resource_updated(uri)
            except Exception:
                _LEGACY_SUBSCRIPTIONS.pop(session, None)


async def _store_agent_result(agent: str, payload: Dict[str, Any]) -> None:
    _latest_results[agent] = payload
    await _notify_resource_updated(f"ate://results/{agent}/latest")


# ─────────────────────────────────────────────────────────────────────────────
# Background Long-Job Manager & FastMCP Initialization
# ─────────────────────────────────────────────────────────────────────────────

JOB_MANAGER = JobManager(
    on_resource_updated=_notify_resource_updated,
    on_agent_result_ready=_store_agent_result,
)


@asynccontextmanager
async def _lifespan(_server: FastMCP) -> AsyncIterator[None]:
    from verilumen_db import init_db
    await init_db()
    logger.info("Initializing Verilumen ATE MCP Server (FastMCP 4.1.8)")
    try:
        yield
    finally:
        await JOB_MANAGER.cancel_all()
        for loop_id, client in list(_http_clients.items()):
            if not client.is_closed:
                await client.aclose()
            _http_clients.pop(loop_id, None)


mcp = FastMCP(
    name="Verilumen ATE Intelligence Suite",
    version="2.0.0",
    lifespan=_lifespan,
    instructions=(
        "You have access to the ATE agents and their stored data:\n"
        "- ate_knowledge: Search local reference guides for ATE concepts.\n"
        "- ate_catalog, ate_agent_results, ate_test_time: read stored inputs, outputs and paired times.\n"
        "- `suite_health`: Cached health check across the suite.\n"
        "- `list_context`: Discover lots, wafers, dies, datasets, STIL files, RA archetypes, and scan pattern catalogs.\n"
        "- `run_analysis`: Run single-agent analysis (shmoo, test_time, dtl, retest, stil, yield_advisor, log_analyzer, ra_advisor).\n"
        "- `get_results`: Read latest telemetry, DTL measurements, wafer maps, failing dies, or job snapshots.\n"
        "- `explain_retest_decision`: Predict RETEST vs SKIP with TreeSHAP attribution.\n"
        "- `full_wafer_analysis`: Retrieve saved runs matching the wafer and lot.\n"
        "- `generate_shmoo_report`: Create PDF characterization report.\n"
        "- `start_long_job` / `get_job_status`: Non-blocking Yield retraining & STIL parsing with progress notifications.\n"
        "Always ground engineering answers in structured tool/resource envelopes; never invent silicon numbers."
    ),
)

# Register MCP resource subscription protocol handlers (modern 2026-07-28 + legacy)
_lowlevel = mcp._mcp_server


async def _on_subscribe(ctx: Any, params: mt.SubscribeRequestParams) -> mt.EmptyResult:
    _LEGACY_SUBSCRIPTIONS.setdefault(ctx.session, set()).add(str(params.uri))
    return mt.EmptyResult()


async def _on_unsubscribe(ctx: Any, params: mt.UnsubscribeRequestParams) -> mt.EmptyResult:
    uri = str(params.uri)
    if ctx.session in _LEGACY_SUBSCRIPTIONS:
        _LEGACY_SUBSCRIPTIONS[ctx.session].discard(uri)
    return mt.EmptyResult()


_lowlevel.add_request_handler("resources/subscribe", mt.SubscribeRequestParams, _on_subscribe)
_lowlevel.add_request_handler("resources/unsubscribe", mt.UnsubscribeRequestParams, _on_unsubscribe)
_lowlevel.add_request_handler(
    "subscriptions/listen",
    mt.SubscriptionsListenRequestParams,
    ListenHandler(_SUBSCRIPTION_BUS),
)


# ─────────────────────────────────────────────────────────────────────────────
# Internal Service Helpers (Shared Client + Cached Health + Agent Dispatch)
# ─────────────────────────────────────────────────────────────────────────────

async def _probe_all_health(refresh: bool = False) -> SuiteHealthEnvelope:
    async with _get_health_lock():
        now = time.monotonic()
        cached_map = _health_cache.get("services")
        age = max(0.0, now - float(_health_cache.get("ts", 0.0)))
        if not refresh and cached_map is not None and age < HEALTH_CACHE_TTL_SEC:
            online_n = sum(1 for item in cached_map.values() if item.status == "ONLINE")
            overall = "healthy" if online_n == len(cached_map) else ("degraded" if online_n > 0 else "offline")
            return SuiteHealthEnvelope(
                status=overall,
                online_count=online_n,
                total_count=len(cached_map),
                cached=True,
                cache_age_sec=round(age, 2),
                services=cached_map,
                summary=f"Suite health (cached {age:.1f}s): {online_n}/{len(cached_map)} ATE engines ONLINE.",
            )

        client = _get_http_client()

        async def _probe_one(agent: str, base_url: str, path: str) -> tuple[str, ServiceHealthItem]:
            t0 = time.perf_counter()
            try:
                resp = await client.get(f"{base_url}{path}", timeout=3.0)
                ms = round((time.perf_counter() - t0) * 1000.0, 1)
                status: Literal["ONLINE", "OFFLINE", "DEGRADED"] = "ONLINE" if resp.status_code == 200 else "DEGRADED"
                return agent, ServiceHealthItem(
                    agent=agent,
                    port=SERVICE_PORTS[agent],
                    status=status,
                    http_code=resp.status_code,
                    latency_ms=ms,
                )
            except Exception as exc:
                ms = round((time.perf_counter() - t0) * 1000.0, 1)
                return agent, ServiceHealthItem(
                    agent=agent,
                    port=SERVICE_PORTS[agent],
                    status="OFFLINE",
                    latency_ms=ms,
                    error=type(exc).__name__,
                )

        pairs = await asyncio.gather(
            *[_probe_one(agent, url, path) for agent, (url, path) in HEALTH_REGISTRY.items()]
        )
        services = dict(pairs)
        _health_cache["ts"] = time.monotonic()
        _health_cache["services"] = services

        online_n = sum(1 for item in services.values() if item.status == "ONLINE")
        overall = "healthy" if online_n == len(services) else ("degraded" if online_n > 0 else "offline")
        offline_list = [k for k, v in services.items() if v.status != "ONLINE"]
        suffix = f" Offline: {', '.join(offline_list)}." if offline_list else ""
        return SuiteHealthEnvelope(
            status=overall,
            online_count=online_n,
            total_count=len(services),
            cached=False,
            cache_age_sec=0.0,
            services=services,
            summary=f"Suite health (live probe): {online_n}/{len(services)} ATE engines ONLINE.{suffix}",
        )


def _base_url(agent: str) -> str:
    return SERVICE_REGISTRY[agent][0]


async def _run_shmoo(p: RunAnalysisParams, _ctx: Any) -> AgentAnalysisEnvelope:
    if p.action == "report":
        rep = await _generate_shmoo_report_impl(p.session_id or "", p.text_mode, p.test_methodology)
        data = rep.model_dump(mode="json")
        return AgentAnalysisEnvelope(
            agent="shmoo",
            action="report",
            status="ok" if rep.source == "live" else "fallback",
            source=rep.source,
            resource_uri="ate://results/shmoo/latest",
            metrics={"session_id": rep.session_id},
            data=data,
            summary=rep.summary,
        )

    client = _get_http_client()
    try:
        r = await client.post(f"{_base_url('shmoo')}/api/demo/load", headers=_shmoo_headers())
        r.raise_for_status()
        raw = r.json()
        res = raw.get("results", {})
        meta = raw.get("meta", {})
        opt = raw.get("optimizations", {})
        op_pt = opt.get("operating_point", {})
        v_rec = res.get("recommended_vdd", op_pt.get("recommended_vdd"))
        f_rec = res.get("recommended_freq", op_pt.get("recommended_freq"))
        v_margin = res.get("voltage_margin_v")
        f_margin = res.get("freq_margin_ghz")
        cpk_v = res.get("cpk_vmin")
        cpk_f = res.get("cpk_fmax")
        pattern_type = res.get("shmoo_plot_type")
        cv_acc = res.get("cv_accuracy")
        summary = f"Shmoo demo session {raw['session_id']}. " + ", ".join(
            f"{key}={v}" for key, v in res.items() if type(v) in (float, int)
        )
        payload = {
            "session_id": raw.get("session_id"),
            "source_file": raw.get("source_file"),
            "pattern_type": pattern_type,
            "cv_accuracy": cv_acc,
            "recommended_vdd": v_rec,
            "recommended_freq": f_rec,
            "voltage_margin_v": v_margin,
            "freq_margin_ghz": f_margin,
            "boundary_slope": res.get("boundary_slope"),
            "boundary_intercept": res.get("boundary_intercept"),
            "boundary_r2": res.get("boundary_r2"),
            "cpk_vmin": cpk_v,
            "cpk_fmax": cpk_f,
            "total_points": meta.get("total_points", meta.get("n_points")),
            "plot_url": f"{_base_url('shmoo')}{raw.get('plot_url', '')}",
            "summary": summary,
        }
        return AgentAnalysisEnvelope(
            agent="shmoo",
            action="demo",
            status="ok",
            source="live",
            resource_uri="ate://results/shmoo/latest",
            metrics={"recommended_vdd": v_rec, "recommended_freq": f_rec, "cpk_vmin": cpk_v, "cpk_fmax": cpk_f},
            data=payload,
            summary=summary,
        )
    except Exception as exc:
        logger.warning("Agent result unavailable (%s)", type(exc).__name__)
        return AgentAnalysisEnvelope(
            agent='shmoo', action='demo', status="error", source="live",
            resource_uri='ate://results/shmoo/latest', summary="No verified agent result available.",
        )


async def _run_test_time(p: RunAnalysisParams, _ctx: Any) -> AgentAnalysisEnvelope:
    client = _get_http_client()
    if p.action == "fail_logs":
        try:
            r = await client.get(f"{_base_url('test_time')}/api/demo/logs")
            r.raise_for_status()
            files = r.json().get("files", [])
            summary = f"Test Time Opt scanned {len(files)} ATE fail logs."
            return AgentAnalysisEnvelope(
                agent="test_time",
                action="fail_logs",
                status="ok",
                source="live",
                resource_uri="ate://results/test_time/latest",
                metrics={"total_log_files": len(files)},
                data={"total_log_files": len(files), "sample_files": [f.get("name") for f in files[:10]]},
                summary=summary,
            )
        except Exception as exc:
            logger.warning("Agent result unavailable (%s)", type(exc).__name__)
            return AgentAnalysisEnvelope(
                agent='test_time', action='fail_logs', status="error", source="live",
                resource_uri='ate://results/test_time/latest', summary="No verified agent result available.",
            )

    try:
        last_done = None
        async with client.stream("GET", f"{_base_url('test_time')}/api/demo/simulate") as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                try:
                    msg = json.loads(line[6:].strip())
                except Exception:
                    continue
                if msg.get("type") == "done":
                    last_done = msg
                    break

        done = last_done or {}
        total_n = done["total_n"]
        selected_n = done["selected_n"]
        saved_pct = done["saved_pct"]
        saved_mb = done["saved_mb"]
        full_ms = done["full_ms"]
        lstm_ms = done["lstm_ms"]
        saved_ms = round(full_ms - lstm_ms, 2)
        summary = (
            f"Vector Memory compressed {total_n} STIL patterns to {selected_n} ({saved_pct}% reduction, "
            f"{saved_mb} MB RAM saved, {full_ms:.1f}ms -> {lstm_ms:.1f}ms, {saved_ms}ms saved/die)."
        )
        return AgentAnalysisEnvelope(
            agent="test_time",
            action="demo",
            status="ok",
            source="live",
            resource_uri="ate://results/test_time/latest",
            metrics={
                "total_patterns": total_n,
                "selected_patterns": selected_n,
                "compression_pct": saved_pct,
                "ram_saved_mb": saved_mb,
                "time_saved_ms": saved_ms,
            },
            data={
                "total_patterns": total_n,
                "selected_patterns": selected_n,
                "compression_ratio_pct": saved_pct,
                "vector_ram_saved_mb": saved_mb,
                "original_test_time_ms": full_ms,
                "optimized_test_time_ms": lstm_ms,
                "time_saved_ms": saved_ms,
                "reason": done.get("reason"),
            },
            summary=summary,
        )
    except Exception as exc:
        logger.warning("Agent result unavailable (%s)", type(exc).__name__)
        return AgentAnalysisEnvelope(
            agent='test_time', action='demo', status="error", source="live",
            resource_uri='ate://results/test_time/latest', summary="No verified agent result available.",
        )


async def _run_dtl(p: RunAnalysisParams, _ctx: Any) -> AgentAnalysisEnvelope:
    client = _get_http_client()
    if p.action == "three_month":
        try:
            r = await client.get(f"{_base_url('dtl')}/api/v1/analysis/three-month")
            r.raise_for_status()
            bundle = r.json()
            summary = "DTL three-month analysis retrieved from the agent."
            return AgentAnalysisEnvelope(
                agent="dtl",
                action="three_month",
                status="ok",
                source="live",
                resource_uri="ate://results/dtl/latest",
                data={"bundle": bundle},
                summary=summary,
            )
        except Exception as exc:
            logger.warning("Agent result unavailable (%s)", type(exc).__name__)
            return AgentAnalysisEnvelope(
                agent='dtl', action='three_month', status="error", source="live",
                resource_uri='ate://results/dtl/latest', summary="No verified agent result available.",
            )

    lot = p.lot_id or "LOT-2024-001"
    die = p.die_id or "DIE-01"
    try:
        r = await client.post(f"{_base_url('dtl')}/api/v1/recommendations", json={"lot_id": lot, "die_id": die})
        r.raise_for_status()
        raw = r.json()
        recs = raw.get("recommendations", [])
        summary = f"DTL generated {len(recs)} dynamic limit recommendations for {lot}/{die}."
        return AgentAnalysisEnvelope(
            agent="dtl",
            action="recommendations",
            status="ok",
            source="live",
            resource_uri="ate://results/dtl/latest",
            metrics={"recommendations_count": len(recs) if "recommendations" in data else None},
            data={"lot_id": lot, "die_id": die, "recommendations": recs, "request_id": raw.get("request_id")},
            summary=summary,
        )
    except Exception as exc:
        logger.warning("Agent result unavailable (%s)", type(exc).__name__)
        return AgentAnalysisEnvelope(
            agent='dtl', action='recommendations', status="error", source="live",
            resource_uri='ate://results/dtl/latest', summary="No verified agent result available.",
        )


async def _run_retest(p: RunAnalysisParams, _ctx: Any) -> AgentAnalysisEnvelope:
    client = _get_http_client()
    if p.action == "batch":
        try:
            r = await client.get(f"{_base_url('retest')}/analysis/month12-batch", params={"cost_per_hour": p.cost_per_hour})
            r.raise_for_status()
            data = r.json()
            kpis = data.get("kpis", {})
            cost_info = data.get("cost_impact", {})
            savings = cost_info.get("savings_usd", cost_info.get("cost_saved_usd"))
            summary = f"Retest Month-12 audit. Stored metrics {kpis}. Cost impact {cost_info}."
            return AgentAnalysisEnvelope(
                agent="retest",
                action="batch",
                status="ok",
                source="live",
                resource_uri="ate://results/retest/latest",
                metrics={"total_savings_usd": savings, "accuracy": kpis.get("accuracy")},
                data={"kpis": kpis, "cost_impact": cost_info, "total_savings_usd": savings},
                summary=summary,
            )
        except Exception as exc:
            logger.warning("Agent result unavailable (%s)", type(exc).__name__)
            return AgentAnalysisEnvelope(
                agent='retest', action='batch', status="error", source="live",
                resource_uri='ate://results/retest/latest', summary="No verified agent result available.",
            )

    exp = await _explain_retest_impl(
        fail_test=p.fail_test,
        voltage_v=p.voltage_v,
        temperature_c=p.temperature_c,
        first_test_time_sec=p.first_test_time_sec,
        wafer_id=p.wafer_id or "W001",
        ate_site=p.ate_site,
        fail_bin=p.fail_bin,
        device_id=p.device_id,
        failure_event=p.failure_event,
        test_month=p.test_month,
    )
    return AgentAnalysisEnvelope(
        agent="retest",
        action="predict",
        status="ok" if exp.source == "live" else "fallback",
        source=exp.source,
        resource_uri="ate://results/retest/latest",
        metrics={"probability_percent": exp.probability_percent, "fail_bin": exp.fail_bin},
        data=exp.model_dump(mode="json"),
        summary=exp.summary,
    )


async def _run_stil(p: RunAnalysisParams, ctx: Any) -> AgentAnalysisEnvelope:
    if p.action in ("parse", "parse_async"):
        job = await JOB_MANAGER.start_job(
            "stil_parse",
            p.filename or "",
            ctx=ctx,
            stil_url=_base_url("stil"),
            http_client=_get_http_client(),
        )
        return AgentAnalysisEnvelope(
            agent="stil",
            action=p.action,
            status="running",
            source="live",
            resource_uri=job.resource_uri,
            run_id=job.run_id,
            metrics={"progress": job.progress},
            data=job.model_dump(mode="json"),
            summary=job.summary,
        )

    client = _get_http_client()
    files = p.filenames or ([p.filename] if p.filename else [])
    if p.action in ("optimize", "explain"):
        endpoint = "/api/optimize" if p.action == "optimize" else "/api/explain-setup"
        try:
            if not files:
                fl = await client.get(f"{_base_url('stil')}/api/files")
                if fl.status_code == 200:
                    files = [f.get("name") for f in fl.json().get("files", [])][:2]
            r = await client.post(f"{_base_url('stil')}{endpoint}", json={"names": files})
            r.raise_for_status()
            data = r.json()
            summary = f"STIL {p.action} completed across {len(files)} file(s)."
            return AgentAnalysisEnvelope(
                agent="stil",
                action=p.action,
                status="ok",
                source="live",
                resource_uri="ate://results/stil/latest",
                data=data,
                summary=summary,
            )
        except Exception as exc:
            logger.warning("Agent result unavailable (%s)", type(exc).__name__)
            return AgentAnalysisEnvelope(
                agent='stil', action=p.action, status="error", source="live",
                resource_uri='ate://results/stil/latest', summary="No verified agent result available.",
            )

    # Default synchronous quick analyze (for small files or immediate inspection)
    try:
        target = (p.filename or "").strip()
        if not target:
            fl = await client.get(f"{_base_url('stil')}/api/files")
            if fl.status_code == 200:
                entries = fl.json().get("files", [])
                if entries:
                    target = entries[0].get("name", "")
        r = await client.get(f"{_base_url('stil')}/api/analyze", params={"name": target})
        r.raise_for_status()
        data = r.json()
        summary = (
            f"STIL analyzed '{target}': signals={len(data.get('signals', []))}, "
            f"clocks={len(data.get('clocks', []))}, setup_cycles={data.get('setup_cycles')}."
        )
        return AgentAnalysisEnvelope(
            agent="stil",
            action="analyze",
            status="ok",
            source="live",
            resource_uri="ate://results/stil/latest",
            data=data,
            summary=summary,
        )
    except Exception as exc:
        logger.warning("Agent result unavailable (%s)", type(exc).__name__)
        return AgentAnalysisEnvelope(
            agent='stil', action='analyze', status="error", source="live",
            resource_uri='ate://results/stil/latest', summary="No verified agent result available.",
        )


async def _resolve_yield_dataset_id(client: httpx.AsyncClient, dataset_id: Optional[str]) -> str:
    if dataset_id and dataset_id.strip():
        return dataset_id.strip()
    try:
        ds = await client.get(f"{_base_url('yield_advisor')}/api/datasets")
        if ds.status_code == 200:
            rows = ds.json().get("datasets", [])
            if rows:
                first = rows[0]
                return str(first.get("dataset_id") or first.get("id") or first) if isinstance(first, dict) else str(first)
    except Exception:
        pass
    return "yi_synthetic_v2"


async def _run_yield_advisor(p: RunAnalysisParams, ctx: Any) -> AgentAnalysisEnvelope:
    if p.action == "retrain":
        job = await JOB_MANAGER.start_job(
            "yield_retrain",
            p.dataset_id or "yi_synthetic_v2",
            ctx=ctx,
        )
        return AgentAnalysisEnvelope(
            agent="yield_advisor",
            action="retrain",
            status="running",
            source="live",
            resource_uri=job.resource_uri,
            run_id=job.run_id,
            metrics={"progress": job.progress},
            data=job.model_dump(mode="json"),
            summary=job.summary,
        )

    client = _get_http_client()
    target = await _resolve_yield_dataset_id(client, p.dataset_id)
    subpath = "dashboard" if p.action == "dashboard" else "recommendations"
    try:
        r = await client.get(f"{_base_url('yield_advisor')}/api/datasets/{target}/{subpath}")
        r.raise_for_status()
        data = r.json()
        recs = data.get("recommendations", [])
        fpy_block = data.get("fpy_summary") or ((data.get("report") or {}).get("fpy_summary") or {})
        fpy = fpy_block.get("fpy_pct", fpy_block.get("overall_fpy_pct"))
        if fpy is None and isinstance(data.get("fpy"), (int, float)):
            fpy = data["fpy"] * 100 if data["fpy"] <= 1 else data["fpy"]
        summary = f"Yield Advisor {target} ({subpath})"
        if fpy is not None:
            summary += f" · FPY {fpy}%"
        if "recommendations" in data:
            summary += f" · {len(recs)} recommendations"
        return AgentAnalysisEnvelope(
            agent="yield_advisor",
            action=subpath,
            status="ok",
            source="live",
            resource_uri="ate://results/yield_advisor/latest",
            metrics={"fpy_pct": fpy, "recommendations_count": len(recs) if "recommendations" in data else None},
            data=data,
            summary=summary,
        )
    except Exception as exc:
        logger.warning("Agent result unavailable (%s)", type(exc).__name__)
        return AgentAnalysisEnvelope(
            agent='yield_advisor', action=subpath, status="error", source="live",
            resource_uri='ate://results/yield_advisor/latest', summary="No verified agent result available.",
        )


async def _run_log_analyzer(p: RunAnalysisParams, _ctx: Any) -> AgentAnalysisEnvelope:
    client = _get_http_client()
    lot_id = p.lot_id or "LOT_1"
    if p.action == "evaluation":
        try:
            r = await client.get(f"{_base_url('log_analyzer')}/api/evaluation/cumulative")
            r.raise_for_status()
            data = r.json()
            summary = f"Log Analyzer cumulative curve retrieved ({len(data.get('series', []))} policies)."
            return AgentAnalysisEnvelope(
                agent="log_analyzer",
                action="evaluation",
                status="ok",
                source="live",
                resource_uri="ate://results/log_analyzer/latest",
                data=data,
                summary=summary,
            )
        except Exception as exc:
            logger.warning("Agent result unavailable (%s)", type(exc).__name__)
            return AgentAnalysisEnvelope(
                agent='log_analyzer', action='evaluation', status="error", source="live",
                resource_uri='ate://results/log_analyzer/latest', summary="No verified agent result available.",
            )

    try:
        if p.die_id and p.die_id.strip():
            r = await client.post(
                f"{_base_url('log_analyzer')}/api/session/start",
                json={"lot_id": lot_id, "die_id": p.die_id, "policy": "ml_adaptive"},
            )
        else:
            r = await client.post(
                f"{_base_url('log_analyzer')}/api/session/start-new-die",
                json={"lot_id": lot_id, "policy": "ml_adaptive"},
            )
        r.raise_for_status()
        data = r.json()
        summary = f"Log Analyzer started adaptive session for lot {lot_id} (die={data.get('die_id', p.die_id or 'new')})."
        return AgentAnalysisEnvelope(
            agent="log_analyzer",
            action="session",
            status="ok",
            source="live",
            resource_uri="ate://results/log_analyzer/latest",
            data=data,
            summary=summary,
        )
    except Exception as exc:
        logger.warning("Agent result unavailable (%s)", type(exc).__name__)
        return AgentAnalysisEnvelope(
            agent='log_analyzer', action='session', status="error", source="live",
            resource_uri='ate://results/log_analyzer/latest', summary="No verified agent result available.",
        )


async def _run_ra_advisor(p: RunAnalysisParams, _ctx: Any) -> AgentAnalysisEnvelope:
    client = _get_http_client()
    action = p.action if p.action in ("simulate", "predict", "evaluate") else "evaluate"
    if action in ("simulate", "predict"):
        try:
            bitmap = p.bitmap
            sim_data: Dict[str, Any] = {}
            if bitmap is None:
                r_sim = await client.post(
                    f"{_base_url('ra_advisor')}/api/simulate",
                    json={"archetype": p.archetype, "rows": p.rows, "cols": p.cols},
                )
                r_sim.raise_for_status()
                sim_data = r_sim.json()
                bitmap = sim_data.get("bitmap")
            r_pred = await client.post(
                f"{_base_url('ra_advisor')}/api/predict",
                json={
                    "bitmap": bitmap,
                    "spare_rows": p.spare_rows,
                    "spare_cols": p.spare_cols,
                    "spare_blocks": p.spare_blocks,
                },
            )
            r_pred.raise_for_status()
            pred = r_pred.json()
            algo = pred.get("final_used_algorithm") or pred.get("ml_recommendation") or "row"
            conf = float(pred['confidence']) * 100.0
            feasible = bool(pred.get("is_feasible", True))
            summary = (
                f"RA Advisor ({sim_data.get('archetype', p.archetype)}): "
                f"recommended='{algo}' ({conf:.1f}% confidence, feasible={feasible}, "
                f"saved={pred['time_saved_ms']:.1f}ms)."
            )
            return AgentAnalysisEnvelope(
                agent="ra_advisor",
                action=action,
                status="ok",
                source="live",
                resource_uri="ate://results/ra_advisor/latest",
                metrics={
                    "recommended_algorithm": algo,
                    "optimal_algorithm": pred.get("optimal_algorithm"),
                    "confidence": pred.get("confidence"),
                    "is_feasible": feasible,
                    "time_saved_ms": pred.get("time_saved_ms"),
                    "retest_cycles_avoided": pred.get("retest_cycles_avoided"),
                },
                data={"simulation": sim_data, "prediction": pred},
                summary=summary,
            )
        except Exception as exc:
            logger.warning("Agent result unavailable (%s)", type(exc).__name__)
            return AgentAnalysisEnvelope(
                agent='ra_advisor', action=action, status="error", source="live",
                resource_uri='ate://results/ra_advisor/latest', summary="No verified agent result available.",
            )

    try:
        r = await client.post(
            f"{_base_url('ra_advisor')}/api/evaluate",
            json={"num_dies": p.num_dies, "rows": p.rows, "cols": p.cols},
        )
        r.raise_for_status()
        data = r.json()
        sess = data.get("session_summary", {})
        summary = (
            f"RA Advisor evaluated {sess.get('dies_processed', p.num_dies)} dies: "
            f"top1={sess.get('top1_accuracy_percent', 'N/A')}, "
            f"cycles_avoided={sess['retest_cycles_avoided']}, "
            f"time_saved={sess['cumulative_time_saved_ms']:.1f}ms."
        )
        return AgentAnalysisEnvelope(
            agent="ra_advisor",
            action="evaluate",
            status="ok",
            source="live",
            resource_uri="ate://results/ra_advisor/latest",
            metrics=sess,
            data=data,
            summary=summary,
        )
    except Exception as exc:
        logger.warning("Agent result unavailable (%s)", type(exc).__name__)
        return AgentAnalysisEnvelope(
            agent='ra_advisor', action='evaluate', status="error", source="live",
            resource_uri='ate://results/ra_advisor/latest', summary="No verified agent result available.",
        )


_AGENT_RUNNERS: Dict[str, Callable[[RunAnalysisParams, Any], Awaitable[AgentAnalysisEnvelope]]] = {
    "shmoo": _run_shmoo,
    "test_time": _run_test_time,
    "dtl": _run_dtl,
    "retest": _run_retest,
    "stil": _run_stil,
    "yield_advisor": _run_yield_advisor,
    "log_analyzer": _run_log_analyzer,
    "ra_advisor": _run_ra_advisor,
}


async def _explain_retest_impl(
    *,
    fail_test: str,
    voltage_v: float,
    temperature_c: float,
    first_test_time_sec: float,
    wafer_id: str,
    ate_site: int,
    fail_bin: int,
    device_id: str,
    failure_event: int,
    test_month: int,
) -> RetestExplanationEnvelope:
    client = _get_http_client()
    payload = {
        "Wafer_ID": wafer_id,
        "ATE_Site": ate_site,
        "Fail_Test": fail_test,
        "Fail_Bin": fail_bin,
        "First_Result": "FAIL",
        "Voltage_V": voltage_v,
        "Temperature_C": temperature_c,
        "First_Test_Time_sec": first_test_time_sec,
        "Test_Month": test_month,
        "Device_ID": device_id,
        "Failure_Event": failure_event,
    }
    try:
        r = await client.post(f"{_base_url('retest')}/predict/single-with-shap", json=payload)
        r.raise_for_status()
        data = r.json()
        pred = data.get("prediction", {})
        rec = pred["recommendation"].upper()
        prob = float(pred["probability_percent"])
        exp_block = data.get("explanation") or {}
        shap_raw: Dict[str, float] = {}
        contribs = exp_block.get("feature_contributions")
        if isinstance(contribs, list) and contribs:
            for item in contribs:
                if not isinstance(item, dict):
                    continue
                fname = str(item.get("raw_feature") or item.get("feature") or "").strip()
                sval = item.get("shap_value")
                if fname and isinstance(sval, (int, float)):
                    shap_raw[fname] = float(sval)
        else:
            shap_raw = {
                k: float(v)
                for k, v in exp_block.items()
                if isinstance(v, (int, float))
            }
        sorted_drivers = sorted(shap_raw.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
        drivers = [RetestDriver(feature=k, shap_value=round(v, 4)) for k, v in sorted_drivers]
        driver_str = ", ".join(f"{d.feature}={d.shap_value:+.3f}" for d in drivers[:3])
        summary = f"Retest AI ({device_id}, Bin {fail_bin}): {rec} (P(benefit)={prob:.1f}%). Top SHAP: {driver_str}."
        env = RetestExplanationEnvelope(
            device_id=device_id,
            wafer_id=wafer_id,
            fail_test=fail_test,
            fail_bin=fail_bin,
            recommendation=rec,
            probability_percent=round(prob, 2),
            expected_base_rate=data.get("expected_value"),
            top_drivers=drivers,
            shap_explanation=shap_raw,
            source="live",
            summary=summary,
        )
        await _store_agent_result("retest", env.model_dump(mode="json"))
        return env
    except Exception as exc:
        raise RuntimeError("No verified agent result available") from exc


async def _generate_shmoo_report_impl(
    session_id: str,
    text_mode: Literal["template", "llm"],
    test_methodology: Literal["MBIST", "LBIST", "ATPG"],
) -> ShmooReportEnvelope:
    client = _get_http_client()
    sid = session_id.strip()
    try:
        if not sid:
            demo_r = await client.post(f"{_base_url('shmoo')}/api/demo/load", headers=_shmoo_headers())
            demo_r.raise_for_status()
            sid = str(demo_r.json().get("session_id") or "")
        r = await client.post(
            f"{_base_url('shmoo')}/api/report",
            headers={**_shmoo_headers(), "Content-Type": "application/json"},
            json={"session_id": sid, "text_mode": text_mode, "test_methodology": test_methodology},
        )
        r.raise_for_status()
        ct = r.headers.get("content-type", "")
        if "application/json" in ct:
            data = r.json()
            report_url = f"{_base_url('shmoo')}{data.get('report_url', '')}"
            pattern_type = data.get("pattern_type", "Normal Shmoo")
        else:
            report_url = f"{_base_url('shmoo')}/api/report"
            pattern_type = "Normal Shmoo"
        summary = f"Generated {test_methodology} PDF Shmoo report ({len(r.content)} bytes) for session {sid or 'demo'}."
        return ShmooReportEnvelope(
            session_id=sid or "demo",
            report_url=report_url,
            pattern_type=pattern_type,
            test_methodology=test_methodology,
            source="live",
            summary=summary,
        )
    except Exception as exc:
        raise RuntimeError("No verified agent result available") from exc


async def _get_or_fetch_agent_payload(agent: str) -> Dict[str, Any]:
    """A latest read never launches an unrelated demo or fills gaps from memory."""
    rows = (await ate_agent_results(agent))["runs"]
    if not rows:
        return {"source": "cached", "summary": f"No stored result for {agent}."}
    row = rows[0]
    return {**row, "source": "cached", "summary": f"{agent} · {row['origin']} · {row['action']} · {row['id']}"}


if str(ROOT_DIR / "packages") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "packages"))

from verilumen_audit import audited


@mcp.tool(annotations=_READ_ONLY)
@audited
async def ate_test_time(comparison_id: str | None = None, lot_id: str | None = None,
                        wafer_id: str | None = None) -> dict:
    """Fetch paired test durations and weighted savings for a single stored execution."""
    from verilumen_db.timing import summary
    return await summary(comparison_id, lot_id=lot_id, wafer_id=wafer_id)


@mcp.tool(annotations=_READ_ONLY)
@audited
async def ate_agent_results(agent: str, run_id: str | None = None, lot_id: str | None = None,
                            wafer_id: str | None = None) -> dict:
    """Read recorded per-agent runs with linked inputs, outputs and source IDs."""
    from verilumen_db.records import runs_for
    canonical = "yield" if agent == "yield_advisor" else agent
    return {"agent": canonical, "runs": await runs_for(canonical, lot_id, wafer_id, run_id=run_id)}


@mcp.tool(annotations=_READ_ONLY)
@audited
async def ate_knowledge(query: str) -> dict:
    """Search local Verilumen guides for definitions. Excerpts are reference material only."""
    from mcp_router import guide_evidence
    docs = await asyncio.to_thread(guide_evidence, query)
    return {"references": [{"subject":d["subject"], "citation":d["citation"], "excerpt":d["text"]}
                           for d in docs.values()]}


@mcp.tool(annotations=_READ_ONLY)
@audited
async def ate_catalog(
    agent: str | None = None,
    offset: int = 0,
    dataset_id: str | None = None,
    filename: str | None = None,
) -> dict:
    """List registered agent datasets, execution counts, or inspect CSV/STIL/LOG file contents from the suite database."""
    from verilumen_db.file_inspector import inspect_dataset
    from verilumen_db.records import catalog_summary, datasets_for

    canonical = "yield" if agent == "yield_advisor" else agent
    if dataset_id or filename:
        inspected = await inspect_dataset(dataset_id=dataset_id, filename=filename, agent=canonical)
        if inspected is None:
            return {"found": False, "error": "No matching file found in evidence catalog"}
        return {"found": True, "file": inspected}
    if agent is None:
        return {"agents": await catalog_summary()}
    return {"agent": canonical, "datasets": await datasets_for(canonical, max(0, offset))}


@mcp.tool(annotations=_READ_ONLY)
@audited
async def suite_health(refresh: bool = False) -> SuiteHealthEnvelope:
    """
    Check all ten ATE services. Uses a 15-second TTL health cache by default;
    pass refresh=True to bypass the cache and probe live ports.
    """
    env = await _probe_all_health(refresh=refresh)
    return _envelope_result(env)  # type: ignore[return-value]


@mcp.tool(annotations=_READ_ONLY)
@audited
async def list_context(
    agent: Literal["all", "shmoo", "test_time", "dtl", "retest", "stil", "yield_advisor", "log_analyzer", "ra_advisor"] = "all",
    lot_id: str = "",
) -> ContextCatalogEnvelope:
    """
    Discover available wafer lots, dies, datasets, STIL setup files, Retest devices,
    and Log Analyzer scan pattern catalogs across one or all ATE agents.
    """
    client = _get_http_client()
    targets = list(AGENTS) if agent == "all" else [agent]
    lots: List[Any] = []
    datasets: List[Any] = []
    stil_files: List[Any] = []
    devices: List[Any] = []
    details: Dict[str, Any] = {}

    async def _fetch(ag: str) -> None:
        try:
            if ag == "dtl":
                r = await client.get(f"{_base_url('dtl')}/api/v1/lots")
                if r.status_code == 200:
                    lt = r.json().get("lots", [])
                    lots.extend(lt)
                    details["dtl_lots"] = lt
            elif ag == "retest":
                r_dev, r_info = await asyncio.gather(
                    client.get(f"{_base_url('retest')}/datasets/single-event-options"),
                    client.get(f"{_base_url('retest')}/model/info"),
                    return_exceptions=True,
                )
                if not isinstance(r_dev, Exception) and r_dev.status_code == 200:
                    d_json = r_dev.json()
                    devices.extend(d_json.get("devices", [])[:20])
                    details["retest_total_events"] = len(d_json.get("events", []))
                if not isinstance(r_info, Exception) and r_info.status_code == 200:
                    details["retest_model_info"] = r_info.json()
            elif ag == "stil":
                r = await client.get(f"{_base_url('stil')}/api/files")
                if r.status_code == 200:
                    files = r.json().get("files", [])
                    stil_files.extend([f.get("name") for f in files[:25]])
            elif ag == "yield_advisor":
                r = await client.get(f"{_base_url('yield_advisor')}/api/datasets")
                if r.status_code == 200:
                    ds = r.json().get("datasets", [])
                    datasets.extend(ds)
            elif ag == "log_analyzer":
                r = await client.get(f"{_base_url('log_analyzer')}/api/catalog")
                if r.status_code == 200:
                    cat = r.json()
                    details["log_analyzer_catalog"] = cat
            elif ag == "shmoo":
                details["shmoo_demo_dataset"] = "Normal_Shmoo_Dataset_500.csv"
            elif ag == "test_time":
                r = await client.get(f"{_base_url('test_time')}/api/demo/logs")
                if r.status_code == 200:
                    details["test_time_logs_count"] = len(r.json().get("files", []))
            elif ag == "ra_advisor":
                r = await client.get(f"{_base_url('ra_advisor')}/health")
                if r.status_code == 200:
                    ra_meta = r.json()
                    details["ra_advisor_archetypes"] = ra_meta.get("supported_archetypes", [])
                    details["ra_advisor_model_trained"] = ra_meta.get("model_trained")
        except Exception as exc:
            details[f"{ag}_error"] = type(exc).__name__

    await asyncio.gather(*[_fetch(ag) for ag in targets])
    if lot_id and lot_id not in lots:
        details["requested_lot_id"] = lot_id

    summary = (
        f"Context ({agent}): {len(lots)} DTL lots, {len(datasets)} yield datasets, "
        f"{len(stil_files)} STIL files, {len(devices)} retest sample devices."
    )
    env = ContextCatalogEnvelope(
        agent=agent,
        lots=lots,
        datasets=datasets,
        stil_files=stil_files,
        devices=devices,
        parameters=["IDDQ_nom", "Vdd_min", "Freq_max", "Leakage_uA"],
        details=details,
        summary=summary,
    )
    return _envelope_result(env)  # type: ignore[return-value]


@mcp.tool(annotations=_COMPUTE_NON_IDEMPOTENT)
@audited
async def run_analysis(
    agent: AgentName,
    params: Optional[RunAnalysisParams] = None,
    ctx: Context | None = None,
) -> AgentAnalysisEnvelope:
    """
    Execute analysis on a specific ATE agent with validated parameter bounds:
      - `shmoo`: M-BIST VDD/Freq boundary & SPC guardband characterization ('demo' | 'report')
      - `test_time`: LSTM STIL vector compression & cycle savings ('demo' | 'fail_logs')
      - `dtl`: Dynamic guardband limit recommendations or 3-month drift ('recommendations' | 'three_month')
      - `retest`: Single-die prediction or Month-12 batch cost audit ('predict' | 'batch')
      - `stil`: STIL setup analysis, async parsing, CUDA GBC optimization ('analyze' | 'parse_async' | 'optimize' | 'explain')
      - `yield_advisor`: Yield dashboard, Pareto recovery, or async ML retrain ('dashboard' | 'recommendations' | 'retrain')
      - `log_analyzer`: Adaptive scan pattern session or cumulative detection curve ('session' | 'evaluation')
      - `ra_advisor`: Memory BISR/BIRA fail-bitmap simulation, feasibility repair prediction, or die-batch evaluation ('simulate' | 'predict' | 'evaluate')
    Updates live `ate://results/{agent}/latest` resource subscribers automatically.
    """
    p = params or RunAnalysisParams()
    env = await _AGENT_RUNNERS[agent](p, ctx)
    await _store_agent_result(agent, env.model_dump(mode="json"))
    return _envelope_result(env)  # type: ignore[return-value]


@mcp.tool(annotations=_READ_ONLY)
@audited
async def get_results(
    agent: Optional[AgentName] = None,
    view: Literal[
        "latest",
        "measurements",
        "wafer_map",
        "failing_dies",
        "evaluation_curve",
        "model_justification",
        "job_status",
        "file_content",
    ] = "latest",
    dataset_id: str = "",
    lot_id: str = "LOT-2024-001",
    die_id: str = "DIE-01",
    wafer_id: str = "WFR-9082",
    test_parameter: str = "IDDQ_nom",
    recommendation_id: str = "REC-01",
    pattern_id: Annotated[int, Field(ge=1, le=10000)] = 38,
    run_id: str = "",
) -> AgentResultsEnvelope:
    """
    Read cached or live telemetry results without triggering heavy mutations:
      - `latest`: Latest cached/live result envelope for `agent` (or wafer `wafer_id` if omitted)
      - `measurements`: DTL die measurement distribution & Cpk (`lot_id`, `die_id`, `test_parameter`)
      - `wafer_map` / `failing_dies`: Yield Advisor spatial die map or failing die coordinates
      - `evaluation_curve` / `model_justification`: Log Analyzer policy curve or pattern tree path
      - `job_status`: Snapshot of an async `run_id` background job
      - `file_content`: Inspect parsed CSV columns/stats, STIL signals/clocks/patterns, or log failures for `dataset_id`
    """
    client = _get_http_client()
    if view == "file_content":
        from verilumen_db.file_inspector import inspect_dataset
        canon = "yield" if agent == "yield_advisor" else agent
        target_id = dataset_id.strip() or None
        inspected = await inspect_dataset(
            dataset_id=target_id,
            filename=run_id.strip() or None,
            agent=canon,
        )
        env = AgentResultsEnvelope(
            agent=agent,
            view="file_content",
            source="cached",
            resource_uri=f"ate://files/{target_id or 'lookup'}",
            data=inspected or {"error": "No matching CSV, STIL, or log artifact found"},
            summary=(
                f"Inspected {inspected['source']} ({inspected['parsed'].get('format')})"
                if inspected
                else "No matching file found."
            ),
        )
        return _envelope_result(env)  # type: ignore[return-value]
    if view == "job_status":
        job = JOB_MANAGER.get(run_id)
        if not job:
            env = AgentResultsEnvelope(
                agent=agent,
                view=view,
                source="cached",
                resource_uri=f"ate://jobs/{run_id}",
                data={"error": f"Unknown run_id {run_id!r}"},
                summary=f"Job '{run_id}' was not found.",
            )
            return _envelope_result(env)  # type: ignore[return-value]
        env = AgentResultsEnvelope(
            agent=agent or ("yield_advisor" if job.job_type == "yield_retrain" else "stil"),
            view=view,
            source="live",
            resource_uri=job.resource_uri,
            data=job.model_dump(mode="json"),
            summary=job.summary,
        )
        return _envelope_result(env)  # type: ignore[return-value]

    if view == "measurements":
        try:
            r = await client.get(
                f"{_base_url('dtl')}/api/v1/dies/{die_id}/measurements",
                params={"lot_id": lot_id, "parameter": test_parameter},
            )
            r.raise_for_status()
            data = r.json()
            env = AgentResultsEnvelope(
                agent="dtl",
                view=view,
                source="live",
                resource_uri="ate://results/dtl/latest",
                data=data,
                summary=f"DTL measurements for {lot_id}/{die_id} ({test_parameter}): Cpk={data.get('cpk')}.",
            )
            return _envelope_result(env)  # type: ignore[return-value]
        except Exception as exc:
            raise RuntimeError("No verified agent result available") from exc

    if view in ("wafer_map", "failing_dies"):
        target_ds = await _resolve_yield_dataset_id(client, dataset_id)
        suffix = "wafer-map" if view == "wafer_map" else f"recommendations/{recommendation_id}/failing-dies"
        try:
            r = await client.get(f"{_base_url('yield_advisor')}/api/datasets/{target_ds}/{suffix}")
            r.raise_for_status()
            data = r.json()
            env = AgentResultsEnvelope(
                agent="yield_advisor",
                view=view,
                source="live",
                resource_uri="ate://results/yield_advisor/latest",
                data=data,
                summary=f"Yield Advisor {view} fetched for '{target_ds}'.",
            )
            return _envelope_result(env)  # type: ignore[return-value]
        except Exception as exc:
            raise RuntimeError("No verified agent result available") from exc

    if view in ("evaluation_curve", "model_justification"):
        url = (
            f"{_base_url('log_analyzer')}/api/evaluation/cumulative"
            if view == "evaluation_curve"
            else f"{_base_url('log_analyzer')}/api/session/model-justification"
        )
        req_params = None if view == "evaluation_curve" else {"pattern_id": pattern_id, "lot_id": lot_id}
        try:
            r = await client.get(url, params=req_params)
            r.raise_for_status()
            data = r.json()
            env = AgentResultsEnvelope(
                agent="log_analyzer",
                view=view,
                source="live",
                resource_uri="ate://results/log_analyzer/latest",
                data=data,
                summary=f"Log Analyzer {view} retrieved for pattern P{pattern_id}, lot {lot_id}.",
            )
            return _envelope_result(env)  # type: ignore[return-value]
        except Exception as exc:
            raise RuntimeError("No verified agent result available") from exc

    # view == "latest"
    if agent:
        cached = agent in _latest_results
        payload = await _get_or_fetch_agent_payload(agent)
        env = AgentResultsEnvelope(
            agent=agent,
            view="latest",
            source="cached" if cached else payload.get("source", "live"),
            resource_uri=f"ate://results/{agent}/latest",
            data=payload,
            summary=str(payload.get("summary") or f"Latest telemetry for {agent}."),
        )
        return _envelope_result(env)  # type: ignore[return-value]

    wafer_uri = f"ate://wafer/{wafer_id}/summary"
    full = await _run_full_wafer_analysis_impl(wafer_id=wafer_id, lot_id=lot_id, cost_per_hour=250.0, ctx=None)
    env = AgentResultsEnvelope(
        agent=None,
        view="latest",
        source="live",
        resource_uri=wafer_uri,
        data=full.model_dump(mode="json"),
        summary=full.summary,
    )
    return _envelope_result(env)  # type: ignore[return-value]


@mcp.tool(annotations=_READ_ONLY)
@audited
async def explain_retest_decision(
    fail_test: str = "MBIST_03",
    voltage_v: Annotated[float, Field(ge=0.4, le=2.5)] = 1.05,
    temperature_c: Annotated[float, Field(ge=-40.0, le=150.0)] = 85.0,
    first_test_time_sec: Annotated[float, Field(gt=0.0, le=600.0)] = 0.25,
    wafer_id: str = "W001",
    ate_site: Annotated[int, Field(ge=1, le=64)] = 1,
    fail_bin: Annotated[int, Field(ge=1, le=255)] = 45,
    device_id: str = "DEV-001",
    failure_event: Annotated[int, Field(ge=1, le=100000)] = 1,
    test_month: Annotated[int, Field(ge=0, le=120)] = 12,
) -> RetestExplanationEnvelope:
    """
    Predict RETEST vs. SKIP for a failed die using calibrated XGBoost and compute
    TreeSHAP feature attribution showing which parameters drove the decision.
    """
    env = await _explain_retest_impl(
        fail_test=fail_test,
        voltage_v=voltage_v,
        temperature_c=temperature_c,
        first_test_time_sec=first_test_time_sec,
        wafer_id=wafer_id,
        ate_site=ate_site,
        fail_bin=fail_bin,
        device_id=device_id,
        failure_event=failure_event,
        test_month=test_month,
    )
    return _envelope_result(env)  # type: ignore[return-value]


async def _run_full_wafer_analysis_impl(
    *,
    wafer_id: str,
    lot_id: str,
    cost_per_hour: float,
    ctx: Context | None,
) -> FullWaferAnalysisEnvelope:
    from verilumen_db.catalog import AGENTS as registered
    from verilumen_db.records import runs_for

    results_map = {}
    summary_lines = [f"Stored agent runs for {wafer_id} / {lot_id}"]
    for agent in registered:
        runs = await runs_for(agent, lot_id, wafer_id, limit=1)
        if runs:
            results_map[agent] = runs[0]
            summary_lines.append(f"{agent} · {runs[0]['origin']} · {runs[0]['id']}")
    if not results_map:
        summary_lines.append("No matching runs recorded.")

    wafer_uri = f"ate://wafer/{wafer_id}/summary"
    full_env = FullWaferAnalysisEnvelope(
        wafer_id=wafer_id,
        lot_id=lot_id,
        cost_per_hour=cost_per_hour,
        agents_completed=list(results_map),
        resource_uri=wafer_uri,
        results=results_map,
        summary="\n".join(summary_lines),
    )
    await _notify_resource_updated(wafer_uri)

    if ctx is not None:
        await ctx.report_progress(100.0, 100.0, f"Read saved agent results for {wafer_id}")
    return full_env


@mcp.tool(annotations=_READ_ONLY)
@audited
async def full_wafer_analysis(
    wafer_id: str = "WFR-9082",
    lot_id: str = "LOT-2024-001",
    cost_per_hour: Annotated[float, Field(ge=1.0, le=10000.0)] = 250.0,
    ctx: Context | None = None,
) -> FullWaferAnalysisEnvelope:
    """
    Read agent results stored for this wafer and lot. Only exact matches are included.
    """
    env = await _run_full_wafer_analysis_impl(
        wafer_id=wafer_id,
        lot_id=lot_id,
        cost_per_hour=cost_per_hour,
        ctx=ctx,
    )
    return _envelope_result(env)  # type: ignore[return-value]


@mcp.tool(annotations=_COMPUTE_NON_IDEMPOTENT)
@audited
async def generate_shmoo_report(
    session_id: str = "",
    text_mode: Literal["template", "llm"] = "template",
    test_methodology: Literal["MBIST", "LBIST", "ATPG"] = "MBIST",
) -> ShmooReportEnvelope:
    """
    Generate a PDF characterization report for a Shmoo ML session. If `session_id` is omitted,
    loads the demo session first using the Windows Credential Manager / env API key.
    """
    env = await _generate_shmoo_report_impl(session_id, text_mode, test_methodology)
    return _envelope_result(env)  # type: ignore[return-value]


@mcp.tool(annotations=_COMPUTE_NON_IDEMPOTENT)
@audited
async def start_long_job(
    job_type: Literal["yield_retrain", "stil_parse"],
    target: str = "",
    ctx: Context | None = None,
) -> JobStatusEnvelope:
    """
    Launch a non-blocking long-running ATE compute job and return its `run_id` immediately:
      - `yield_retrain`: Prepares, trains, and LOLO-evaluates a candidate Yield Advisor logistic model
        in an isolated slot (champion `yi_ml_v1` untouched; production_authorized remains False).
      - `stil_parse`: Streams and parses large IEEE 1450 .stil vector setups (e.g. 18.2 MB STIL).
    Emits MCP `notifications/progress` updates and `ResourceUpdated` notifications on completion.
    """
    env = await JOB_MANAGER.start_job(
        job_type,
        target,
        ctx=ctx,
        stil_url=_base_url("stil"),
        http_client=_get_http_client(),
    )
    return _envelope_result(env)  # type: ignore[return-value]


@mcp.tool(annotations=_READ_ONLY)
@audited
async def get_job_status(run_id: str) -> JobStatusEnvelope:
    """
    Retrieve real-time progress (0-100%), current phase, logs, and final result payload
    for any asynchronous Yield retraining or STIL parsing job started via `start_long_job`.
    """
    job = JOB_MANAGER.get(run_id)
    if job is not None:
        return _envelope_result(job)  # type: ignore[return-value]
    from mcp_jobs import _utc_iso

    now = _utc_iso()
    missing = JobStatusEnvelope(
        run_id=run_id,
        job_type="stil_parse",
        target="",
        status="FAILED",
        progress=0.0,
        phase="not_found",
        started_at=now,
        updated_at=now,
        resource_uri=f"ate://jobs/{run_id}",
        error=f"Unknown run_id {run_id!r}",
        summary=f"No tracked job found for run_id '{run_id}'.",
    )
    return _envelope_result(missing)  # type: ignore[return-value]


# ─────────────────────────────────────────────────────────────────────────────
# Subscribable MCP Resources (Templates + Concrete Discovery URIs)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.resource("ate://results/{agent}/latest", mime_type="application/json")
async def read_agent_latest_resource(agent: str) -> str:
    """Latest structured result envelope for a specific ATE microservice agent."""
    if agent not in SERVICE_REGISTRY:
        return json.dumps({"error": f"Unknown ATE agent {agent!r}", "valid_agents": list(AGENTS)}, indent=2)
    payload = await _get_or_fetch_agent_payload(agent)
    return json.dumps(payload, indent=2, default=str)


for _agent_key in AGENTS:
    def _make_agent_resource(target_agent: str):
        async def _reader() -> str:
            return await read_agent_latest_resource(target_agent)
        return _reader

    mcp.resource(
        f"ate://results/{_agent_key}/latest",
        name=f"{_agent_key}_latest_result",
        description=f"Subscribable latest structured telemetry envelope for ATE agent '{_agent_key}'.",
        mime_type="application/json",
    )(_make_agent_resource(_agent_key))


@mcp.resource("ate://wafer/{wafer_id}/summary", mime_type="application/json")
async def read_wafer_summary_resource(wafer_id: str) -> str:
    """Consolidated cross-agent wafer summary envelope for `{wafer_id}`."""
    env = await _run_full_wafer_analysis_impl(
        wafer_id=wafer_id,
        lot_id="LOT-2024-001",
        cost_per_hour=250.0,
        ctx=None,
    )
    return json.dumps(env.model_dump(mode="json"), indent=2, default=str)


@mcp.resource(
    "ate://wafer/WFR-9082/summary",
    name="default_wafer_WFR_9082_summary",
    description="Subscribable consolidated multi-agent summary for default production wafer WFR-9082.",
    mime_type="application/json",
)
async def read_default_wafer_summary() -> str:
    return await read_wafer_summary_resource("WFR-9082")


@mcp.resource("ate://jobs/{run_id}", mime_type="application/json")
async def read_job_resource(run_id: str) -> str:
    """Live progress and output snapshot for an async background job (`run_id`)."""
    job = JOB_MANAGER.get(run_id)
    if job is None:
        return json.dumps({"run_id": run_id, "status": "NOT_FOUND"}, indent=2)
    return json.dumps(job.model_dump(mode="json"), indent=2, default=str)


# ─────────────────────────────────────────────────────────────────────────────
# 10 Grounded Engineering Scenario Prompts
# ─────────────────────────────────────────────────────────────────────────────

register_prompts(mcp, _get_or_fetch_agent_payload)


if __name__ == "__main__":
    logger.info("Starting Verilumen ATE Intelligence FastMCP server (stdio, show_banner=False)")
    mcp.run(show_banner=False)
