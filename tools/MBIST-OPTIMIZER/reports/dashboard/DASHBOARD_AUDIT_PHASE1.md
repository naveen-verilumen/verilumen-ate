# Dashboard audit — Phase 1

Read-only audit of the MBIST-OPTIMIZER frontend, the FastAPI backend, and the four technique workflows. No application source, test, dataset, schema, route, or configuration file was changed. No backend test suite was run.

The audit distinguishes four evidence classes and does not merge them:

- Original source rows in the PMIC die datalog.
- Synthetic injected MBIST events.
- Hand-trace evidence, including the closed two-cell CFid traces.
- Simulator results, including the one-bit scenario engine and the unverified synthetic word-memory models.

## 1. Executive summary

The application is a React 18 and Vite 6 frontend talking to a FastAPI 0.1.0 backend. Navigation reaches an overview, a Unified SoC page, Technique 1 scheduling, Technique 2 overview / March / Fault Occurrence, Technique 3 defect-risk governance, a Repair page, and a readiness report.

The pages that are wired to live endpoints return data. A read-only probe of the already running backend on port 8088 returned HTTP 200 for health, overview, die occurrence, repair, readiness, risk governance, SoC presets, and March timing. Frontend `tsc --noEmit` completed with exit code 0. The Vite server on port 5188 was not running, so no browser pass was performed.

The important problems are presentation and scope, not missing routes for the pages that are on the sidebar.

- The March Selection Guide is a static client model. Its CFid text claims 440 address pairs and March SS support. The closed CFid implementation is two addresses, one bit, one port, MATS+ and March C- only.
- The Overview and the Fault Occurrence page describe the same die file with different strength. Overview says modeled ATE measurements and a silicon datalog. Fault Occurrence says synthetic modeled estimates and not measured tester data.
- March timing verifies 1,200 of 1,200 reference-inventory memories. The PMIC overview is 24 memories. The timing panel heading says 10 picked configurations; the live response contains 8.
- The Repair page is the blocked raw-inventory profile (574 memories with spares, 1,824 dies labeled unrepairable). The PMIC controller-grouping optimizer runs only inside Unified SoC.
- The SoC fault-coverage card drops the word “theoretical” from the enum while the enum values are `THEORETICAL_*`.

No Critical defect was verified. Five findings are High, six are Medium, and four are Low.

## 2. Current architecture

### Frontend

- Entry: `frontend/src/main.tsx` mounts `App`.
- Router: `frontend/src/App.tsx` with `react-router-dom` 6.28.
- Shell: `frontend/src/layouts/AppLayout.tsx`.
- HTTP helpers: `frontend/src/services/api.ts` (`getJson`, `sendJson`), `pmicApi.ts`, and `unifiedSocApi.ts`.
- Shared fetch hook: `frontend/src/hooks/useApi.ts`.
- Shared loading and error: `frontend/src/components/Status.tsx` (`QueryState`).
- Styling: Tailwind. Charts: Recharts.
- Dev server: `frontend/vite.config.ts` port 5188, proxy `/api` to `http://127.0.0.1:8088`.
- Scripts: `dev`, `build` (`tsc --noEmit && vite build`), `typecheck`.

### Backend

- Entry: `backend/app/main.py`.
- Settings: `backend/app/core/config.py`. Environment prefix `MBIST_`. Default data directory is `data/raw`. Default constraints file is `config/scheduling_constraints.json`.
- CORS allows `http://localhost:5173` and `http://127.0.0.1:5173` only.
- Dataset load errors become HTTP 503.

### How the frontend reaches the backend

The browser calls same-origin paths beginning with `/api`. Vite forwards those paths to port 8088. The frontend does not embed a backend host. A direct browser call from port 5188 to port 8088 would be outside the CORS allowlist. The proxy path does not need that allowlist.

```text
Browser
  → React routes in App.tsx
  → fetch("/api/...")
  → Vite proxy :5188
  → FastAPI :8088
  → router (dashboard, techniques, scheduling, fault-risk, risk-prediction, soc-optimization)
  → service or engine
  → CSV / JSON / in-memory model
```

### Routes

| Path | Page | Data source |
| --- | --- | --- |
| `/` | Overview | `GET /api/dashboard/overview` |
| `/soc-optimization` | Unified SoC | `/api/soc-optimization/*` |
| `/scheduling` | Technique 1 | PMIC scheduling API, plus the legacy scheduling engine when that tab is selected |
| `/technique-2` | Technique 2 overview | Static page |
| `/march` | March guide and timing | Static guide plus `GET /api/techniques/march-timing` |
| `/fault-risk` | Fault Occurrence | `GET /api/fault-risk/pmic-dies`, experimental events, experimental evidence |
| `/risk` | Technique 3 | `/api/risk-prediction/*` |
| `/repair` | Repair profile | `GET /api/techniques/repair` |
| `/reports` | Readiness | `GET /api/reports/readiness` |
| `/dataset` | Redirect to `/` | Dataset explorer is not mounted |
| `/constraints`, `/scheduling/constraints` | Redirect to `/scheduling` | Constraint API remains |
| `/experimental-march-selector`, `/scheduling/analytics` | Redirect | No separate page |

## 3. Four-technique audit

### Technique 1 — Power-aware test scheduling

`SchedulingView` renders `Technique1Analytics`. The default tab is PMIC. A second tab is labeled Legacy SoC (1,200 Memories).

The PMIC tab calls `frontend/src/services/pmicApi.ts`:

- `GET /api/scheduling/pmic/scenarios`
- `GET /api/scheduling/pmic/algorithms`
- `POST /api/scheduling/pmic/optimize`
- `GET /api/scheduling/pmic/comparison`
- `POST /api/scheduling/pmic/recommend`

Comparison status is derived in the client from solver and feasibility fields. `OPTIMAL` is reserved for CP-SAT when both solver status and feasibility status are `OPTIMAL`. Heuristic rows stay `FEASIBLE`. Session power is documented as a sum of inventory values, not measured silicon power.

The legacy tab calls `GET /api/scheduling/workspace`, `GET /api/scheduling/constraints`, and `GET /api/scheduling/schedules/{algorithm}`. Algorithms offered there are PPO V2 placement-first, First Fit Decreasing, and Longest Processing Time. Makespan is the sum of session longest March SS times. The PPO coefficient 0.100238 is described as an inference-time setting.

`ModelManagement.tsx` and `GraphSample.tsx` still contain training, promote, rollback, and graph calls. Nothing in `frontend/src` imports them. Those controls are not on the current scheduling page.

The condition “My configured constraints” still calls the saved constraint file. Its sentence says to use the Constraints section. That section now redirects to `/scheduling`, so the sentence points at a page that is gone. The constraint API itself is still registered.

### Technique 2 — March selection and fault occurrence

Three surfaces stay separate, and they should stay separate.

**March page.** `MarchView` renders `MarchSelectionGuide` and `MarchTimingPanel`. The guide does not call an API. Support text lives in `frontend/src/features/march_selection/marchGuideModel.ts`. Timing comes from `GET /api/techniques/march-timing`.

The live timing response was `rows_matched = 1200`, `rows_checked = 1200`, and 8 examples. The panel heading is hardcoded as “10 Picked Configurations”. The backend picks two rows per `mem_type` from the reference inventory (`timing.py`, `_example_frame`). The panel title “Technical Details & Reference Inventory Verification” and the “1,200 of 1,200” badge match that inventory. They do not describe the 24-memory PMIC catalog.

**Fault Occurrence.** `FaultRiskDashboard` calls `GET /api/fault-risk/pmic-dies`. The live summary was 21 MBIST-failing dies and 0 identified failing memories. Diagnosis fields are the unavailable status supplied by the API. The source notice on that response is: synthetic modeled ATE estimates, not measured tester data.

`ExperimentalMbistSection` calls:

- `GET /api/fault-risk/experimental-mbist-events`
- `GET /api/fault-risk/experimental-mbist-evidence`

The evidence section states that March rows are retrieved from existing one-bit, single-port traces and are not simulations of the 32-bit catalog memories. `FAULT_11` stays `NO_EXACT_MAPPING`. `FAULT_12` stays `UNTRACED`. The page says untraced is not a miss. That distinction is intact.

**CFid two-cell implementation.** `run_cfid_word_memory` and `apply_cfid_cells` live in `backend/app/techniques/fault_simulation/word_memory_simulator.py`. They are not exported from the package `__init__.py` and no router calls them. The March guide does not read them. The experimental evidence lookup uses the Stage 3E scenario traces, not this path. Closure status `COMPLETE_WITH_EXPLICIT_LIMITATIONS` remains limited to two addresses, one bit, one port, MATS+, and March C-.

**Other Technique 2 APIs that the current pages do not call.** These routes still exist and were not treated as broken pages:

- `GET /api/fault-risk/process-a`
- `GET /api/fault-risk/process-b`
- `GET /api/fault-risk/simulator-scope`
- `GET /api/fault-risk/dashboard`
- `/api/march-selection/pmic/*`

Unified SoC calls the PMIC March engine in process through `MarchAdapter`. It does not need the HTTP March routes for that.

The Technique 2 overview is static. It lists MATS+ 5N, March C- 10N, and March SS 22N, and it links to March and Fault Occurrence. It describes a validated fault simulator and multi-bit fail-closed behavior. It does not state that the mounted evidence lookup is the one-bit scenario engine, or that the two-cell CFid path is a separate unsupported-in-UI implementation.

### Technique 3 — Risk and escape prevention

`/risk` renders `Technique3GovernanceDashboard`. It loads governance, data quality, model health, calibration curves, cutoffs, and the refusal explanation. A probe posts to `/api/risk-prediction/train-refusal-probe`.

The live governance payload had:

- `is_production_authorized = false`
- `test_skipping_authorized = false`
- `ate_dispatch_authorized = false`
- `production_guard_status = LOCKED_EXPERIMENTAL_REFUSAL_GUARD_ACTIVE`
- Protocol name: 20-fold leave-one-lot-out

The refusal text says production optimization is refused because the labels are a synthetic proxy and are not physical silicon ground truth. The page badge says refusal guard locked and offline governance only.

There is no live escape-rate, DPPM, or test-skipping workflow on this page. The older risk profile used by Reports still says the model was not run. That profile is a different surface from the governance dashboard. The governance page does not score new dies.

### Technique 4 — Repair optimization

`/repair` calls `GET /api/techniques/repair`, which builds `build_repair_profile` from the raw dataset bundle (`memories.csv`, `die_results.csv`, `fail_events.csv`).

The live response was status `blocked`, with the summary: 574 memories have spares, 1,824 dies labeled unrepairable, mean `t_repair_ms` 64.185 ms, and no repair solution calculated. BIRA and BISR records are absent. The profile says no grouping search and no repair allocation are run.

A second Technique 4 implementation exists for Unified SoC: `PMICControllerGroupingOptimizer`, area proxy, and `GroupingAdapter` in `backend/app/services/soc_optimizer/adapters.py`. The Repair page does not call it. The sidebar label is “Repair”. The profile title is “Controller grouping and memory repair”. A reader can take the blocked page as the SoC grouping result. It is not.

## 4. Unified SoC integration audit

`UnifiedSoCDashboard` loads presets, Pareto, governance context, and a comparison, then evaluates one preset or a custom request.

| Technique | What SoC actually runs | Independent page still available |
| --- | --- | --- |
| T1 | `SchedulingAdapter` over the PMIC scheduling engine: serial, first fit, first fit decreasing, longest processing time, CP-SAT | Yes, `/scheduling` |
| T2 | `MarchAdapter` over `PMICMarchSelectionEngine`, the theoretical fault matrix, and `compute_dual_timing` | Yes, `/march` and `/fault-risk`. Those pages do not show the SoC March assignment |
| T3 | `RiskGovernanceAdapter` read-only governance and refusal context | Yes, `/risk` |
| T4 | `GroupingAdapter` over the PMIC controller-grouping optimizer and area proxy | The `/repair` page is a different, blocked inventory profile |

Shared flow inside `SoCOptimizationEngine.evaluate_configuration`:

1. Resolve per-memory March durations from the selected policy.
2. Resolve a grouping candidate and controller map.
3. Copy durations and controller IDs onto a detached inventory frame.
4. Run the selected scheduler under the selected power scenario.
5. Attach governance context. Governance does not authorize test skipping.

Baselines stored on the engine are 14.41792 ms (reference), 18.02240 ms (model), and 7,363.20 µm² (area proxy). Speedup is computed against the model baseline. The compare route documents the same baseline pair.

Six presets were returned: `PRESET_BASELINE_SS_K4`, `PRESET_BALANCED_K4`, `PRESET_SPEED_PARETO_K6`, `PRESET_MAX_PARALLEL_K7`, `PRESET_LOW_POWER_THROTTLED`, `PRESET_AREA_MINIMIZED_K3`.

`POST /api/soc-optimization/evaluate` was not called in this audit, so a fresh schedule result was not rechecked. The integration is real code, not a stub, and it uses the theoretical March matrix rather than the hand-traced one-bit simulator or the two-cell CFid engine.

Fault-coverage enums are `THEORETICAL_STATIC_AND_DYNAMIC`, `THEORETICAL_FULL_STATIC`, `THEORETICAL_MINIMAL_STATIC`, and `THEORETICAL_CUSTOM`. The KPI card title is “Fault Coverage”. The visible model level removes the `THEORETICAL_` prefix and replaces only the first underscore, so `THEORETICAL_STATIC_AND_DYNAMIC` displays as `STATIC AND_DYNAMIC`. The tooltip on the element still holds the full enum. The Pareto legend tooltips say “Covers” for those class sets. A chart footnote says the models are theoretical and without physical silicon qualification.

## 5. Frontend and UX audit

The shell is consistent: dark panel, accent links, T1 and T2 groups, and a footer on every route except `/fault-risk`. Fault Occurrence carries its own source and experimental notices, so the missing footer does not remove the local disclosure. It does remove the global sentence on that route.

Hierarchy is understandable. Overview, SoC, the two technique groups, then Defect Risk, Repair, and Reports. Empty and error states exist through `QueryState` and local error banners. Several pages wait until every request succeeds before drawing, so one failed Technique 3 call blanks the whole governance page.

Terminology that is easy to misread:

- “Fault Coverage” and “Covers” on SoC, beside a theoretical matrix.
- “validated fault simulator” on the Technique 2 overview.
- “10 Picked Configurations” beside an 8-row example list.
- “My configured constraints” and “Constraints section” after the constraints route was redirected.
- “Repair” for a blocked inventory profile, while SoC grouping is elsewhere.
- “Memory coverage” on the legacy scheduler, which counts scheduled memories, not fault coverage.
- Error text that says to start the backend on port 8000.

`OverviewDashboard` does not render `synthetic_notice`, `limitations`, or `fault_events_status`, even though the live overview payload contains them. The insight under the die-outcome chart hardcodes “ATE datalog” and “21 fails / 3,000 dies, 0.70% fail rate”. The live counts match that sentence today (21, 2,979, 0.70). The sentence will stay if the API counts change, because it is not taken from the response. The component also falls back to 21, 0.70, and 2,979 when those fields are absent. The live payload included the fields, so the fallback was not used.

Responsive behavior is present in the shell (`md:` sidebar, mobile menu) and in the main grids. It was not exercised in a browser.

## 6. Backend and API audit

Registered routers, all under `/api`:

| Router | Prefix |
| --- | --- |
| health | `/health` |
| dataset | `/dataset` |
| dashboard | `/dashboard` |
| techniques and reports | `/techniques`, `/reports/readiness` |
| scheduling constraints | `/scheduling/constraints` |
| scheduling engine | `/scheduling` |
| PMIC scheduling | `/scheduling/pmic` |
| PMIC March | `/march-selection/pmic` |
| fault risk, die occurrence, experimental events | `/fault-risk` |
| risk governance | `/risk-prediction` |
| unified SoC | `/soc-optimization` |

Frontend calls that match a registered route were found for overview, PMIC scheduling, legacy scheduling, March timing, die occurrence, experimental events and evidence, repair, readiness, risk governance, and SoC. No sidebar page calls a path that is absent from the backend.

Mismatches that were verified:

- Health reports `dataset_loaded` for `memories.csv`, `die_results.csv`, and `fail_events.csv`. Overview returns the PMIC-7A counts (24 memories, 3,000 dies). Both responses were HTTP 200 in the same process.
- Reports readiness is built from the raw bundle and the four raw profiles. Live rows: scheduling “Descriptive only — no schedule produced”; March “Coverage table only — no operation removed”; risk “Not run — labels described, model not trained”; repair “Blocked — no bitmap or repair-solution records”. That is a different readiness picture from the PMIC scheduling page and the SoC page.
- March timing checks the 1,200-row reference inventory. Overview memory count is 24.
- CORS origins are port 5173. Vite is port 5188. The proxy hides this for normal UI use.
- `QueryState` and `useApi` tell the user to start port 8000. The running API is on 8088.

Hardcoded frontend values that can drift from the API: the March guide support table, the “10 picked” heading, the overview die-outcome sentence and numeric fallbacks, the SoC baseline text in the compare docstring (18.02240 ms and 7,363.20 µm², also stored on the engine), and the PMIC reference power-cap labels in `PMICAnalytics.tsx` (80, 11, 8, 5, and 4 mW).

The two-cell CFid functions and the catalog word-memory entry point have no HTTP route. That is missing integration, not a failed call.

## 7. Data provenance and validation audit

| Surface | Live or source statement | Class |
| --- | --- | --- |
| `GET /api/health` | Raw files `memories.csv`, `die_results.csv`, `fail_events.csv` loaded | Synthetic inventory used by Reports, Repair, and the legacy scheduler |
| `GET /api/dashboard/overview` | “modeled ATE datalog measurements and verified architectural specifications”; fault status says “silicon ATE datalog”; 21 fails / 3,000 dies | PMIC die file, worded as measurement |
| `GET /api/fault-risk/pmic-dies` | “Synthetic modeled ATE estimates… not measured tester data”; 21 failing dies; 0 identified memories | Same die population, weaker and more precise wording |
| Experimental events and evidence | `SYNTHETIC_INJECTED`, `NOT_A_DETECTION_RESULT`, `UNVERIFIED_SYNTHETIC_MODEL`; lookup of one-bit traces | Injected events plus hand-trace lookup |
| March guide CFid paragraph | “440 valid ordered address pairs” and March SS “8 of 8” | Static text. It is not the closed two-cell result and it is not a Stage 3E trace |
| Two-cell CFid engine | `UNVERIFIED_SYNTHETIC_MODEL`, `model_coverage_claimed = false` | Not shown in the UI |
| March timing | 1,200 of 1,200 reference inventory rows | Reference inventory check, not a PMIC-7A catalog check and not a detection result |
| Technique 3 governance | Production, test skipping, and ATE dispatch unauthorized; refusal cites a synthetic proxy | Governance record, not an escape measurement |
| Repair profile | Formula of `t_repair_ms`; no bitmap; no allocation | Raw inventory description |
| SoC fault matrix | `THEORETICAL_*` classifications from `ALGORITHM_FAULT_COVERAGE` | Theoretical table, not the hand-traced simulator |

`det_*` flags and generator-forced March SS detection flags are not used by the audited pages as detection evidence. The experimental section keeps that boundary.

## 8. Functional issues

### F1 — March guide states a CFid scope the closed implementation does not have

- Technique: Technique 2, March Selection.
- Location: `frontend/src/features/march_selection/marchGuideModel.ts`.
- Description: The guide says the parameterized simulator tested all 440 ordered pairs and all four symbols, and that March C- and March SS detect 8 of 8 configurations. The closed word-memory CFid path supports two addresses, one bit, one port, MATS+, and March C- for the established orders. March SS is unsupported on that path. Three MATS+ orders are rejected. The guide does not call either simulator.
- Evidence: Source text in `FAULT_FAMILIES` for `CFid`. `MarchView` fetches only `/api/techniques/march-timing`. Package `__init__.py` does not export `run_cfid_word_memory`.
- Severity: High.
- Correction: Replace that paragraph with the closed scope and the Stage 3E boundary, and keep `FAULT_11` / `FAULT_12` and March SS untraced cases out of a “detected” count. Do this in a later change, not in this audit.
- Dependencies: The CFid closure report and the Stage 3E evaluation report. No change to the simulator.

### F2 — Overview and Fault Occurrence describe the die file differently

- Technique: Overview and Technique 2.
- Location: `backend/app/services/pmic_overview_service.py` (`PMIC_NOTICE`, `fault_events_status`); `backend/app/techniques/fault_risk/pmic_die_service.py` (`SOURCE_NOTICE`); `frontend/src/features/dashboard/OverviewDashboard.tsx`.
- Description: Overview says modeled ATE measurements and a silicon datalog. Fault Occurrence says synthetic modeled estimates and not measured tester data. Overview also hides the API notice and hardcodes the 21 / 0.70% sentence.
- Evidence: Live overview notice and fault status, and live die notice, both HTTP 200, both 21 failing dies.
- Severity: High.
- Correction: Use one provenance sentence on both surfaces, render the API notice and limitations on Overview, and bind the die-outcome sentence to the response fields.
- Dependencies: Agreement on the wording already used by the die service. No dataset edit.

### F3 — Repair page and SoC grouping are different engines

- Technique: Technique 4 and Unified SoC.
- Location: `backend/app/techniques/repair_optimization/profile.py`; `RepairView.tsx`; `backend/app/services/soc_optimizer/adapters.py` (`GroupingAdapter`).
- Description: `/repair` reports the raw inventory and runs no allocation. SoC runs the PMIC grouping optimizer. The sidebar does not say which one is open.
- Evidence: Live repair status `blocked` and the 574 / 1,824 summary. SoC presets load from a different router.
- Severity: High.
- Correction: Title the Repair page as the blocked inventory profile, and name the SoC grouping result as a separate PMIC model. Do not merge the two result sets.
- Dependencies: None for a label change. A later data join would need its own approval.

### F4 — March timing verifies a different inventory than the PMIC overview

- Technique: Technique 2.
- Location: `MarchTimingPanel.tsx`; `backend/app/techniques/march_selection/timing.py`.
- Description: The live check is 1,200 of 1,200 reference-inventory memories and 8 examples. The panel heading says 10 picked configurations. Overview reports 24 PMIC memories. A reader can treat the badge as verification of the PMIC catalog.
- Evidence: Live `rows_matched`, `rows_checked`, and `examples.length`. `_example_frame` takes two rows per memory type.
- Severity: High.
- Correction: Say “1,200-memory reference inventory” in the panel, and set the example heading from `examples.length`.
- Dependencies: None. Do not retarget the checker to the 24-memory catalog in this wording fix.

### F5 — SoC fault-coverage label drops “theoretical”

- Technique: Unified SoC.
- Location: `frontend/src/features/unified_soc/components/SoCKpiGrid.tsx`; `SoCParetoBubbleChart.tsx`; `backend/app/schemas/unified_soc.py`.
- Description: The card is titled “Fault Coverage”. Display text strips `THEORETICAL_` and replaces one underscore. The legend tooltips say “Covers”. The enum and the chart footnote say the classes are theoretical and not silicon-qualified. The matrix is not the hand-traced simulator.
- Evidence: Enum values and the `replace` calls. Evaluate was not re-run.
- Severity: High.
- Correction: Keep the full enum, or show “Theoretical” in the card title and the legend. Format every underscore. Do not change the matrix.
- Dependencies: None.

### F6 — Readiness report is the raw inventory, not the PMIC workflow

- Technique: Reports, all four techniques.
- Location: `backend/app/services/report_service.py`; `ReportsView.tsx`.
- Description: Readiness is built from the raw profiles. Live rows say scheduling produced no schedule, March is a coverage table, risk was not run, and repair is blocked. The PMIC scheduler, the governance dashboard, and SoC grouping are absent from that table.
- Evidence: Live `/api/reports/readiness` rows.
- Severity: Medium.
- Correction: Label the page as the raw-inventory readiness report, or add a second labeled section for the PMIC and SoC surfaces. Do not replace one with the other.
- Dependencies: F3.

### F7 — Health and Overview report different datasets

- Module: API health and dashboard.
- Location: `backend/app/api/health.py`; `backend/app/api/dashboard.py`.
- Description: Health lists the raw CSVs. Overview, with no `dataset` query, returns PMIC-7A counts. `dataset=raw` on the overview route returns the raw builder.
- Evidence: Live health files and live overview counts in one process.
- Severity: Medium.
- Correction: Name the dataset on the health payload and on the Overview header.
- Dependencies: None.

### F8 — Constraint copy refers to a removed page

- Technique: Technique 1, legacy tab.
- Location: `frontend/src/features/scheduling/analytics/ux.ts`; `App.tsx` redirects for `/constraints` and `/scheduling/constraints`.
- Description: The option “My configured constraints” says to use the Constraints section. That route redirects to scheduling. The constraint API still serves the saved file, and the legacy tab still requests it.
- Evidence: Source sentence and route table. The constraint endpoint was not mutated.
- Severity: Medium.
- Correction: Say that the option uses the saved constraint file, and remove the reference to a Constraints section.
- Dependencies: None. Do not delete the constraint API.

### F9 — Recovery text names port 8000

- Module: Shared frontend.
- Location: `frontend/src/components/Status.tsx`; `frontend/src/hooks/useApi.ts`; `frontend/vite.config.ts`; `backend/app/main.py`.
- Description: Errors tell the user to start port 8000. The dev proxy targets 8088, and the API that answered this audit is on 8088. CORS allows 5173, while Vite is 5188.
- Evidence: Source ports. Live health on 8088. Port 5188 was not accepting connections.
- Severity: Medium.
- Correction: Point the error text at the Vite app and the proxy target. Add 5188 to CORS only if the UI will call the API directly.
- Dependencies: The actual launch command used by the project. This audit did not change it.

### F10 — Dataset explorer and model management are not mounted

- Module: Dataset and Technique 1 training UI.
- Location: `frontend/src/pages/DatasetPage.tsx`; `ModelManagement.tsx`; `GraphSample.tsx`; `App.tsx`.
- Description: `/dataset` redirects home. No route imports `DatasetPage`, `ModelManagement`, or `GraphSample`. Training, promote, rollback, and graph endpoints remain on the scheduling engine.
- Evidence: Import search under `frontend/src`.
- Severity: Medium.
- Correction: Either mount them behind a clearly labeled legacy section, or leave them unmounted and stop treating them as current UI. Do not remove the APIs in a cleanup pass without a separate decision.
- Dependencies: None for a label. Training behavior is a separate approval.

### F11 — Two-cell CFid and catalog word-memory have no dashboard

- Technique: Technique 2.
- Location: `word_memory_simulator.py`; no matching router or frontend client.
- Description: The supported CFid path and the catalog word-memory path cannot be opened from the app. Experimental evidence still uses the one-bit lookup. This is missing integration. It is not a failed request, and it is not a production detection claim.
- Evidence: Frontend search found no `run_cfid` client. Routers do not reference the word-memory module.
- Severity: Medium.
- Correction: Leave it unwired until a separate API approval. Do not present the March guide text as that implementation.
- Dependencies: F1. The closure report already lists API and dashboard work as future work.

### F12 — Unused Technique 2 HTTP routes

- Technique: Technique 2.
- Location: `backend/app/api/fault_risk.py`; `backend/app/api/pmic_march_selection.py`.
- Description: Process A, Process B, simulator-scope, the Scope B dashboard, and the PMIC March HTTP routes are not called by the current pages. SoC uses the March engine in process. The current Fault Occurrence page is the die list plus the experimental section.
- Evidence: Frontend search for those paths returned no page calls.
- Severity: Low.
- Correction: Document them as retained APIs. Do not remount them onto Fault Occurrence as part of a visual cleanup.
- Dependencies: None.

### F13 — Numeric fallbacks can invent the known die counts

- Module: Overview.
- Location: `OverviewDashboard.tsx`; `pmic_overview_service.py` column-missing branch.
- Description: If the die fail column or the response fields are absent, both sides can show 21 fails and a 0.70% rate. The live payload had the column and the fields, so this branch did not run.
- Evidence: Source fallbacks. Live values were present and matched.
- Severity: Low.
- Correction: Show an unavailable state when the column or field is absent.
- Dependencies: F2.

### F14 — Footer omitted on Fault Occurrence

- Module: Shell.
- Location: `AppLayout.tsx`, condition `pathname !== "/fault-risk"`.
- Description: The global synthetic-data footer is hidden on Fault Occurrence. The page has its own die notice and experimental provenance.
- Evidence: Layout condition.
- Severity: Low.
- Correction: Keep the local notices. Restore the footer only if a later pass wants one global sentence on every route.
- Dependencies: None.

### F15 — Technique 2 overview overstates the mounted simulator

- Technique: Technique 2.
- Location: `Technique2OverviewView.tsx`.
- Description: The overview says the guide uses the validated fault simulator and that multi-bit and multi-port memories are fail-closed. The mounted guide is static. The mounted evidence lookup is one-bit and single-port. The two-cell CFid path is not on the page.
- Evidence: Overview source and the March and evidence call sites.
- Severity: Low.
- Correction: Name the one-bit lookup and the static guide in the overview copy.
- Dependencies: F1 and F11.

## 9. Visual and usability issues

- SoC model-level text can read `STATIC AND_DYNAMIC` because only the first underscore is replaced (F5).
- The March timing heading says 10 configurations while eight rows are returned (F4).
- Overview die-outcome copy will not track the API if the counts change (F2).
- Technique 3 blanks the whole page until all six requests succeed.
- The scheduling KPI “Memory coverage” means memories placed in sessions. The words collide with fault coverage elsewhere.
- Legacy and PMIC scheduling share one page with a tab, which is the right split, provided the tab stays visible. It is visible in source.
- No browser check of spacing, mobile menu, or chart overflow was possible because port 5188 was down.

## 10. Missing functionality

These are absent on purpose or not yet approved. They are not described as completed.

- No UI or API for `run_cfid_word_memory` or the catalog word-memory entry.
- No March SS CFid execution on the two-cell path.
- No mapping of `FAULT_11` or `FAULT_12` onto a traced order.
- No live escape, DPPM, or test-skipping action. Technique 3 refuses those actions.
- No BIRA, BISR, bitmap, or repair allocation on the Repair page.
- Dataset explorer and PPO model-management screens are not routed.
- The constraints editor page is not routed. The constraint file API remains.
- Process A, Process B, and the PMIC March HTTP UI are not mounted.

## 11. Risk and priority classification

| ID | Severity | Status | Why it is this severity |
| --- | --- | --- | --- |
| F1 | High | Verified in source | The March page can state a detection scope the closed model does not have |
| F2 | High | Verified live | Two pages, one die population, two provenance strengths |
| F3 | High | Verified live | Blocked repair numbers can be read as the SoC grouping result |
| F4 | High | Verified live | 1,200-row timing check beside a 24-memory overview, plus an 8-versus-10 heading |
| F5 | High | Verified in source | “Fault Coverage” and “Covers” sit on a theoretical enum |
| F6 | Medium | Verified live | Readiness table omits the PMIC and SoC workflows |
| F7 | Medium | Verified live | Health and Overview name different datasets |
| F8 | Medium | Verified in source | Constraint sentence points at a redirected page |
| F9 | Medium | Verified in source; port 8088 answered; port 5188 did not | Wrong recovery port |
| F10 | Medium | Verified in source | Training and dataset screens exist only as unmounted files |
| F11 | Medium | Verified in source | CFid closure is real and invisible in the app |
| F12 | Low | Verified in source | Retained APIs, current pages do not call them |
| F13 | Low | Potential | Fallback did not run on the live payload |
| F14 | Low | Verified in source | Local notices remain |
| F15 | Low | Verified in source | Overview wording is broader than the mounted tools |

No Critical finding. Runtime browser behavior, a fresh SoC `evaluate` result, and the full backend suite were not used as evidence.

## 12. Recommended implementation roadmap

Do not start these until a separate approval. Each item is a wording or labeling change unless a later approval expands it. None of them require editing datasets.

1. Correct the March guide CFid paragraph to the closed two-cell scope and the separate Stage 3E lookup (F1, F15).
2. Put the die-service provenance sentence on Overview, render the API notice, and stop hardcoding the fail count (F2, F13).
3. Label March timing as the 1,200-memory reference inventory and drive the example count from the response (F4).
4. Title Repair as the blocked raw-inventory profile and keep SoC grouping named as a separate PMIC model (F3, F6).
5. Keep “Theoretical” on the SoC fault-coverage card and legend, and format the enum without dropping characters (F5).

After those, in a later pass if approved:

6. Name the dataset on health and on the readiness page (F7, F6).
7. Fix the constraint sentence and the port 8000 error text (F8, F9).
8. Decide whether the dataset explorer and model-management screens stay unmounted (F10).
9. Leave CFid API, catalog mapping, March SS, and Process A/B remounts for their own approvals (F11, F12).

## Verification actually performed

- Frontend `npm run typecheck` (`tsc --noEmit`) in `frontend`: exit code 0.
- Existing backend on `http://127.0.0.1:8088`: HTTP 200 for `/api/health`, `/api/dashboard/overview`, `/api/fault-risk/pmic-dies`, `/api/techniques/repair`, `/api/reports/readiness`, `/api/risk-prediction/governance`, `/api/soc-optimization/presets`, and `/api/techniques/march-timing`.
- Port 5188 did not accept a connection. No browser walk was performed.
- `POST /api/soc-optimization/evaluate` was not called.
- The backend pytest suite was not run.

## Files and modules inspected

Frontend: `package.json`, `vite.config.ts`, `main.tsx`, `App.tsx`, `AppLayout.tsx`, `api.ts`, `pmicApi.ts`, `unifiedSocApi.ts`, `useApi.ts`, `Status.tsx`, Overview, scheduling analytics and `ux.ts`, `PMICAnalytics.tsx`, March view, timing panel, `marchGuideModel.ts`, Technique 2 overview, Fault Occurrence, experimental section, risk governance dashboard, Repair view, Reports view, Unified SoC dashboard, KPI grid, Pareto chart, and the Dataset and ModelManagement files for mount status.

Backend: `main.py`, `config.py`, dashboard and PMIC overview service, health, techniques, report service, repair profile, March timing, fault-risk and die and experimental routers, risk governance router, PMIC scheduling and March routers, scheduling engine and constraints routers, unified SoC router, SoC engine, and SoC adapters. The word-memory CFid module was inspected only to confirm it has no dashboard route.

## Confirmation

No application code, test, dataset, schema, style, route, or configuration file was modified. The only file created is this report.
