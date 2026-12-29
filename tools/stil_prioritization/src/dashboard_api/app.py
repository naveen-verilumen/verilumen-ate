"""Read-only FastAPI backend for Historical STIL Ranking Dashboard."""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from historical_ranker import HistoricalRanker, HistoricalRankerConfig

from .schemas import (
    DieSummaryResponse,
    DieSummarySchema,
    HealthResponse,
    RankedEntitySchema,
    RankingResponse,
)


def _exec_path(dataset_root: Path, mode: str) -> Path:
    m = mode.upper()
    if m == "CHARACTERIZATION":
        return dataset_root / "execution_characterization.json"
    if m == "PRODUCTION":
        return dataset_root / "execution_production.json"
    raise HTTPException(status_code=400, detail=f"Invalid mode: {mode}")


def _pattern_type_from_id(pattern_id: str) -> str:
    if pattern_id.startswith("pat_synth_sa_"):
        return "STUCK_AT"
    if pattern_id.startswith("pat_synth_tr_"):
        return "TRANSITION"
    return "UNKNOWN"


def create_app(dataset_root: Path | None = None) -> FastAPI:
    default_dataset = Path(__file__).resolve().parents[2] / "dataset"
    root = dataset_root or (default_dataset if default_dataset.is_dir() else Path("dataset"))
    app = FastAPI(title="STIL File Prioritization API", version="1.0.0")

    from pathlib import Path as _SuitePath
    import sys as _suite_sys

    _packages = _SuitePath(__file__).resolve().parents[4] / "packages"
    if (_packages / "verilumen_db" / "capture.py").is_file():
        if str(_packages) not in _suite_sys.path:
            _suite_sys.path.insert(0, str(_packages))
        from verilumen_db.capture import Capture
        app.add_middleware(Capture, agent="stil_prioritization")
    extra_origins = [
        o.strip() for o in os.getenv("VERILUMEN_CORS_ORIGINS", "").split(",") if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:3000",
            "http://localhost:3000",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:5179",
            "http://localhost:5179",
            "http://127.0.0.1:8009",
            "http://localhost:8009",
            *extra_origins,
        ],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_csp_header(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000"
        )
        return response

    @app.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", agent="stil_prioritization", dataset_root=str(root))

    @app.get("/api/rankings/stil", response_model=RankingResponse)
    def get_stil_rankings(
        mode: str = Query("PRODUCTION"),
        alpha: float = Query(1.0, gt=0),
        beta: float = Query(1.0, gt=0),
        max_dies: Optional[int] = Query(None, ge=1),
        lot: Optional[str] = Query(None),
        wafer: Optional[str] = Query(None),
        die_id: Optional[str] = Query(None),
    ) -> RankingResponse:
        exec_file = _exec_path(root, mode)
        ranker = HistoricalRanker(HistoricalRankerConfig(alpha=alpha, beta=beta))
        if die_id is None and lot is None and wafer is None:
            rep = ranker.rank_from_execution_results(exec_file, max_dies=max_dies)
            items = [RankedEntitySchema(**vars(r)) for r in rep.stil_file_rankings]
            return RankingResponse(
                execution_mode=rep.execution_mode,
                dies_included=rep.dies_included,
                alpha=rep.alpha,
                beta=rep.beta,
                total_items=len(items),
                items=items,
            )

        data = json.loads(exec_file.read_text(encoding="utf-8"))
        dies = data["dies"][:max_dies] if max_dies is not None else data["dies"]
        if die_id is not None:
            dies = [d for d in dies if d["die_id"] == die_id]
        tmp_payload = {"execution_mode": data["execution_mode"], "dies": dies}
        tmp_path = root / ".tmp_filter_exec.json"
        # Use in-memory aggregation via ranker._compute_rankings without writing to disk
        from collections import defaultdict

        stil_stats: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
        for d in dies:
            for p in d["patterns"]:
                if p["execution_result"] == "UNKNOWN":
                    continue
                idx = 0 if p["execution_result"] == "PASS" else 1
                stil_stats[p["stil_file"]][idx] += 1
        ranked = ranker._compute_rankings(stil_stats, "STIL_FILE")
        items = [RankedEntitySchema(**vars(r)) for r in ranked]
        return RankingResponse(
            execution_mode=data["execution_mode"],
            dies_included=len(dies),
            alpha=alpha,
            beta=beta,
            total_items=len(items),
            items=items,
        )

    @app.get("/api/rankings/patterns", response_model=RankingResponse)
    def get_pattern_rankings(
        mode: str = Query("PRODUCTION"),
        alpha: float = Query(1.0, gt=0),
        beta: float = Query(1.0, gt=0),
        max_dies: Optional[int] = Query(None, ge=1),
        pattern_type: Optional[str] = Query(None),
        stil_file: Optional[str] = Query(None),
        limit: int = Query(100, ge=1, le=2000),
    ) -> RankingResponse:
        exec_file = _exec_path(root, mode)
        ranker = HistoricalRanker(HistoricalRankerConfig(alpha=alpha, beta=beta))
        if stil_file is None:
            rep = ranker.rank_from_execution_results(exec_file, max_dies=max_dies)
            items = [RankedEntitySchema(**vars(r)) for r in rep.pattern_rankings]
            dies_inc = rep.dies_included
            exec_mode = rep.execution_mode
        else:
            from collections import defaultdict

            # Load original STIL pattern order from DIE_001/stil_manifest.json if available
            original_order: Dict[str, int] = {}
            manifest_path = root / "DIE_001" / "stil_manifest.json"
            if manifest_path.exists():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                for f_entry in manifest.get("files", []):
                    if f_entry.get("file_name") == stil_file:
                        for idx, pat_entry in enumerate(f_entry.get("patterns", [])):
                            original_order[pat_entry["pattern_id"]] = idx
                        break

            data = json.loads(exec_file.read_text(encoding="utf-8"))
            dies = data["dies"][:max_dies] if max_dies is not None else data["dies"]
            pat_stats: Dict[str, List[int]] = defaultdict(lambda: [0, 0])
            for d in dies:
                for p in d["patterns"]:
                    if p["stil_file"] != stil_file:
                        continue
                    if p["pattern_id"] not in original_order:
                        original_order[p["pattern_id"]] = len(original_order)
                    if p["execution_result"] == "UNKNOWN":
                        continue
                    idx = 0 if p["execution_result"] == "PASS" else 1
                    pat_stats[p["pattern_id"]][idx] += 1

            # Ensure all patterns in the STIL file are included (even 0 executions)
            for pid in original_order:
                if pid not in pat_stats:
                    pat_stats[pid] = [0, 0]

            raw_items: List[RankedEntitySchema] = []
            for pid, (passes, failures) in pat_stats.items():
                executions = passes + failures
                raw_rate = round((failures / executions), 6) if executions > 0 else 0.0
                smoothed = round((failures + alpha) / (executions + alpha + beta), 6)
                raw_items.append(
                    RankedEntitySchema(
                        entity_id=pid,
                        entity_type="PATTERN",
                        executions=executions,
                        passes=passes,
                        failures=failures,
                        raw_failure_rate=raw_rate,
                        smoothed_failure_rate=smoothed,
                        rank=0,
                    )
                )

            raw_items.sort(
                key=lambda r: (
                    0 if r.failures > 0 else 1,
                    -r.raw_failure_rate if r.failures > 0 else 0.0,
                    -r.failures if r.failures > 0 else 0,
                    -r.executions if r.failures > 0 else 0,
                    original_order.get(r.entity_id, 999999),
                )
            )
            items = [
                RankedEntitySchema(**{**r.model_dump(), "rank": idx + 1})
                for idx, r in enumerate(raw_items)
            ]
            dies_inc = len(dies)
            exec_mode = data["execution_mode"]

        if pattern_type is not None:
            pt_upper = pattern_type.upper()
            items = [i for i in items if _pattern_type_from_id(i.entity_id) == pt_upper]
        items = items[:limit]
        return RankingResponse(
            execution_mode=exec_mode,
            dies_included=dies_inc,
            alpha=alpha,
            beta=beta,
            total_items=len(items),
            items=items,
        )

    @app.get("/api/rankings/defect-count", response_model=RankingResponse)
    def get_defect_count_rankings(
        mode: str = Query("PRODUCTION"),
        max_dies: Optional[int] = Query(None, ge=1),
        entity_type: str = Query("STIL_FILE"),
        limit: int = Query(100, ge=1, le=2000),
    ) -> RankingResponse:
        exec_file = _exec_path(root, mode)
        ranker = HistoricalRanker(HistoricalRankerConfig(alpha=1.0, beta=1.0))
        rep = ranker.rank_from_execution_results(exec_file, max_dies=max_dies)
        source = rep.stil_file_rankings if entity_type.upper() == "STIL_FILE" else rep.pattern_rankings
        sorted_items = sorted(source, key=lambda r: (-r.failures, r.entity_id))[:limit]
        items = [
            RankedEntitySchema(
                entity_id=r.entity_id,
                entity_type=r.entity_type,
                executions=r.executions,
                passes=r.passes,
                failures=r.failures,
                raw_failure_rate=r.raw_failure_rate,
                smoothed_failure_rate=r.smoothed_failure_rate,
                rank=idx + 1,
            )
            for idx, r in enumerate(sorted_items)
        ]
        return RankingResponse(
            execution_mode=rep.execution_mode,
            dies_included=rep.dies_included,
            alpha=1.0,
            beta=1.0,
            total_items=len(items),
            items=items,
        )

    @app.get("/api/dies/summary", response_model=DieSummaryResponse)
    def get_dies_summary(
        mode: str = Query("PRODUCTION"),
        max_dies: Optional[int] = Query(None, ge=1),
        die_id: Optional[str] = Query(None),
    ) -> DieSummaryResponse:
        exec_file = _exec_path(root, mode)
        data = json.loads(exec_file.read_text(encoding="utf-8"))
        dies = data["dies"][:max_dies] if max_dies is not None else data["dies"]
        if die_id is not None:
            dies = [d for d in dies if d["die_id"] == die_id]

        summaries: List[DieSummarySchema] = []
        for d in dies:
            pats = d["patterns"]
            p_cnt = sum(1 for p in pats if p["execution_result"] == "PASS")
            f_cnt = sum(1 for p in pats if p["execution_result"] == "FAIL")
            u_cnt = sum(1 for p in pats if p["execution_result"] == "UNKNOWN")
            summaries.append(
                DieSummarySchema(
                    die_id=d["die_id"],
                    execution_mode=d["execution_mode"],
                    overall_result=d["overall_result"],
                    executed_patterns=d["executed_patterns"],
                    pass_count=p_cnt,
                    fail_count=f_cnt,
                    unknown_count=u_cnt,
                    first_failing_pattern=d["first_failing_pattern"],
                    total_execution_time_s=d["total_execution_time_s"],
                )
            )
        return DieSummaryResponse(
            execution_mode=data["execution_mode"],
            total_dies=len(summaries),
            dies=summaries,
        )

    packages_dir = Path(__file__).resolve().parents[4] / "packages"
    if packages_dir.is_dir() and str(packages_dir) not in sys.path:
        sys.path.insert(0, str(packages_dir))
    try:
        from verilumen_spa.mount import mount_spa

        mount_spa(app, Path(__file__).resolve().parents[2] / "frontend" / "dist")
    except ImportError:
        pass

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    raw_port = os.getenv("STIL_PRIORITIZATION_PORT")
    if not raw_port or not raw_port.isdigit() or not (1024 <= int(raw_port) <= 65535):
        raise RuntimeError("STIL_PRIORITIZATION_PORT must be set to a valid port (1024-65535)")
    _host = os.getenv("HOST", "127.0.0.1").strip() or "127.0.0.1"
    uvicorn.run(app, host=_host, port=int(raw_port))
