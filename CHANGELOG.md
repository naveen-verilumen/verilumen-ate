# Changelog

All notable changes to **Verilumen ATE Intelligence** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html) with `desktop/package.json` as the single source of truth.

---

## [Unreleased]

---

## [1.1.8] - 2026-12-30

### Added
- **DC Parametric (B04) TTO-Block Agent (`tools/dc_parametric`, `:8011` / dev `:5181`)**:
  - Added 3-stage ML pipeline reducing B04 test time in the bundled benchmark from 310 ms to 59 ms (251 ms saved, 80.97% reduction, 0 escapes), wired with ledger capture (`verilumen_db.capture`) and registered across `docs/sdlc/port-registry.md`, `unified_backend.py`, `run_suite.py`, `ate_backend.py`, `mcp_server.py`, `mcp_router.py`, `agentEmbedUrls.ts`, `suiteTools.ts`, and `packages/verilumen_copilot/tto_demo.json`.
- **MBIST Optimizer (`tools/MBIST-OPTIMIZER`, `:8012`)**:
  - Integrated power-aware MBIST scheduling and cycle-level power analysis on suite port `8012`, wired into `unified_backend.py`, `run_suite.py`, `ate_backend.py`, `mcp_server.py`, `mcp_router.py`, `agentEmbedUrls.ts`, `suiteTools.ts`, `tto_demo.json`, and `verilumen_db.capture`.
- **Scan Chain Diagnosis Agent (`tools/scan_chain_diagnosis`, `:8013` / dev `:5182`)**:
  - Added enterprise scan chain diagnosis agent (Tessent/compact log ingestion, STIL topology mapping, vectorized cell localization, root-cause classification, break detection, and diagnosis-only `GET /api/tto/optimization` for `scan_atpg` / `B05`) with `@verilumen/ui`, `mount_spa`, ledger capture, and suite registration.
- **IDDQ Optimizer (`tools/iddq_opt`, `:8014` / dev `:5183`)**:
  - Integrated IDDQ optimization (`B03`) with FastAPI backend, React frontend, hardware and settling-time modules, comparison and quality analysis, ledger capture, and TTO model timing capture (`packages/verilumen_db/timing.py`).
- **7-Table Relational Agent Ledger & Evidence Inspector (`packages/verilumen_db/`)**:
  - Added `ate_artifacts`, `ate_artifact_chunks`, `ate_datasets`, `ate_executions`, `ate_execution_files`, `ate_comparisons`, and `ate_timings` (`ledger_models.py`, `catalog.py`, `capture.py`, `timing.py`, `scopes.py`, `records.py`, `answers.py`, `api.py`), plus streaming CSV/STIL/WGL/LOG/XLSX inspection (`file_inspector.py`), `cli.py status`/`backup`, `RecordedRuns.tsx` (`Settings → Database & Runs`), `docs/agent-database.md`, `docs/ate-validation-and-rollout.md`, `docs/ATE_P0_P3.md`, `tests_agent_ledger.py`, `tests_ate_integrity.py`, and `scripts/check_ate_fixtures.py`.
- **Local RAG Guide Retrieval & Verification (`packages/verilumen_copilot/retrieval.py`, `scripts/check_ate_guides.py`)**:
  - Added conceptual local Markdown guide retrieval and the `ate_knowledge` read-only MCP tool (`mcp_server.py`, `mcp_router.py`), rendering document citations in `AICopilotDrawer.tsx` while keeping `private_docs/` gitignored.
- **Multi-Client Docker Deployment (`docker-compose.yml`, `Dockerfile.backend`, `Dockerfile.frontend`, `docker/`)**:
  - Added PostgreSQL 16 + Nginx reverse proxy + backend/frontend container setup with `docs/DOCKER_DEPLOYMENT.md` and `.env.docker.example`.

### Changed
- **Load Board Configurator (`#14`, `:8010`)**:
  - Updated Load Board Configurator to the latest version (pin setup, card catalog, file import).
- **Dashboard, Copilot & Suite Orchestration**:
  - Restored classic **"Test time by block"** TTO view (`TestTimeAnalyticsView.tsx`) without the Escape-risk budget bar, added `tto_dashboard_context.py` demo bridge, automatic Ollama discovery/preload and model abstraction (`mcp_router.py`, `SettingsPage.tsx`), and registered all 14 suite agents across `docs/sdlc/port-registry.md`, `unified_backend.py`, `run_suite.py`, `ate_backend.py`, `mcp_server.py`, and `tools/ate_frontend/`.

### Fixed
- **IDDQ Port Allocation (`:8014` / dev `:5183`)**:
  - Moved `tools/iddq_opt` default suite ports from `8011`/`5181` to `8014`/`5183` to avoid colliding with DC Parametric (`8011`/`5181`).
- **Next.js Dev & Build Cache Isolation (`tools/ate_frontend/next.config.ts`, `run_suite.py`)**:
  - Isolated `PHASE_DEVELOPMENT_SERVER` output into `.next-dev` (cleared cleanly on `run_suite.py` launch) so running `npm run build` cannot break a live `next dev` session with missing chunk errors (`Cannot find module './611.js'`).
- **Hydration & Copilot Safety Checks**:
  - Added `suppressHydrationWarning` to `tools/ate_frontend/src/app/layout.tsx` and refined Copilot scope/numeric evidence checks (`mcp_router.py`).

---

## [1.1.7] - 2026-12-21

### Added
- **Unified Light/Dark Theme & Settings (`@verilumen/ui`, `ate_frontend`, all 9 agent UIs)**:
  - Added `packages/verilumen_ui/light.css` and `packages/verilumen_ui/suiteTheme.js` with cross-iframe theme synchronization across the central Next.js shell and all agent UIs, plus `SettingsPage.tsx` in `tools/ate_frontend`.
- **Interactive Test Time Block & Copilot Upgrades**:
  - Added `tools/ate_frontend/src/components/testtime/blockInteractions.ts`, `src/lib/copilot.ts`, and `src/lib/suiteTools.ts` for interactive TTO block exploration and local Ollama Copilot integration.

### Changed
- **Log Analyzer Dashboard UI (`#10`)**:
  - Refined Adaptive Scan Log Analyzer UI and pattern prioritization layout (`tools/log analyzer/...`).
- **Local Ollama Copilot & Security Guardrails (`#9`)**:
  - Updated local Ollama Copilot routing and dashboard tool access guardrails (`mcp_router.py`, `packages/verilumen_copilot/knowledge.md`, `tests_copilot_security.py`, `tools/ate_frontend/ate_backend.py`).

---

## [1.1.6] - 2026-12-18

### Fixed
- **Differential `.blockmap` Auto-Updates & Single-Release Publishing**:
  - Passed `--publish never` in `desktop/scripts/build-windows.ps1` and removed `GITHUB_TOKEN` from the `Build Windows Installer & Update Artifacts` step in `.github/workflows/release.yml` so `electron-builder` no longer races with `softprops/action-gh-release@v2` to create duplicate GitHub releases that left `.exe.blockmap` 404ing.
  - Added `actions/cache` for `C:\vlb\rt` and `C:\vlb\stage\python` in `.github/workflows/release.yml` (`VL_REUSE_PYTHON=1`) to speed up tag builds and preserve identical Python blocks across differential updates.

---

## [1.1.5] - 2026-12-18

### Added
- **STIL Prioritizer Updated & Integrated (`:8009`)**:
  - Wired `tools/stil_prioritization` into `unified_backend.py`, `run_suite.py`, `docs/sdlc/port-registry.md`, `tools/ate_frontend/ate_backend.py`, `tools/ate_frontend/src/lib/agentEmbedUrls.ts`, `DashboardShell.tsx` (alphabetical entry in the **Agents** navigation drawer), `scripts/pre_push_check.py`, `.github/workflows/ci.yml`, and Windows desktop packaging (`desktop/electron/main.js`, `desktop/supervisor.py`, `desktop/scripts/build-windows.ps1`).
- **V93000 Load Board Configurator Integrated (`:8010`)**:
  - Merged `tools/load_board_configurator` and wired it into `unified_backend.py`, `run_suite.py`, `docs/sdlc/port-registry.md`, `tools/ate_frontend/ate_backend.py`, `agentEmbedUrls.ts`, `scripts/pre_push_check.py`, `.github/workflows/ci.yml`, and Windows desktop packaging.
  - Added **Load Board Configurator (`LBC`)** separately in the top navigation bar and standalone drawer section (separate from `Autonomous ATE Agents`).
- **Registry & Governance**:
  - Updated `docs/sdlc/port-registry.md` (`:8009`, `:8010`, `:5179`, `:5180`), `.github/CODEOWNERS`, `docs/sdlc/ownership.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `INSTALL.md`, and `README.md`.

### Changed
- **Homepage Updated**:
  - Removed the Overview window and all Overview navigation controls from `tools/ate_frontend/src/components/dashboard/DashboardShell.tsx`.
  - Set **Test Time Optimization (`TTO`)** (`TestTimeAnalyticsView`) as the main homepage on initial launch and updated agent back-navigation to `← Test Time (TTO)`.

---

## [1.1.4] - 2026-12-09

### Added
- **`@verilumen/ui` Shared Design System (`packages/verilumen_ui/`)**: Offline self-hosted font bundle (`Space Grotesk`, `IBM Plex Sans`, `JetBrains Mono` `.woff2`), Deep Silicon Dark (`#05080e` / `#0c121b` / `#6bc1f2` / `#6ee7a8`) CSS tokens, Tailwind v4 `@theme` layer, and shared Recharts/Plotly palette (`chartTheme.ts`).
- **Automated Quality & Toolchain Gates**:
  - Updated `.github/workflows/ci.yml` to typecheck, test, and build all 6 Vite SPAs alongside `tools/ate_frontend` and `scripts/pre_push_check.py`.
  - Updated `scripts/pre_push_check.py` with frontend dependency lock verification (`vite 6.4.6`, `react 19.2.8`, `tailwindcss 4.3.5`, `lucide-react 1.31.0`), `@verilumen/ui` offline font checks, secret pattern leak scanning, and `CODEOWNERS` doc checks.
  - Added `.githooks/commit-msg` enforcing Conventional Commits.
- **Database Security & Safe Backups**:
  - Added `python -m packages.verilumen_db.cli backup` using SQLite `Connection.backup()` for WAL-safe online snapshots.
  - Added `mask_database_url()` and production Postgres TLS (`ssl=require` / `sslmode=require`) enforcement in `packages/verilumen_db/session.py`.
- **Engineering & SDLC Documentation**:
  - Added `CHANGELOG.md`, `CONTRIBUTING.md`, `docs/sdlc/ownership.md`, `docs/sdlc/github-setup.md`, `docs/sdlc/port-registry.md`, `docs/MASTER_DEVOPS_GUIDE.md`, and `docs/ONBOARDING_HANDBOOK.md`.
- **RA Advisor MCP Integration**:
  - Registered missing `ra_advisor` (`:8005`) across `mcp_schemas.py`, `mcp_router.py` (with `_keyword_matches()` word-boundary matching so `"ra"` no longer false-matches `"parametric"`), `mcp_server.py`, `mcp_prompts.py`, `ate_backend.py`, `MCPStatusBadge.tsx`, and `AICopilotDrawer.tsx`.

### Changed
- **FastAPI 8000-Series Service Consolidation**:
  - Migrated Shmoo ML (`tools/shmoo_ml`, `:5000` -> `:8006`), STIL Setup (`still/still/dashboard/server.py`, `:8765` -> `:8007`), and Test Time & Vector Memory Opt (`tools/test_time_opt/server/app.py`, `:8787` -> `:8008`) to FastAPI.
- **Unified Frontend Stack & UI Theme**:
  - Standardized all 6 Vite sub-agent frontends (`dtl`, `ra_advisor`, `retest_reduction`, `Yeild-Adivisor`, `test_time_opt/client`, `log analyzer`) to exact pinned versions (`vite 6.4.6`, `react 19.2.8`, `react-dom 19.2.8`, `tailwindcss 4.3.5`, `@tailwindcss/vite 4.3.5`, `lucide-react 1.31.0`, `recharts 3.11.2`, `typescript 5.9.3`, `vitest 3.2.7`), removing Tailwind v3 configs and external Google Fonts CDNs.
  - Restyled all 8 agent UIs (including `tools/shmoo_ml` and `still/still/dashboard`) to match `tools/ate_frontend` Deep Silicon Dark (`#05080e`).
  - Added `tools/ra_advisor/frontend` SPA build & `dist/` staging to `run_suite.py` and `desktop/scripts/build-windows.ps1`.
- **Security Hardening**:
  - Changed default service bindings from `0.0.0.0` to `127.0.0.1` (`still/still/dashboard/server.py`, `tools/shmoo_ml/run.py`, `tools/shmoo_ml/src/app.py`, `tools/test_time_opt/server/index.js`, `tools/retest_reduction/server/index.js`, `tools/dtl/src/dtl_agent/api/settings.py`), and disabled hardcoded `debug=True` in `tools/shmoo_ml/src/app.py`.
  - Replaced wildcard CORS (`*`) with explicit local suite origin allowlists across `ate_backend.py`, `ra_advisor`, `retest_reduction`, `test_time_opt`, and `shmoo_ml`, and added CSP `frame-ancestors` header to `ra_advisor`.
  - Added production/staging destructive `VERILUMEN_RESEED` guard to `ate_backend.py` and `packages/verilumen_db/cli.py`.
  - Added outer keyring failure fallback in `_resolve_shmoo_api_key()` and removed hardcoded developer CSV fallback path in `tools/shmoo_ml/src/app.py`.

### Fixed
- **Desktop Backend Crash on Launch (`ModuleNotFoundError: No module named 'greenlet'`)**:
  - Added `greenlet>=3.0.0` and updated `sqlalchemy>=2.0.36` to `sqlalchemy[asyncio]>=2.0.36` in `desktop/requirements-desktop.txt`, fixing `ate_backend.py` (`:8000`) async SQLite startup failures on packaged builds.
- **Stale Cached Python Dependencies During Reuse Builds (`VL_REUSE_PYTHON=1`)**:
  - Added `.requirements.sha256` hash validation in `desktop/scripts/build-windows.ps1` so modified `requirements-desktop.txt` entries trigger reinstallation even when `torch` is already present; removed obsolete `npm install --omit=dev` in `test_time_opt`; and expanded the post-pack Python import gate (`fastapi`, `uvicorn`, `jinja2`, `multipart`, `greenlet`, `sqlalchemy.ext.asyncio`, `aiosqlite`, `httpx`, `fastmcp`, `mcp`, `keyring`, `pydantic`, `torch`, `lightgbm`, `xgboost`, `reportlab`, `openpyxl`, `matplotlib`, `psutil`).
- **Electron Startup `ERR_CONNECTION_REFUSED (-102)` & Node OOM**:
  - Hardened `desktop/supervisor.py`: prioritized `:8000` and `:3000` (`NODE_OPTIONS="--max-old-space-size=512"`) startup before ML workers; capped `OMP_NUM_THREADS`/`MKL_NUM_THREADS`/`OPENBLAS_NUM_THREADS`/`NUMEXPR_NUM_THREADS`/`TORCH_NUM_THREADS=1`; staggered the 8 companion workers; removed 5 redundant `static_proxy.js` Node processes (`5173–5177`); added critical auto-restart monitoring (up to 5 restarts per 60s) for `:8000` and `:3000`; and replaced `tasklist.exe` polling in `parent_alive()` with Win32 `OpenProcess` + `WaitForSingleObject`.
  - Hardened `desktop/electron/main.js`: switched `:3000` readiness probe from TCP `waitForPort` to `waitForHttp("http://127.0.0.1:3000/", 180000)`, added HTTP re-verification and up to 5 `win.loadURL` retry attempts, and kept legacy ports (`[3000, 5000, 8000, 8001, 8002, 5173..5177, 8003..8008, 8765, 8787]`) in `SERVICE_PORTS` orphan cleanup.
- **Other Fixes**:
  - Fixed pre-existing `ReferenceError: runAnalysis is not defined` in `still/still/dashboard/static/app.js` (line 102 calling `runAnalysis()` instead of `analyze()`).
  - Updated `INSTALL.md` repository release URL from `Vsgoexe/ate-app` to `naveen-verilumen/verilumen-ate` and installer references to `Verilumen-ATE-Setup-1.1.4.exe`.
  - Removed stale unused root `package-lock.json`.

#### Root-Cause Diagnostic Logs & Verification (`1.1.4`)
- **Pre-fix incident logs observed on target systems**:
  - `verilumen-ate-frontend-3.log`: `ModuleNotFoundError: No module named 'greenlet'` / `ImportError: The SQLAlchemy asyncio module requires that the Python 'greenlet' library is installed.`
  - `verilumen-standalone-4.log`: `FATAL ERROR: Zone Allocation failed - process out of memory`
  - `verilumen-dist-8.log` (`:5175`) & `verilumen-test-time-opt-1.log` (`:8787`): `EADDRINUSE`
  - `supervisor.log` (`2026-12-08T10:52:37.764Z`): `startup failed: Error: ERR_CONNECTION_REFUSED (-102) loading 'http://127.0.0.1:3000/'`
- **Bundled Python packages & `1.1.4` verification**:
  - Installed in staged Python: `greenlet-3.5.6`, `sqlalchemy-2.1.10`, `aiosqlite-0.22.1` (`Verify bundled Python imports: OK`).
  - Built `Verilumen-ATE-Setup-1.1.4.exe` (`474.38 MB` / `497,422,874` bytes) + `.blockmap` (`496.83 KB`) + `latest.yml`.
  - Packaged runtime verification (`supervisor.log` `2026-12-09T12:49:06.806Z`): `Dashboard ready at http://127.0.0.1:3000`, `Demo warmup /api/analysis/demo/load: HTTP 200`, `Demo warmup /api/v1/analysis/demo/load: HTTP 202`, `http://127.0.0.1:3000/` & `http://127.0.0.1:8000/api/health` HTTP `200`, `/api/mcp/status?refresh=true` `all_online: true` (`8/8` services on ports `8001–8008`).

---

## [1.1.3] - 2026-11-29

### Added
- Unified backend hub (`unified_backend.py`), relational database core (`packages/verilumen_db/`), shared SPA hosting (`packages/verilumen_spa/`), and Windows Credential Manager secret provisioning (`verilumen_secrets.py`).

## [1.1.2] - 2026-11-20

### Changed
- Dynamic version syncing across `desktop/package.json`, `version.json`, and `tools/ate_frontend/src/version.json`, plus Viewer capitalization polish.

## [1.1.1] - 2026-11-15

### Added
- Initial Electron desktop suite installer pipeline (`desktop/`) and UI version badge in `DashboardShell`.
