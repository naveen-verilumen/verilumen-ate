# Legacy SoC (1,200 Memories) reference audit

Inspection only. No application file, dataset, algorithm, or test was changed.

The visible control is a dataset tab inside the Technique 1 workspace. The default tab is already PMIC-7A. Choosing **Legacy SoC (1,200 Memories)** mounts a second scheduling screen that calls the original `/api/scheduling/...` engine and `data/raw/memories.csv`. That CSV and that engine are also used outside this tab. Removing the tab is not the same as deleting the inventory.

## How the option is wired

```
/scheduling
  SchedulingPage
    SchedulingView
      Technique1Analytics
        state dataset: "pmic" | "legacy"   default "pmic"
        tab "PMIC-7A SoC (24 Memories)"     -> PMICAnalytics
        tab "Legacy SoC (1,200 Memories)"   -> LegacySchedulingAnalytics
```

`LegacySchedulingAnalytics` is a private function in the same file. It is not a route and it is not in the sidebar. Nothing else sets `dataset` to `"legacy"`. Opening Technique 1 does not load the 1,200-memory schedule until the user selects that tab and runs scheduling.

The legacy screen then requests:

- `GET /api/scheduling/workspace?scenario_id=...`
- `GET /api/scheduling/constraints`
- `GET /api/scheduling/schedules/{algorithm}?scenario_id=...`

Those handlers load `data/raw/memories.csv` through `DatasetRepository` (`DEFAULT_DATA_DIR = data/raw`). The PMIC screen uses a different client, `frontend/src/services/pmicApi.ts`, and `/api/scheduling/pmic/...`, backed by the 24-memory PMIC catalog.

## Occurrence inventory

### 1. Technique 1 header and toggle

| Location | What it is | Role |
| --- | --- | --- |
| `frontend/src/features/scheduling/analytics/Technique1Analytics.tsx` lines 13–50 | Tab list labeled `Dataset Target`. Buttons `PMIC-7A SoC (24 Memories)` and `Legacy SoC (1,200 Memories)`. State `"pmic" \| "legacy"`. | Frontend selection logic. This is the control in the screenshot. |
| Same file, line 50 | `dataset === "pmic" ? <PMICAnalytics /> : <LegacySchedulingAnalytics />` | Frontend selection logic. The only mount point for the legacy screen. |
| Same file, `LegacySchedulingAnalytics` from line 55 | Full legacy results page: scenario cards, PPO/FFD/LPT selection, comparison table, session details. | Legacy SoC scheduling view. Not shared with PMIC. |

Sidebar text in `frontend/src/layouts/AppLayout.tsx` says “Power-Aware Scheduling” and “Test Scheduling”. It does not name Legacy SoC or 1,200 memories. No navigation label change is required to remove the toggle.

`/scheduling/analytics` redirects to `/scheduling` (`frontend/src/pages/SchedulingAnalyticsPage.tsx`). There is no separate legacy URL.

### 2. Legacy-only UI modules

These are imported by `LegacySchedulingAnalytics` and by frontend tests. PMIC analytics does not import them.

| File | Role |
| --- | --- |
| `frontend/src/features/scheduling/analytics/ux.ts` | Selection copy and scenario ids for the legacy screen (`METHOD_OPTIONS`, `CONDITION_OPTIONS`, including the 1,200-memory PPO/FFD/LPT cards). Frontend selection logic. |
| `frontend/src/features/scheduling/analytics/scheduleResults.ts` | Builds the legacy comparison rows and `/api/scheduling/schedules/...` paths. Frontend selection and response mapping. |
| `frontend/src/features/scheduling/analytics/SessionDetails.tsx` | Session expander for the legacy result. Display and selection. |
| `frontend/src/features/scheduling/analytics/sessionModel.ts` | Turns a legacy `ScheduleDetails` payload into session cards. Frontend mapping. |
| `frontend/src/types/scheduling.ts` | Types for the legacy schedule API. Shared with those components and tests. |
| `frontend/tests/ppo-dashboard.test.ts` | Asserts the legacy algorithm list and reads `Technique1Analytics.tsx` as text. Test reference. It does not assert the words “Legacy SoC”. |
| `frontend/tests/analytics-model.test.ts`, `session-details.test.ts`, `scheduling-tabs.test.ts` | Tests of the legacy comparison and session helpers. Test reference. |

`PMICAnalytics.tsx` is the PMIC-7A workspace. It has its own 24-memory copy and does not mention Legacy SoC. Preserve it.

### 3. Backend routes the legacy tab calls

| Location | Role |
| --- | --- |
| `backend/app/api/scheduling_engine.py` | `/api/scheduling/workspace`, `/constraints`, `/schedules/{algorithm}`. Data-loading and scheduling API. Also used by tests and by the PPO V2 checkpoint workflow. |
| `backend/app/techniques/scheduling/engine.py`, `inventory.py`, `ppo_v2_inference.py`, `baselines.py`, `environment.py` | Shared scheduling implementation. `inventory.py` reads `memories.csv`. `environment.py` comments that the inventory size is 1,200. |
| `backend/app/data/loader.py`, `backend/app/data/schema.py` | Loader and schema. `schema.py` expects `memories.csv` to have 1,200 rows. Shared data-loading logic. |
| `backend/app/core/config.py` | `DEFAULT_DATA_DIR = data/raw`. Shared configuration. |
| `data/raw/memories.csv` | The 1,200-row inventory. Source data. Do not delete in this removal. |
| `backend/app/data/pmic_adapter.py` module docstring | Says the PMIC adapter must not alter the 1,200-row `memories.csv` loader. Documentation inside source. The adapter itself serves PMIC and must be preserved. |

The PMIC scheduling routes under `/api/scheduling/pmic/` do not go through this toggle.

### 4. Other 1,200-memory uses that are not the toggle

These mention 1,200 or `memories.csv` but are not the Legacy SoC tab. Do not remove them as part of hiding that option.

| Location | Why it is not the toggle |
| --- | --- |
| `GET /api/dashboard/overview?dataset=raw` in `backend/app/api/dashboard.py` | Optional raw overview. The live Overview page calls `/api/dashboard/overview` with no query, which returns the PMIC overview. No current screen sets `dataset=raw`. |
| `frontend/src/features/dashboard/OverviewDashboard.tsx` | “Legacy reference (retired)” labels two die-level metrics. That is retired overview copy, not the 1,200-memory scheduling tab. |
| `frontend/src/pages/DatasetPage.tsx` and `DatasetExplorer.tsx` | Explorer of `memories.csv`. `/dataset` redirects to `/`. The explorer is not mounted. |
| `frontend/src/features/march_selection/marchGuideModel.ts` | “1,200 of 1,200” timing check. Technique 2 reference inventory. |
| `backend/app/techniques/march_selection/timing.py` and `backend/tests/test_march_timing.py` | Same reference-inventory timing check. One test value `1200` is also a clock in MHz (`512, 1, 1200`), which is unrelated. |
| `backend/app/techniques/fault_risk/data_loader.py`, `schemas.py`, `toy_simulator_bridge.py` | Technique 3 qualification against the 1,200-row inventory (“0 of 1,200”). |
| `backend/app/techniques/risk_prediction/schemas.py` and `governance_service.py` | `nested_base_fits = 1200` and `legacy_placeholder_status` for a purged 5-fold string. Not the SoC toggle. |
| `frontend/src/features/risk_prediction/components/ModelArchitectureCard.tsx` | Display text “300 prim + 1,200 nest”. Technique 3 model size. |
| `backend/app/techniques/repair_optimization/pmic_area_model.py` | `A_BASE_CONTROLLER_UM2 = 1200.0` square micrometres. Unrelated number. |
| `backend/app/techniques/scheduling/experiment_settings.py` | Solver time budget band “501 to 1,200 memories”. Shared budget rule, not a dataset selector. |
| `frontend/src/features/march_selection/marchGuideModel.ts` `legacyContext` and `MarchSelectionGuide.tsx` “Legacy Context” | Technique 2 March guide wording. Not this toggle. |
| `backend/tests/test_pmic_api.py` `test_legacy_endpoints_regression` and `test_pmic_march_selection_api.py` | Regression guards that older endpoints still respond. They protect shared APIs. |
| `reports/technique1/**` PPO reports | Historical results on the 1,200-memory inventory (4.074 ms, 29 sessions, and similar). Documentation of experiments. Not the dashboard control. |
| `docs/DATASET_SCHEMA.md`, `docs/IMPLEMENTATION_STATUS.md`, `docs/MODEL_PERSISTENCE.md`, `docs/SCHEDULING_ALGORITHM_COMPARISON.md`, `docs/TECHNIQUE1_PPO_V2_TRAINING_PLAN.md` | Describe the 1,200-row inventory and the inactive PPO registry. Documentation of the shared dataset. |
| `reports/dashboard/DASHBOARD_AUDIT_PHASE1.md` and `DASHBOARD_PHASE3_IMPLEMENTATION_PLAN.md` | Already describe this tab. Historical audit text. |
| `reports/technique2/TECHNIQUE2_IMPLEMENTATION_READINESS.md` | Proposes a similar switcher for Technique 2. Out of scope. Do not edit Technique 2. |

Substring matches inside `backend/.venv` and PPO metric JSON (`gae_return` values that merely contain the digits `1200`) are unrelated and were excluded.

## Safe to remove after approval

Only the user-facing Legacy SoC choice and the screen that exists solely for it:

1. The tab button, the `"legacy"` state, and the conditional mount in `Technique1Analytics.tsx`.
2. The `LegacySchedulingAnalytics` function, once nothing can mount it.
3. Frontend modules that then have no remaining UI importer: `ux.ts` scenario/algorithm cards, `scheduleResults.ts`, `SessionDetails.tsx`, and `sessionModel.ts`, together with the frontend tests that exist only to cover those modules.

After that, Technique 1 at `/scheduling` renders `PMICAnalytics` directly. The header can keep “Technique 1 Workspace” and “Power-Aware Memory Test Scheduling” without a dataset switch. PMIC-7A remains the only workspace.

Default selection is already PMIC. There is no fallback that loads the 1,200-memory schedule on first paint.

## Must be preserved

- `PMICAnalytics.tsx`, `pmicApi.ts`, `types/pmicScheduling.ts`, and `/api/scheduling/pmic/`.
- `data/raw/memories.csv`, `die_results.csv`, and `fail_events.csv`.
- `DatasetRepository`, `schema.py` row-count checks, health file listing, and March timing’s 1,200-row verification.
- The scheduling engine, PPO V2 checkpoint loader, FFD, and LPT. The legacy tab is one client of those APIs. Tests and the saved 1,200-memory experiments are others.
- Technique 2 March views, Technique 3 risk and fault-risk qualification, Technique 4 repair, and the Unified SoC Platform.
- `GET /api/dashboard/overview?dataset=raw`. It is unused by the current overview screen, but it is a shared data API, not part of the toggle.
- The unmounted `DatasetExplorer`. It is already unreachable because `/dataset` redirects home.

Deleting the CSV or the scheduling engine would break March timing, dataset validation, fault-risk qualification, and the PPO regression tests. That is outside this removal.

## Impact on shared functionality

Removing the tab stops one UI from calling `/api/scheduling/schedules/...`. The route can stay. PMIC optimization does not use that route.

`ppo-dashboard.test.ts` reads `Technique1Analytics.tsx` and expects a “Methodology & Assumptions” block that lives in `LegacySchedulingAnalytics`. Deleting that function requires updating or retiring that assertion. The PMIC screen has its own comparison matrix and Winner badge, which this plan does not change.

No sidebar item disappears. Constraints routes already redirect to `/scheduling`.

## Implementation plan

Do not start until this plan is approved.

### Phase A — UI only

- Render `PMICAnalytics` as the Technique 1 page.
- Delete the dataset tab and `LegacySchedulingAnalytics`.
- Keep all backend routes, CSV files, and PMIC behavior unchanged.

### Phase B — Unreferenced frontend

- If Phase A leaves `ux.ts`, `scheduleResults.ts`, `SessionDetails.tsx`, and `sessionModel.ts` with no UI importer, remove those files and the frontend tests that only cover them.
- Adjust `ppo-dashboard.test.ts` so it no longer requires the legacy page source.
- Run frontend typecheck and the remaining frontend tests. Do not run the backend suite for this UI removal.

### Phase C — Explicitly out of scope

- Do not delete `data/raw/memories.csv`.
- Do not change `scheduling_engine.py`, inventory loading, PPO inference, FFD, or LPT.
- Do not change Technique 2, Technique 3, Technique 4, or Unified SoC.
- Do not rewrite historical `reports/technique1` experiment write-ups.

## Stop

This audit is the deliverable. No removal has been implemented.
