# Scan Diagnosis React Shell

Enterprise **Vite + React 19** SPA + **FastAPI** adapters over the existing Python diagnosis engine, aligned with the VERILUMEN ATE Intelligence onboarding handbook.

## Folder structure

```text
api/
  main.py                 # FastAPI app (loopback, CORS, CSP, /health, SPA mount)
  requirements.txt        # References ../requirements.txt
  adapters/
    data_loader.py        # parse/cache/STIL via existing src modules
    diagnosis_service.py  # KPI/dashboard/workspace aggregation (no algo changes)
    paths.py
  models/schemas.py
  routers/diagnosis.py    # /api/v1/... and /api/tto/optimization

frontend/
  package.json            # Exact pinned Vite 6.4.6 / React 19.2.8 / Tailwind 4.3.5
  src/
    app/                  # Page & providers
    components/scan-diagnosis/
    lib/kpiDrillDown/     # types, api client, workspace builder, profiles
```

## Run (Single Server — Production / Suite Mode)

From `tools/scan_chain_diagnosis/`:

```powershell
pip install -r requirements.txt
cd frontend
npm ci
npm run build
cd ..
python run.py
```

- UI: http://127.0.0.1:8009
- Liveness health: http://127.0.0.1:8009/health
- Detailed health: http://127.0.0.1:8009/api/v1/health
- TTO metrics: http://127.0.0.1:8009/api/tto/optimization
- Docs: http://127.0.0.1:8009/docs

## Run (Development — Two Terminals)

```powershell
# Terminal 1 — FastAPI (127.0.0.1:8009)
python run.py

# Terminal 2 — Vite dev server (127.0.0.1:5179, proxies /api -> 127.0.0.1:8009)
cd frontend
npm run dev
```

UI (dev): http://127.0.0.1:5179

### Embed Mode

Append `?embed=1` to force Deep Silicon Dark parity when embedded in the VERILUMEN hub (`http://127.0.0.1:3000`).

## Live Engine

- Calls existing helpers: `rank_chains_by_frequency`, `detect_chain_breaks`, `locate_failing_cells`, `build_topology_analysis`
- Loads failures via existing parser + disk cache; **`ml_pipeline.apply_failure_ml`** runs on every load before localization
- If live compute fails → aggregates `output/SCD-FR-*.json` exports

## Algorithms

Diagnosis algorithms under `src/chain_breaks.py`, `chain_ranking.py`, parsers, topology, ML, and report generators' core math are **not modified**. API only imports and calls them.

## Monorepo Integration Checklist

When placed inside `verilumen-ate/tools/scan_chain_diagnosis/`:
- Replace inline tokens in `frontend/src/app/globals.css` with `@import "@verilumen/ui/tailwind.css";`
- Alias `@verilumen/ui` to `packages/verilumen_ui` in `frontend/vite.config.ts`
- Swap inline `StaticFiles` in `api/main.py` for `mount_spa` from `packages/verilumen_spa/mount.py`
- Register port `8009` and `scan_chain_diagnosis` in `docs/sdlc/port-registry.md`, `unified_backend.py`, `run_suite.py`, `agentEmbedUrls.ts`, `DashboardShell.tsx`, and MCP server files.
