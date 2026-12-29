# Technique 1 scheduling engine

This engine builds inventory March SS schedules for the 1,200 synthetic memories. It does not change `data/raw`, and it does not claim a production test-time reduction.

## Objective

```
session duration = max march_ss_time_us in the session
T_sched          = sum of session durations
```

Savings are `serial sum of march_ss_time_us - T_sched`. The serial sum on this file is 78.604 ms. Mean die March time (309.991 ms) and mean die total time (634.174 ms) are different quantities and are not the savings baseline.

## Pipeline

1. Build a memory graph from `memories.csv`.
2. Encode each memory with a relational GNN.
3. Decode a session sequence with a pointer network.
4. Train the encoder and decoder with PPO inside a scheduling environment.
5. Compare Memory-ID first-fit, first-fit decreasing, longest processing time, and a serial reference.
6. Refine a finished schedule with CP-SAT moves inside a session window.

`test_power_mw` is a synthetic per-memory estimate. Session power in a result is the sum of those estimates. It is not measured silicon power.

## Constraint source

`config/scheduling_constraints.json` is the stored configuration. The shipped file has no power cap, the controller rule disabled, and no zone limits.

Named scenarios do not write that file:

| Scenario | What it changes for one run |
|---|---|
| `configured` | Uses the file as stored. An unset cap is an unconstrained diagnostic. |
| `experimental_power_cap` | Overlays 171.179 mW as an experimental assumption. |
| `experimental_power_and_controller` | Overlays that cap and enables one memory per controller. |

171.179 mW comes from the validation script's 8% example. It is not an approved silicon limit. The controller rule is not confirmed by a hardware description in this repository. Unset zone limits stay unvalidated. The engine does not invent a number for them.

An unconstrained run is labeled `power_not_validated`. `power_constrained_feasibility_claimed` stays false unless a cap is actually configured and the schedule meets it. `production_ready` stays false.

## Algorithms

All four baselines and the learned policy read the same `ActiveRules` object for a scenario. A comparison across different scenarios is not a valid saving.

- Memory-ID first-fit places memories in `mem_id` order into the first feasible session.
- First-fit decreasing uses the same placement after sorting by `march_ss_time_us` descending.
- Longest processing time uses that same order and chooses the feasible session with the smallest current duration.
- Serial places one memory in each session. Its makespan is the serial sum when every memory fits alone.

If a memory cannot fit in an empty session under an enabled cap or zone limit, it is left unscheduled and the result is infeasible. The cap is not raised.

## CP-SAT

OR-Tools CP-SAT reassigns the memories inside a window of sessions, plus one spare session. The model keeps exactly-once assignment, the configured power cap, the controller rule when it is enabled, and configured zone limits. The objective is the sum of session durations. The solver time limit is chosen by the experiment setting: automatic from the memory count, or a manual override. A memory that exceeds a cap on its own is reported as `INFEASIBLE` and is not forced into a session.

The integer model rounds duration to microseconds and power to 0.001 mW. The published makespan is recomputed from the original floats. A window that covers every memory and returns `OPTIMAL` is a global result for that slot count. Larger inventories are local-window refinements, not a global optimality certificate.

## Power model

Gradient boosting or an MLP would need session-level measured power. This dataset does not have those labels. `GET /api/scheduling/power-model` returns `unavailable` and `model_trained: false`.

## Reproducibility

`config/technique1_training.json` records the smoke budget: seeds 7, 11, and 19, one update, one episode, Adam learning rate 3e-4, clip 0.2, discount 0.99, GAE lambda 0.95. Checkpoints and histories are written under `reports/technique1/`. A completed run does not prove production generalization. The measured baseline, CP-SAT, and PPO figures are in `docs/SCHEDULING_ALGORITHM_COMPARISON.md` and `docs/PPO_TRAINING.md`.

Automatic experiment mode, selected in the UI or with `seed_mode: automatic`, uses the fixed seeds 7, 11, 19, 42, and 123. Manual mode uses the integers in the request and does not reorder or replace them. Each seed is trained and written to its own checkpoint and `ppo_{scenario}_seed{seed}_experiment.json`. The seed list is stored on the training status and in `reports/technique1/experiments/`. Five seeds do not guarantee convergence or generalization. Calls that omit `seed_mode` still use `technique1_training.json`, so the smoke budget stays 7, 11, and 19.

## Solver time budget

Automatic CP-SAT time limits are engineering defaults based on the memory count, not a claim that the limit finds the best schedule:

| Memories | Seconds |
|---|---|
| Up to 100 | 2 |
| 101–500 | 5 |
| 501–1,200 | 10 |
| Above 1,200 | 15 |

`GET /api/scheduling/experiment-defaults` returns the budget for the loaded inventory before a solve. `POST /api/scheduling/cpsat` with `time_limit_mode: automatic` recalculates it on the server. Manual mode uses `time_limit_s` and records that override. The response copies the solver status (`OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, or `UNKNOWN`). Optimality is proven only when the status is `OPTIMAL` and the optimality field is `global`. A time limit that expires is not reported as optimal. Requests that omit `time_limit_mode` still use the requested seconds, or 2 seconds when the field is omitted.

## Saved model

After PPO finishes, the engine evaluates every seed against Memory-ID first-fit, first-fit decreasing, and longest processing time, then writes `state_dict` checkpoints under `backend/models/checkpoints/`. The new version is not the active model. `POST /api/scheduling/models/infer` loads the active version, checks the dataset fingerprint and saved normalization, and decodes without a learning update. If no compatible model is active, the API returns the message in `docs/AI_INFERENCE_WORKFLOW.md` and does not invent a schedule. CP-SAT can refine that schedule with `algorithm: "saved_model"`. The older `reports/technique1/ppo_*.pt` files remain the per-seed training artifacts used by `POST /api/scheduling/ppo/schedule`.

## Known limitations

- The inventory is synthetic.
- There is no historical session log, so PPO is trained by simulation on the same 1,200 memories it schedules.
- Numeric features are z-scored on that full inventory. There is no held-out product.
- Physical edges are k-nearest neighbours (k = 8) on `x_mm` and `y_mm` because the CSV has no netlist.
- Unconstrained packing collapses to one session. That is the correct optimum when no cap or controller rule is enabled, and it is not evidence of a power-aware design.
- Die-level time is not part of `T_sched`.
