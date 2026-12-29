# Scheduling algorithm comparison

Every row below uses one scenario. Do not subtract a makespan from one scenario and a makespan from another, and do not subtract a makespan from 309.991 ms or 634.174 ms.

## Shared objective

`T_sched` is the sum of per-session maximum `march_ss_time_us`. The savings denominator is the serial inventory sum, 78.604 ms on this file.

## Methods

| Method | Order | Placement |
|---|---|---|
| Memory-ID first-fit | `mem_id` | First session that satisfies the enabled rules |
| First-fit decreasing | Longest `march_ss_time_us` first | First feasible session |
| Longest processing time | Same longest-first order | Feasible session with the smallest current duration |
| Serial | `mem_id` | A new session for every memory |
| PPO pointer | Learned | Masked sample during training, greedy argmax at decode |
| CP-SAT | Incumbent sessions | Reassignment inside a window, including moves and swaps |

Session power is the sum of synthetic `test_power_mw`. Controller conflicts are extra memories that share a `controller_id` inside one session. They make the schedule infeasible only when the controller rule is enabled. Zone violations are counted only for zones that have a configured limit. An unset limit is `unvalidated`, not zero.

## How to read the shipped configuration

With the shipped file, the power cap is unset, the controller rule is off, and no zone limit exists. First-fit, FFD, and LPT then place every memory in one session. The makespan is the longest memory, not a power-validated result. Serial stays at 78.604 ms and 1,200 sessions. The large percentage saving in that mode is the gap between a serial sum and a single concurrent session. It is an unconstrained diagnostic.

## How to read the experimental scenarios

`experimental_power_cap` applies 171.179 mW for that run only. `experimental_power_and_controller` also enables one memory per controller. Those runs can be compared with each other only when both used the same scenario. The controller rule remains an experimental assumption. The cap remains an experimental assumption.

The validation script's inventory-order first-fit and length-sorted first-fit, under the 8% cap and the controller rule, are the Memory-ID and FFD rows of `experimental_power_and_controller`. Session count cannot fall below the busiest controller's memory count while that rule is on.

## CP-SAT

Refinement starts from a named baseline or from a PPO checkpoint. It returns the solver status (`OPTIMAL`, `FEASIBLE`, `INFEASIBLE`, or `UNKNOWN`). If the model is infeasible, the status says so and the enabled constraints stay in the model. The best feasible solution found is kept; a worse feasible window is not allowed to replace a better incumbent.

## Measured run on this inventory

Recorded by `backend/scripts/record_technique1_run.py` against the copied CSVs. The constraint file was not modified. These are simulation figures, not production test-time reduction.

Shipped configuration (power cap unset, controller off, zones unset). Power is not validated:

| Algorithm | Sessions | Makespan | Saved vs 78.604 ms | Max synthetic session power |
|---|---:|---:|---:|---:|
| Memory-ID first-fit | 1 | 0.601 ms | 99.236% | 2139.736 mW |
| First-fit decreasing | 1 | 0.601 ms | 99.236% | 2139.736 mW |
| Longest processing time | 1 | 0.601 ms | 99.236% | 2139.736 mW |
| Serial | 1,200 | 78.604 ms | 0% | 12.532 mW |

The one-session makespan is the longest memory. It is an unconstrained diagnostic.

Experimental 171.179 mW cap, controller rule off. Zone limits still unvalidated. Controller-conflict counts are diagnostic only:

| Algorithm | Sessions | Makespan | Saved vs serial | Max session power | Controller conflicts |
|---|---:|---:|---:|---:|---:|
| Memory-ID first-fit | 13 | 5.632 ms | 92.835% | 171.178 mW | 578 |
| First-fit decreasing | 13 | 1.519 ms | 98.067% | 171.179 mW | 592 |
| Longest processing time | 13 | 1.519 ms | 98.067% | 171.166 mW | 589 |
| Serial | 1,200 | 78.604 ms | 0% | 12.532 mW | 0 |

Experimental 171.179 mW cap and the controller rule. Both are still assumptions. Conflicts are zero because the rule is enabled:

| Algorithm | Sessions | Makespan | Saved vs serial | Max session power |
|---|---:|---:|---:|---:|
| Memory-ID first-fit | 29 | 10.269 ms | 86.936% | 137.541 mW |
| First-fit decreasing | 29 | 3.175 ms | 95.961% | 171.132 mW |
| Longest processing time | 29 | 3.175 ms | 95.961% | 170.124 mW |
| Serial | 1,200 | 78.604 ms | 0% | 12.532 mW |

FFD and LPT tie on makespan in these two experimental runs. Their maximum session power differs, so the assignments are not the same schedule.

CP-SAT, 3 second limit, same experimental cap and controller rule:

| Start | Status | Makespan after | Improved |
|---|---|---:|---|
| Memory-ID first-fit (10.269 ms) | UNKNOWN, local window | 8.673 ms, 29 sessions, feasible | yes |
| First-fit decreasing (3.175 ms) | UNKNOWN, local window | 3.175 ms, feasible | no |

The solver did not certify optimality. The FFD incumbent was kept.

PPO smoke training is in `docs/PPO_TRAINING.md`. One update did not beat FFD.

## Metrics on every row

Sessions, inventory makespan, serial baseline, absolute and percent time saved, maximum and average synthetic session power, controller conflicts, zone violations, duplicate count, unscheduled count, feasibility, execution time, and solver status when a solver ran.
