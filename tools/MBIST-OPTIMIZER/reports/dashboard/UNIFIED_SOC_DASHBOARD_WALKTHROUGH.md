# Unified SoC dashboard walkthrough

Inspection only. No source file, API, scenario, or calculation was changed. The walkthrough is taken from the components that render `/soc-optimization`. No browser pass was run for this report.

The screen is the sidebar item “Unified SoC Platform”. It is not the Technique 1, March, Fault Occurrence, Defect Risk, or Repair page. Those pages stay independently reachable.

## 1. Component hierarchy

```text
App
  AppLayout                         frontend/src/layouts/AppLayout.tsx
    Route /soc-optimization         frontend/src/App.tsx
      UnifiedSoCPage                frontend/src/pages/UnifiedSoCPage.tsx
        UnifiedSoCDashboard         frontend/src/features/unified_soc/UnifiedSoCDashboard.tsx
          header                    static title, Stage 15 badge, refresh button
          error banner              shown only after a failed request
          SoCGovernanceBanner       components/SoCGovernanceBanner.tsx
          SoCPresetsBar             components/SoCPresetsBar.tsx
            SoCConfigurationModal   components/SoCConfigurationModal.tsx
          SoCKpiGrid                components/SoCKpiGrid.tsx
          SoCParetoBubbleChart      components/SoCParetoBubbleChart.tsx
          SoCScheduleGantt          components/SoCScheduleGantt.tsx
          SoCTradeoffMatrix         components/SoCTradeoffMatrix.tsx
```

Data client: `frontend/src/services/unifiedSocApi.ts`. Types: `frontend/src/types/unifiedSoc.ts`.

On first load the page calls, in parallel:

| Call | Endpoint | Fills |
| --- | --- | --- |
| `fetchPresets` | `GET /api/soc-optimization/presets` | Six scenario cards |
| `fetchGovernanceContext` | `GET /api/soc-optimization/governance-context` | Protocol counts on the banner |
| `fetchPareto` | `GET /api/soc-optimization/pareto` | Bubble chart |
| `compareConfigurations({})` | `POST /api/soc-optimization/compare` | KPI selection, Gantt, tradeoff table |

The selected KPI row starts as the comparison row whose role is `INTEGRATED_MODEL_BASELINE`. Choosing a preset calls `POST /api/soc-optimization/evaluate` and replaces the KPI row and the Gantt. Choosing a Pareto point or a table row only switches the already loaded configuration. A custom scenario calls `evaluate`, then `compare` again with that request appended.

Static text includes the page title, the Stage 15 badge, the subtitle, the governance refusal sentence, the prevalence figure `378.37/M`, the speedup card’s `18.0224 ms`, the Gantt badges “24/24 Memories Covered”, “Controller Exclusivity”, and “Power Enforced”, and the custom-scenario form options. Everything else is filled from the responses above.

Fields the API returns and this page does not render: `serial_execution_time_ms`, `hpwl_mm`, `quota_tuple`, `algorithm_selection_counts`, `governance_safety_caveat`, `disclosures`, `technique3_refusal_guard_active`, `configured_timeout_s`, `fallback_used`, the full `validation` object, `reference_baseline_makespan_ms`, governance `safety_policy_summary`, calibrator fits, locked cutoffs, and the Pareto `summary` object. Infeasible Pareto candidates are returned and are not drawn.

## 2. Page walkthrough

The order below is the order on the page.

### A. Header

The header is the title “Unified SoC MBIST Optimization Platform”, a “Stage 15” badge, the sentence naming T1 through T4, and “Refresh Platform Data”.

It tells the reader which product surface this is and reloads presets, governance, Pareto, and the comparison. The sidebar already names the page. “Stage 15” is an internal build label. The subtitle repeats the four technique names that the sections below already exercise.

An engineer needs a title and a way to reload. The stage badge and the long subtitle do not change a decision.

The same technique names appear in the sidebar and again in the custom-scenario form. Refresh is the only control that is not repeated.

Retain the title and the refresh button. Shorten the subtitle. The stage badge can leave the overview.

### B. Governance banner

The banner says Technique 3 offline governance is active, the refusal guard is locked with HTTP 403, production optimization and test skipping are refused, low-risk prevalence is 378.37 per million, and March results are theoretical models without silicon qualification. On the right it shows fold count, nested partition count, base-fit count, and eligible-record count from `SoCGovernanceContextResponse`.

This is the safety boundary for the whole page. The refusal and the theoretical-March sentence are essential on the overview. The fold, partition, fit, and eligible-record counts explain how the offline study was built. They do not change the schedule the user is looking at. The prevalence figure is essential as a warning, and it is typed into the component rather than read from `modeled_population_prevalence_dppm`.

The Defect Risk page at `/risk` is the full governance workspace. This banner is a summary of that restriction, not a second copy of the protocol.

Retain the refusal, the ban on test skipping, the prevalence warning, and the theoretical-March sentence. Move the protocol counts into a collapsed detail. Do not soften the refusal language. A later edit should display the prevalence from the response instead of a fixed string, after checking that the field is the same quantity.

### C. Architectural scenario cards

Six cards come from `PRESETS_CATALOG`:

| Preset | Card label | Category shown | Area on the card |
| --- | --- | --- | --- |
| `PRESET_BASELINE_SS_K4` | Baseline (March SS, K=4, 80mW) | Model Baseline | 7,363.2 µm² |
| `PRESET_BALANCED_K4` | Balanced Candidate (K=4) | PARETO CANDIDATE | 7,363.2 µm² |
| `PRESET_SPEED_PARETO_K6` | High Throughput (K=6 Pareto) | PARETO CANDIDATE | 9,747.2 µm² |
| `PRESET_MAX_PARALLEL_K7` | Max Parallel (K=7 Pareto, Time-Opt) | PARETO CANDIDATE | 10,939.2 µm² |
| `PRESET_LOW_POWER_THROTTLED` | Low Power Throttled (Strict 8mW) | STRESS TEST | 7,363.2 µm² |
| `PRESET_AREA_MINIMIZED_K3` | Area Minimized (K=3) | PARETO CANDIDATE | 6,155.2 µm² |

Each card also clamps the label to one line and the description to two lines. The descriptions name March policy, grouping id, power cap, and, for the baseline, the 18.02240 ms makespan. The response also carries `expected_fault_coverage_level` and, for the baseline, `expected_makespan_ms`. The card shows neither. The category badge replaces only the first underscore, so a two-word category can still contain an underscore. A check mark marks the selected card. “Configure Custom Scenario” opens the modal.

These six points are the designed corners of the tradeoff: baseline, balanced March, more controllers, maximum parallelism, a strict power cap, and minimum area. All six belong on the main screen. The clamp hides the distinguishing words. The badge “6 Presets” repeats the number of cards. Area is useful and is also on the KPI card and in the table after a selection.

Retain all six cards and the custom-scenario button. Show the full label, drop the clamped paragraph or replace it with one unclamped line of policy and power, and show the expected theoretical class level that the preset already returns. Do not change the preset definitions.

The modal is not on the first screen. It sets March policy, timing hypothesis, grouping candidate, scheduler, power scenario, an optional cap, solver timeout, and an FFD fallback, then evaluates. It is the only place those controls exist. Keep it. Its March options say “7 classes”, “5 classes”, and “1-2 classes”. Those counts are the theoretical matrix, and the modal does not say “theoretical” in the option text. A later label pass should add that word. Do not change the option values.

### D. KPI cards

The six cards read the selected `SoCConfigurationResponse`.

**Concurrent makespan.** Feasible schedules show `concurrent_makespan_ms`. Infeasible schedules show “INFEASIBLE”. Under it: bottleneck workload and sync gap. The footer shows solver status and runtime. This is the primary test-time result. The Gantt header repeats the same makespan. Solver runtime is diagnostic, not a schedule result. Keep the makespan, bottleneck, and infeasible state. The solver footer can move to the Gantt or the collapsed detail.

**Speedup vs baseline.** `speedup_vs_baseline_pct` against a fixed line “Model Base: 18.0224 ms”, plus a status word (Throughput Gain, Baseline, Throttled, Infeasible) and a session count. The comparison response already carries `model_baseline_makespan_ms`. The card does not read it. The word “speedup” sits beside a value that already says percent. Session count is repeated on the Gantt title. Keep the percent and name the baseline. Drop the status adjective and the hardcoded baseline once the response field is shown. Do not present the percent as measured tester time.

**Area proxy.** `total_area_proxy_um2`, overhead versus baseline, and `K`. The footer is `area_disclosure_tag`, truncated. Preset cards and the tradeoff table show the same area. The overhead and controller count are the part the other surfaces do not put next to the selected scenario. Keep the number, the overhead, and K. Keep the disclosure available on hover or in one footnote, not clipped inside a six-column card.

**Peak test power.** `peak_power_mw` plus VDD_CORE, VDD_AON, and VDD_IO_ANA peaks. This is the only place the three domains are split out. The tradeoff table shows only the total. Keep the card. The domain lines are useful and are not redundant.

**Power headroom.** Headroom, scenario cap, and utilization. Utilization is computed in the browser as peak divided by cap. The footer repeats the cap and the headroom already shown above. Keep the headroom and the cap. Remove the footer. Label the utilization as calculated from those two response fields.

**Theoretical fault coverage.** Class count, the classification with the word “Theoretical” kept, dropped classes, and `march_qualification_status` in a truncated footer. The Pareto legend and the tradeoff “Fault Classes” column repeat the count. The distinction from silicon-qualified detection is required. Keep the card and the word “Theoretical”. Show dropped classes without clipping. The qualification string can sit in the detail disclosure.

### E. Content below the first viewport

**Pareto chart.** Plots Pareto candidates, non-Pareto candidates, and reference benchmarks that have a makespan. Axes are fixed: makespan 0–50 ms, area 4,000–33,000 µm². Bubble size follows the theoretical class count. A hover tooltip shows makespan, area, class list, and dropped classes. The tooltip calls the area a “Silicon Area Proxy”. The footer repeats that the classes are theoretical and not silicon-qualified. Clicking a point selects it for the KPI row and the Gantt.

The chart is the only view of the shape of the tradeoff, including reference points that are not the six presets. The table below is the precise numeric comparison of the six presets. Both are useful. The footer repeats the banner and the KPI title. “Silicon Area Proxy” overstates the area model. Infeasible candidates are omitted from the plot with no note.

Keep the chart and the click-to-select behavior. Shorten the legend labels. Delete the footer sentence if the KPI title and the governance banner already say the coverage is theoretical. Rename the tooltip area label to “Area proxy”. Add one line when infeasible points are absent.

**Session Gantt.** One block per session: index, duration, total power, domains, a duration bar scaled to the longest session with a 15% minimum width, a power bar against the cap, and the memory ids. If the schedule is infeasible, it shows the first rejection reason. The header repeats the makespan. Three green badges are fixed strings. They are not read from `validation.complete_coverage`, `validation.controller_exclusivity_satisfied`, or `validation.global_power_satisfied`. If `global_power_cap_mw` is null, the power bar uses 80 mW.

This is the only session-level view. An engineer needs it to see which memories share a session. The makespan badge duplicates the KPI. The fixed green badges can show a pass when the validation object does not. The duration bar is relative, so a short session still looks at least 15% as long as the longest one.

Keep the session list, durations, power, domains, and memory ids. Remove the makespan badge. Drive the three badges from `validation`, or remove them until they do. State that the duration bar is relative to the longest session. Do not use 80 mW when the response has no cap.

**Tradeoff matrix.** One row per compared configuration: name, id, role, makespan, speedup versus the model baseline, area, area overhead, peak power, theoretical class count, and feasibility. A click selects that row for the KPI and Gantt. Deltas use `model_baseline_makespan_ms` and `baseline_area_proxy_um2` from the comparison response. `reference_baseline_makespan_ms` is not shown.

This is the working comparison. It repeats every KPI, which is appropriate in a table and excessive if the user must also read the same numbers in six cards and on the chart. The role badge has the same single-underscore replacement as the preset badges.

Keep the table. It is the right place for the comparison. Shorten the role text. Do not remove it in favor of the chart, because the chart hides infeasible rows and does not show power.

Nothing below the matrix is part of the page. The app footer from `AppLayout` still appears under it.

## 3. Recommendations

### Keep

| Element | Why it stays |
| --- | --- |
| Page title and refresh | Identifies the surface and reloads the four calls |
| Refusal sentence, test-skipping ban, prevalence warning, theoretical-March sentence | Safety boundary. Not duplicated as an action on this page |
| All six scenario cards and the custom-scenario action | They are the defined design points and the only way to ask for another configuration |
| Makespan, infeasible state, bottleneck | Primary schedule result |
| Speedup percent, with the baseline named from the response | Comparison against the model baseline |
| Area proxy, overhead, and K | Selected grouping result |
| Peak power and the three domain peaks | Only domain split on the page |
| Headroom and cap | Power feasibility of the selected scenario |
| Theoretical class count, level, and dropped classes | Required distinction from silicon-qualified detection |
| Pareto chart | Shape of the tradeoff, including non-preset reference points |
| Session list with memory ids | Only per-session assignment view |
| Tradeoff table | Exact comparison and row selection |
| Custom scenario modal | Only editor for policy, grouping, scheduler, cap, and timeout |

### Simplify

| Element | Change | Risk |
| --- | --- | --- |
| Subtitle | One short line, or none. The sidebar and the sections already name the techniques | Low. Static text |
| Stage 15 badge | Remove from the overview | Low. Not a data field |
| Governance protocol block | Collapse folds, partitions, base fits, and eligible-record count. Leave the refusal visible | Medium. The counts must remain reachable, not deleted |
| Prevalence figure | Read it from the governance response after confirming the field unit | Medium. A wrong field would change a safety number |
| Scenario cards | Full labels. Replace the clamped description with policy, power, and the preset’s theoretical class level. Drop the “6 Presets” badge | Low. Do not edit `presets.py` |
| Category badges | Replace every underscore, or use the short words already used for the baseline | Low |
| KPI footers | Drop repeated headroom, repeated session count, and clipped solver and qualification lines. Keep one number and one supporting line per card | Low. Values remain in the table and Gantt |
| Speedup baseline | Use `model_baseline_makespan_ms` from the comparison response instead of the fixed 18.0224 | Medium. The card must still say it is the model baseline, not a measured time |
| Pareto legend and footer | Shorter legend. Remove the footer if the banner and KPI title already say theoretical | Low. Do not drop the word “theoretical” from the KPI |
| Pareto tooltip | Say “Area proxy”, not “Silicon Area Proxy” | Low. Corrects an overclaim |
| Gantt header | Remove the makespan badge. Label the duration bar as relative to the longest session | Low |
| Gantt badges | Bind them to `validation`, or show them only when those flags are true | High if left hardcoded. They can report a pass the payload does not support |
| Power bar | If `global_power_cap_mw` is null, do not substitute 80 mW | Medium. The nominal scenario’s cap is 80 mW only when the response says so |
| Modal March options | Add “theoretical” beside the class counts | Low. Do not change the stored policy values |
| Tradeoff role text | Replace every underscore | Low |

### Remove from the overview

| Element | Why this is safe | Where the information remains |
| --- | --- | --- |
| Stage 15 badge | Internal label. No schedule meaning | This report and the component comment |
| “6 Presets” badge | The six cards are visible | The card row |
| KPI headroom footer | Repeats the headroom and the cap in the same card | The headroom value and the cap line |
| KPI “speedup” unit word | The value is already a percent | The card title |
| Pareto footer sentence | Repeats the theoretical-coverage warning | Governance banner and the KPI title |
| Gantt makespan badge | Repeats the makespan KPI | The makespan card and the table |

Do not remove the refusal banner, the theoretical-coverage label, any of the six presets, the session memory lists, or the tradeoff table.

## 4. Proposed layout

1. Title and refresh.
2. One governance line: refusal locked, test skipping refused, prevalence, theoretical March models. A disclosure holds the protocol counts.
3. Six scenario cards in one row on a wide screen. Each card: full name, one line of policy and power, area, theoretical class level, selected mark. Custom scenario stays at the right of the heading.
4. Six KPI cards, one primary value and one supporting line each.
5. Pareto chart, with a short legend and no second disclaimer.
6. Session list for the selected scenario.
7. Tradeoff table.

The modal stays closed until requested.

## 5. Files for a later implementation

| File | What a later edit would touch |
| --- | --- |
| `frontend/src/features/unified_soc/UnifiedSoCDashboard.tsx` | Header subtitle and Stage badge |
| `frontend/src/features/unified_soc/components/SoCGovernanceBanner.tsx` | Collapse protocol counts. Bind prevalence |
| `frontend/src/features/unified_soc/components/SoCPresetsBar.tsx` | Card text, clamp, badge |
| `frontend/src/features/unified_soc/components/SoCKpiGrid.tsx` | Footers, hardcoded baseline, utilization label |
| `frontend/src/features/unified_soc/components/SoCParetoBubbleChart.tsx` | Legend, footer, tooltip wording, omitted infeasible note |
| `frontend/src/features/unified_soc/components/SoCScheduleGantt.tsx` | Badges, makespan badge, cap fallback, bar caption |
| `frontend/src/features/unified_soc/components/SoCTradeoffMatrix.tsx` | Role text |
| `frontend/src/features/unified_soc/components/SoCConfigurationModal.tsx` | “Theoretical” on the March option labels |

No backend file is required for the text and layout changes. Binding prevalence and the speedup baseline uses fields the responses already have. Binding the Gantt badges uses `validation` on the configuration response.

Do not change `backend/app/services/soc_optimizer/presets.py`, the SoC engine, the adapters, or the schemas for this refinement.

## 6. Risks and dependencies

- The refusal text and the theoretical-March sentence must stay visible without opening a disclosure.
- `378.37/M` is hardcoded. Replacing it depends on confirming which governance field is that same quantity.
- `18.0224 ms` is hardcoded. The comparison payload’s `model_baseline_makespan_ms` is the matching source. The card must still say model baseline.
- The Gantt pass badges are not evidence. Wiring them to `validation` can turn a badge from green to a real failure. That is the point of the change, and it should be checked against a feasible and an infeasible selection.
- The power bar’s 80 mW fallback can draw a cap the selected scenario does not have.
- Preset descriptions mention makespan and grouping ids. Showing a shorter line must not be treated as a new scenario definition.
- Pareto click and table click both set the selected configuration. A layout change must keep both selections writing the same KPI and Gantt state.
- Custom evaluate refreshes the comparison and can add a row. The table must still accept that row.
- Infeasible Pareto points are already absent from the chart. A note should say so, without implying those points were feasible.

## 7. Highest-priority refinements

1. Keep the refusal and the theoretical-coverage wording on the open page, and move the fold and partition counts into a disclosure.
2. Stop clamping scenario names. Show policy, power, area, and the preset’s theoretical class level instead of a two-line description.
3. Remove repeated KPI footers, the hardcoded 18.0224 ms line, and the repeated makespan badge.
4. Stop rendering fixed green Gantt badges. Use `validation`, or omit the badges.
5. Change “Silicon Area Proxy” to “Area proxy”, and do not add another theoretical-coverage paragraph under the chart.

No implementation follows this report.
