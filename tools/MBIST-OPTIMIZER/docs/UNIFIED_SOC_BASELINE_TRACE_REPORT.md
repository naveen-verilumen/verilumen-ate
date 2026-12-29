# Unified SoC Baseline Trace

Read-only trace of the Standard testing time `18.0224 ms` and the inventory March SS sum `46.858 ms`. No formulas, configurations, datasets, or displays were changed.

## 1. Origin of 18.0224 ms

`18.0224 ms` is `18.02240 ms` after the shared display formatter removes the trailing zero.

It is the concurrent makespan of one modeled schedule:

- All 24 PMIC-7A memories.
- March SS on every memory (22 operations per address).
- Two background passes.
- Four controllers, grouping `PMIC_GRP_K4_211_003`, quota `(2, 1, 1)`.
- CP-SAT, reported optimal.
- Nominal power scenario: 80.0 mW global, domain caps 50.0 / 25.0 / 35.0 mW, one memory per controller in a session.
- Eight sessions. The makespan is the sum of those session durations. A session lasts as long as its slowest memory.

It is not a stored catalog field, not the sum of the 24 memory times, and not a measured tester result. The engine also stores `18.02240` as a named constant. That constant is the speedup denominator and the graph’s reference line. The Standard card shows the solver’s own makespan. Existing tests require those two numbers to match.

### Display path

1. `SoCPresetsBar.tsx` labels preset `PRESET_BASELINE_SS_K4` as **Standard**.
2. The preset request is in `backend/app/services/soc_optimizer/presets.py`: name `Integrated Model Baseline (March SS, K=4)`, policy `CONSERVATIVE`, hypothesis B, grouping `PMIC_GRP_K4_211_003`, algorithm `cpsat`, scenario `nominal_unconstrained`. `expected_makespan_ms` is `18.02240`. The card does not display that expected field.
3. `UnifiedSoCDashboard.tsx` calls `POST /api/soc-optimization/compare` with an empty body.
4. `compare_configurations` in `backend/app/services/soc_optimizer/engine.py` evaluates every preset through `evaluate_configuration`.
5. The Standard card matches the evaluated row whose `config_name` is the preset name and displays `concurrent_makespan_ms`.
6. `formatDuration` prints that value as `18.0224 ms`.

### Functions that produce the number

| Step | Location | What it does |
| --- | --- | --- |
| Per-memory time | `MarchAdapter.resolve_march_durations` in `adapters.py` | Conservative policy selects the eligible algorithm with the most operations. Only March SS covers the requested seven theoretical classes, so every memory is March SS. |
| Cycle formula | `calculate_cycles` / `calculate_time_ms` in `timing_calculator.py` | `ops × words × 2 backgrounds × test_ports`, then `cycles / (clock_MHz × 1000)`, rounded to 5 decimals. |
| Grouping | `GroupingAdapter.resolve_grouping` | Loads candidate `PMIC_GRP_K4_211_003` from the Technique 4 enumeration. The id means K=4, quota `(2, 1, 1)`, enumeration index 003. |
| Schedule | `run_cpsat_schedule` in `pmic_engine.py` | Minimizes the sum of session durations. Each session duration is the longest selected memory. The returned makespan is `sum(session.duration_us) / 1000`. The constant `FEASIBLE_SYNCHRONIZED_OPTIMAL_MS` is not written into that result. |
| Rounding | `evaluate_configuration` | `concurrent_makespan_ms = round(sched_res.total_makespan_ms, 5)`. |
| Named baseline | `SoCOptimizationEngine.__init__` and `SoCComparisonResponse.model_baseline_makespan_ms` | Both set `18.02240`. Speedup is `(18.02240 − makespan) / 18.02240`. |

`test_03_integrated_model_baseline_reproduction` requires this request to return `18.02240` ms, status `OPTIMAL`, 8 sessions, area proxy `7363.20` µm², and a synchronization gap of `3.60448` ms.

### Why the arithmetic is 18.02240

Each Core SRAM March SS time is `3.60448` ms:

`22 × 2048 × 2 × 1 / 25 / 1000 = 3.60448`.

The same value is stored on each `MEM_SRAM_B*` row in `data/PMIC Dataset/generated/memory_catalog.csv`.

Quota `(2, 1, 1)` puts the eight identical Core SRAMs on two controllers, four each. Four times `3.60448` is `14.41792` ms. That is `bottleneck_controller_workload_ms` and the separate project-reference lower bound. It assumes the four memories on the busiest controller run one after another and that other controllers can overlap them with no extra wait.

The CP-SAT schedule cannot finish in that lower bound. Its makespan is one Core SRAM duration longer:

`14.41792 + 3.60448 = 18.02240`.

The recorded gap is exactly that extra `3.60448` ms. The single AON controller and the single IO controller each hold eight memories, so the schedule needs at least eight sessions. This investigation did not re-run CP-SAT, so the memory membership of each of those eight sessions is not listed here. The makespan identity and the eight-session count are already asserted by the existing test.

The power cap is present, but the scenario text says controller exclusivity is the binding constraint at 80.0 mW. Core SRAM power is 4.5 mW, so several Core memories can share the 80.0 mW cap. They still cannot share one controller in one session.

## 2. Standard workload

| Item | Standard |
| --- | --- |
| Memories | All 24 catalog memories. `MarchAdapter` iterates `self._catalog_adapter.memories`. |
| Algorithm | March SS on every memory. |
| Timing hypothesis | B: two backgrounds. |
| Controllers | 4. |
| Grouping | `PMIC_GRP_K4_211_003`, quota `(2 core, 1 AON, 1 IO)`. |
| Power | 80.0 mW global; VDD_CORE 50.0, VDD_AON 25.0, VDD_IO_ANA 35.0. |
| Execution | Parallel within a session, sessions in sequence. Not one-memory-after-another. |
| Source of the displayed time | Solver output. A matching constant is kept for the reference line and the Time Saved denominator. |
| Nature | Synthetic modeled schedule. `SILICON_DISCLAIMER` in `pmic_engine.py` says it is not a physical ATE measurement. Fault coverage used to choose March SS is the theoretical PMIC table, not the one-bit simulator. |

## 3. The other five configuration times

All six presets are evaluated by the same `evaluate_configuration` path. Each one walks the same 24-memory catalog. None of them reads a stored makespan into the card. `expected_makespan_ms` is `18.02240` only on Standard and `null` on the others.

The displayed time is always that configuration’s CP-SAT `concurrent_makespan_ms`, using hypothesis B.

| Card | Preset | March policy | What the policy selects | Grouping | Power scenario |
| --- | --- | --- | --- | --- | --- |
| Standard | `PRESET_BASELINE_SS_K4` | Conservative | March SS on all 24 | K=4 `PMIC_GRP_K4_211_003` | 80.0 mW nominal |
| Balanced | `PRESET_BALANCED_K4` | Balanced | March SS on Core SRAM; March C− on the other memories, because peripherals request only the five static classes and March C− is the shortest eligible algorithm | Same K=4 grouping | 80.0 mW nominal |
| Faster Testing | `PRESET_SPEED_PARETO_K6` | Balanced | Same March mix as Balanced | K=6 `PMIC_GRP_K6_411_031` | 80.0 mW nominal |
| Maximum Speed | `PRESET_MAX_PARALLEL_K7` | Time-optimized | MATS+ on all 24, because only SAF is requested and MATS+ has 5 operations | K=7 `PMIC_GRP_K7_412_072` | 80.0 mW nominal |
| Power Saving | `PRESET_LOW_POWER_THROTTLED` | Conservative | March SS on all 24 | Same K=4 grouping as Standard | 8.0 mW strict scenario |
| Minimum Area | `PRESET_AREA_MINIMIZED_K3` | Conservative | March SS on all 24 | K=3 `PMIC_GRP_K3_111_001` | 80.0 mW nominal |

They include the same 24 memories. They are not the same test workload. Balanced and Faster Testing shorten the peripheral March sequences. Maximum Speed shortens every memory to MATS+. Power Saving keeps Standard’s March SS times but tightens the power cap, so fewer memories can share a session. Minimum Area keeps March SS but uses three controllers, so less overlap is possible.

A shorter bar is a different modeled schedule of the same memory list. It is not evidence that the same March SS test finished sooner.

## 4. Origin of 46.858 ms

`46.858 ms` is the three-decimal display of `46.85824` ms.

Unrounded value:

`sum(memory_catalog.csv march_ss_time_us) / 1000 = 46.85824`.

`PMICOverviewService.build_overview` computes that sum and publishes it as `inventory-serial-march`, rounded to 3 decimals. The service description says it is every PMIC-7A memory, one after another, with no concurrency. The per-memory `march_ss_time_us` values are the stored March SS hypothesis-B times. Their total matches the formula sum:

| Group | Count | One memory | Group sum |
| --- | --- | --- | --- |
| Core SRAM, 2048×32, 25 MHz, 1 test port | 8 | 3.60448 ms | 28.83584 ms |
| Sequencer, 512×32, 25 MHz, 1 test port | 4 | 0.90112 ms | 3.60448 ms |
| Trim RF, 256×16, 25 MHz, 1 test port | 4 | 0.45056 ms | 1.80224 ms |
| ADC FIFO, 512×16, 20 MHz, 2 test ports | 4 | 2.2528 ms | 9.0112 ms |
| Comm Buffer, 256×32, 25 MHz, 2 test ports | 4 | 0.90112 ms | 3.60448 ms |
| Total | 24 | | 46.85824 ms |

The same `46.85824` is stored as `THEORETICAL_SERIAL_BASELINE_MS` in `pmic_engine.py` and `SERIAL_BASELINE_MS` in `pmic_controller_grouping.py`. The scheduling page and the overview insight also contain the display literal `46.858`.

Standard’s evaluation computes this sum again as `serial_execution_time_ms` from the freshly calculated March SS durations. The card does not show that field. It shows the concurrent makespan.

## 5. Are the two baselines the same workload?

They use the same 24 memories and, for Standard only, the same March SS hypothesis-B duration of each memory.

They do not use the same execution model.

| | 18.02240 ms | 46.85824 ms |
| --- | --- | --- |
| Question it answers | How long is the packed CP-SAT schedule? | How long is the sum of the 24 March SS times? |
| Sessions | 8 concurrent sessions | 24 isolated memories, no schedule |
| Controllers | 4, with exclusivity | Not applied |
| Power cap | 80.0 mW and domain caps | Not applied |
| Algorithm | March SS | March SS |
| Shown on | Standard card, Time Saved baseline, graph reference line | Overview serial sum and scheduling serial reference |

`18.02240 / 46.85824` is not a measured speedup. The Standard response’s own serial field is the 46.85824 ms sum. Its displayed testing time is the packed schedule of those same durations.

The other five cards should not be compared with 46.85824 ms as if they ran March SS. Only Standard, Power Saving, and Minimum Area keep March SS on all 24 memories. Balanced, Faster Testing, and Maximum Speed change the operation count.

## 6. Which baseline to retain

Keep both, for different sentences.

- Keep `18.02240` ms as the Unified SoC reference. Time Saved and the graph reference line are defined against the synchronized Standard schedule. Replacing it with `46.858` ms would make every packed schedule look faster for a reason that is only the removal of sequential execution, including Standard itself.
- Keep `46.858` ms as the inventory serial sum. It is the sum of the stored March SS times and is the serial field inside the Standard evaluation.
- Do not treat the hardcoded `18.02240` as a substitute for the solver. The card already uses the solver. The constant is valid only while this Standard request still solves to that makespan, which the existing reproduction test checks.

## 7. Unresolved points

- This trace did not re-execute CP-SAT, so the eight session memberships are not reproduced here. The makespan, session count, and `3.60448` ms gap are taken from `test_03_integrated_model_baseline_reproduction` and from the duration arithmetic above.
- The graph reference line and the Time Saved sentence read `model_baseline_makespan_ms`. That field is assigned `18.02240` in the engine and the schema. It is not copied from the Standard row after the solve. If a future solver result moved, the card and the reference line could diverge.
- Grouping index `003` is the fourth enumerated `(2, 1, 1)` candidate. Its controller membership is produced by `enumerate_candidate_groupings`, not written out as a static memory list in the preset file.
- March eligibility here is the theoretical `ALGORITHM_FAULT_COVERAGE` table. It is not a result of the one-bit fault simulator.
