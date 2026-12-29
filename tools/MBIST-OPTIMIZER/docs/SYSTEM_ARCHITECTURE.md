# System architecture

```
Browser (React)
    │  GET /api/...   via Vite proxy in development
    ▼
FastAPI
    ├── api/            HTTP adapters. No filesystem path from the client.
    ├── services/       Summaries, validation, dashboard, readiness report
    ├── techniques/     One package per technique
    │     scheduling/           profile, constraint sheet, graph, GNN, pointer, PPO, baselines, CP-SAT
    │     march_selection/      profile + a pruner that refuses to drop operations
    │     risk_prediction/      profile + a trainer that refuses to fit
    │     repair_optimization/  profile + a repair optimizer that refuses to run
    └── data/           CSV load, expected schema, shared checks
            │
            ▼
        data/raw/*.csv  loaded once per process
```

## Request path

1. A route asks the repository for the three frames.
2. A missing or unreadable file becomes HTTP 503. The message names the file and does not include a path.
3. Services compute counts, distributions, and checks from those frames.
4. Technique routes return a capability profile: objective, fields, calculated evidence, assumptions, and limitations.
5. The React pages render that payload. They do not embed the statistics.

## Why the techniques are separate

Scheduling, March selection, risk scoring, and repair answer different questions and use different grains (memory, fault event, die). They share the loader and the check helpers. They do not share a fake combined saving. The reports page places their readiness side by side and leaves claimed time reduction null.

## What is intentionally not implemented

- March pruning. Element sequences are absent and the March SS flag is forced.
- A gradient-boosting risk model. Feature timing is not approved, and the labels are synthetic.
- BIRA or BISR search. Bitmaps and repair solutions are absent.
- A session-power predictor. There are no measured session-power labels, so Technique 1 does not train one.

Technique 1 does build inventory schedules. The shipped power cap stays unset unless a person edits the constraint sheet or selects a named experimental scenario. A scenario overlay does not write `scheduling_constraints.json`. An unset cap is labeled unconstrained and is not a power-feasibility claim. PyTorch and OR-Tools are imported by the scheduling engine. scikit-learn is still imported only inside the refused risk-training entry point.

## Frontend

`AppLayout` holds the navigation. Overview, test scheduling, constraints, March selection, defect risk, repair, and reports each call their own endpoint. `/dataset` redirects to Overview. The dataset APIs remain available.

## Configuration

`MBIST_DATA_DIR` overrides the default `data/raw` directory for operators and tests. Clients cannot pass it.

`MBIST_CONSTRAINTS_PATH` overrides `config/scheduling_constraints.json`. That file stores the makespan objective, the optional power cap, the controller toggle, and any zone limits a person has entered. It is not a silicon specification, and the API does not accept a filesystem path from the client.
