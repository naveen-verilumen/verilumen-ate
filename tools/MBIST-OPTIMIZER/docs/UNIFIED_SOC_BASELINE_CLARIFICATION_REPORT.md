# Unified SoC Baseline Clarification

This report records how the Unified SoC Platform now keeps two different time references separate. Both numbers come from the current March SS workload on all 24 PMIC-7A memories. They are modeled estimates, not measured tester times.

## Files changed

- `backend/app/services/soc_optimizer/engine.py`
- `backend/app/schemas/unified_soc.py`
- `backend/app/api/unified_soc.py`
- `backend/tests/test_unified_soc_optimization.py`
- `frontend/src/types/unifiedSoc.ts`
- `frontend/src/features/unified_soc/UnifiedSoCDashboard.tsx`
- `frontend/src/features/unified_soc/components/SoCBaselineStrip.tsx`
- `frontend/src/features/unified_soc/components/SoCKpiGrid.tsx`
- `frontend/src/features/unified_soc/components/SoCParetoBubbleChart.tsx`

The six preset definitions, CP-SAT scheduler, grouping, power caps, March policies, timing formulas, catalog, area formulas, and recommendation logic were not changed.

## Source of each baseline

**Sequential March SS Baseline** is `serial_execution_time_ms` on the evaluated Standard configuration. That field is the sum of the 24 March SS durations produced by the existing March adapter for the conservative policy and hypothesis B. The dashboard does not store `46.85824` as its own number. Under the current catalog that sum is `46.85824 ms`.

**Standard Scheduled Baseline** is `concurrent_makespan_ms` on that same evaluated Standard configuration, and only when the result is feasible and the makespan is present. The comparison response publishes it as `model_baseline_makespan_ms`. Under the current nominal 80 mW scenario that evaluated makespan is `18.02240 ms`, with 4 controllers and 8 sessions. The preset field `expected_makespan_ms` remains an annotation on the preset definition. Runtime comparisons do not read it.

The Standard request is recognized by its scenario: grouping `PMIC_GRP_K4_211_003`, conservative March policy, hypothesis B, `nominal_unconstrained`, CP-SAT, and no custom March, controller, or power overrides.

## Changes to baseline data flow

Previously `SoCOptimizationEngine` stored `model_baseline_makespan_ms = 18.02240` and the comparison schema defaulted to the same number. Speedup and makespan deltas used that stored value even when it was not the result just returned by the solver.

A single configuration evaluation no longer computes a speedup. After `compare_configurations` evaluates its requests, it finds the Standard request and copies:

- `model_baseline_makespan_ms` from that result's `concurrent_makespan_ms` when the result is feasible
- `sequential_march_ss_baseline_ms` from that result's `serial_execution_time_ms`

If the Standard request is missing, infeasible, or has no makespan, `model_baseline_makespan_ms` is null. Speedup and makespan deltas are then null as well. There is no stored-makespan fallback. The schema default is null, so an omitted field cannot reappear as `18.02240`.

The sequential sum can still be shown when scheduling fails, because the March adapter calculates it before the solver. If the Standard request itself is absent, both fields are null and the dashboard shows a review state.

`reference_baseline_makespan_ms` (`14.41792 ms`) is unchanged. It is the largest single-controller workload, not either of the two baselines on the dashboard.

## Time Saved calculation

The Time Saved KPI uses only the scheduled baseline:

```
(Standard Scheduled Baseline - selected configuration time) / Standard Scheduled Baseline × 100
```

The selected time is that configuration's `concurrent_makespan_ms`. The sequential sum is not the denominator. On the loaded Standard card this is `0.0%` against `18.02240 ms`. The comparison response stores the same ratio, rounded to two decimals, on each configuration after the Standard result is known.

## Graph reference verification

The Testing Time vs. Area reference line reads `comparisonData.model_baseline_makespan_ms`. That is the same field as the Standard Scheduled Baseline card. If the field is null, the line is not drawn. The six plotted points still come from the six evaluated configuration results.

## Test results

Targeted pytest, from `backend`:

`test_scheduled_baseline_has_no_stored_fallback`, `test_03_integrated_model_baseline_reproduction`, `test_14_compare_configurations_tradeoffs`, `test_20_power_headroom_and_speedup_mathematical_precision`

Result: 4 passed in 34.58s.

`test_03` still checks that the Standard evaluation makespan is approximately `18.02240 ms`, with 8 sessions and a synchronization gap of `3.60448 ms`. It no longer treats a stored constant as the speedup source. `test_14` checks that the comparison baseline equals the evaluated Standard makespan and that the sequential field equals that configuration's serial sum, approximately `46.85824 ms`. The no-fallback test checks that an infeasible or non-Standard result does not produce a scheduled baseline, and that a null baseline does not produce a speedup.

Frontend production build (`tsc --noEmit && vite build`) completed successfully after the display change.

The loaded dashboard at `http://localhost:5188/soc-optimization` showed:

- Sequential March SS Baseline: `46.85824 ms`
- Standard Scheduled Baseline: `18.02240 ms`, with 4 controllers and 8 sessions
- Time Saved for Standard: `0.0%` versus `18.02240 ms`
- The six configuration cards at their existing times: `18.0224 ms`, `16.05632 ms`, `10.89536 ms`, `2.4576 ms`, `28.83584 ms`, and `28.83584 ms`

## Remaining limitations

These times are calculated from the synthetic PMIC timing model and the CP-SAT schedule. They are not physical ATE measurements.

The sequential baseline is taken from the Standard evaluation's March SS serial sum. A comparison that does not include the Standard request cannot show either baseline.

A lone `/evaluate` call does not invent a speedup. Time Saved on the dashboard is computed when the comparison payload contains a valid Standard scheduled makespan.

The preset catalog still records `expected_makespan_ms = 18.02240` as the expected reproduction value. That annotation is not the dashboard reference.

Other pages still have their own serial-baseline labels. This change is limited to the Unified SoC comparison path.
