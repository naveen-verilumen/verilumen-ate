# Verilumen — ATE Intelligence

Internal monorepo for the Verilumen Semiconductor ATE Intelligence platform.

## Architecture

- **Hub & Orchestration**: `unified_backend.py`, `run_suite.py`, `mcp_server.py`, `mcp_router.py`
- **Dashboard Frontend**: `tools/ate_frontend/` (Next.js + `ate_backend.py`)
- **Database Layer**: `packages/verilumen_db/` (SQLAlchemy async core: SQLite WAL / PostgreSQL)
- **SPA Hosting**: `packages/verilumen_spa/`
- **Domain Agents**:
  - `tools/dtl/` — Dynamic Test Limits
  - `tools/retest_reduction/` — Retest Reduction AI
  - `Yeild-Adivisor/` — Yield Improvement Advisor
  - `log analyzer/log analyzer/adaptive_scan_agent/` — Adaptive Scan Log Analyzer
  - `tools/ra_advisor/` — RA Advisor
  - `tools/shmoo_ml/` — M-BIST Shmoo ML Optimization
  - `still/still/` — STIL Test Setup Optimizer
  - `tools/stil_prioritization/` — STIL File Prioritization
  - `tools/test_time_opt/` — Test Time & Vector Memory Optimization
  - `tools/load_board_configurator/` — V93000 Load Board Configurator
- **Desktop Packaging**: `desktop/` (Electron + NSIS release pipeline)
