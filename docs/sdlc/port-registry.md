# Verilumen ATE Service & Port Registry

Every service in the Verilumen suite binds strictly to **`127.0.0.1`** by default (overridable via `HOST` / `API_HOST` only behind an authenticated reverse proxy / TLS terminator) and restricts CORS origins to explicit suite localhost ports.

Any PR adding a new service or port **must** register it here and update [`run_suite.py`](../../run_suite.py) and [`tools/ate_frontend/ate_backend.py`](../../tools/ate_frontend/ate_backend.py).

---

## 1. Production / Unified Suite Ports (`VERILUMEN_UNIFIED=1`)

| Port | Service | Framework / Entrypoint | Health Endpoint | Bind Default | Notes |
|------|---------|------------------------|-----------------|--------------|-------|
| **3000** | Central ATE Dashboard UI | Next.js (`tools/ate_frontend`) | `/` | `127.0.0.1` | Main shell embedding all 9 agents + native TTO & Load Board views |
| **8000** | Unified Hub & DB Backend | FastAPI (`unified_backend.py` / `ate_backend.py`) | `/health`, `/api/unified/status` | `127.0.0.1` | Owns `verilumen_ate.db`, WebSockets, Copilot & MCP supervisor |
| **8001** | Dynamic Test Limits (DTL) | FastAPI (`tools/dtl`) | `/api/v1/health` | `127.0.0.1` | Serves built DTL Vite SPA (`/three-month`) |
| **8002** | Retest Reduction AI | FastAPI (`tools/retest_reduction`) | `/health` | `127.0.0.1` | Serves built Retest Vite SPA |
| **8003** | Yield Improvement Advisor | FastAPI (`Yeild-Adivisor/Yeild-Adivisor-main`) | `/api/health` | `127.0.0.1` | Serves built Yield Advisor Vite SPA |
| **8004** | Adaptive Scan Log Analyzer | FastAPI (`log analyzer/.../adaptive_scan_agent`) | `/health` | `127.0.0.1` | Serves built Log Analyzer Vite SPA |
| **8005** | RA Advisor (Memory BIRA/BISR) | FastAPI (`tools/ra_advisor`) | `/health` | `127.0.0.1` | Serves built RA Advisor Vite SPA (`tools/ra_advisor/frontend/dist`) |
| **8006** | M-BIST Shmoo ML | FastAPI (`tools/shmoo_ml/run.py`) | `/api/health` | `127.0.0.1` | Requires `SHMOO_API_KEY`; serves `/vl-ui/` tokens & fonts |
| **8007** | STIL Test-Setup Optimizer | FastAPI (`still/still/dashboard/server.py`) | `/health` | `127.0.0.1` | Serves `/vl-ui/` tokens & offline fonts |
| **8008** | Test Time & Vector Memory Opt | FastAPI (`tools/test_time_opt/server/app.py`) | `/api/health` | `127.0.0.1` | Serves built Vector Memory Vite SPA (`client/dist`) |
| **8009** | STIL File Prioritization | FastAPI (`tools/stil_prioritization/src/dashboard_api/app.py`) | `/health` | `127.0.0.1` | Serves built STIL Prioritization Vite SPA (`frontend/dist`) |
| **8010** | Load Board Configurator | FastAPI (`tools/load_board_configurator/app/main.py`) | `/health` | `127.0.0.1` | Serves built Load Board Configurator Vite SPA (`frontend/dist`) |
| **8011** | DC Parametric (B04) TTO Agent | FastAPI (`tools/dc_parametric/app.py`) | `/health` | `127.0.0.1` | Serves built DC Parametric Vite SPA (`frontend/dist`) |
| **8012** | MBIST Optimizer | FastAPI (`tools/MBIST-OPTIMIZER/backend/app/main.py`) | `/health` | `127.0.0.1` | Serves built MBIST Optimizer Vite SPA (`frontend/dist`) |
| **8013** | Scan Chain Diagnosis Agent | FastAPI (`tools/scan_chain_diagnosis/api/main.py`) | `/health` | `127.0.0.1` | Serves built Scan Chain Diagnosis Vite SPA (`frontend/dist`); TTO block `scan_atpg` (`B05`) |
| **8014** | IDDQ Optimizer (B03) | FastAPI (`tools/iddq_opt/server/app.py`) | `/health` | `127.0.0.1` | Serves built IDDQ Optimizer Vite SPA (`frontend/dist`); TTO block `iddq` (`B03`) |

---

## 2. Classic Dev-Only Vite HMR Ports (`VERILUMEN_UNIFIED=0`)

Only started when running standalone hot-reload Vite dev servers during UI development:

| Port | Agent Dev Server | Notes |
|------|------------------|-------|
| **5173** | Test Time Opt (`tools/test_time_opt/client`) | Reserved for standalone Vite dev |
| **5174** | DTL Three-Month (`tools/dtl/frontend`) | Hot-reload dev server |
| **5175** | Retest Reduction (`tools/retest_reduction/frontend`) | Hot-reload dev server |
| **5176** | Yield Advisor (`Yeild-Adivisor/.../frontend`) | Hot-reload dev server |
| **5177** | Adaptive Log Analyzer (`log analyzer/.../frontend`) | Hot-reload dev server |
| **5178** *(reserved)* | RA Advisor (`tools/ra_advisor/frontend`) | Use `--port 5178` if running Vite HMR standalone |
| **5179** *(reserved)* | STIL File Prioritization (`tools/stil_prioritization/frontend`) | Hot-reload dev server (`vite.config.ts` port `5179`) |
| **5180** *(reserved)* | Load Board Configurator (`tools/load_board_configurator/frontend`) | Hot-reload dev server (`vite.config.ts` port `5180`) |
| **5181** *(reserved)* | DC Parametric (`tools/dc_parametric/frontend`) | Hot-reload dev server (`vite.config.ts` port `5181`) |
| **5182** *(reserved)* | Scan Chain Diagnosis (`tools/scan_chain_diagnosis/frontend`) | Hot-reload dev server (`vite.config.ts` port `5182`) |
| **5183** *(reserved)* | IDDQ Optimizer (`tools/iddq_opt/frontend`) | Hot-reload dev server (`vite.config.ts` port `5183`) |
| **3001** | Legacy Express bridge (`tools/retest_reduction/server/index.js`) | Optional Retest Express proxy; binds `127.0.0.1` |

---

## 3. Embedding & CORS Policy

- Every embedded backend serves:
  `Content-Security-Policy: frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000`
- Every CORS middleware forbids wildcards (`*`) and explicitly allows only the suite's localhost/loopback origins (plus comma-separated extras from `VERILUMEN_CORS_ORIGINS`).
