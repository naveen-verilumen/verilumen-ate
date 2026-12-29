# Technique 1: Power-Aware MBIST Scheduling — Constraint Validation Report

**Document ID:** `REPORT-TECH1-CONSTRAINT-V1.0`  
**Date:** 2026-11-16  
**Auditor:** Automated MBIST Scientific & Architecture Audit System  
**Subject:** Constraint Verification, Feasibility Boundaries, and Timing Hierarchy for PMIC-7A Architecture  
**Authoritative Sources:** `memory_catalog.csv`, `pmic_memory_architecture.json`, `memory_architecture_specification.md`  

---

## 1. Executive Summary

This report provides the mathematical and architectural validation of all hardware, power, and timing constraints for the **PMIC-7A MBIST scheduling domain**. It establishes the exact hierarchy of timing baselines, analyzes the feasibility of power stress scenarios, and resolves the relationship between theoretical asynchronous lower bounds and actual feasible synchronized schedules.

### Key Governance Invariant:
> [!IMPORTANT]
> **Reporting Distinction Mandate:**
> A theoretical asynchronous lower bound must **NEVER** be reported as an achieved or feasible test schedule. In physical ATE testing with block-synchronized MBIST sessions, synchronization wait times are unavoidable. The achieved test time is strictly the synchronized session makespan.

---

## 2. Comprehensive Constraint Verification Matrix

All 24 memories and constraints were verified against hardware specifications:

### Table 2.1: PMIC-7A Hardware Constraint Audit

| Constraint Class | Physical Mechanism | Specification in PMIC-7A | Enforcement in Solver | Verification Status |
| :--- | :--- | :--- | :--- | :---: |
| **Memory Completeness** | All embedded memories must be tested | Exactly 24 memories ($M=24$) | Each memory assigned to exactly one session ($\sum_s x_{i,s} = 1$) | **100% VERIFIED** (Zero duplicates, zero omissions) |
| **Controller Exclusivity** | Physical test bus exclusivity | 4 controllers, $C \le 1$ | $\sum_{i \in C_c} x_{i,s} \le 1, \quad \forall c, s$ | **100% VERIFIED** (Hard constraint enforced) |
| **Global Power Cap** | Tester probe card current limit | Nominal: $80.0\text{ mW}$; Stress: $11.0\text{ mW}, 8.0\text{ mW}$ | $\sum_i P_i \cdot x_{i,s} \le P_{\text{cap}}, \quad \forall s$ | **100% VERIFIED** (Integer-scaled power summation) |
| **Power Domain Caps** | On-chip rail LDO / PMIC regulator limit | `VDD_CORE`: 50 mW (Nominal) / 4.0 mW (Throttled)<br/>`VDD_AON`: 25 mW / 2.5 mW<br/>`VDD_IO_ANA`: 35 mW / 3.0 mW | $\sum_{i \in D_d} P_i \cdot x_{i,s} \le P_{\text{domain\_cap}}, \quad \forall d, s$ | **AUDITED** (Domain caps active in CP-SAT) |
| **IR-Drop Zone Limits** | Localized metal grid current density | 4 zones (`Z00`, `Z01`, `Z10`, `Z11`) | $\sum_{i \in Z_z} P_i \cdot x_{i,s} \le P_{\text{zone\_cap}}, \quad \forall z, s$ | **100% VERIFIED** (Checked per quadrant) |

---

## 3. Hierarchy of Timing Baselines & Bounds

To eliminate ambiguity, Technique 1 defines three distinct timing baselines:

```
┌────────────────────────────────────────────────────────────────────────┐
│ TIMING BASELINE HIERARCHY (PMIC-7A Architecture)                       │
├────────────────────────────────────────────────────────────────────────┤
│ 1. SERIAL EXECUTION BASELINE:                                          │
│    └── Makespan = 46.85824 ms (24 sequential sessions)                 │
│                                                                        │
│ 2. ACTUAL FEASIBLE SYNCHRONIZED SCHEDULE (Optimal CP-SAT / FFD):       │
│    └── Makespan = 18.02240 ms (8 synchronized block sessions)          │
│    └── Time Saved vs. Serial = 28.83584 ms (61.54% test time savings)  │
│                                                                        │
│ 3. THEORETICAL ASYNCHRONOUS LOWER BOUND:                               │
│    └── Makespan = 14.41792 ms (Critical path on CTRL_SRAM_0 / 1)       │
│    └── Unachievable under synchronized session ATE architectures       │
└────────────────────────────────────────────────────────────────────────┘
```

### Table 3.1: Quantitative Comparison of Timing Models

| Timing Model | Makespan ($\mu\text{s}$) | Makespan (ms) | Sessions | Feasibility on ATE | Physical Meaning |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Serial Baseline** | $46,858.24$ | **$46.85824$** | 24 | Feasible | Tests every memory sequentially in isolation ($C=1$). |
| **Synchronized Feasible Schedule** | $18,022.40$ | **$18.02240$** | **8** | **FEASIBLE & CERTIFIED** | Actual achieved schedule under block-synchronized ATE MBIST execution. |
| **Theoretical Asynchronous Bound**| $14,417.92$ | **$14.41792$** | Continuous | **UNACHIEVABLE IN BLOCK TEST** | Mathematical limit if each memory started asynchronously without session barrier. |

---

## 4. Mathematical Root Cause of the 3.60 ms Synchronization Gap

A critical finding of this audit is explaining why the actual feasible synchronized makespan is **$18.02240\text{ ms}$**, exactly **$3.60448\text{ ms}$ longer** than the theoretical asynchronous bound ($14.41792\text{ ms}$):

1. **Controller Workloads:**
   - `CTRL_SRAM_0`: 4 Core SRAMs $\times 3.60448\text{ ms} = \mathbf{14.41792\text{ ms}}$.
   - `CTRL_SRAM_1`: 4 Core SRAMs $\times 3.60448\text{ ms} = \mathbf{14.41792\text{ ms}}$.
   - `CTRL_ANA_0`: 4 ADC FIFOs ($4 \times 2.25280 = 9.01120\text{ ms}$) + 4 Comm Buffers ($4 \times 0.90112 = 3.60448\text{ ms}$) = $\mathbf{12.61568\text{ ms}}$.
   - `CTRL_SEQ_0`: 4 Patch RAMs ($4 \times 0.90112 = 3.60448\text{ ms}$) + 4 Trim RF ($4 \times 0.45056 = 1.80224\text{ ms}$) = $\mathbf{5.40672\text{ ms}}$.
2. **Asynchronous Idealization:**
   In an idealized continuous asynchronous model, `CTRL_ANA_0` finishes all 8 of its memories in $12.62\text{ ms}$ and goes idle, while `CTRL_SRAM_0` and `CTRL_SRAM_1` continue until $14.42\text{ ms}$.
3. **Synchronized Block Execution Reality:**
   Under standard ATE MBIST hardware architectures, tests are dispatched in **synchronized sessions**:
   - All tests in Session $s$ start simultaneously at $T_s$.
   - Next Session $s+1$ cannot begin until *every* memory in Session $s$ has finished ($T_{s+1} = T_s + \max_{i \in s} t_i$).
   - Because `CTRL_SRAM_0` and `CTRL_SRAM_1` each have 4 memories, they require at least 4 sessions of duration $3.60448\text{ ms}$ ($4 \times 3.60448 = 14.41792\text{ ms}$).
   - In those 4 sessions, `CTRL_ANA_0` can execute its 4 ADC FIFOs ($2.25280\text{ ms}$ each), as they finish within the $3.60448\text{ ms}$ window.
   - However, `CTRL_ANA_0` has **eight (8) memories in total**. Because $C \le 1$, `CTRL_ANA_0` **strictly requires a minimum of 8 sessions**.
   - The remaining 4 memories on `CTRL_ANA_0` (the 4 Comm Buffers, each $0.90112\text{ ms}$) **cannot run in the first 4 sessions** because `CTRL_ANA_0` is already occupied by the ADC FIFOs.
   - Consequently, these 4 Comm Buffers must execute in **4 additional sessions**, each having a duration of $0.90112\text{ ms}$:
     $$\text{Added Makespan} = 4 \times 0.90112\text{ ms} = \mathbf{3.60448\text{ ms}}$$
   - Adding this to the 4 Core SRAM sessions:
     $$\text{Makespan}_{\text{sync}} = 14.41792\text{ ms} + 3.60448\text{ ms} = \mathbf{18.02240\text{ ms}}$$

---

## 5. Feasibility Audit of Sensitivity Stress Scenarios

### Table 5.1: Multi-Scenario Feasibility & Makespan Audit

| Scenario ID | Description | Power Cap ($P_{\text{cap}}$) | Controller Exclusivity ($C \le 1$) | Feasible Sessions | Achieved Makespan (ms) | Time Saved vs. Serial | Feasibility Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Scenario 1** | Nominal Unconstrained | $80.0\text{ mW}$ | Enforced | 8 | **$18.02240$** | $61.54\%$ | **FEASIBLE & OPTIMAL** |
| **Scenario 2** | Moderate Margin | $11.0\text{ mW}$ | Enforced | 9 | **$24.33024$** | $48.08\%$ | **FEASIBLE (Interleaved)** |
| **Scenario 3** | Strict Sensitivity | $8.0\text{ mW}$ | Enforced | 8 | **$28.83584$** | $38.46\%$ | **FEASIBLE (SRAM Serialized)**|
| **Scenario 4** | Core Domain Throttled | $P_{\text{core}} \le 4.0\text{ mW}$ | Enforced | None | — | — | **MATHEMATICALLY INFEASIBLE** |

### Critical Finding on Scenario 4 (Core Domain Throttling):
- In `pmic_memory_architecture.json` line 31 and `memory_architecture_specification.md` line 163, Scenario 4 proposes `throttled_sensitivity_cap_mw: 4.0` for `VDD_CORE`.
- However, each Core SRAM bank (`MEM_SRAM_B0` through `MEM_SRAM_B7`) consumes **$4.5\text{ mW}$ individually**.
- Since $4.5\text{ mW} > 4.0\text{ mW}$, a single Core SRAM memory alone violates the cap ($P_i > P_{\text{cap}}$).
- **Audit Conclusion:** A $4.0\text{ mW}$ core domain cap renders all 8 Core SRAM banks **completely unschedulable**. To achieve the intended physical serialization of the two SRAM controllers without making single memories unschedulable, the core cap must be set between single and double memory power ($4.5\text{ mW} \le P_{\text{core\_cap}} < 9.0\text{ mW}$, e.g. $5.0\text{ mW}$).
