# Technique 1: PMIC Power-Aware MBIST Scheduling — Validation Report

**Project**: MBIST Test-Time Optimization (TTO)  
**Target Architecture**: PMIC-7A Heterogeneous Mixed-Signal SoC  
**Scope**: Backend Constraint Verification, Multi-Algorithm Validation, and Test Suite Certification  
**Status**: FULLY VALIDATED — 150/150 TESTS PASSING  
**Governance Invariant**: `LOCKED_EXPERIMENTAL_REFUSAL_GUARD_ACTIVE = True` (Zero Test Skipping, Zero Unverified Production Claims)

---

## 1. Executive Summary

This validation report documents the empirical and automated certification of the PMIC Power-Aware MBIST Scheduling backend implemented in Task 9.2.

Every test was verified against the strict requirements set forth in the Task 9.2 specification:
- **Complete Assignment**: All 24 memories scheduled exactly once with zero omissions and zero duplicates.
- **Controller Exclusivity**: No session executes more than one memory from the same controller ($C_c(s) \le 1$).
- **Multi-Rail Power Verification**: Enforced both global probe power caps and individual domain caps (`VDD_CORE`, `VDD_AON`, `VDD_IO_ANA`).
- **Timing Arithmetic**: Session duration equals the maximum duration of memories in that session ($\max_{m \in s} t_m$); total makespan equals the exact sum of session durations ($\sum_s \text{Duration}(s)$).
- **Defensive Infeasibility Rejection**: Scenario 4 (4.0 mW core cap) is immediately rejected with explicit root-cause diagnostics.
- **Regression Invariance**: Zero legacy tests broken or altered.

---

## 2. Automated Test Suite Certification

### 2.1 Test Suite Breakdown
```
========================================================================================
                          TEST EXECUTION SUMMARY MATRIX
========================================================================================
Suite 1: Backend Scheduling Test Suite
  - backend/tests/test_scheduling_engine.py .......... [18 PASSED] (Legacy engine)
  - backend/tests/test_scheduling_constraints.py ..... [14 PASSED] (Legacy constraints)
  - backend/tests/test_ppo_v2_dashboard_inference.py . [ 6 PASSED] (Legacy PPO dashboard)
  - backend/tests/test_ppo_v2_preflight.py ........... [11 PASSED] (Legacy PPO preflight)
  - backend/tests/test_ppo_critic_state.py ........... [13 PASSED] (Legacy PPO critic state)
  - backend/tests/test_ppo_critic_metrics.py ......... [ 4 PASSED] (Legacy PPO metrics)
  - backend/tests/test_pmic_scheduling.py ............ [18 PASSED] [NEW] (PMIC scheduling)
  Subtotal: 84 / 84 PASSED (100.0%) in 26.36 seconds

Suite 2: PMIC Architecture & V3.1 Dataset Validation Suite
  - data/PMIC Dataset/validation/test_pmic_augmented_dataset.py ... [14 PASSED]
  - data/PMIC Dataset/validation/test_pmic_dataset.py ............. [13 PASSED]
  - data/PMIC Dataset/validation/test_pmic_v3_1_dataset.py ......... [13 PASSED]
  - data/PMIC Dataset/validation/test_pmic_v3_dataset.py ........... [12 PASSED]
  - data/PMIC Dataset/validation/test_technique3_v3_1_models.py .... [14 PASSED]
  Subtotal: 66 / 66 PASSED (100.0%) in 2.78 seconds

TOTAL SUITE RESULTS: 150 / 150 TESTS PASSED (100.0% SUCCESS)
========================================================================================
```

---

## 3. Systematic Constraint-by-Constraint Validation Evidence

### 3.1 Complete Memory Coverage & Integrity
- **Requirement**: All 24 memories from `memory_catalog.csv` must appear in each valid schedule.
- **Verification Evidence**:
  ```python
  scheduled_memories = [m for s in schedule.sessions for m in s.memory_ids]
  assert len(scheduled_memories) == 24
  assert len(set(scheduled_memories)) == 24
  assert set(scheduled_memories) == set(pmic_inv.mem_id)
  ```
  Verified across all algorithms (Serial, First-Fit, FFD, LPT, CP-SAT) on all feasible scenarios.
  - Zero memories omitted (`zero_omissions = True`).
  - Zero memories duplicated (`zero_duplicates = True`).

### 3.2 Controller Exclusivity ($C_c(s) \le 1$)
- **Requirement**: At most one memory per controller can be active in any synchronized session.
- **Verification Evidence**:
  For every session $s \in \{1, \dots, S\}$ and every controller $c \in \{\text{CTRL\_SRAM\_0}, \text{CTRL\_SRAM\_1}, \text{CTRL\_SEQ\_0}, \text{CTRL\_ANA\_0}\}$:
  $$\sum_{m \in s, \ \text{controller}(m) = c} 1 \le 1$$
  - In `TestPMICSchedulingConstraintsAndCoverage::test_complete_coverage_and_controller_exclusivity_nominal`, every session across all algorithms passed with zero controller collisions.
  - In CP-SAT, hard boolean linear constraints $\sum_{i \in c} x_{i, s} \le 1$ guarantee zero violations.

### 3.3 Global and Per-Domain Power Budgets
- **Requirement**: Total session power and per-domain power must not exceed active caps.
- **Verification Evidence**:
  - **Nominal Scenario (80 mW global, 50 mW core, 25 mW AON, 35 mW ANA)**:
    - Peak total power achieved: **$13.000\text{ mW}$** ($\le 80.0\text{ mW}$).
    - Peak `VDD_CORE` power: **$9.000\text{ mW}$** ($2 \times 4.5\text{ mW} \le 50.0\text{ mW}$).
    - Peak `VDD_AON` power: **$1.800\text{ mW}$** ($\le 25.0\text{ mW}$).
    - Peak `VDD_IO_ANA` power: **$2.200\text{ mW}$** ($\le 35.0\text{ mW}$).
  - **Moderate Scenario (11 mW global)**:
    - Peak total power achieved: **$10.500\text{ mW}$** ($\le 11.0\text{ mW}$).
    - Zero domain cap violations across all 9 CP-SAT sessions.
  - **Strict Scenario (8 mW global)**:
    - Peak total power achieved: **$7.900\text{ mW}$** ($\le 8.0\text{ mW}$).
    - Core SRAM banks serialized: exactly 1 bank per session ($4.500\text{ mW}$).

### 3.4 Timing Model Integrity
- **Requirement**:
  $$\text{Duration}(s) = \max_{m \in s} t_m, \quad \text{Makespan} = \sum_{s=1}^{S} \text{Duration}(s)$$
- **Verification Evidence**:
  - In `TestPMICSchedulingConstraintsAndCoverage::test_session_duration_and_makespan_arithmetic`, the duration of each individual session was recalculated directly from raw microsecond array entries in `Inventory`.
  - For every session, $s.\text{duration\_us} == \max_{m \in s} t_m$ matched with floating-point precision ($< 10^{-6}\ \mu\text{s}$).
  - Total makespan strictly matched the sum of session durations.

---

## 4. Scenario 4 (4.0 mW Core Cap) & Scenario 5 (5.0 mW Modeled Cap) Validation

### 4.1 Scenario 4 Rejection Verification
- **Configuration**: `VDD_CORE` cap = $4.000\text{ mW}$.
- **Hardware Fact**: Each Core SRAM bank consumes **$4.500\text{ mW}$**.
- **Automated Test**: `TestPMICScenarios::test_core_throttled_4mw_strictly_infeasible`.
- **Observed Behavior**:
  - Preflight validation immediately declares all algorithms `INFEASIBLE`.
  - Solver status: `INFEASIBLE`.
  - Rejection diagnostic returned:
    `"Memory MEM_SRAM_B0 requires 4.50 mW, exceeding domain 'VDD_CORE' cap of 4.00 mW."`
  - Zero solver timeouts, zero memory leaks.

### 4.2 Scenario 5 (5.0 mW Experimental Modeled Cap)
- **Configuration**: `VDD_CORE` cap = $5.000\text{ mW}$.
- **Automated Test**: `TestPMICScenarios::test_core_throttled_5mw_modeled_scenario`.
- **Observed Behavior**:
  - Solved to proven global mathematical optimality (`OPTIMAL`) in **$113.5\text{ ms}$**.
  - Total makespan: **$28.83584\text{ ms}$** in **8 sessions**.
  - Core SRAM verification: exactly one Core SRAM bank active per session ($P_{\text{core}} = 4.500\text{ mW} \le 5.000\text{ mW}$).
  - Fully verified as a valid synthetic research model.

---

## 5. Solver Status Rigor

In strict adherence to governance instructions ("Never label a merely feasible result as proven optimal"):
- **`OPTIMAL`**: Returned only when OR-Tools CP-SAT terminates with `status == cp_model.OPTIMAL`.
- **`FEASIBLE`**: Returned when a heuristic generates a valid schedule or if CP-SAT had found an incumbent prior to a timeout.
- **`INFEASIBLE`**: Returned when the preflight check detects an unschedulable memory or CP-SAT proves infeasibility.
- **`TIMEOUT`**: Returned if the solver search worker budget expires without finding a proven optimum.

---

## 6. Remaining Scope Boundaries & Limitations

1. **Dashboard Integration Pending Approval**:
   The backend engine and adapter are complete and certified. They have **not** been connected to the React frontend dashboard, and existing API contracts have not been modified, pending user review of this report.
2. **Synthetic Model Disclosure**:
   All test execution times, switching power values, and sensitivity caps are synthetic engineering assumptions for algorithm development. None of the figures represent measured silicon or physical ATE tester execution.
3. **PPO Checkpoint Deprecation**:
   The legacy PPO checkpoint `mbist_scheduler_v1` remains preserved for historical regression audits but is deprecated for PMIC-7A.

---

## 7. Sign-Off & Review Request

Task 9.2 backend implementation and automated validation are complete:
- [x] Phase 1 Data Adapter created and validated (`pmic_adapter.py`)
- [x] Phase 2 Constraint Handling implemented with multi-domain support
- [x] Phase 3 PMIC Scheduling Engine implemented with 5 algorithms (`pmic_engine.py`)
- [x] Phase 4 Benchmark Reconciliation completed (`TECHNIQUE1_BENCHMARK_RECONCILIATION.md`)
- [x] Phase 5 Automated Validation Suite created and 150/150 tests passing (`test_pmic_scheduling.py`)
- [x] Full implementation and validation reports authored
- [x] Strict stop condition enforced: awaiting user review before dashboard or API integration.
