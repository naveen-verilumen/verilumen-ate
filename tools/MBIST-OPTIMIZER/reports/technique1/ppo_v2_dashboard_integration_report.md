# PPO V2 dashboard integration

Inference only. The preserved checkpoint was loaded, checked, and left unchanged. No training, coefficient optimization, optimizer step, registry activation, or checkpoint write was performed.

## Checkpoint verification

| Item | Result |
| --- | --- |
| File | `reports/technique1/ppo_explicit_march_pointer_experiment/explicit_march_pointer/policy_seed7.pt` |
| SHA256 before load | `97d55b888d0f93d42bee39e16ae690f50e00526e6fc7e52e2191a1db75db8268` |
| SHA256 after inference | Same hash. Byte comparison also passed. |
| Architecture | Existing GNN, pointer, and actor weights, with the 71-input critic (`critic.net.0.weight` shape `(64, 71)`). |
| Saved March coefficient | `0.0006000020075589418` remains in the file. |
| Inference coefficient | Python value `0.100238`, written only into the in-memory parameter with `fill_`. |
| File flags | `published` and `active` remain false. |

A missing file, a hash mismatch, or a state dict that does not match this explicit-pointer network raises `SchedulingError` and does not load another checkpoint. The stock greedy decoder is not used for the dashboard PPO result.

`0.100238` is an inference-time coefficient. It came from coefficient-only Adam on frozen rollouts. It is not a fully learned PPO weight, and it was not written back to the checkpoint.

## Backend

New loader and placement-first decoder: `backend/app/techniques/scheduling/ppo_v2_inference.py`.

`ScheduleEngine.ppo_v2_schedule` uses the existing inventory, scenario rules, graph, masks, and `evaluate_schedule` path. It does not add a second scheduler implementation for FFD or LPT.

`GET /api/scheduling/schedules/ppo_v2_placement_first` is the dashboard PPO result. `GET /api/scheduling/schedules/ppo_v2_sampled` keeps the existing categorical sampler as an optional comparison. The older `GET /api/scheduling/schedules/ppo` route is unchanged and still looks for a per-scenario checkpoint.

Placement-first scoring:

1. Score every currently legal memory placement.
2. Select the legal memory with the highest score.
3. Leave the close-session action unused while any legal placement exists.
4. Close the session only when no legal placement remains.
5. Continue until every memory is scheduled once.

The response `model_inference` record includes the model name, checkpoint id and hash, both the saved and inference coefficients, the coefficient role, decoder, inference configuration, frozen status, training status, and load status. `execution_time_s` is wall-clock inference time. `inventory_makespan_ms` is simulated March makespan. Session rows keep the scheduler's session indexes, memory ids, controller ids, March duration, synthetic test-power sum, and constraint-validation result. Power remains `power_is_measured: false`.

## Frontend

The scheduling results page defaults to the experimental power and controller scenario and to PPO placement-first, FFD, and LPT. Sampled PPO is an unselected option.

The summary shows best makespan, every tied best algorithm, session count, scheduled-memory coverage, and feasibility. The comparison table shows makespan, sessions, relative difference from the best feasible makespan, and feasibility. Those numbers come from the schedule API. The page also shows the PPO disclosure fields, including that `0.100238` is not a fully learned weight and that no training was performed. Session expansion still uses the returned memory and controller assignments. Synthetic inventory and the experimental power cap are labeled. FFD and LPT stay labeled as deterministic baselines.

## Tests

| Command | Result |
| --- | --- |
| `pytest tests/test_ppo_v2_dashboard_inference.py` | 5 passed |
| Re-run of the comparison test after the measured-makespan assertions | 1 passed |
| `pytest tests/test_scheduling_engine.py::test_scheduling_apis` and the checkpoint hash test | 2 passed |
| `frontend` `npm run typecheck` | Passed |
| `frontend/tests/ppo-dashboard.test.ts`, `analytics-model.test.ts`, `scheduling-tabs.test.ts`, `session-details.test.ts` | Passed |

The new backend test checks hash rejection, 71-input loading, the exact coefficient `0.100238`, an unchanged checkpoint, placement-first selection, closure only with no legal placement, 1,200 unique assignments, controller and power feasibility, and identical scenario inputs for PPO, FFD, and LPT. The direct engine result matches the API membership and makespan. The frontend test checks the comparison-gap calculation and that session rows keep the API memory and controller ids.

## Measured schedules

Scenario: `experimental_power_and_controller`. Inventory: 1,200 synthetic memories. Same power cap, controller rule, and makespan definition for all three.

| Algorithm | Makespan | Sessions | Feasible | Difference from best |
| --- | --- | --- | --- | --- |
| PPO V2 placement-first | 4.074 ms | 29 | Yes | 28.315% |
| FFD | 3.175 ms | 29 | Yes | 0% |
| LPT | 3.175 ms | 29 | Yes | 0% |

FFD and LPT were executed as separate baseline implementations. On this scenario their makespans match. PPO does not beat either baseline. One observed inference runtime was 30.531 s. That duration is not added to the 4.074 ms March makespan.

## Limitations

- Placement-first is a decoding rule applied to the frozen network. It is not a newly trained close-session policy.
- The sampled decoder remains available, and it is not the selected dashboard result.
- Session power is the sum of synthetic `test_power_mw` values. The power cap is an experimental assumption, not a measured silicon limit.
- The dashboard was not exercised in a browser. Verification is the API test, the frontend node tests, and the TypeScript check.
- No claim is made that this checkpoint should replace FFD or LPT, or that another training pilot should start.
