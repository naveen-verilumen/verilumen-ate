# LBC M9 - FastAPI backend

Adds `app/main.py`, `config.py`, `schemas.py`, `service.py`, `runs.py` and `tests/test_m9_api.py`.
**Overwrites** `app/main.py`, `app/config.py`, `app/schemas.py` if your M0 skeleton has them. Does not touch M6's `app/jobs.py`, `app/cache.py`, `app/advisor/*`.

## Adapter points (read first)
I did not have your M2-M6 split modules or M6's `jobs.py` in front of me. So `app/service.py`:
* imports the engine as `lc` from `app/engine/lb_configurator_legacy.py` (the M0.3 copy, same function names). To use the split modules, change that one import.
* runs the advisor in its own small job runner (`app/runs.py`) with the same temp-folder idea as M6 `runner.py`. To use M6's `JobManager`, change `_advisor_task` / `JOBS.submit` in `service.py`.
* `try_mount_spa()` (M9.5) is **untested**: open `packages/verilumen_spa/mount.py` and fix the call. It does nothing until `frontend/dist` exists.
* `/api/tto/optimization` is a placeholder (M11 needs the TTO owner's decision). It returns `status: "not_implemented"`.

## Routes
GET /health, GET /api/config/defaults, POST /api/pinlist/validate (multipart `file`), POST /api/analyze, GET /api/demo,
GET /api/jobs/{id}, GET /api/pinmap/{run_id}?site=&card=&page=&page_size=, GET /api/report/{run_id}, GET /api/tto/optimization (placeholder)

Flow: validate -> `pinlist_id` -> analyze with that id (source "live"); without it the demo list is used (source "demo").
The analyze reply has the engine result at once plus `advisor_job_id`; poll `/api/jobs/{id}` (queued/running/done/failed).
Advisor risks arrive in the job result; they are merged into the Excel report once the job is done.

## Run
`pip install fastapi uvicorn python-multipart pydantic` (+ `httpx` for tests). Use the exact versions that match `tools/test_time_opt/requirements.txt` (M0.4), no ranges.
`python -m app.main` (127.0.0.1:8009, port from `LBC_PORT`). Tests: `python -m pytest tests/test_m9_api.py -q` (about 1 min).

## Known limits
* The engine sweep (1-16 sites) is not fast: about 9 s in my sandbox for the first run of a given input. It runs in a worker thread, so the server stays responsive; an identical repeat is cached and returns well under 1 s. Only the advisor is a background job, as the plan says.
* Run store, uploads and job cache are in memory and bounded (20 runs, 100 jobs); a restart clears them.
* Uploads: .xlsx/.csv only, 5 MB, 5000 pins, parsed from memory (no file path used, no pickle/eval). Excel is read with pandas/openpyxl, not read-only mode.
* CORS origins include 127.0.0.1/localhost:5173 (Vite default): confirm in M10.
