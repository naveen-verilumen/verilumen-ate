# MBIST Optimizer — scoped package

Standalone Memory Scheduling Agent with the existing Overview dashboard and Failure Analysis window.

This package does not include March Algorithm Selection, Hierarchical MBIST, Dynamic Test Ordering, MLEA, Technique 3 risk prediction, repair, or reports.

Startup, routes, retained shared March timing helpers, and excluded features are documented in `docs/SCOPED_PACKAGE.md`. The file inventory is `docs/SCOPED_FILE_MANIFEST.md`.

## Installation

From this directory, using Python 3.11:

```powershell
py -3.11 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install --upgrade pip
backend\.venv\Scripts\python -m pip install torch==2.16.0+cpu --index-url https://download.pytorch.org/whl/cpu
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
cd frontend
npm ci
```

## Run

Backend, from `backend/`:

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8088
```

Frontend, from `frontend/`:

```powershell
npm run dev
```

Open `http://127.0.0.1:5188`.

## Tests

From `backend/`:

```powershell
.\.venv\Scripts\python -m pytest
```

From `frontend/`:

```powershell
npm run typecheck
npm run build
```
