# Repair Module Removal Audit

Read-only inspection. No application file was modified.

The sidebar no longer links to Repair. The page is still mounted at `/repair` and still calls `GET /api/techniques/repair`.

The folder `backend/app/techniques/repair_optimization/` contains two unrelated implementations:

- The blocked raw-inventory repair profile used by `/repair` and by the Reports readiness row.
- The PMIC controller-grouping optimizer, area proxy, and schemas used by Unified SoC.

Deleting the folder, or any of the PMIC files inside it, would remove the SoC grouping engine.

## Dependency map

```text
Sidebar
  AppLayout.tsx
    no Repair link (already removed)

Browser
  /repair
    App.tsx
      pages/RepairPage.tsx
        features/repair_optimization/RepairView.tsx
          useApi  GET /api/techniques/repair
          components/TechniqueView.tsx
            components/SimpleBarChart.tsx   (also imported by DatasetExplorer)
            components/Status.tsx            (shared)
            types/api.ts TechniqueProfile    (shared)

Backend route
  app/api/techniques.py
    GET /api/techniques/repair
      repair_optimization/profile.py  build_repair_profile
        raw DatasetBundle: memories.csv, die_results.csv, fail_events.csv
        shared helpers: data/checks.py, techniques/__init__ field helpers, schemas.TechniqueProfile

Reports, still routed at /reports
  frontend ReportsView.tsx
    GET /api/reports/readiness
      app/services/report_service.py
        build_repair_profile        (same function, not the /repair route)
        plus scheduling, march, and risk profiles

Refusal stub
  repair_optimization/__init__.py  optimize_repair
    raises OptimizationRefused
    called by backend/tests/test_foundation.py
    not called by SoC, Technique 1, Technique 2, or Technique 3

Unified SoC  (must stay)
  services/soc_optimizer/engine.py
    GroupingAdapter in services/soc_optimizer/adapters.py
      repair_optimization/pmic_area_model.py
      repair_optimization/pmic_controller_grouping.py
      repair_optimization/schemas.py
        pmic_grouping_adapter.py is used by the grouping optimizer
  tests/test_pmic_controller_grouping.py imports those same modules

Technique 1
  scheduling/inventory.py requires the column has_repair
  It does not import repair_optimization and does not call /repair

Technique 2
  PMIC March catalog copies the memory field has_repair
  March timing and the March page do not call the Repair API
  Hand-trace wording that says a write "repairs" a bit is not this module

Technique 3
  Risk governance excludes repaired_rows and repaired_cols from pre-test features
  The governance funnel has scan_pass_unrepairable
  Neither path imports repair_optimization
```

There is no `pmic_bira_engine.py` in the repository. Older roadmap text names that file and a future `/api/repair-optimization/pmic/` router. Those endpoints are not registered. `backend/app/main.py` has no repair-specific include. The only live Repair HTTP route is `GET /api/techniques/repair` on the shared techniques router.

## 1. Safe to delete

These files exist only to render `/repair`.

| File | Why it is exclusive |
| --- | --- |
| `frontend/src/pages/RepairPage.tsx` | Returns `RepairView` and has no other importer. |
| `frontend/src/features/repair_optimization/RepairView.tsx` | The only Repair screen. Its only caller is `RepairPage`. |
| `frontend/src/components/TechniqueView.tsx` | The only current importer is `RepairView`. An older March report said Risk also used it. The current Risk page does not. |

`TechniqueView` is a generic profile renderer, not repair math. After `RepairView` is gone it has no importer. `SimpleBarChart` must stay: `DatasetExplorer` still imports it, even though `/dataset` currently redirects home.

No Repair-only frontend hook, API client, or type file exists. The page uses the shared `useApi` hook and the shared `TechniqueProfile` type.

## 2. Safe to disconnect

| Item | Current wiring | Disconnect effect |
| --- | --- | --- |
| Route `/repair` in `frontend/src/App.tsx` | Renders `RepairPage`. | Replace with a redirect to `/`, matching `/dataset` and `/constraints`. |
| `RepairPage` import in `App.tsx` | Used only by that route. | Remove with the route. |
| `GET /api/techniques/repair` in `backend/app/api/techniques.py` | Used by `RepairView` and `test_foundation.py`. | Reports does not call this route. Removing it does not change SoC, Technique 1, Technique 2, or Technique 3. `test_techniques_do_not_claim_results` must drop its repair request and the two BIRA/BISR assertions. |

Leave `build_repair_profile` in place when disconnecting the route. Reports calls the function directly.

## 3. Must preserve

### Unified SoC grouping engine

Do not delete or edit these files. `GroupingAdapter` imports them, and `UnifiedSoCEngine` constructs that adapter.

- `backend/app/techniques/repair_optimization/pmic_area_model.py`
- `backend/app/techniques/repair_optimization/pmic_controller_grouping.py`
- `backend/app/techniques/repair_optimization/pmic_grouping_adapter.py`
- `backend/app/techniques/repair_optimization/schemas.py`
- `backend/app/techniques/repair_optimization/__init__.py`
- `backend/app/services/soc_optimizer/adapters.py`
- `backend/app/services/soc_optimizer/engine.py`
- `backend/tests/test_pmic_controller_grouping.py`

`__init__.py` both re-exports the PMIC symbols and defines `optimize_repair`. Deleting the package init to remove the stub would break `from app.techniques.repair_optimization import optimize_repair` in `test_foundation.py`. The SoC adapter imports the submodules directly, so it does not need the stub, but the file is the package marker for the grouping modules.

### Repair profile used by Reports

- `backend/app/techniques/repair_optimization/profile.py` (`build_repair_profile`)
- `backend/app/services/report_service.py`

`GET /api/reports/readiness` builds four rows: scheduling, March, risk, and repair. The repair row title from the API is "Controller grouping and memory repair", with status "Blocked — no bitmap or repair-solution records". `/reports` is still a route. Removing this function changes that response. That is a Reports change, not a Repair-page change.

The profile reads shared raw columns (`has_repair`, `spare_rows`, `spare_cols`, `repaired_rows`, `repaired_cols`, `unrepairable`, `t_repair_ms`). It does not run BIRA, BISR, or the PMIC grouping optimizer.

### Shared data and calculations

Do not delete datasets or columns.

| Data | Who uses it |
| --- | --- |
| `memories.csv` column `has_repair` | Technique 1 inventory features, Technique 2 PMIC catalog, the repair profile, schema checks. |
| `die_results.csv` columns `repaired_rows`, `repaired_cols`, `unrepairable`, `t_repair_ms` | Repair profile, Technique 3 feature exclusion and governance, dataset quality checks. |
| `data/PMIC Dataset/generated/repair_resources.csv` | PMIC dataset validation and the generator. Not imported by `backend/app`. |
| `data/PMIC Dataset/generated/synthetic_repair_experiments.csv` | Same. Not imported by the Repair page or by `backend/app`. |

`optimize_repair` does not calculate a repair. It always raises `OptimizationRefused`. Leave it until a separate test cleanup is approved.

Shared frontend pieces that must stay: `useApi`, `QueryState`, `Status`, `SimpleBarChart`, and `TechniqueProfile` in `frontend/src/types/api.ts`.

## 4. Requires further investigation

| Item | Why it is not a delete target yet |
| --- | --- |
| Reports repair row | Exclusive to the readiness comparison, but the Reports page and `/api/reports/readiness` are outside this removal. Dropping the row changes a live API contract and `test_foundation.py` only asserts that every row has a null claimed reduction, not that four rows exist. Confirm before changing `report_service.py`. |
| `optimize_repair` | Exclusive refusal stub. Safe to keep. Removing it requires editing `test_other_optimization_entry_points_refuse` and the package init that also documents PMIC exports. |
| PMIC repair CSVs | Unused by the running Repair page. They are named as Layer 4 repair inputs in dataset validation and planning documents. Do not delete without a separate data-approval decision. |
| Historical docs and reports | `README.md`, `docs/SYSTEM_ARCHITECTURE.md`, Stage 15 docs, and technique reports mention `/repair` or this package. They are not runtime dependencies. Do not rewrite them as part of the page removal. |
| `DatasetExplorer` / `SimpleBarChart` | Not on the current router (`/dataset` redirects to `/`). The chart component is still imported, so it stays. |

## Impact on other techniques

| Module | Depends on the Repair page or `GET /api/techniques/repair`? | Depends on something inside `repair_optimization/`? |
| --- | --- | --- |
| Technique 1, Power-Aware Scheduling | No | No. It reads the `has_repair` column from the memory inventory. |
| Technique 2, March | No | No. The PMIC catalog exposes `has_repair` as a memory attribute. |
| Technique 3, Defect Risk / Fault Occurrence | No | No. Governance names `repaired_rows`, `repaired_cols`, and unrepairable dies. Those fields are not produced by this module. |
| Unified SoC | No | Yes. Area and controller grouping are implemented in this package and called through `GroupingAdapter`. |
| Reports | No HTTP dependency | Yes. Readiness includes `build_repair_profile`. |
| Overview | No | No |

Removing the page and redirecting `/repair` does not change scheduling, March, risk, fault occurrence, or SoC results. Removing the PMIC files in the same package would change SoC area and grouping.

## Recommended implementation sequence

Wait for approval. The recommended first change is the page only.

1. In `frontend/src/App.tsx`, replace the `/repair` route with `<Navigate to="/" replace />` and remove the `RepairPage` import.
2. Delete `frontend/src/pages/RepairPage.tsx`.
3. Delete `frontend/src/features/repair_optimization/RepairView.tsx`. Remove the directory if it is empty.
4. Delete `frontend/src/components/TechniqueView.tsx` after confirming it still has no other importer.
5. Leave `SimpleBarChart`, `useApi`, `TechniqueProfile`, the backend route, `profile.py`, `report_service.py`, the PMIC grouping modules, datasets, and tests unchanged in that change.
6. Run frontend typecheck and the production build.

A later, separate change can remove `GET /api/techniques/repair` and the two assertions in `test_techniques_do_not_claim_results`. Do that only with an explicit backend approval. Do not remove `build_repair_profile` in that change, because Reports still calls it.

Do not do any of the following in the page removal:

- Delete or edit the four `pmic_*.py` / `schemas.py` modules.
- Delete `optimize_repair` or `repair_optimization/__init__.py`.
- Change `report_service.py` or the Reports page.
- Change SoC adapters, the SoC engine, Technique 1 inventory, Technique 2, or Technique 3.
- Delete CSV files or drop `has_repair`, spare, or `t_repair_ms` columns.
- Rewrite historical reports.

## Approval boundary

No file outside this audit was changed. Implementation should wait for approval of the page-and-redirect sequence above. Backend route removal and the Reports row are separate decisions.
