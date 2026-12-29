# Three-Module Removal Audit

Read-only inspection. No application file was modified.

The sidebar already hides Defect Risk, Repair, and Reports. These routes are still mounted:

| Module | Route | Page |
| --- | --- | --- |
| Defect Risk | `/risk` | `RiskPage` → `Technique3GovernanceDashboard` |
| Repair | `/repair` | `RepairPage` → `RepairView` |
| Reports | `/reports` | `ReportsPage` → `ReportsView` |

`/fault-risk` is Technique 2 Fault Occurrence. It is not Defect Risk. Do not remove it.

## Dependency map

```text
Defect Risk  /risk
  App.tsx
    pages/RiskPage.tsx
      features/risk_prediction/RiskView.tsx
        Technique3GovernanceDashboard.tsx
          components/*  (governance, health, data quality, tiers, calibration, refusal)
          types/riskGovernance.ts
          GET /api/risk-prediction/governance
          GET /api/risk-prediction/data-quality
          GET /api/risk-prediction/model-health
          GET /api/risk-prediction/calibration-curves
          GET /api/risk-prediction/cutoffs-and-tiers
          GET /api/risk-prediction/refusal-explanation
          POST /api/risk-prediction/train-refusal-probe
  backend/app/api/risk_governance.py
    techniques/risk_prediction/governance_service.py
      techniques/risk_prediction/*  (trainer, calibrator, tiers, population, stores)
      backend/data/technique3/   locked diagnostic artifacts
      train_risk_model()  always raises OptimizationRefused

  Separate blocked profile, not the governance dashboard:
    GET /api/techniques/risk-prediction
      techniques/risk_prediction/profile.py  build_risk_profile
      raw memories.csv, die_results.csv, fail_events.csv

Repair  /repair
  App.tsx
    pages/RepairPage.tsx
      features/repair_optimization/RepairView.tsx
        components/TechniqueView.tsx
        GET /api/techniques/repair
          techniques/repair_optimization/profile.py  build_repair_profile
  optimize_repair() in repair_optimization/__init__.py
    always raises OptimizationRefused
    not used by the page

  Same folder, different engine, used by Unified SoC:
    pmic_area_model.py
    pmic_controller_grouping.py
    pmic_grouping_adapter.py
    schemas.py
      services/soc_optimizer/adapters.py  GroupingAdapter
      services/soc_optimizer/engine.py

Reports  /reports
  App.tsx
    pages/ReportsPage.tsx
      features/reports/ReportsView.tsx
        GET /api/reports/readiness
          app/api/techniques.py  readiness()
            app/services/report_service.py  build_report
              build_scheduling_profile   Technique 1 raw profile
              build_march_profile        Technique 2 raw profile
              build_risk_profile         Defect Risk raw profile
              build_repair_profile       Repair raw profile
  No download, export, PDF, or document generator exists.

Unified SoC governance link
  evaluate_configuration does not call the risk service.
  It writes fixed fields: technique3_refusal_guard_active,
  governance_safety_caveat, and a refusal disclosure.
  GET /api/soc-optimization/governance-context
    engine.get_governance_context
      RiskGovernanceAdapter
        RiskGovernanceService
  frontend fetchGovernanceContext() exists and has no caller.
  The current SoC page does not request that endpoint.

Overview
  GET /api/dashboard/overview
  Does not call Defect Risk, Repair, or Reports.
```

## 1. Exclusively used by these three modules

Safe frontend deletion candidates. Nothing else imports them.

Defect Risk:

- `frontend/src/pages/RiskPage.tsx`
- `frontend/src/features/risk_prediction/RiskView.tsx`
- `frontend/src/features/risk_prediction/Technique3GovernanceDashboard.tsx`
- `frontend/src/features/risk_prediction/components/GovernanceRefusalBanner.tsx`
- `frontend/src/features/risk_prediction/components/CalibrationCurvesChart.tsx`
- `frontend/src/features/risk_prediction/components/RiskTierAllocationSection.tsx`
- `frontend/src/features/risk_prediction/components/RefusalAuditModal.tsx`
- `frontend/src/features/risk_prediction/components/ModelHealthSection.tsx`
- `frontend/src/features/risk_prediction/components/ModelArchitectureCard.tsx`
- `frontend/src/features/risk_prediction/components/DataQualitySection.tsx`
- `frontend/src/types/riskGovernance.ts`

Repair:

- `frontend/src/pages/RepairPage.tsx`
- `frontend/src/features/repair_optimization/RepairView.tsx`
- `frontend/src/components/TechniqueView.tsx` (only importer is `RepairView`)

Reports:

- `frontend/src/pages/ReportsPage.tsx`
- `frontend/src/features/reports/ReportsView.tsx`

Backend pieces that have no remaining caller once the pages and the Reports row are gone:

- `backend/app/services/report_service.py`
- `build_repair_profile` in `backend/app/techniques/repair_optimization/profile.py`
- `build_risk_profile` in `backend/app/techniques/risk_prediction/profile.py`
- `GET /api/techniques/repair`
- `GET /api/techniques/risk-prediction`
- `GET /api/reports/readiness`
- Schema types `ReadinessRow` and `ReportComparison` in `backend/app/schemas/__init__.py` and their re-exports in `backend/app/schemas/models.py`
- Frontend type `ReportComparison` in `frontend/src/types/api.ts`

`backend/app/api/risk_governance.py` serves only `/api/risk-prediction/*`. Unified SoC does not call that router. It calls `RiskGovernanceService` directly. The router file is exclusive. The service is not.

There is no Repair-only or Reports-only export pipeline to delete.

## 2. Shared files that must stay

### Technique 2 Fault Occurrence

Do not treat `fault_risk` as Defect Risk.

- `frontend/src/pages/FaultRiskPage.tsx`
- `frontend/src/features/fault_risk/`
- `frontend/src/types/faultRisk.ts`
- `backend/app/techniques/fault_risk/`
- `backend/app/api/fault_risk.py`
- `backend/app/api/pmic_die_occurrence.py`
- `backend/app/api/experimental_mbist_events.py`
- Route `/fault-risk`

`build_report` methods on the die-occurrence and experimental-event services are Fault Occurrence reports. They are not `report_service.py`.

### Technique 1 and Technique 2 engines

Keep scheduling, March selection, March timing, the March checker, and the PMIC scheduling engine. On `backend/app/api/techniques.py`, keep:

- `GET /api/techniques/scheduling`
- `GET /api/techniques/march-selection`
- `POST /api/techniques/march-selection/check`
- `GET /api/techniques/march-timing`

`GET /api/techniques/march-timing` is used by the March page. The scheduling and March profile routes are not used by the current dashboards, but they belong to those techniques. `build_scheduling_profile` and `build_march_profile` stay even if Reports stops calling them.

### Unified SoC grouping

These files live under `repair_optimization` and are the SoC area and controller-grouping implementation:

- `backend/app/techniques/repair_optimization/pmic_area_model.py`
- `backend/app/techniques/repair_optimization/pmic_controller_grouping.py`
- `backend/app/techniques/repair_optimization/pmic_grouping_adapter.py`
- `backend/app/techniques/repair_optimization/schemas.py`
- `backend/app/techniques/repair_optimization/__init__.py`
- `backend/app/services/soc_optimizer/adapters.py`
- `backend/app/services/soc_optimizer/engine.py`
- `backend/tests/test_pmic_controller_grouping.py`

`__init__.py` also defines `optimize_repair`. Leave the package init in place. Deleting it to remove the stub removes the package that holds the grouping engine.

### Governance restriction still attached to SoC

`evaluate_configuration` does not load risk models. It always sets `technique3_refusal_guard_active` and `governance_safety_caveat`.

`GET /api/soc-optimization/governance-context` does load `RiskGovernanceService`. The current SoC page does not call `fetchGovernanceContext`, but the route is part of the SoC API. Keep these until that route is explicitly retired:

- `backend/app/techniques/risk_prediction/governance_service.py`
- The risk model, calibration, tier, population, and store modules it imports
- `train_risk_model` in `backend/app/techniques/risk_prediction/__init__.py`
- `backend/data/technique3/`
- `RiskGovernanceAdapter` and `engine.get_governance_context`
- `frontend/src/services/unifiedSocApi.ts` function `fetchGovernanceContext`
- `frontend/src/types/unifiedSoc.ts` governance response fields

`train_risk_model` always refuses. Tests in `test_foundation.py`, `test_pmic_march_extensions.py`, and the Technique 3 stage tests call it. Do not delete the refusal.

### Shared infrastructure and data

Keep the dataset loader, raw `memories.csv`, `die_results.csv`, and `fail_events.csv`, PMIC-7A data, Overview, `useApi`, `QueryState`, `SimpleBarChart`, and `TechniqueProfile`.

`has_repair` is a Technique 1 inventory feature and a Technique 2 catalog field. `repaired_rows` and `repaired_cols` are Technique 3 excluded-feature names. Do not drop those columns.

Do not delete:

- `data/PMIC Dataset/generated/repair_resources.csv`
- `data/PMIC Dataset/generated/synthetic_repair_experiments.csv`

No running page or `backend/app` module loads those two files. They are PMIC dataset artifacts, not the Repair page.

## 3. Shared files that need an edit to disconnect

Do not delete these files. Remove only the three-module wiring.

| File | Edit |
| --- | --- |
| `frontend/src/App.tsx` | Remove the three page imports. Redirect `/risk`, `/repair`, and `/reports` to `/`. Leave `/fault-risk`. |
| `backend/app/api/techniques.py` | Remove the risk, repair, and readiness handlers and their imports. Keep scheduling and March handlers. |
| `backend/app/schemas/__init__.py` and `backend/app/schemas/models.py` | Remove `ReadinessRow` and `ReportComparison` only after `report_service.py` and the readiness route are gone. |
| `frontend/src/types/api.ts` | Remove the `ReportComparison` type only after `ReportsView` is gone. Leave `TechniqueProfile`. |
| `backend/tests/test_foundation.py` | Stop requesting `/api/techniques/repair`, `/api/techniques/risk-prediction`, and `/api/reports/readiness`. Keep the `train_risk_model` and `optimize_repair` refusal checks if those functions stay. |

`backend/app/main.py` includes `risk_governance.router`. Removing that include is the disconnect for `/api/risk-prediction/*`. Leave the include in the first approved step if the service and SoC governance route stay.

## 4. Uncertain dependencies

| Item | Why it is unresolved |
| --- | --- |
| `GET /api/soc-optimization/governance-context` | Unused by the current SoC screen, but it is a live SoC route and it instantiates the Defect Risk governance service. Removing the service breaks this route. Removing only the Defect Risk page does not. |
| `backend/app/api/risk_governance.py` | Exclusive HTTP surface for `/risk`. Safe to unmount only after confirming the SoC governance route, which uses the service rather than this router, is still wanted. |
| `backend/data/technique3/` | Used by the governance service. The service code opens `.parquet` files. The tracked directory currently contains CSV and JSON artifacts, not parquet files. That mismatch already exists. Do not delete the directory in a page removal. |
| `optimize_repair` | Exclusive refusal stub inside the SoC grouping package init. The Repair page does not call it. Leave it unless a later test cleanup is approved. |
| Historical docs and reports | `README.md`, Stage 15 docs, and dashboard audits name these routes. They are not runtime dependencies. Do not rewrite them in the removal change. |
| Technique 3 stage tests | `test_technique3_stage*.py` and `test_risk_prediction_governance_api.py` exercise the risk package. They are not used by Technique 1, Technique 2, or SoC evaluation. Delete them only if the corresponding risk modules are deleted. |

## Impact on the modules that stay

| Remaining module | Effect of removing the three pages | Effect of also deleting the risk package or the PMIC grouping files |
| --- | --- | --- |
| Overview | None. It uses `/api/dashboard/overview`. | None from the page removal. |
| Technique 1 | None. Scheduling routes and the PMIC scheduler stay. | None, if `has_repair` stays on the inventory. |
| Technique 2 March and Fault Occurrence | None. `/march` and `/fault-risk` stay. | A mistaken delete of `fault_risk` would remove Fault Occurrence. |
| Unified SoC evaluation, presets, compare, and Pareto | None. Evaluation hardcodes the refusal caveat and does not call the risk service or the repair profile. | Deleting `pmic_area_model.py`, `pmic_controller_grouping.py`, or `schemas.py` breaks area and grouping. Deleting `RiskGovernanceService` breaks only `/api/soc-optimization/governance-context`. |

## Recommended removal sequence

Approve this sequence before editing. The first change is the three pages only.

1. In `App.tsx`, redirect `/risk`, `/repair`, and `/reports` to `/` with `<Navigate to="/" replace />`. Remove the three page imports. Do not change `/fault-risk`.
2. Delete the frontend files listed in section 1.
3. Leave every backend route, service, dataset, SoC adapter, and `train_risk_model` in place.
4. Run frontend typecheck and the production build.

A second change, only with separate approval, can remove the exclusive backend surface:

5. Delete `report_service.py`, `repair_optimization/profile.py`, and `risk_prediction/profile.py`.
6. Remove `GET /api/techniques/risk-prediction`, `GET /api/techniques/repair`, and `GET /api/reports/readiness` from `techniques.py`.
7. Remove the unused `ReadinessRow` and `ReportComparison` schema types.
8. Update `test_foundation.py` so it no longer calls those three routes.
9. Do not remove `GET /api/techniques/scheduling`, the March routes, `optimize_repair`, `train_risk_model`, the PMIC grouping modules, or `RiskGovernanceService`.

Do not, in either change:

- Delete `backend/app/techniques/fault_risk/` or `/fault-risk`.
- Delete the four PMIC grouping modules under `repair_optimization/`.
- Delete `backend/data/technique3/` or the PMIC repair CSVs.
- Change scheduling, March timing, March simulation, Overview, or SoC evaluation math.
- Unmount `/api/soc-optimization/governance-context` unless that SoC route is explicitly dropped.

## Risks

- The names collide. `fault_risk`, `RiskGovernanceAdapter`, and `repair_optimization` all sound like the modules being removed. Only the page, the blocked profiles, the readiness report, and the `/api/risk-prediction` router are the three modules. The grouping engine and Fault Occurrence are not.
- Removing `build_repair_profile` or `build_risk_profile` before Reports is disconnected will break `GET /api/reports/readiness`.
- Removing `RiskGovernanceService` while the SoC governance route remains will make that route fail. SoC preset comparison will still run, because evaluation does not call the service.
- `test_foundation.py` will fail if the three technique routes disappear and the test is not updated.
- Deleting `TechniqueView.tsx` is safe today. `SimpleBarChart.tsx` is not exclusive. `DatasetExplorer` still imports it.

No application file was changed. Wait for approval before the page-and-redirect sequence.
