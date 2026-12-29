# Changelog

All notable changes to **Verilumen ATE Intelligence** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html) with `desktop/package.json` as the single source of truth.

---

## [Unreleased]

### Added
- **Scan Chain Diagnosis Agent (`tools/scan_chain_diagnosis`, `:8013` / dev `:5182`)**:
  - Added enterprise scan chain diagnosis agent (Tessent/compact log ingestion, STIL topology mapping, vectorized cell localization, root-cause ML classification, break detection, and diagnosis-only `GET /api/tto/optimization` for `scan_atpg` / `B05`).
  - Wired monorepo shims (`@verilumen/ui`, `mount_spa`) and registered in `docs/sdlc/port-registry.md`, `unified_backend.py`, `run_suite.py`, `ate_backend.py`, `mcp_server.py`, `mcp_router.py`, `agentEmbedUrls.ts`, `suiteTools.ts`, and `packages/verilumen_copilot/tto_demo.json`.
- **DC Parametric (B04) TTO-Block Agent (`tools/dc_parametric`, `:8011` / dev `:5181`)**:
  - Added 3-stage ML pipeline (XGBoost slow-settle gate, RandomForest settling residual, LogisticRegression + Ridge ground-bounce monitor) reducing B04 test time from 310 ms to 59 ms (251 ms saved, 80.97% reduction, 0 escapes).
  - Registered in `docs/sdlc/port-registry.md`, `unified_backend.py`, `run_suite.py`, `ate_backend.py`, `mcp_server.py`, `mcp_router.py`, `agentEmbedUrls.ts`, `suiteTools.ts`, and `testTimeData.ts` (B04 savings & click-to-navigate).
- Updated Load Board Configurator to the latest version (pin setup, card catalog, file import).
- **IDDQ Optimization Tool (`tools/iddq_opt`)**:
  - Added an IDDQ optimization tool with Python backend, frontend interface, hardware and settling-time modules, comparison and quality analysis, and automated tests.
  - Added demo dataset and release checklist.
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
