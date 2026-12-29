# Technique 1 analytics dashboard

The page layout and tab routes are described in `docs/TECHNIQUE_1_UX_REDESIGN.md`. Test scheduling (`/scheduling`) is the only sidebar entry. `/scheduling/analytics` redirects there. The app overview dashboard and constraint sheet stay in place.

The page reads the scheduling APIs. It does not recompute session duration, makespan, or feasibility in place of those responses. Display helpers only label fields the API already returned and subtract two returned makespans when a CP-SAT call is compared with the schedule that was loaded first.

## What opens automatically

Opening the page requests:

- `GET /api/scheduling/workspace?scenario_id=...` for the scenario list and memory count
- `GET /api/scheduling/constraints` for the serial inventory baseline

Scheduling, PPO decoding, training, and CP-SAT do not run on open.

## Controls

| Control | API |
|---|---|
| Scheduling condition | `shipped_default`, `experimental_power_cap`, `experimental_power_and_controller`, `configured` |
| Run Scheduling | `GET /api/scheduling/schedules/{first_fit_decreasing\|longest_processing_time\|ppo}` for the selected cards. PPO uses the existing greedy schedule path and does not train. |

Changing the condition clears the previous result table. Training, model registry, graph, and CP-SAT endpoints remain available and are not started from this page.

`shipped_default` forces an unset cap, the controller rule off, and no zone limits. It does not write `scheduling_constraints.json`. `configured` is the file as stored. While that file is still the shipped default, the two scenarios match.

## How results are labeled

- Baseline bars are `evaluated_schedule`.
- The PPO schedule button is `greedy_policy_decode`. It is not plotted as a sampled episode.
- Saved history rows are `sampled_training_episode`. Training duration is shown as "not recorded" because the history files do not store it.
- CP-SAT status text is the solver status string. Global optimality is claimed only when the status is `OPTIMAL` and the optimality field is `global`.
- An unset cap, or `power_validation = not_validated`, is shown as "Power limit has not been verified."
- An unenforced zone limit is shown as "Zone limit has not been verified."
- Session power is labeled as a sum of synthetic `test_power_mw`.

The graph view is a seeded sample (`GET /api/scheduling/graph/view`). Edge filters hide types in that sample. Resampling changes the seed. The engine graph is not edited.

## Verification

Backend pytest covers the graph sample, saved sampled-episode labels, and the shipped-default scenario. `frontend/tests/analytics-model.test.ts` checks that comparison rows stay on one scenario and that power and zone captions stay explicit. `frontend/tests/scheduling-tabs.test.ts` checks tab paths and that Constraints is not captured by a scheduling tab. The production build typechecks the page. A headless browser pass checked sidebar navigation, the scheduling tabs, refresh, back and forward, and the analytics redirect.
