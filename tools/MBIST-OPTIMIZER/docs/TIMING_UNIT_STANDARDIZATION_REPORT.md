# Timing Unit Standardization Report

Displayed durations now use milliseconds. The shared formatter converts a stored value once from its source unit. Timing formulas, schedulers, March sequences, fault simulation, recommendation logic, stored datasets, and API payloads were not changed. Power, area, and clock frequency were not changed.

## Shared formatter

`frontend/src/utils/formatDuration.ts`

`formatDuration(value, unit)` accepts `ns`, `us`, `ms`, or `s`. It multiplies by `1e-6`, `1e-3`, `1`, or `1,000` respectively, then appends ` ms`. Trailing zeros are removed. A missing, blank, or non-finite value is `—`. Zero is `0 ms`.

The source unit is required on every call. A value that is already in milliseconds is passed with unit `ms`, so it is not divided again. `toMilliseconds(toMilliseconds(0.22, "us"), "ms")` remains `0.00022`.

`formatLabeledDuration` reads a unit label such as `ms` or `µs` from an API quantity. `formatStoredDuration` parses a stored millisecond string and treats `(blank)` as missing.

## Techniques covered

1. Power-Aware Test Scheduling: makespan, session duration, memory duration, serial baseline, solver runtime, chart distribution labels, and the 24-memory serial sum.
2. March Algorithm Selection: Model A execution times on the comparison, execution-time cards, and recommendation text. The unmounted timing panel and PMIC selector use the same formatter.
3. Defect Risk / Escape Prevention: die-table MBIST time. Risk-prediction charts show rates, DPPM, and calibration scores, not durations.
4. Repair Optimization: the repair view has no duration display.

Dashboard March SS cards, the March time chart, its axis and tooltips, the insight sentence, the readiness report cards, and the SoC testing-time labels, Gantt lengths, baseline text, and Pareto axis, reference line, and tooltip also use the formatter.

## Files changed

- `frontend/src/utils/formatDuration.ts`
- `frontend/tests/format-duration.test.ts`
- `frontend/tests/ts-extension-loader.mjs`
- `frontend/tests/march-timing.test.ts`
- `frontend/src/features/march_selection/MarchSelectionGuide.tsx`
- `frontend/src/features/march_selection/timingModel.ts`
- `frontend/src/features/march_selection/MarchTimingPanel.tsx`
- `frontend/src/features/march_selection/MarchPmicSelector.tsx`
- `frontend/src/features/scheduling/analytics/PMICAnalytics.tsx`
- `frontend/src/features/dashboard/OverviewCharts.tsx`
- `frontend/src/features/dashboard/OverviewDashboard.tsx`
- `frontend/src/features/dashboard/insights.ts`
- `frontend/src/features/reports/ReportsView.tsx`
- `frontend/src/features/fault_risk/ExperimentalMbistSection.tsx`
- `frontend/src/features/unified_soc/components/SoCPresetsBar.tsx`
- `frontend/src/features/unified_soc/components/SoCScheduleGantt.tsx`
- `frontend/src/features/unified_soc/components/SoCKpiGrid.tsx`
- `frontend/src/features/unified_soc/components/SoCParetoBubbleChart.tsx`
- `frontend/src/features/unified_soc/components/SoCConfigurationModal.tsx`
- `docs/TIMING_UNIT_STANDARDIZATION_REPORT.md`

## Conversion examples

| Stored value | Source unit | Display |
| --- | --- | --- |
| 1 | ns | 0.000001 ms |
| 0.05 | µs | 0.00005 ms |
| 0.22 | µs | 0.00022 ms |
| 0.44 | µs | 0.00044 ms |
| 28.16 | µs | 0.02816 ms |
| 3.175 | ms | 3.175 ms |
| 41.45152 | ms | 41.45152 ms |
| 46.858 | ms | 46.858 ms |
| 1 | s | 1,000 ms |
| 10 | s | 10,000 ms |

The default manual March configuration is 4 words, 1 bit, 1 port, and 800 MHz. Its displayed times are MATS+ `0.00005 ms`, March C− `0.0001 ms`, and March SS `0.00022 ms`. At 8 words, March SS is `0.00044 ms`. Those numbers are the existing Model A results in microseconds, converted only for display. The two-decimal rounding inside `validateTimingConfig` is unchanged.

Scheduling memory durations that arrive as microseconds are converted once. Session duration and makespan already arrive in milliseconds and are formatted with unit `ms`. The previous line that showed both milliseconds and a microsecond parenthetical now shows the millisecond duration only. Solver runtime arrives in seconds and is displayed in milliseconds.

## Validation

- `node --experimental-strip-types tests/format-duration.test.ts` passed. It checks ns, µs, ms, seconds, small values, a blank stored time, and that converting an already-millisecond value does not divide it again.
- `node --experimental-strip-types --experimental-loader ./tests/ts-extension-loader.mjs tests/march-timing.test.ts` passed. The verified example `28.16` µs displays as `0.02816 ms`.
- `npm run build` passed (`tsc --noEmit` and Vite).
- Browser check on `http://localhost:5188/march`: the three default times appeared in ms, no microsecond suffix was present, the clock still showed MHz, DRDF at 8 words recommended March SS at `0.00044 ms`, and a 16-bit width stayed on Review. A 390 px viewport did not overflow the page.
- Scheduling showed `46.858 ms` and mW, with no microsecond suffix. The overview page showed ms and no microsecond suffix.
- The full backend test suite was not run.

Comparison thresholds, chart scales, and Gantt bar widths still use the raw numbers. They are not passed through the text formatter.

## Remaining exceptions

- The custom search time-limit field in the SoC configuration dialog still accepts 1 to 60 and is submitted in seconds. Its caption remains `1 to 60 seconds` and its placeholder remains `Seconds`. Changing that number into milliseconds would change the solver request. The 10-second and 3-second preset buttons display `10,000 ms` and `3,000 ms`; their request modes are unchanged.
- `timeFormula` and the March SS qualification note in `marchGuideModel.ts` still describe the engineering quotient in microseconds. Those strings are not rendered. `execution_time_equation` from the API is also left as source text and is not shown on the current March page.
- A missing SoC testing time still reads `Not available`. A numeric testing time then goes through the shared formatter.
- Repair Optimization has no timing value to convert. Risk-prediction percentages, DPPM, and scores were left unchanged.
