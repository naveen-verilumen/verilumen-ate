# Dashboard Phase 3 — implementation plan

Inspection and planning only. No application source, test, dataset, schema, route, or configuration file was changed. The five Dashboard Phase 2 corrections stay as they are.

This plan covers the six findings the Phase 1 audit classified as Medium: F6, F7, F8, F9, F10, and F11. Their severity is unchanged.

Phase 2 already corrected the five High findings: March guide CFid scope, Overview provenance wording, March timing inventory versus example count, Repair page title, and theoretical SoC fault-coverage labels. Those edits do not close the six items below, except for the guide-text half of F11.

## 1. The six original findings

### F6 — Readiness report is the raw inventory, not the PMIC workflow

- Description: `/api/reports/readiness` is built from the raw-inventory profiles. The recorded live rows said scheduling produced no schedule, March is a coverage table, risk was not run, and repair is blocked. The PMIC scheduler, the governance dashboard, and SoC grouping are absent from that table.
- Module: Reports, all four technique profiles in the raw bundle.
- Frontend: `frontend/src/features/reports/ReportsView.tsx`, mounted by `frontend/src/pages/ReportsPage.tsx` at `/reports`.
- Backend: `GET /api/reports/readiness` in `backend/app/api/techniques.py`, built by `backend/app/services/report_service.py` from `build_overview` on the raw bundle. The response note says the comparison is readiness, not a test-time result.
- Evidence: Phase 1 live response. Current `ReportsView` still titles the page “Comparative readiness” and renders `data.note`, `data.synthetic_notice`, and `data.rows` with no raw-inventory label.
- Impact: A reader can treat the blocked raw rows as the status of the PMIC scheduler, Technique 3 governance, or PMIC SoC grouping. Phase 2 retitled only the Repair page. The Reports row still uses the API title “Controller grouping and memory repair”.
- Recommended correction: Add a page label that these rows are the raw-inventory readiness report, and that they are not the PMIC scheduler, the governance dashboard, or the PMIC SoC grouping model. Keep the existing table. Do not replace the rows and do not add a second section that invents PMIC or SoC readiness.

### F7 — Health and Overview report different datasets

- Description: `GET /api/health` lists the raw CSVs. `GET /api/dashboard/overview` with no query returns the PMIC-7A overview. `dataset=raw` on that route returns the raw builder.
- Module: API health and the Overview dashboard.
- Frontend: `frontend/src/features/dashboard/OverviewDashboard.tsx`. No page calls `/api/health`.
- Backend: `backend/app/api/health.py` returns `HealthResponse` (`status`, `dataset_loaded`, `files`, `detail`) for `FILE_NAMES` in the raw data directory. `backend/app/api/dashboard.py` selects `build_pmic_overview()` unless `dataset=raw`.
- Evidence: Phase 1 live health files were `memories.csv`, `die_results.csv`, and `fail_events.csv`, while the overview counts were 24 memories and 3,000 dies. `HealthResponse` still has no dataset-name field. Overview now renders `synthetic_notice`, which the PMIC service fills with the PMIC-7A notice, plus the Phase 2 sentence that the figures are synthetic modeled ATE estimates.
- Impact: Health and Overview can be read as one dataset. The Overview notice names PMIC-7A, but the page does not say that health is a different bundle.
- Recommended correction: On the Overview header, state that this page is the default PMIC-7A overview and that `/api/health` reports the raw CSV bundle. Do not change `HealthResponse` in this pass. A health-field change is a schema change and is not required for the page label.

### F8 — Constraint copy refers to a removed page

- Description: The legacy scheduling option “My configured constraints” says to use the Constraints section. `/constraints` and `/scheduling/constraints` redirect to `/scheduling`. The constraint API still serves the saved file.
- Module: Technique 1, legacy tab.
- Frontend: `frontend/src/features/scheduling/analytics/ux.ts` (`CONDITION_OPTIONS`, id `configured`). The legacy tab is inside `frontend/src/features/scheduling/analytics/Technique1Analytics.tsx`.
- Backend: `GET /api/scheduling/constraints` remains. The option still selects scenario id `configured`. Redirects are in `frontend/src/App.tsx`.
- Evidence: The sentence is still “Use the constraints configured in the Constraints section.”
- Impact: The option implies an editor that the navigation no longer opens. The saved-file behavior itself is still valid.
- Recommended correction: Change that one sentence so it says the option uses the saved constraint file. Do not delete the constraint API and do not restore a Constraints page.

### F9 — Recovery text names port 8000

- Description: Failed API calls tell the user to start the backend on port 8000. `frontend/vite.config.ts` proxies `/api` to `http://127.0.0.1:8088`. CORS allows only port 5173. Phase 1 found the API on 8088. `README.md` still documents uvicorn on port 8000 and Vite on port 5173.
- Module: Shared frontend error state.
- Frontend: `frontend/src/components/Status.tsx` and `frontend/src/hooks/useApi.ts`.
- Backend: `backend/app/main.py` CORS list. The UI does not call the API cross-origin when it uses the Vite proxy, so the CORS list does not affect the normal dev path.
- Evidence: Both frontend strings still say port 8000. Vite proxy target is still 8088. CORS origins are still `http://localhost:5173` and `http://127.0.0.1:5173`.
- Impact: A failed page sends the operator to the wrong port relative to the current Vite config. README and Vite also disagree with each other, so a single hardcoded port can still be wrong for someone who followed README.
- Recommended correction: Change the two user-facing sentences to say the page loads `/api` through the Vite dev server, and that the current proxy target in `vite.config.ts` is `http://127.0.0.1:8088`. Do not change CORS, the Vite port, or the README in this pass.

### F10 — Dataset explorer and model management are not mounted

- Description: `/dataset` redirects to `/`. Nothing imports `DatasetPage`, `ModelManagement`, or `GraphSample`. Training, promote, rollback, and graph endpoints remain on the scheduling engine.
- Module: Dataset explorer and Technique 1 training UI.
- Frontend: `frontend/src/pages/DatasetPage.tsx`, `frontend/src/features/dataset/DatasetExplorer.tsx`, `frontend/src/features/scheduling/analytics/ModelManagement.tsx`, `frontend/src/features/scheduling/analytics/GraphSample.tsx`, `frontend/src/App.tsx`.
- Backend: `GET /api/dataset/summary`, `/validation`, and the three table summaries. Scheduling engine routes under `/api/scheduling/train`, `/models`, `/graph`, and `/cpsat`.
- Evidence: `App.tsx` still redirects `/dataset`. A search of `frontend/src` finds the three components defined and not imported by a route or by `Technique1Analytics`.
- Impact: Those screens are not part of the current navigation. Mounting them would present the raw dataset and model-training controls as current product UI. The audit allowed leaving them unmounted.
- Recommended correction: Leave them unmounted. Do not add routes. Do not delete the components or the APIs in this pass. No code change is required to carry out that disposition. Record it so a later cleanup does not treat the files as abandoned features to wire up.

### F11 — Two-cell CFid and catalog word-memory have no dashboard

- Description: `run_cfid_word_memory` and the catalog word-memory entry have no HTTP route and no frontend client. Experimental evidence still uses the one-bit scenario lookup. The audit’s correction was to leave the path unwired until a separate API approval, and not to present the March guide as that implementation.
- Module: Technique 2.
- Frontend: `frontend/src/features/march_selection/marchGuideModel.ts` now states the closed scope. `frontend/src/features/fault_risk/ExperimentalMbistSection.tsx` still requests `/api/fault-risk/experimental-mbist-evidence`.
- Backend: `backend/app/techniques/fault_simulation/word_memory_simulator.py` is not referenced by a router.
- Evidence: Phase 2 replaced the 440-pair and March SS support text. No new client or route was added. The closure report still lists API and dashboard integration as future work.
- Impact: The guide no longer claims the unsupported scope. The engine remains invisible, which is the approved state until a separate API approval.
- Recommended correction: Do not add a page, a route, or a client in this pass. Do not edit the Phase 2 CFid paragraph again.

## 2. Current status

| Finding | Current status | Why |
| --- | --- | --- |
| F6 | Open | Reports still has no raw-inventory label. Phase 2 changed the Repair page only. |
| F7 | Partially resolved | Overview shows the PMIC notice and the synthetic-estimate sentence. Health still has no dataset name, and Overview does not say that health is the raw bundle. |
| F8 | Open | The Constraints-section sentence is unchanged. |
| F9 | Open | Both error strings still say port 8000. |
| F10 | Open | The screens are still unmounted. The recommended disposition is to leave them that way. |
| F11 | Partially resolved | The misleading guide claim was corrected in Phase 2. The missing dashboard remains, and it should stay missing. |

None of the six became irrelevant. None depends on an API response that is known to be absent. F6 and F7 can be labeled from contracts that already exist. F9’s port sentence can be corrected without a live server. F10 and F11 need a decision not to build, rather than a runtime check.

## 3. Recommended corrections and the implementation table

Prefer four small frontend edits, in the order below. F10 and F11 are decisions not to change code.

| Finding | Current status | Files affected | Proposed change | Backend dependency | Risk | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| F8 | Open | `frontend/src/features/scheduling/analytics/ux.ts` | Replace the `configured` sentence with: the option uses the saved constraint file. Leave the option id `configured`. | No | Low | Legacy tab shows the new sentence. `GET /api/scheduling/constraints` is still called. `/constraints` still redirects. |
| F9 | Open | `frontend/src/components/Status.tsx`, `frontend/src/hooks/useApi.ts` | Replace “port 8000” with a sentence that `/api` is loaded through the Vite server and that `vite.config.ts` currently proxies it to `http://127.0.0.1:8088`. | No | Low | Force a failed `useApi` call and read the message. Confirm CORS and `vite.config.ts` are untouched. |
| F6 | Open | `frontend/src/features/reports/ReportsView.tsx` | Retitle the visible heading as the raw-inventory readiness report. Add one sentence that the rows are not the PMIC scheduler, Technique 3 governance, or PMIC SoC grouping. Keep `data.note`, `data.rows`, and `data.time_quantities`. | No | Low | `/reports` shows the label and the same four API rows. No second table appears. |
| F7 | Partially resolved | `frontend/src/features/dashboard/OverviewDashboard.tsx` | Add one sentence under the existing notice: this page is the default PMIC-7A overview (`/api/dashboard/overview` without `dataset=raw`); `/api/health` reports the raw CSV bundle. Do not edit the Phase 2 synthetic-estimate sentence. | No for this label. Yes if a later change adds a dataset name to `HealthResponse`. | Low | Overview shows both sentences. `GET /api/health` response shape is unchanged. |
| F10 | Open | None | Leave `DatasetPage`, `ModelManagement`, and `GraphSample` unmounted. Do not add a route and do not delete the APIs. | No | Low | `App.tsx` still redirects `/dataset`. Scheduling still has no training panel. |
| F11 | Partially resolved | None | Leave the two-cell CFid path and the catalog word-memory path unwired. Do not edit `marchGuideModel.ts`. | Yes, if a later approval adds an API. Not for this pass. | High if wired now. Low if left unwired. | March guide still states two addresses, one bit, one port, and unsupported March SS. No new `/api` client appears. |

Grouping: F8 and F9 are copy fixes in isolated files. F6 and F7 are labels on existing responses and can land together. F10 and F11 are explicit non-changes and should be confirmed in the same approval so they are not picked up as leftover work.

## 4. Implementation order

1. F8, then F9. Both are string replacements with no data flow change.
2. F6, then F7. Both are labels beside data the pages already render. F7 must not rewrite the Phase 2 provenance sentence.
3. Confirm F10 and F11 as no-code dispositions in the same change review. Do not start an API, a route, or a training screen.

Out of this sequence:

- Do not add a second Reports section for PMIC or SoC. That would need new aggregation and would mix evidence sets.
- Do not add a field to `HealthResponse`.
- Do not change CORS, Vite ports, or `README.md` while the documented port and the running proxy still disagree.
- Do not mount the dataset explorer or model management.
- Do not expose `run_cfid_word_memory`.

## 5. Browser verification plan

Do not start or reconfigure services for this assessment. Port 5188 was down during Phase 2. A later implementation pass can verify as follows.

### Frontend

From `MBIST-OPTIMIZER/frontend`:

```powershell
npm run dev
```

`frontend/package.json` maps that script to `vite`. `vite.config.ts` serves port 5188 and proxies `/api` to `http://127.0.0.1:8088`. Open `http://127.0.0.1:5188`.

`README.md` still says open port 5173 and proxy to port 8000. That text does not match `vite.config.ts`. Use the Vite file for the browser pass. Do not switch ports in order to make README true.

### Backend

The UI needs a backend already listening on the proxy target, `http://127.0.0.1:8088`. Phase 1 recorded HTTP 200 from that port. This plan does not start it.

If nothing is listening on 8088, the pages will show the error state. That is useful for F9 and useless for F6, F7, and F8’s data. Do not retarget the proxy during the check.

`README.md` starts uvicorn with:

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

from `MBIST-OPTIMIZER/backend`. That command does not match the current proxy. Starting it would not feed the Vite app unless the proxy were changed, which this plan forbids.

### Routes

| Route | Finding | What to look at |
| --- | --- | --- |
| `/scheduling` | F8 | Open the Legacy SoC tab. Read the “My configured constraints” card. Select it only to confirm the existing constraint request still runs. Do not edit the constraint file. |
| `/reports` | F6 | Read the new raw-inventory label. Confirm the four readiness rows still come from the response. |
| `/` | F7 | Read the existing PMIC notice, the Phase 2 synthetic-estimate sentence, and the new health-versus-overview sentence. |
| Any page after the backend is stopped | F9 | Read the `QueryState` and hook error text. |
| `/dataset`, `/march`, `/fault-risk` | F10, F11 | `/dataset` still redirects home. March guide CFid text is unchanged from Phase 2. Fault Occurrence evidence is still the one-bit lookup. |

### Expected API data

Use the recorded Phase 1 responses as the oracle for this plan. This assessment did not call the API again.

- `GET /api/health`: `dataset_loaded` true and files `memories.csv`, `die_results.csv`, `fail_events.csv`.
- `GET /api/dashboard/overview`: 24 memories, 3,000 dies, 21 MBIST-failing dies, PMIC notice text.
- `GET /api/reports/readiness`: four raw-profile rows, including repair blocked, and a note that the comparison is readiness rather than a test-time result.
- `GET /api/scheduling/constraints`: the saved sheet. The legacy tab already requests it when that scenario is active.
- `GET /api/techniques/march-timing`: 1,200 checked rows and 8 examples. Phase 2 already labels that split. Do not re-open it.

### Limits

- No browser pass is possible until port 5188 is up and port 8088 answers the proxy.
- CORS will not be exercised if the browser stays on 5188 and uses `/api`.
- F10 and F11 have no new screen to click.
- Do not run the backend test suite for this plan.

## 6. Risks and unresolved questions

- README and Vite disagree on ports (8000/5173 versus 8088/5188). The F9 sentence should follow Vite. Changing README or CORS is a separate decision.
- The PMIC overview notice still says “modeled ATE datalog measurements” because that string is in the backend. Phase 2 placed a qualifying sentence under it. F7’s new sentence must not delete that qualifying sentence.
- Reports and the Repair page will use different visible titles on purpose: Reports keeps the API row text, and the page label says those rows are the raw profile. Phase 2’s Repair title stays on `/repair` only.
- F10 files look unused. Deleting them is out of scope. A later deletion needs its own approval because the endpoints are still live.
- F11 stays future work from the CFid closure report. Wiring it would be a new API, not a medium-priority label fix.
- Adding a PMIC section to Reports, or a dataset name to health, would be a backend change. This plan does not include either one.

## 7. Files inspected

- `reports/dashboard/DASHBOARD_AUDIT_PHASE1.md`
- `frontend/src/App.tsx`
- `frontend/src/features/reports/ReportsView.tsx`
- `frontend/src/features/dashboard/OverviewDashboard.tsx`
- `frontend/src/features/scheduling/analytics/ux.ts`
- `frontend/src/components/Status.tsx`
- `frontend/src/hooks/useApi.ts`
- `frontend/src/pages/DatasetPage.tsx`
- `frontend/vite.config.ts`
- `frontend/package.json`
- `backend/app/api/health.py`
- `backend/app/api/dashboard.py`
- `backend/app/api/techniques.py`
- `backend/app/services/report_service.py`
- `backend/app/schemas/__init__.py` (`HealthResponse`, `ReportComparison`)
- `backend/app/main.py` (CORS list only)
- `README.md` (run commands only)
- Phase 2 result files were read only to confirm they did not close F6–F10: `RepairView.tsx`, `marchGuideModel.ts`, `MarchTimingPanel.tsx`, `SoCKpiGrid.tsx`

## Confirmation

No application code or configuration was modified. The only file created is this plan.
