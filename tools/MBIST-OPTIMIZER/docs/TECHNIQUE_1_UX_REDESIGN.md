# Technique 1 scheduling page

Test scheduling in the sidebar is the only entry for Technique 1. The page is two steps: select one condition, then select FFD, LPT, and PPO and run them. `/scheduling/analytics` and former section paths redirect to `/scheduling`. Constraints remain `/scheduling/constraints`.

**Run Scheduling** requests each selected algorithm from `GET /api/scheduling/schedules/{algorithm}` for the selected scenario: `first_fit_decreasing`, `longest_processing_time`, and `ppo`. It does not start training or a schedule when the page opens. The table shows makespan, session count, and feasibility from those responses. Session details below the table use that same response's assignments, so each algorithm's sessions and controller mappings stay separate. A compact status chip carries the experimental or diagnostic disclosure.

## What the words mean

| On screen | Engine name |
|---|---|
| Total scheduled test time | Inventory makespan |
| Original serial test time | Serial inventory March SS sum |
| Power limit has not been verified | Power not validated |
| Diagnostic run without power restrictions | Unconstrained diagnostic |
| First-Fit Decreasing | FFD |
| Longest Processing Time | LPT |
| AI scheduling model (PPO) | PPO |
| Schedule refinement | CP-SAT |
| Memory relationship model | GNN |
| Memory selection model | Pointer network |
| Two memories competing for the same controller | Controller conflict |

The shortest feasible row is highlighted. Rows from another scenario are dropped when the conditions change. Feasibility details stay on the result tooltip. Training, model management, session inspection, and CP-SAT refinement remain available through their APIs and are not started from this page.

## Verification

Frontend typecheck, production build, `frontend/tests/analytics-model.test.ts`, and `frontend/tests/scheduling-tabs.test.ts`.
