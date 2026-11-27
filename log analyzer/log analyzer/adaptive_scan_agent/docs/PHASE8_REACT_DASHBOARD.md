# Phase 8 — React dashboard

The dashboard is a review and demo interface for the Phase 6 agent. On this synthetic dataset, the validated policy remains a random-forest static prior plus the Naive Bayes likelihood-ratio update. This phase does not add a model, change that formula, or execute hardware patterns.

## Architecture

```text
React / Vite / TypeScript
        |
        |  HTTP JSON
        v
FastAPI adapter (src/api/dashboard.py)
        |
        v
AdaptivePatternAgent
        |
        v
Random forest prior + Naive Bayes update
```

The React application displays values returned by the API. It does not compute static probabilities, adaptive scores, or ranks. `create_app()` in `src/api/app.py` is the FastAPI application.

## Frontend

`frontend/` is a Vite + React + TypeScript app with no UI component library.

- `src/pages/DashboardPage.tsx` loads the catalog and evaluation curve, then renders the session returned by each API call.
- `src/services/api.ts` is the only HTTP client.
- `src/components/` holds the header, die controls, recommendation card, PASS/FAIL controls, status cards, timeline, top patterns, static-versus-adaptive comparison, rank chart, cumulative chart, agent state, and explanation panel.
- `src/types/session.ts` matches the JSON shape. Display strings such as `STATIC PRIOR`, `ADAPTIVE UPDATE`, and the explanation summary are produced in Python.

The first screen shows the recommended pattern, why the agent selected it, what has been observed, how the remaining ranking moved, and how many patterns remain.

## Backend

`src/api/dashboard.py` is a thin adapter.

- `POST /api/session/start` builds one `AdaptivePatternAgent` from `forest_naive_bayes_history` for the selected catalog die, then calls `start_new_die()`.
- `POST /api/session/observe` calls `observe(pattern_id, result)` and then `recommend_next()`.
- `POST /api/session/simulate` asks `PatternSimulator` for the current recommendation only, then uses the same observe path.
- `POST /api/session/reset` constructs a new agent on the same fitted history and calls `start_new_die()` again. It does not refit the forest.
- Read endpoints return the current session view.

The explanation block is read-only. Its adaptive score is `recommend_next().score`. Its evidence string is `recommend_next().evidence`. The likelihood ratio is the log-odds term from `HistoryRelationship.evidence`, which is the same term the existing scorer adds to `logit(prior)`. The adapter does not replace that score with a second formula.

Rank movement compares the static order of the remaining patterns with the agent's current order. Removing an executed pattern from both lists is not counted as a move.

## API

| Method | Path | Role |
| --- | --- | --- |
| GET | `/api/health` | Process check |
| GET | `/api/catalog` | Lot and die ids |
| GET | `/api/evaluation/cumulative` | Saved Phase 7 aggregate curve |
| POST | `/api/session/start` | `{lot_id, die_id}` |
| POST | `/api/session/observe` | `{pattern_id, result}` |
| POST | `/api/session/simulate` | Reveal the selected pattern |
| GET | `/api/session/state` | Full session view |
| GET | `/api/session/recommendation` | Recommendation, explanation, top patterns |
| POST | `/api/session/reset` | Fresh die state on the same history |

Responses needed by the UI include the recommendation, explanation fields, top remaining patterns, static and adaptive ranks, movement summary, timeline, and counts. They do not include hidden ground truth, future compare results, `ground_truth.json`, or training labels for the current die.

Errors returned to the UI:

- Select a lot and a die.
- Start a die before requesting session state, a recommendation, an observation, a simulation, or a reset.
- Result must be PASS or FAIL.
- Pattern was already executed.
- That pattern is not on this die.
- No patterns remain.
- Die is not in the catalog.
- This session has no generated compare results to simulate.

The frontend maps a failed connection to "Backend unavailable. Start the Python API and try again."

## Agent boundary

The Python agent remains the source of truth for the static probability, adaptive score, ranking, die state, PASS/FAIL observation, and next recommendation. The public calls are `start_new_die()`, `recommend_next()`, and `observe(pattern_id, result)`. `observe` accepts only PASS or FAIL.

Before any observation, the source label is `STATIC PRIOR` and the first pattern matches `rank_patterns` on the random-forest prior. After the first observation, the source label is `ADAPTIVE UPDATE`.

## Simulation mode

Simulation mode is labeled on the dashboard. The server keeps the generated compare vector inside `PatternSimulator`. The sequence is:

```text
simulator reveals the selected pattern
        |
        v
PASS or FAIL for that pattern only
        |
        v
agent.observe()
        |
        v
agent.recommend_next()
```

Future observations are not loaded into the agent. Manual PASS and FAIL send the result the user entered and do not read the simulator.

## Leakage boundary

The session view includes the fixed notice `Hidden future results: NOT AVAILABLE TO AGENT`. Catalog responses contain lot and die ids only. The cumulative chart reads `reports/phase7_cumulative_failures.csv`, which is the saved Phase 7 mean curve over positive dies. That file is evaluation data. It is not passed to `AdaptivePatternAgent`.

A session whose simulator holds a different compare vector still produces the same next ranking when both sessions are given the same manual PASS or FAIL. Tests reject payloads that contain ground-truth or future-result fields.

## How to run the backend

From `adaptive_scan_agent`:

```text
pip install -r requirements.txt
python scripts/run_dashboard.py
```

The API listens on `http://127.0.0.1:8000`. The script adds `src` to the Python path. The first "Start New Die" fits the existing random-forest pipeline for that held-out die, so the first response takes longer than later observations. Reset reuses that fit.

## How to run the frontend

From `adaptive_scan_agent/frontend`:

```text
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to port 8000.

Checks:

```text
npm test
npm run build
```

Backend checks, from `adaptive_scan_agent`:

```text
pytest -q
```

## Limitations

On this synthetic dataset, the dashboard demonstrates the already validated agent. It is not a production ATE interface, it does not execute scan patterns on hardware, and it does not establish a production test-time reduction. The in-memory session serves one die at a time in the API process. The cumulative chart is a stored aggregate, not a live ground-truth readout for the die on screen.
