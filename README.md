# Verilumen — ATE Intelligence

Internal monorepo for the Verilumen Semiconductor ATE Intelligence platform.

## Architecture

- **Hub & Orchestration**: `unified_backend.py`, `run_suite.py`, `mcp_server.py`, `mcp_router.py`
- **Dashboard Frontend**: `tools/ate_frontend/` (Next.js + `ate_backend.py`)
- **Database Layer**: `packages/verilumen_db/` (SQLAlchemy async core: SQLite WAL / PostgreSQL)
- **SPA Hosting**: `packages/verilumen_spa/`
- **Domain Agents**:
  - `tools/shmoo_ml/` — M-BIST Shmoo ML Optimization (`:5000`)
  - `tools/dtl/` — Dynamic Test Limits (`:8001`)
  - `tools/retest_reduction/` — Retest Reduction AI (`:8002`)
  - `Yeild-Adivisor/` — Yield Improvement Advisor (`:8003`)
  - `log analyzer/log analyzer/adaptive_scan_agent/` — Adaptive Scan Log Analyzer (`:8004`)
  - `tools/ra_advisor/` — RA Advisor (`:8005`)
  - `still/still/` — STIL Test Setup Optimizer (`:8765`)
  - `tools/test_time_opt/` — Test Time & Vector Memory Optimization (`:8787`)
- **Desktop Packaging**: `desktop/` (Electron + NSIS release pipeline)
