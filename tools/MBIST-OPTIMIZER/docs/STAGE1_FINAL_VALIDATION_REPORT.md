# Stage 1 Final Backend Validation Report

**Date:** 2026-12-21  
**Scope:** Post-Stage-1 cleanup backend regression validation, failure classification against pre-cleanup baseline evidence, individual execution of expensive Stage 1 tests, and frontend typecheck.  
**Preservation:** No application code, tests, datasets, configuration, baselines, Stage 1 backup, or cleanup audit files were modified. Stage 2 archival has **not** been started.

---

## 1. Executive Summary

- **Regressions caused by Stage 1 cleanup:** **0** (all **1,285** passing backend tests pass, and all **26** failures match the `2026-12-11` pre-cleanup baseline 1:1 by test nodeid and error message).
- **Previously timed-out Stage 1 tests:** Both `test_split_generation_determinism` (`34.76s`) and `test_outer_test_label_masking_invariance` (`718.68s`) **PASSED** when executed individually without a `30s` timeout.
- **Frontend typecheck (`tsc --noEmit`):** **PASSED** (0 errors).

---

## 2. Exact Commands & Test Results

### 2.1 Full Backend Suite (61 Test Files with Per-File / Per-Test Timeouts)
Executed from `MBIST-OPTIMIZER\backend`:
```powershell
.\.venv\Scripts\python.exe "C:\Users\Keerthan\.gemini\antigravity\brain\13378da3-6aa8-4ef1-8e40-45b71431112a\scratch\run_pytest_with_timeout.py"
```
*(Runs `.\.venv\Scripts\python.exe -m pytest <file> -v -p no:cacheprovider` with a `60s` per-file timeout and `30s` per-test drill-down on any timed-out file.)*

- **Passed:** `1,283`
- **Failed:** `26` (across 5 files)
- **Skipped:** `0`
- **Timed out (at 30s limit):** `2` (`tests/test_technique3_stage1_validation.py::test_split_generation_determinism` and `test_outer_test_label_masking_invariance`)

### 2.2 Individual Runs of the Two Expensive Stage 1 Tests (No Short Timeout)
Executed from `MBIST-OPTIMIZER\backend`:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_technique3_stage1_validation.py::test_split_generation_determinism -v -p no:cacheprovider
.\.venv\Scripts\python.exe -m pytest tests/test_technique3_stage1_validation.py::test_outer_test_label_masking_invariance -v -p no:cacheprovider
```

| Test Case | Outcome | Pytest Duration | Total Wall Time | Root Cause of Long Runtime |
| :--- | :---: | :---: | :---: | :--- |
| `tests/test_technique3_stage1_validation.py::test_split_generation_determinism` | **PASSED** | `34.76s` | `35.61s` | Calls `LoloSplitter.generate_splits()` twice (`~17–18s` each) over 72,721 dies × 20 outer folds × 25 inner/nested partitions. |
| `tests/test_technique3_stage1_validation.py::test_outer_test_label_masking_invariance` | **PASSED** | `718.68s` (`0:11:58`) | `719.65s` | Calls `LoloSplitter.generate_splits()` once, then loops over all 20 outer folds calling `generate_splits()` 20 more times (`21` total full split generations). |

### 2.3 Combined Full-Suite Accounting (All 1,311 Backend Tests)
- **Passed:** `1,285` (`1,283 + 2`)
- **Failed:** `26` (all pre-existing; see Section 3)
- **Skipped:** `0`
- **Timed out:** `0` (when given >12 minutes for `test_outer_test_label_masking_invariance`)

### 2.4 Focused Verification of the 5 Failing Files
Executed from `MBIST-OPTIMIZER\backend`:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_march_selection_checker.py tests/test_pmic_march_extensions.py tests/test_pmic_march_selection_api.py tests/test_risk_prediction_governance_api.py tests/test_selection_checker_validation.py -v --tb=line -p no:cacheprovider
```
- **Result:** `37 passed, 26 failed` in `10.25s`.

### 2.5 Frontend Typecheck
Executed from `MBIST-OPTIMIZER\frontend`:
```powershell
npm run typecheck
```
- **Result:** `tsc --noEmit` exited with code `0` (0 errors).

---

## 3. Failure Classification (26 Failures Across 5 Files)

Every failure was compared directly against the pre-cleanup full-suite baseline log recorded on **2026-12-11** (`26 failed, 1261 passed` in `820.72s`). All 26 failing test nodeids and assertion errors match the pre-cleanup baseline identically.

| Test File | Failed / Total | Failing Test Nodeids | Observed Error | Classification | Evidence |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `tests/test_march_selection_checker.py` | 2 / 8 | `test_invalid_inputs_are_rejected`, `test_check_endpoint_and_existing_profile_stay_separate` | `POST /api/techniques/march-selection/check` returns `410 Gone` instead of `422`/`200`. | **Pre-existing** | Identical `410 == 422` and `410 == 200` failures recorded in `2026-12-11` pre-cleanup log. |
| `tests/test_selection_checker_validation.py` | 2 / 6 | `test_repeated_api_results_match_the_simulator_trace`, `test_invalid_inputs_are_rejected_without_deduplication` | `POST /api/techniques/march-selection/check` returns `410 Gone` instead of `200`/`422`. | **Pre-existing** | Identical `410 == 200` and `410 == 422` failures recorded in `2026-12-11` pre-cleanup log. |
| `tests/test_pmic_march_selection_api.py` | 18 / 18 | All 18 tests (`test_get_pmic_march_memories` through `test_regression_pmic_scheduling_and_legacy_checker`) | `/api/march-selection/pmic/...` and `/api/techniques/march-selection/check` return `410 Gone`. | **Pre-existing** | All 18 identical `410` failures recorded in `2026-12-11` pre-cleanup log. |
| `tests/test_pmic_march_extensions.py` | 3 / 17 | `test_authoritative_40_fault_catalog_audit`, `test_frozen_modules_unmodified`, `test_experimental_refusal_guard_active` | Relative `Path("data/PMIC Dataset/generated/fault_catalog.csv")` / `Path("backend/app/...")` not found when `pytest` runs with CWD `backend/`. | **Pre-existing** | Identical `AssertionError` on relative paths recorded in `2026-12-11` pre-cleanup log (CWD assumption). |
| `tests/test_risk_prediction_governance_api.py` | 1 / 14 | `test_risk_route_preservation` | `assert 'to="/risk"' in layout_content` fails in `frontend/src/layouts/AppLayout.tsx`. | **Pre-existing** | Identical `AppLayout.tsx` assertion failure recorded in `2026-12-11` pre-cleanup log. |

**Regression Count:** **0 regressions** (and **0 unverified** failures). Note also that all Stage-1-cleanup-sensitive suites—including `test_memory_profile_api.py` (`20/20` passed), `test_pmic_memory_profile.py` (`4/4` passed), `test_pmic_overview_dashboard.py` (`6/6` passed), `test_pmic_scheduling.py` (`27/27` passed), and `test_pmic_api.py` (`21/21` passed)—passed 100%.

---

## 4. Timeout Findings & Remaining Risks

1. **Why the earlier `pytest -q` run appeared stalled:** `test_outer_test_label_masking_invariance` alone takes **~12 minutes (`718.68s`)** because it runs `LoloSplitter.generate_splits()` 21 times sequentially over 72,721 dies. Combined with the rest of `test_technique3_stage1_validation.py` (~`115s` for the other 17 tests) and `test_word_memory_catalog_geometry.py` (`51.61s`), an unsplit full-suite run takes ~`15–25` minutes depending on CPU contention, which can easily look like a hang under `-q` (no per-test output).
2. **Pre-existing `410 Gone` and CWD-sensitive tests:** 22 tests target removed/deprecated `410 Gone` March-selection endpoints, 3 tests assume repository-root CWD instead of `backend/`, and 1 test checks a removed `/risk` route string in `AppLayout.tsx`. These were not caused by Stage 1 cleanup and remain unaddressed per the no-modification rule.
3. **Stage 2 archival pending:** Stage 2 (`ARCHIVE` moves) has not been started and awaits explicit approval.
