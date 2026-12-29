# Dependencies

Scoped package pins for Memory Scheduling Agent, Overview, and Failure Analysis.

## Backend

```powershell
py -3.11 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install --upgrade pip
backend\.venv\Scripts\python -m pip install torch==2.16.0+cpu --index-url https://download.pytorch.org/whl/cpu
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
```

Required packages:

| Package | Why it is required |
|---|---|
| `fastapi`, `uvicorn`, `pydantic`, `pydantic-settings` | API runtime |
| `pandas`, `numpy` | Dataset loading, overview, scheduling, Failure Analysis |
| `ortools` | PMIC and Technique 1 CP-SAT scheduling |
| `torch` | Technique 1 GNN/PPO models |
| `scikit-learn` | Technique 1 memory graph |
| `joblib` | scikit-learn dependency |
| `scipy` | Failure Analysis Process A/B APIs |
| `jsonschema`, `referencing` | Memory profiles |
| `pytest`, `httpx` | Tests |

`lightgbm` and `pyarrow` were exclusive to Technique 3 and are not part of this package.

## Frontend

```powershell
cd frontend
npm ci
npm run typecheck
npm run build
```

The suite-aligned frontend uses exact pinned Verilumen versions (`react 19.2.8`, `vite 6.4.6`, `tailwindcss 4.3.5`, `recharts 3.11.2`, `lucide-react 1.31.0`, `typescript 5.9.3`, `vitest 3.2.7`) with `@verilumen/ui` design tokens. `puppeteer` remains in `devDependencies` for `npm run test:ui`. Root `requirements.txt` points to `backend/requirements-suite.txt` for suite mode (`MBIST_SUITE_MODE=1`), while `backend/requirements.txt` adds standalone PPO/scikit-learn/pytest dependencies.
