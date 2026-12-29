# Scheduling Visualization Lab — refinement report

The preview remains at `/scheduling-visualization-preview`. It is not in the sidebar, and the Scheduling dashboard was not changed. The CP-SAT objective, constraints, and solver settings were not changed.

## 1. Scenario-loading fix

Selecting a scenario now clears the comparison before the request starts. The Gantt, utilization, power, and algorithm charts unmount together. A loading panel names the scenario being requested and states that the previous charts are hidden. The silicon disclaimer is hidden while that request is open, so the previous scenario’s text is not shown next to the new selection.

The new charts render only after that request returns. All four views are derived from the one response. If the request fails, the charts stay empty, the error text is shown, and a Retry button runs the same scenario again.

An aborted request does not write an error and does not write charts. Each effect run uses an active flag and aborts the previous `fetch`. A response applies only when its effect is still the active one.

## 2. Race-condition test results

On the live preview, comparison requests were held until released:

- Choosing Strict cleared the bars immediately. Peak text from the previous scenario was gone, and the loading panel was visible.
- Choosing Nominal before Strict was released kept the charts hidden and the selector on Nominal.
- Releasing Nominal, then releasing the older Strict request, left Nominal on screen: global cap 80 mW and peak 13 mW. The older Strict payload did not replace it.

A forced HTTP 500 showed `Diagnostic comparison failure`, zero memory bars, and Retry. Retry then loaded `core_throttled_4mw`: INFEASIBLE, the domain-cap violation string, and zero memory bars.

## 3. CP-SAT 20-run repeatability

`run_cpsat_schedule` was called 20 times on `sensitivity_moderate` with the same inventory, the same scenario, and `timeout_s=10`. The engine file was not edited.

| Item | Result |
| --- | --- |
| Solver status | OPTIMAL on all 20 runs |
| Constraint check | valid on all 20 runs |
| Makespan | 24.33024 ms on all 20 runs |
| Session count | 9 on 9 runs, 10 on 11 runs |
| Peak power | 10.5 mW on 18 runs, 10.8 mW on 2 runs |
| Distinct memory groupings | 19 |
| Runtime | 0.454 s to 4.820 s |

Configuration read from the current solver setup:

- No `random_seed` is set.
- `num_search_workers = 4`.
- `max_time_in_seconds` is the call timeout, 10 seconds here.
- Objective: `Minimize(sum(dur))`, the sum of session durations.
- Session count is not in the objective.
- Peak power is not in the objective.
- Symmetry breaking requires non-increasing session durations. It does not choose one memory grouping when several groupings share that minimum sum.
- Every run finished with status OPTIMAL, so the variation is not a timeout.

## 4. Root cause of varying CP-SAT packings

The variation is multiple optimal solutions, returned through a parallel search that is not repeatable.

Any assignment whose session durations sum to 24.33024 ms is optimal under the current objective. Nine-session and ten-session groupings both reach that sum. Peak power can be 10.5 mW or 10.8 mW because the objective does not look at peak power. Both peaks came from runs the validator marked valid.

Four search workers do not share a fixed seed. OR-Tools can return different optimal solutions on different runs because the workers do not finish in a fixed order. That matches these 20 runs: the makespan stayed fixed, and the packing almost never repeated.

This is expected nondeterminism from the current solver configuration, together with a makespan-only objective. It is not an infeasible schedule and not a visualization defect. The lab still draws the payload it received.

## 5. Proposed solver change, not applied

A smaller search configuration can make one optimal packing repeat without adding an objective:

```python
solver.parameters.num_search_workers = 1
solver.parameters.random_seed = 1
```

The model would still minimize the sum of session durations under the same constraints. The single worker and fixed seed are what make that search repeat. The returned packing would be one of the optimal packings, and it could differ from a packing produced by the current four-worker runs. Search time would also change.

This was not applied. It needs approval because it changes solver configuration, even though it does not change the objective or the constraints. Adding session count or peak power to the objective would change optimization semantics and was not proposed for implementation.

## 6. Visualization improvements

Utilization text now shows two decimal places. The ratio itself is still busy time divided by schedule length. On the moderate schedule the labels read 59.26%, 59.26%, 22.22%, and 51.85%.

Session color uses a distinct hue for each session index, spaced by the golden angle, instead of an eight-color cycle. The legend still says `Session N`. Each bar shows `S{n}` before the memory id, and the tooltip and accessible name still include the session number. Timing math in `deriveSchedule.ts` was not changed.

## 7. Regression test results

Compared with the original audit on `sensitivity_moderate` after the loading fix:

| Check | Result |
| --- | --- |
| CP-SAT, FFD, LPT, FF, Serial | 24 distinct bars each. Peaks 10.5, 10.8, 10.5, 8.5, and 4.5 mW. |
| Session labels | Every bar name includes its session number. |
| Utilization | Two decimal places. The underlying ratio is unchanged. |
| Rapid scenario switch | Previous charts clear immediately. An older response does not overwrite the latest selection. |
| Failed request | Error text, no bars, Retry recovers. |
| Infeasible 4.0 mW core scenario | INFEASIBLE, domain-cap text, no memory bars. |
| Makespan and peak | Still the fields on the comparison response. Nominal settled at peak 13 mW and cap 80 mW. |
| Gantt, busy time, and power sums | Same derivation as the audit. That file was not edited. |

The five scenario ids still come from the existing scenario list. Sidebar entries are still Overview, Power-Aware Scheduling, and Fault Analysis.

## 8. Remaining limitations

CP-SAT can show a different valid packing, and sometimes a different peak, on the next load of the same scenario. Makespan stays 24.33024 ms while the objective remains makespan only. The lab does not freeze a packing.

The power chart is still constant per-memory power from the session lists. It is not a measured waveform.

Domain-cap violations on an empty infeasible schedule remain table text, because there is no interval to mark.

## 9. Integration recommendation

Do not add the lab to the Scheduling dashboard yet.

The loading frame that showed the previous scenario has been removed, and the chart checks from the audit still hold. Integration still waits for an explicit approval. A decision on the single-worker CP-SAT seed is separate, and it should be made before anyone treats one CP-SAT picture as the only optimal packing.
