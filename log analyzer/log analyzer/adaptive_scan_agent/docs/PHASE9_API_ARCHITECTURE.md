# Phase 9 — API architecture

The review API is a single FastAPI application in front of the existing agent. On this synthetic dataset, the policy remains a random-forest static prior plus the Naive Bayes update. This phase does not train a model, change that formula, or execute hardware patterns.

## Architecture

```text
React / Vite / TypeScript
        |
        |  HTTP JSON only
        v
create_app()  in  src/api/app.py
        |
        v
SessionStore  (in memory, one process)
        |
        v
AdaptivePatternAgent
        |
        v
Random forest prior + Naive Bayes update
```

React does not read raw logs, model files, CSV files, `ground_truth.json`, or Python objects. `src/api/app.py` is the only application factory. `scripts/run_dashboard.py` calls `create_app()`.

| Module | Role |
| --- | --- |
| `src/api/app.py` | Routes, HTTP errors, OpenAPI |
| `src/api/schemas.py` | Pydantic request and response models |
| `src/api/sessions.py` | Isolated in-memory sessions |
| `src/api/dashboard.py` | Formats agent scores for the dashboard. No second FastAPI app |

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Agent name, policy `random_forest_naive_bayes`, mode `synthetic_review` |
| GET | `/api/catalog` | Pattern ids, pattern count, lot ids, and die ids |
| GET | `/api/evaluation/cumulative` | Saved Phase 7 curve for the dashboard chart |
| POST | `/api/session/start` | New session and static-prior recommendation |
| GET | `/api/session/state?session_id=` | Counts, observations, and current recommendation |
| GET | `/api/session/recommendation?session_id=` | Next pattern, adaptive score, static score, rank, evidence |
| POST | `/api/session/observe` | One PASS or FAIL, then the next recommendation |
| POST | `/api/session/reset` | Fresh agent state for that session only |
| POST | `/api/session/simulate` | SIMULATION ONLY. Reveal the selected pattern |

`/api/evaluation/cumulative` stays because the existing dashboard chart reads it. The curve is evaluation data. It is not passed to the agent.

OpenAPI is served at `/openapi.json` and `/docs`. Each session route documents its request model, response model, and error cases.

## Session lifecycle

`POST /api/session/start` with `{"lot_id": "LOT_1", "die_id": "DIE_04"}` creates a session id, builds one `AdaptivePatternAgent` from the existing history for that held-out die, and calls `start_new_die()`. The first recommendation is the static random-forest prior. No current-die evidence exists yet.

`POST /api/session/observe` requires:

```json
{"session_id": "...", "pattern_id": 38, "result": "PASS"}
```

The server checks the session, the pattern, and the result, rejects a second result for the same pattern, calls `agent.observe()`, then `agent.recommend_next()`.

`POST /api/session/reset` keeps the session id and the fitted history, replaces the agent, and calls `start_new_die()` again. The next recommendation matches the original static prior.

A session stores `session_id`, `lot_id`, `die_id`, the agent, `created_at`, and `status` (`active` or `complete`). Compare results for simulation stay on that session's `PatternSimulator` and are not serialized.

## State isolation

The store is a dict guarded by a lock. Each session has its own lock around observe, simulate, reset, and view. Two sessions do not share executed patterns, observations, rankings, or adaptive scores. Resetting one session does not reset another.

The fitted history for a die can be reused as a read-only prior. Die state is not reused.

This store is for local, single-process evaluation. It is not a database and it is not a distributed service.

## Request and response examples

Start:

```json
{
  "session_id": "generated",
  "lot_id": "LOT_1",
  "die_id": "DIE_04",
  "recommendation": {"pattern_id": 38, "source": "static_prior"},
  "score": 0.574,
  "rank": 1,
  "executed_count": 0,
  "remaining_count": 200,
  "pass_count": 0,
  "fail_count": 0,
  "source": "static_prior"
}
```

The live response also includes the explanation, top remaining patterns, rank comparison, and timeline the dashboard already renders. The explanation `evidence` string is the string returned by the agent. The adaptive score is `recommend_next().score`. The static score is the random-forest prior for that pattern. The likelihood ratio is the log-odds term the existing scorer already adds.

State includes `executed_patterns`, `observations`, `observed_pass_count`, `observed_fail_count`, `current_recommendation`, and `recommendation_source`.

Errors use `{"detail": "..."}` and do not include a traceback:

| Status | Case |
| --- | --- |
| 404 | Unknown session or unknown die |
| 400 | Invalid pattern, invalid PASS/FAIL, or a field the schema does not accept |
| 409 | Pattern already executed, no patterns remain, or simulation results are not loaded |
| 422 | Malformed JSON that is not one of the cases above |

Observe requests use `extra = forbid`. `structured_pattern_failure`, future results, and ground truth are rejected and are not applied to the agent.

## Simulation mode

`POST /api/session/simulate` is marked **SIMULATION ONLY** in OpenAPI and in the response field `simulation`. The sequence is:

```text
selected pattern
        |
        v
simulator obtains that pattern's generated PASS/FAIL
        |
        v
agent.observe()
        |
        v
agent.recommend_next()
```

Future results are not preloaded. Manual PASS and FAIL do not read the simulator.

## Leakage boundary

Catalog responses contain pattern ids, the pattern count, and lot/die ids. Session responses contain recommendations, scores, ranks, and results that have already been observed. They do not contain `ground_truth.json`, training labels for the current die, or future compare results. The health payload says `synthetic_review`.

## How React connects

`frontend/src/services/api.ts` is the only client. Start stores `session_id`. Observe, state, reset, and simulate send that id. The page still renders the recommendation, PASS/FAIL controls, reset, ranking comparison, and simulation panel from the response fields. It does not compute a rank.

## How to run the API

From `adaptive_scan_agent`:

```text
pip install -r requirements.txt
python scripts/run_dashboard.py
```

The API listens on `http://127.0.0.1:8000`. Interactive docs are at `http://127.0.0.1:8000/docs`.

From `frontend`:

```text
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to port 8000.

## Limitations

On this synthetic dataset, the API is a local review interface for the validated agent. The session store lives in one process and is lost when that process stops. It does not execute scan patterns on hardware, it does not connect to ATE, and it does not establish a production deployment or a production test-time reduction.
