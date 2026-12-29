# Scheduling Visualization Dashboard Integration Report

The four validated Scheduling Visualization Lab charts are on the Power-Aware Scheduling page, below the existing KPI cards. The KPI cards, their source fields, and their formatters were not changed. The standalone preview remains at `/scheduling-visualization-preview`.

## 1. Components integrated

The dashboard page is `Technique1Analytics`, which renders `PMICAnalytics`.

New file:

- `frontend/src/features/scheduling/analytics/ScheduleVisualizationPanel.tsx`

It imports the validated lab components and does not reimplement their timing math:

- `GanttChart`
- `UtilizationHeatmap`
- `PowerTimeline`
- `AlgorithmComparison`
- `deriveSchedule`
- `formatMs` and `formatMw`

`PMICAnalytics.tsx` only gained a visibility flag and the panel insertion. The panel is rendered after the KPI section and before the existing session cards. The existing comparison matrix stays after the session cards.

Page order after a completed run:

1. Existing heading, description, and serial reference baseline.
2. Existing power-limit controls and reference rows.
3. Existing algorithm selection and Optimize action.
4. Existing KPI cards, solver status, and controller allocation badges.
5. Execution timeline.
6. Controller utilization.
7. Power consumption timeline.
8. Algorithm comparison charts.
9. Existing session cards and session drilldown.
10. Existing algorithm comparison matrix.

## 2. Original KPI inventory

These bindings were identified before the panel was inserted. The assignments and the card JSX were left in place.

| Display | Source field | Calculation and format |
| --- | --- | --- |
| Serial Reference Baseline | Hardcoded `46.858` | `formatDuration(46.858, "ms")`. Subtext is the fixed string `24 Isolated Sessions`. |
| Recommended Makespan or Scheduled Makespan | Auto: `rec.total_makespan_ms`. Single algorithm: `sched.total_makespan_ms` when the schedule is feasible, otherwise `0`. | Shown only when `activeSchedule` exists, through `formatDuration(..., "ms")`. Otherwise an em dash. |
| Savings subtext | Auto: `rec.time_savings_vs_serial_pct`. Single algorithm: `sched.time_savings_vs_serial_pct` when feasible, otherwise `0`. | `` `${timeSavingsPct.toFixed(1)}% vs serial` ``. Infeasible runs show `Infeasible`. |
| Recommended Algorithm or Selected Algorithm | Auto: `rec.winning_algorithm_code`. Single algorithm: the selected option code. | Value is the code when feasible, otherwise `None`. A tie uses the existing subtext `Tied makespan; see comparison`. |
| Sessions | Auto: `rec.session_count`. Single algorithm: `sched.session_count` when feasible, otherwise `0`. | `String(sessionCount)`, with the existing grouped-session subtext. |
| Peak Session Power | Auto: `rec.peak_power_mw`. Single algorithm: `sched.peak_power_mw` when feasible, otherwise `0`. | `` `${peakPowerMw.toFixed(2)} mW` ``. Subtext is `` `Limit: ${powerLimitMw.toFixed(1)} mW` ``. |
| Power Headroom | Auto: `rec.power_headroom_mw`. Single algorithm: `sched.power_headroom_mw` when present, otherwise `Math.round((limit - peak) * 1000) / 1000` for a feasible run. | `` `+${powerHeadroomMw.toFixed(2)} mW` `` when the value is present. Otherwise an em dash. |
| Solver status | `rec.optimality_claim` or `sched.optimality_claim` | Rendered as text. |
| Controller allocation badges | `controller_allocation_summary` | One badge per controller. Counts come from the response. |
| Recommendation sentence | `rec.recommendation_reason`, with the comparison reason as the existing fallback | Auto mode only. |

The chart peak and chart headroom are labels inside the power timeline. They are not written back into these cards.

## 3. Before-and-after KPI comparison

The card formulas above are the same lines that rendered the values before this integration. Frontend typecheck passed after the insertion.

The browser then displayed these cards from the live recommend and optimize responses. The strings match the formatters and the scheduler fields already recorded for these power limits.

| Run | Makespan | Algorithm | Sessions | Peak | Headroom |
| --- | --- | --- | --- | --- | --- |
| Serial at 11 mW | 46.85824 ms, 0.0% vs serial | SERIAL, baseline | 24 | 4.50 mW, limit 11.0 mW | +6.50 mW |
| Auto at 11 mW | 24.33024 ms, 48.1% vs serial | CP-SAT, exact optimizer | 10 | 10.50 mW, limit 11.0 mW | +0.50 mW |
| Auto at 8 mW | 28.83584 ms, 38.5% vs serial | CP-SAT, tied-makespan subtext | 8 | 7.90 mW, limit 8.0 mW | +0.10 mW |
| Auto at 5 mW | 41.45152 ms, 11.5% vs serial | CP-SAT, tied-makespan subtext | 16 | 4.50 mW, limit 5.0 mW | +0.50 mW |
| Auto at 80 mW | 18.0224 ms, 61.5% vs serial | CP-SAT, tied-makespan subtext | 8 | 13.00 mW, limit 80.0 mW | +67.00 mW |
| Auto at 4 mW | em dash, Infeasible | None, Infeasible | 0 | em dash, limit 4.0 mW | em dash |

The header baseline stayed `46.858 ms` and `24 Isolated Sessions`.

Selecting FFD in the new comparison chart, while the 11 mW Auto result was on screen, left the KPI cards at 24.33024 ms, CP-SAT, 10 sessions, 10.50 mW, and +0.50 mW. The Gantt chart changed to the FFD sessions. The existing session heading stayed `Recommended Schedule Sessions (CP-SAT)`.

The 11 mW CP-SAT response in this session had 10 sessions and a 10.50 mW peak. A later response can have 9 sessions or a 10.80 mW peak. That difference is the existing four-worker CP-SAT search, which was not modified. The cards show the fields of the response that arrived.

## 4. API usage

No API contract, client function, or extra comparison request was added.

- Auto mode still calls `POST /api/scheduling/pmic/recommend` once. The charts read `comparison` and `recommended_schedule` from that response.
- A selected algorithm still calls `POST /api/scheduling/pmic/optimize` once. The charts read that one schedule. The comparison chart lists that algorithm only. The existing `Run Auto Comparison Matrix` button still starts Auto mode.
- Named-scenario `GET /api/scheduling/pmic/comparison` remains the preview page's request. The dashboard does not call it.

## 5. Visualization integration details

All four charts use `deriveSchedule` on the selected comparison item.

- The Gantt chart is full width. Each controller is a row. Memory bars use the session color, show `S{n}` and the memory id, and expose start, completion, duration, controller, domain, and power in the hover tooltip and the click detail panel.
- Utilization merges overlapping busy intervals. The displayed percent uses two decimal places. Busy duration plus idle duration equals the schedule length on the Serial and FFD checks.
- The power timeline is labeled modeled power, not measured silicon power. It stacks controller contributions, draws the global cap, and shows peak, headroom, and cap-sample status from the validated constant-per-memory model.
- The comparison table prints `makespan_ms`, `session_count`, `peak_power_mw`, `feasibility_status`, and `violations` from the response. Choosing a row redraws the three charts and clears the selected memory.

A new Optimize click hides the four charts immediately. They render together when that request succeeds. A failed request leaves them hidden. The existing error text is the retry signal, and clicking Optimize again is the retry.

## 6. Regression test results

Checked in the browser at `http://localhost:5188/scheduling` with the API on port 8088. `npx tsc --noEmit` completed with exit code 0.

| Check | Result |
| --- | --- |
| Serial at 11 mW | 24 unique memory bars. Session 1 starts at 0 ms. `MEM_ADC_FIFO0` completes at 2.2528 ms. Axis ends at 46.85824 ms. Utilization 30.77%, 30.77%, 11.54%, 26.92%. Peak 4.5 mW and headroom 6.5 mW match the cards. |
| Auto at 11 mW, then FFD chart selection | Comparison rows: CP-SAT 24.33024 ms / 10 / 10.5 mW; FFD 27.0336 / 12 / 10.8; LPT 25.23136 / 12 / 10.5; FF 28.83584 / 8 / 8.5; Serial 46.85824 / 24 / 4.5. FFD axis ends at 27.0336 ms. KPI cards stayed on the CP-SAT response. |
| Auto at 8 mW | Cards and CP-SAT row both show 28.83584 ms, 8 sessions, 7.9 mW. Chart cap is 8 mW and headroom is 0.1 mW. |
| Auto at 5 mW | Cards and chart peak both show 4.5 mW. Makespan 41.45152 ms, 16 sessions, 24 bars, cap 5 mW, headroom 0.5 mW. |
| Auto at 80 mW | Cards show 18.0224 ms, 8 sessions, 13.00 mW, +67.00 mW. Timeline includes 18.0224 ms. LPT row peak is 12.4 mW, which stays in the comparison table and does not replace the KPI card. |
| Auto at 4 mW | Existing infeasible banner names `MEM_SRAM_B0` at 4.50 mW. KPI cards stay on the em dash / None / 0 display. Charts show the empty-interval messages and INFEASIBLE rows. |
| Scenario switch | Starting 8 mW, 5 mW, and 80 mW Auto runs removed the memory bars immediately. The previous KPI cards stayed until the new response, which is the existing update behavior. |
| Algorithm switch inside the charts | FFD replaced the bars and left the KPI cards and the CP-SAT session heading unchanged. |
| Failed request and retry | The next recommend call was forced to fail once. The error `Diagnostic schedule request failure` appeared, the charts stayed hidden, and the previous infeasible cards remained. The following Optimize click restored the charts and cleared the error. |
| Session drilldown | Opening a session card at 80 mW showed `Session 2 Detailed Resource Breakdown`. The 18.0224 ms and 13.00 mW cards remained. |
| Preview route | `/scheduling-visualization-preview` still renders Scheduling Visualization Lab. The sidebar is still Overview, Power-Aware Scheduling, and Fault Analysis. |

## 7. Existing functionality verification

These behaviors were exercised and left on their existing code paths:

- Power input, reference rows, algorithm radios, and Optimize.
- Auto recommend versus a single selected algorithm.
- Infeasible banner and the existing infeasible KPI display.
- Session cards and the session resource drilldown.
- Existing comparison matrix and its View controls.
- Recommendation sentence and tied-makespan subtext.
- Serial baseline in the page header.

CP-SAT worker count, seed, objective, and constraints were not edited.

## 8. Remaining limitations

- While a new Optimize request is running, the previous KPI cards and session cards stay visible. The new charts do not. Replacing the cards immediately would change the existing KPI update behavior, so that was not done.
- Two overlapping Optimize clicks still resolve by whichever response finishes last. Guarding that race would change which response is allowed to update the KPI cards, so the existing completion order was kept for the cards and the charts together.
- A reference-row click still only fills the power input. It does not fetch a schedule. Charts clear when Optimize starts.
- A single-algorithm run does not fetch the other four algorithms. The existing Auto action remains the way to load all five.
- CP-SAT can return different valid packings for the same power limit. The charts follow the packing in the response.
- On an infeasible row, the comparison chart can show the same sentence from `violations` and from `rejection_reason`. That display belongs to the validated lab table and was not given a separate formatter.
- The existing session cards still title a session as `session_index + 1`. The charts use the session index returned by the scheduler. The card title was not changed.
- Dashboard presets are global power limits. They do not load the named domain-capped scenarios `core_throttled_5mw` and `core_throttled_4mw`. Those scenarios remain available on the preview page.
