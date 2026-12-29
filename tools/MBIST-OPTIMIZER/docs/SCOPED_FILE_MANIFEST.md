# Scoped file manifest

Source of truth: the reviewed INCLUDE/EXCLUDE audit for Memory Scheduling Agent, Failure Analysis, Overview, and shared dependencies.

## INCLUDE

### Runtime backend

- `backend/app/main.py`
- `backend/app/core/**`
- `backend/app/data/**`
- `backend/app/artifacts/**`
- `backend/app/api/health.py`, `dataset.py`, `dashboard.py`, `memory_profile.py`, `techniques.py`
- `backend/app/api/scheduling_constraints.py`, `scheduling_engine.py`, `pmic_scheduling.py`, `pmic_cycle_power.py`
- `backend/app/api/fault_risk.py`, `pmic_die_occurrence.py`, `experimental_mbist_events.py`
- `backend/app/schemas/**` except deleted `pmic_march_selection.py`
- `backend/app/services/**` except deleted `report_service.py`
- `backend/app/techniques/scheduling/**` except deleted `logical_partitions.py`
- `backend/app/techniques/fault_risk/**`
- `backend/app/techniques/march_selection/timing.py` and `__init__.py`

### Runtime frontend

- `frontend/src/App.tsx`, `main.tsx`, `index.css`, `vite-env.d.ts`
- `frontend/src/layouts/AppLayout.tsx`
- `frontend/src/pages/OverviewPage.tsx`, `SchedulingPage.tsx`, `SchedulingAnalyticsPage.tsx`, `FaultRiskPage.tsx`
- `frontend/src/features/dashboard/**`
- `frontend/src/features/scheduling/**`
- `frontend/src/features/fault_risk/**`
- `frontend/src/features/scheduling_visualization_lab/LabCharts.tsx`, `deriveSchedule.ts`, `formatLab.ts`
- Shared hooks, services, types, `Status.tsx`, `formatDuration.ts`

### Config, data, models

- `config/scheduling_constraints.json`
- `config/technique1_training.json`
- `config/technique1_training_v2.json`
- `data/raw/memories.csv`, `die_results.csv`, `fail_events.csv`
- `data/PMIC Dataset/config/pmic_memory_architecture.json`
- `data/PMIC Dataset/manifest.json`
- `data/PMIC Dataset/architecture/memory_architecture_specification.md`
- `data/PMIC Dataset/generated/memory_catalog.csv`
- `data/PMIC Dataset/generated/die_master.csv`
- `data/PMIC Dataset/generated/power_profiles.csv`
- `data/PMIC Dataset/generated/march_catalog.csv`
- `data/PMIC Dataset/generated/controller_map.csv`
- `data/PMIC Dataset/generated/memory_test_results.csv`
- `data/PMIC Dataset/generated/mbist_failure_events/mbist_failure_events.csv`
- `data/PMIC Dataset/generated/mbist_failure_events/mbist_failure_dataset_documentation.md`
- `data/PMIC Dataset/documentation/**`
- `reports/memory_profiling/**`
- `backend/models/**`
- `reports/technique1/**/*.pt`

### Tests and packaging

- Remaining `backend/tests/test_*.py`
- Remaining `frontend/tests/**`
- `backend/requirements.txt`
- `frontend/package.json`, `package-lock.json`, Vite/Tailwind/TypeScript config
- `artifacts/manifest.json`
- `scripts/restore_artifacts.py`, `scripts/build_artifact_manifest.py`
- `docs/SCOPED_PACKAGE.md`, `docs/SCOPED_FILE_MANIFEST.md`, `docs/DEPENDENCIES.md`, `docs/ARTIFACT_RESTORE.md`
- Scheduling, dashboard, and cycle-power documentation retained under `docs/` and `reports/dashboard`, `reports/scheduling`, `reports/technique1`

## SHARED, retained

- `backend/app/techniques/march_selection/timing.py`
- `data/PMIC Dataset/generated/march_catalog.csv`
- `data/raw/*.csv`
- Memory-profile provenance files listed above
- `scikit-learn`, `joblib`, `scipy`, `pandas`, `numpy`, FastAPI stack
- Frontend React, Vite, Tailwind, Recharts, lucide-react, puppeteer

## EXCLUDE

March selection, Hierarchical MBIST, Dynamic Test Ordering, MLEA, Technique 3, repair, reports UI, fault simulation, Technique 3 artifacts, `lightgbm`, `pyarrow`, and exclusive generator/validation trees.
