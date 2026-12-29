# Scoped MBIST-OPTIMIZER package

This tree is a standalone package for:

1. Memory Scheduling Agent
2. Existing Failure Analysis window
3. Overview dashboard
4. Shared files required by those features

It keeps its own backend and frontend. It does not register the suite or change hub integration.

## Startup

Use Python 3.11 and Node 22.

```powershell
py -3.11 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install --upgrade pip
backend\.venv\Scripts\python -m pip install torch==2.16.0+cpu --index-url https://download.pytorch.org/whl/cpu
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
cd frontend
npm ci
```

Start the backend from `backend/`:

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8088
```

Start the frontend from `frontend/`:

```powershell
npm run dev
```

Open `http://127.0.0.1:5188`. Vite proxies `/api` to `http://127.0.0.1:8088`.

Dashboard routes:

- `/` Overview
- `/scheduling` Power-Aware Scheduling
- `/fault-risk` Fault Analysis

## Included behavior

- Overview uses `/api/dashboard/overview`.
- Scheduling uses PMIC optimize, recommend, comparison, cycle-power analysis, and memory profiles.
- Technique 1 scheduling engine, constraints, PPO models, and checkpoints remain available through `/api/scheduling/*`.
- Failure Analysis uses `/api/fault-risk/pmic-dies` and `/api/fault-risk/experimental-mbist-events`.
- Shared March timing helpers remain in `backend/app/techniques/march_selection/timing.py` because cycle-level power analysis imports them.
- `/api/techniques/march-timing` remains as the shared timing catalog.

## Excluded features

These are not part of this package:

- March Algorithm Selection UI, checker, PMIC selector APIs, and `/api/techniques/march-selection`
- Hierarchical MBIST / logical partitions
- Dynamic Test Ordering
- MLEA
- Technique 3 risk prediction and governance
- Repair optimization
- Reports readiness page
- Fault simulation, catalog-width, CFid, and SAF reference stacks
- Technique 3 `.joblib` / `.parquet` artifacts and exclusive packages `lightgbm` and `pyarrow`

Hidden routes `/risk`, `/repair`, `/reports`, and `/scheduling-visualization-preview` now redirect to Overview or Scheduling so the remaining app still builds and runs.

Shared datasets that excluded techniques also used were retained when scheduling, Overview, memory profiles, or Failure Analysis still need them. That includes `march_catalog.csv`, `memory_catalog.csv`, `die_master.csv`, `memory_test_results.csv`, `controller_map.csv`, and `mbist_failure_events.csv`.

## Tests

From `backend/`:

```powershell
.\.venv\Scripts\python -m pytest
```

From `frontend/`:

```powershell
npm run typecheck
npm run build
node --experimental-strip-types --loader ./tests/ts-extension-loader.mjs --test tests/cycle-power-chart-data.test.ts tests/format-duration.test.ts tests/overview-charts.test.ts tests/overview-insights.test.ts tests/scheduling-tabs.test.ts tests/supply-power-headroom.test.ts
node --test tests/cycle-power-analysis.test.mjs tests/experimental-mbist-profile.test.mjs tests/selected-memory-profile.test.mjs tests/supply-power-headroom-ui.test.mjs
```

The Puppeteer UI tests start their own Vite server and expect the backend on port 8088.
