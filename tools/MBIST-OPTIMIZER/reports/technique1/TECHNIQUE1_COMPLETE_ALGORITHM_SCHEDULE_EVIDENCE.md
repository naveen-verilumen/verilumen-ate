# Technique 1: PMIC MBIST Scheduling — Complete Multi-Algorithm Schedule Evidence

**Project**: MBIST Test-Time Optimization (TTO)  
**Target Architecture**: PMIC-7A Heterogeneous Mixed-Signal SoC (24 Memories, 4 Controllers, 3 Power Domains)  
**Scope**: Exhaustive Session-by-Session Evidence for All Algorithms Across All Feasible Scenarios  
**Governance Status**: DOCUMENTATION CERTIFIED  
**Invariant**: `LOCKED_EXPERIMENTAL_REFUSAL_GUARD_ACTIVE = True` (Zero Test Skipping, Zero Unverified Silicon Claims)

> [!IMPORTANT]
> **Mandatory Modeling Disclosure**  
> All test execution durations, switching power values, and sensitivity caps reported herein are **synthetic engineering assumptions** for optimization research. No physical silicon or actual ATE validation has been performed. All optimality claims refer exclusively to being **proven optimal under the specified mathematical scheduling model and modeled constraints**.

---

## 1. Executive Summary & Verification Matrix

This document provides the exhaustive session-by-session telemetry for all five implemented algorithms:
1. **Serial Baseline** (Single-memory uncoordinated execution)
2. **First-Fit (FF)** (Natural catalog order greedy bin packing)
3. **First-Fit Decreasing (FFD)** (Duration-descending greedy bin packing)
4. **Longest Processing Time (LPT)** (Duration-descending minimum-makespan bin packing)
5. **CP-SAT** (OR-Tools exact Mixed-Integer Programming solver)

Across all five evaluated scenarios:
- **Nominal Unconstrained (80.0 mW)**
- **Sensitivity Moderate Margin (11.0 mW)**
- **Sensitivity Strict Sensitivity (8.0 mW)**
- **Core Domain Throttled Modeled (5.0 mW)**
- **Core Domain Throttled Infeasible (4.0 mW)**

### Table 1.1: Multi-Algorithm Makespan and Session Matrix

| Scenario | Power Caps | Serial | First-Fit | FFD | LPT | CP-SAT (Exact) | CP-SAT Advantage |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Nominal** | Global: 80 mW<br>Core: 50 mW | 46.86 ms (24s) | 18.02 ms (8s) | 18.02 ms (8s) | 18.02 ms (8s) | **18.02240 ms (8s)** | Tied at model optimum |
| **Moderate** | Global: 11 mW<br>Core: 50 mW | 46.86 ms (24s) | 28.84 ms (8s) | 27.03 ms (12s) | 25.23 ms (12s) | **24.33024 ms (9s)** | **CP-SAT wins by 0.90 ms vs LPT, 2.70 ms vs FFD** |
| **Strict** | Global: 8 mW<br>Core: 50 mW | 46.86 ms (24s) | 37.85 ms (12s) | 28.84 ms (8s) | 28.84 ms (8s) | **28.83584 ms (8s)** | CP-SAT and FFD achieve exact model optimum |
| **Core 5.0 mW** | Global: 80 mW<br>Core: 5.0 mW | 46.86 ms (24s) | 28.84 ms (8s) | 28.84 ms (8s) | 28.84 ms (8s) | **28.83584 ms (8s)** | Exact model optimum under core serialization |
| **Core 4.0 mW** | Global: 80 mW<br>Core: 4.0 mW | INFEASIBLE | INFEASIBLE | INFEASIBLE | INFEASIBLE | **INFEASIBLE** | Rejection: Core SRAM (4.5 mW) > 4.0 mW cap |

---

## 2. Scenario 1: Nominal Unconstrained (80.0 mW Global Cap)

- **Configured Global Power Cap**: `80.0 mW`
- **Configured Domain Caps**: `VDD_CORE`: `50.0 mW`, `VDD_AON`: `25.0 mW`, `VDD_IO_ANA`: `35.0 mW`
- **Controller Exclusivity**: Enforced ($C_c(s) \le 1$ for all controllers)

#### 1. OR-Tools CP-SAT (Exact Production Optimizer)
- **Total Makespan**: `18.02240 ms`
- **Session Count**: `8`
- **Peak Power**: `13.000 mW`
- **Status**: `OPTIMAL` (Solver Status: `OPTIMAL`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0, MEM_SEQ_P0, MEM_SRAM_B0, MEM_SRAM_B6 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0, CTRL_SRAM_1 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **2** | MEM_ADC_FIFO1, MEM_SRAM_B2, MEM_SRAM_B7, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SRAM_1, CTRL_SEQ_0 | 4 | 3.60448 | 12.400 mW | 9.000 mW | 1.200 mW | 2.200 mW | +67.6 mW | +41.0 mW | +23.8 mW | +32.8 mW |
| **3** | MEM_ADC_FIFO2, MEM_SRAM_B1, MEM_SRAM_B5, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SRAM_1, CTRL_SEQ_0 | 4 | 3.60448 | 12.400 mW | 9.000 mW | 1.200 mW | 2.200 mW | +67.6 mW | +41.0 mW | +23.8 mW | +32.8 mW |
| **4** | MEM_ADC_FIFO3, MEM_SRAM_B3, MEM_SRAM_B4, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SRAM_1, CTRL_SEQ_0 | 4 | 3.60448 | 12.400 mW | 9.000 mW | 1.200 mW | 2.200 mW | +67.6 mW | +41.0 mW | +23.8 mW | +32.8 mW |
| **5** | MEM_COMM_BUF1, MEM_SEQ_P2 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +76.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |
| **6** | MEM_COMM_BUF3, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |
| **7** | MEM_COMM_BUF0, MEM_SEQ_P3 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +76.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |
| **8** | MEM_COMM_BUF2, MEM_SEQ_P1 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +76.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |

#### 2. First-Fit Decreasing (FFD)
- **Total Makespan**: `18.02240 ms`
- **Session Count**: `8`
- **Peak Power**: `13.000 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_SRAM_B0, MEM_SRAM_B4, MEM_ADC_FIFO0, MEM_SEQ_P0 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **2** | MEM_SRAM_B1, MEM_SRAM_B5, MEM_ADC_FIFO1, MEM_SEQ_P1 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **3** | MEM_SRAM_B2, MEM_SRAM_B6, MEM_ADC_FIFO2, MEM_SEQ_P2 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **4** | MEM_SRAM_B3, MEM_SRAM_B7, MEM_ADC_FIFO3, MEM_SEQ_P3 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **5** | MEM_COMM_BUF0, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |
| **6** | MEM_COMM_BUF1, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |
| **7** | MEM_COMM_BUF2, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |
| **8** | MEM_COMM_BUF3, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |

#### 3. Longest Processing Time (LPT)
- **Total Makespan**: `18.02240 ms`
- **Session Count**: `8`
- **Peak Power**: `12.400 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_SRAM_B0, MEM_SRAM_B4, MEM_ADC_FIFO0, MEM_TRIM_RF0 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 4 | 3.60448 | 12.400 mW | 9.000 mW | 1.200 mW | 2.200 mW | +67.6 mW | +41.0 mW | +23.8 mW | +32.8 mW |
| **2** | MEM_SRAM_B1, MEM_SRAM_B5, MEM_ADC_FIFO1, MEM_TRIM_RF1 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 4 | 3.60448 | 12.400 mW | 9.000 mW | 1.200 mW | 2.200 mW | +67.6 mW | +41.0 mW | +23.8 mW | +32.8 mW |
| **3** | MEM_SRAM_B2, MEM_SRAM_B6, MEM_ADC_FIFO2, MEM_TRIM_RF2 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 4 | 3.60448 | 12.400 mW | 9.000 mW | 1.200 mW | 2.200 mW | +67.6 mW | +41.0 mW | +23.8 mW | +32.8 mW |
| **4** | MEM_SRAM_B3, MEM_SRAM_B7, MEM_ADC_FIFO3, MEM_TRIM_RF3 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 4 | 3.60448 | 12.400 mW | 9.000 mW | 1.200 mW | 2.200 mW | +67.6 mW | +41.0 mW | +23.8 mW | +32.8 mW |
| **5** | MEM_COMM_BUF0, MEM_SEQ_P0 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +76.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |
| **6** | MEM_COMM_BUF1, MEM_SEQ_P1 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +76.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |
| **7** | MEM_COMM_BUF2, MEM_SEQ_P2 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +76.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |
| **8** | MEM_COMM_BUF3, MEM_SEQ_P3 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +76.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |

#### 4. First-Fit (Catalog Order)
- **Total Makespan**: `18.02240 ms`
- **Session Count**: `8`
- **Peak Power**: `13.000 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0, MEM_SEQ_P0, MEM_SRAM_B0, MEM_SRAM_B4 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0, CTRL_SRAM_1 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **2** | MEM_ADC_FIFO1, MEM_SEQ_P1, MEM_SRAM_B1, MEM_SRAM_B5 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0, CTRL_SRAM_1 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **3** | MEM_ADC_FIFO2, MEM_SEQ_P2, MEM_SRAM_B2, MEM_SRAM_B6 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0, CTRL_SRAM_1 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **4** | MEM_ADC_FIFO3, MEM_SEQ_P3, MEM_SRAM_B3, MEM_SRAM_B7 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0, CTRL_SRAM_1 | 4 | 3.60448 | 13.000 mW | 9.000 mW | 1.800 mW | 2.200 mW | +67.0 mW | +41.0 mW | +23.2 mW | +32.8 mW |
| **5** | MEM_COMM_BUF0, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |
| **6** | MEM_COMM_BUF1, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |
| **7** | MEM_COMM_BUF2, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |
| **8** | MEM_COMM_BUF3, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 2.700 mW | 0.000 mW | 1.200 mW | 1.500 mW | +77.3 mW | +50.0 mW | +23.8 mW | +33.5 mW |

#### 5. Serial Execution Baseline
- **Total Makespan**: `46.85824 ms`
- **Session Count**: `24`
- **Peak Power**: `4.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +77.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **2** | MEM_ADC_FIFO1 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +77.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **3** | MEM_ADC_FIFO2 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +77.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **4** | MEM_ADC_FIFO3 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +77.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **5** | MEM_COMM_BUF0 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +78.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **6** | MEM_COMM_BUF1 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +78.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **7** | MEM_COMM_BUF2 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +78.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **8** | MEM_COMM_BUF3 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +78.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **9** | MEM_SEQ_P0 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +78.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **10** | MEM_SEQ_P1 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +78.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **11** | MEM_SEQ_P2 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +78.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **12** | MEM_SEQ_P3 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +78.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **13** | MEM_SRAM_B0 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **14** | MEM_SRAM_B1 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **15** | MEM_SRAM_B2 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **16** | MEM_SRAM_B3 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **17** | MEM_SRAM_B4 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **18** | MEM_SRAM_B5 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **19** | MEM_SRAM_B6 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **20** | MEM_SRAM_B7 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **21** | MEM_TRIM_RF0 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +78.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **22** | MEM_TRIM_RF1 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +78.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **23** | MEM_TRIM_RF2 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +78.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **24** | MEM_TRIM_RF3 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +78.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |

## 3. Scenario 2: Moderate Margin Sensitivity (11.0 mW Global Cap)

- **Configured Global Power Cap**: `11.0 mW`
- **Configured Domain Caps**: `VDD_CORE`: `50.0 mW`, `VDD_AON`: `25.0 mW`, `VDD_IO_ANA`: `35.0 mW`
- **Controller Exclusivity**: Enforced ($C_c(s) \le 1$ for all controllers)

#### 1. OR-Tools CP-SAT (Exact Production Optimizer)
- **Total Makespan**: `24.33024 ms`
- **Session Count**: `9`
- **Peak Power**: `10.500 mW`
- **Status**: `OPTIMAL` (Solver Status: `OPTIMAL`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_COMM_BUF3, MEM_SRAM_B2, MEM_SRAM_B5 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SRAM_1 | 3 | 3.60448 | 10.500 mW | 9.000 mW | 0.000 mW | 1.500 mW | +0.5 mW | +41.0 mW | +25.0 mW | +33.5 mW |
| **2** | MEM_SRAM_B0, MEM_SRAM_B4, MEM_TRIM_RF3 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 10.200 mW | 9.000 mW | 1.200 mW | 0.000 mW | +0.8 mW | +41.0 mW | +23.8 mW | +35.0 mW |
| **3** | MEM_ADC_FIFO2, MEM_SRAM_B7, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +3.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **4** | MEM_ADC_FIFO3, MEM_SRAM_B1, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +3.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **5** | MEM_ADC_FIFO1, MEM_SEQ_P1, MEM_SRAM_B3 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +2.5 mW | +45.5 mW | +23.2 mW | +32.8 mW |
| **6** | MEM_ADC_FIFO0, MEM_SRAM_B6, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +3.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **7** | MEM_COMM_BUF2, MEM_SEQ_P3 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +7.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |
| **8** | MEM_COMM_BUF0, MEM_SEQ_P0 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +7.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |
| **9** | MEM_COMM_BUF1, MEM_SEQ_P2 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 0.90112 | 3.300 mW | 0.000 mW | 1.800 mW | 1.500 mW | +7.7 mW | +50.0 mW | +23.2 mW | +33.5 mW |

#### 2. First-Fit Decreasing (FFD)
- **Total Makespan**: `27.03360 ms`
- **Session Count**: `12`
- **Peak Power**: `10.800 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_SRAM_B0, MEM_SRAM_B4, MEM_SEQ_P0 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 10.800 mW | 9.000 mW | 1.800 mW | 0.000 mW | +0.2 mW | +41.0 mW | +23.2 mW | +35.0 mW |
| **2** | MEM_SRAM_B1, MEM_SRAM_B5, MEM_SEQ_P1 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 10.800 mW | 9.000 mW | 1.800 mW | 0.000 mW | +0.2 mW | +41.0 mW | +23.2 mW | +35.0 mW |
| **3** | MEM_SRAM_B2, MEM_SRAM_B6, MEM_SEQ_P2 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 10.800 mW | 9.000 mW | 1.800 mW | 0.000 mW | +0.2 mW | +41.0 mW | +23.2 mW | +35.0 mW |
| **4** | MEM_SRAM_B3, MEM_SRAM_B7, MEM_SEQ_P3 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 10.800 mW | 9.000 mW | 1.800 mW | 0.000 mW | +0.2 mW | +41.0 mW | +23.2 mW | +35.0 mW |
| **5** | MEM_ADC_FIFO0, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 3.400 mW | 0.000 mW | 1.200 mW | 2.200 mW | +7.6 mW | +50.0 mW | +23.8 mW | +32.8 mW |
| **6** | MEM_ADC_FIFO1, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 3.400 mW | 0.000 mW | 1.200 mW | 2.200 mW | +7.6 mW | +50.0 mW | +23.8 mW | +32.8 mW |
| **7** | MEM_ADC_FIFO2, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 3.400 mW | 0.000 mW | 1.200 mW | 2.200 mW | +7.6 mW | +50.0 mW | +23.8 mW | +32.8 mW |
| **8** | MEM_ADC_FIFO3, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 3.400 mW | 0.000 mW | 1.200 mW | 2.200 mW | +7.6 mW | +50.0 mW | +23.8 mW | +32.8 mW |
| **9** | MEM_COMM_BUF0 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +9.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **10** | MEM_COMM_BUF1 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +9.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **11** | MEM_COMM_BUF2 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +9.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **12** | MEM_COMM_BUF3 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +9.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |

#### 3. Longest Processing Time (LPT)
- **Total Makespan**: `25.23136 ms`
- **Session Count**: `12`
- **Peak Power**: `10.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_SRAM_B0, MEM_SRAM_B4, MEM_COMM_BUF0 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0 | 3 | 3.60448 | 10.500 mW | 9.000 mW | 0.000 mW | 1.500 mW | +0.5 mW | +41.0 mW | +25.0 mW | +33.5 mW |
| **2** | MEM_SRAM_B1, MEM_SRAM_B5, MEM_COMM_BUF1 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0 | 3 | 3.60448 | 10.500 mW | 9.000 mW | 0.000 mW | 1.500 mW | +0.5 mW | +41.0 mW | +25.0 mW | +33.5 mW |
| **3** | MEM_SRAM_B2, MEM_SRAM_B6, MEM_COMM_BUF2 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0 | 3 | 3.60448 | 10.500 mW | 9.000 mW | 0.000 mW | 1.500 mW | +0.5 mW | +41.0 mW | +25.0 mW | +33.5 mW |
| **4** | MEM_SRAM_B3, MEM_SRAM_B7, MEM_COMM_BUF3 | CTRL_SRAM_0, CTRL_SRAM_1, CTRL_ANA_0 | 3 | 3.60448 | 10.500 mW | 9.000 mW | 0.000 mW | 1.500 mW | +0.5 mW | +41.0 mW | +25.0 mW | +33.5 mW |
| **5** | MEM_ADC_FIFO0, MEM_SEQ_P0 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 4.000 mW | 0.000 mW | 1.800 mW | 2.200 mW | +7.0 mW | +50.0 mW | +23.2 mW | +32.8 mW |
| **6** | MEM_ADC_FIFO1, MEM_SEQ_P1 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 4.000 mW | 0.000 mW | 1.800 mW | 2.200 mW | +7.0 mW | +50.0 mW | +23.2 mW | +32.8 mW |
| **7** | MEM_ADC_FIFO2, MEM_SEQ_P2 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 4.000 mW | 0.000 mW | 1.800 mW | 2.200 mW | +7.0 mW | +50.0 mW | +23.2 mW | +32.8 mW |
| **8** | MEM_ADC_FIFO3, MEM_SEQ_P3 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 4.000 mW | 0.000 mW | 1.800 mW | 2.200 mW | +7.0 mW | +50.0 mW | +23.2 mW | +32.8 mW |
| **9** | MEM_TRIM_RF0 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +9.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **10** | MEM_TRIM_RF1 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +9.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **11** | MEM_TRIM_RF2 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +9.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **12** | MEM_TRIM_RF3 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +9.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |

#### 4. First-Fit (Catalog Order)
- **Total Makespan**: `28.83584 ms`
- **Session Count**: `8`
- **Peak Power**: `8.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0, MEM_SEQ_P0, MEM_SRAM_B0 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +2.5 mW | +45.5 mW | +23.2 mW | +32.8 mW |
| **2** | MEM_ADC_FIFO1, MEM_SEQ_P1, MEM_SRAM_B1 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +2.5 mW | +45.5 mW | +23.2 mW | +32.8 mW |
| **3** | MEM_ADC_FIFO2, MEM_SEQ_P2, MEM_SRAM_B2 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +2.5 mW | +45.5 mW | +23.2 mW | +32.8 mW |
| **4** | MEM_ADC_FIFO3, MEM_SEQ_P3, MEM_SRAM_B3 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +2.5 mW | +45.5 mW | +23.2 mW | +32.8 mW |
| **5** | MEM_COMM_BUF0, MEM_SRAM_B4, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +3.8 mW | +45.5 mW | +23.8 mW | +33.5 mW |
| **6** | MEM_COMM_BUF1, MEM_SRAM_B5, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +3.8 mW | +45.5 mW | +23.8 mW | +33.5 mW |
| **7** | MEM_COMM_BUF2, MEM_SRAM_B6, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +3.8 mW | +45.5 mW | +23.8 mW | +33.5 mW |
| **8** | MEM_COMM_BUF3, MEM_SRAM_B7, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +3.8 mW | +45.5 mW | +23.8 mW | +33.5 mW |

#### 5. Serial Execution Baseline
- **Total Makespan**: `46.85824 ms`
- **Session Count**: `24`
- **Peak Power**: `4.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +8.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **2** | MEM_ADC_FIFO1 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +8.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **3** | MEM_ADC_FIFO2 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +8.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **4** | MEM_ADC_FIFO3 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +8.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **5** | MEM_COMM_BUF0 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +9.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **6** | MEM_COMM_BUF1 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +9.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **7** | MEM_COMM_BUF2 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +9.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **8** | MEM_COMM_BUF3 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +9.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **9** | MEM_SEQ_P0 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +9.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **10** | MEM_SEQ_P1 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +9.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **11** | MEM_SEQ_P2 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +9.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **12** | MEM_SEQ_P3 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +9.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **13** | MEM_SRAM_B0 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +6.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **14** | MEM_SRAM_B1 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +6.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **15** | MEM_SRAM_B2 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +6.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **16** | MEM_SRAM_B3 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +6.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **17** | MEM_SRAM_B4 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +6.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **18** | MEM_SRAM_B5 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +6.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **19** | MEM_SRAM_B6 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +6.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **20** | MEM_SRAM_B7 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +6.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **21** | MEM_TRIM_RF0 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +9.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **22** | MEM_TRIM_RF1 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +9.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **23** | MEM_TRIM_RF2 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +9.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **24** | MEM_TRIM_RF3 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +9.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |

## 4. Scenario 3: Strict Sensitivity Cap (8.0 mW Global Cap)

- **Configured Global Power Cap**: `8.0 mW`
- **Configured Domain Caps**: `VDD_CORE`: `50.0 mW`, `VDD_AON`: `25.0 mW`, `VDD_IO_ANA`: `35.0 mW`
- **Controller Exclusivity**: Enforced ($C_c(s) \le 1$ for all controllers)

#### 1. OR-Tools CP-SAT (Exact Production Optimizer)
- **Total Makespan**: `28.83584 ms`
- **Session Count**: `8`
- **Peak Power**: `7.900 mW`
- **Status**: `OPTIMAL` (Solver Status: `OPTIMAL`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_COMM_BUF3, MEM_SEQ_P1, MEM_SRAM_B7 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_1 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **2** | MEM_COMM_BUF2, MEM_SEQ_P0, MEM_SRAM_B4 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_1 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **3** | MEM_COMM_BUF0, MEM_SEQ_P2, MEM_SRAM_B6 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_1 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **4** | MEM_ADC_FIFO2, MEM_SRAM_B5, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **5** | MEM_COMM_BUF1, MEM_SEQ_P3, MEM_SRAM_B3 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **6** | MEM_ADC_FIFO3, MEM_SRAM_B2, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **7** | MEM_ADC_FIFO1, MEM_SRAM_B0, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **8** | MEM_ADC_FIFO0, MEM_SRAM_B1, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |

#### 2. First-Fit Decreasing (FFD)
- **Total Makespan**: `28.83584 ms`
- **Session Count**: `8`
- **Peak Power**: `7.900 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_SRAM_B0, MEM_ADC_FIFO0, MEM_TRIM_RF0 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **2** | MEM_SRAM_B1, MEM_ADC_FIFO1, MEM_TRIM_RF1 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **3** | MEM_SRAM_B2, MEM_ADC_FIFO2, MEM_TRIM_RF2 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **4** | MEM_SRAM_B3, MEM_ADC_FIFO3, MEM_TRIM_RF3 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **5** | MEM_SRAM_B4, MEM_SEQ_P0, MEM_COMM_BUF0 | CTRL_SRAM_1, CTRL_SEQ_0, CTRL_ANA_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **6** | MEM_SRAM_B5, MEM_SEQ_P1, MEM_COMM_BUF1 | CTRL_SRAM_1, CTRL_SEQ_0, CTRL_ANA_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **7** | MEM_SRAM_B6, MEM_SEQ_P2, MEM_COMM_BUF2 | CTRL_SRAM_1, CTRL_SEQ_0, CTRL_ANA_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **8** | MEM_SRAM_B7, MEM_SEQ_P3, MEM_COMM_BUF3 | CTRL_SRAM_1, CTRL_SEQ_0, CTRL_ANA_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |

#### 3. Longest Processing Time (LPT)
- **Total Makespan**: `28.83584 ms`
- **Session Count**: `8`
- **Peak Power**: `7.900 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_SRAM_B0, MEM_ADC_FIFO0, MEM_TRIM_RF0 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **2** | MEM_SRAM_B1, MEM_ADC_FIFO1, MEM_TRIM_RF1 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **3** | MEM_SRAM_B2, MEM_ADC_FIFO2, MEM_TRIM_RF2 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **4** | MEM_SRAM_B3, MEM_ADC_FIFO3, MEM_TRIM_RF3 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +0.1 mW | +45.5 mW | +23.8 mW | +32.8 mW |
| **5** | MEM_SRAM_B4, MEM_COMM_BUF0, MEM_SEQ_P0 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **6** | MEM_SRAM_B5, MEM_COMM_BUF1, MEM_SEQ_P1 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **7** | MEM_SRAM_B6, MEM_COMM_BUF2, MEM_SEQ_P2 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |
| **8** | MEM_SRAM_B7, MEM_COMM_BUF3, MEM_SEQ_P3 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +0.2 mW | +45.5 mW | +23.2 mW | +33.5 mW |

#### 4. First-Fit (Catalog Order)
- **Total Makespan**: `37.84704 ms`
- **Session Count**: `12`
- **Peak Power**: `7.200 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0, MEM_SEQ_P0 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 4.000 mW | 0.000 mW | 1.800 mW | 2.200 mW | +4.0 mW | +50.0 mW | +23.2 mW | +32.8 mW |
| **2** | MEM_ADC_FIFO1, MEM_SEQ_P1 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 4.000 mW | 0.000 mW | 1.800 mW | 2.200 mW | +4.0 mW | +50.0 mW | +23.2 mW | +32.8 mW |
| **3** | MEM_ADC_FIFO2, MEM_SEQ_P2 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 4.000 mW | 0.000 mW | 1.800 mW | 2.200 mW | +4.0 mW | +50.0 mW | +23.2 mW | +32.8 mW |
| **4** | MEM_ADC_FIFO3, MEM_SEQ_P3 | CTRL_ANA_0, CTRL_SEQ_0 | 2 | 2.25280 | 4.000 mW | 0.000 mW | 1.800 mW | 2.200 mW | +4.0 mW | +50.0 mW | +23.2 mW | +32.8 mW |
| **5** | MEM_COMM_BUF0, MEM_SRAM_B0, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +0.8 mW | +45.5 mW | +23.8 mW | +33.5 mW |
| **6** | MEM_COMM_BUF1, MEM_SRAM_B1, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +0.8 mW | +45.5 mW | +23.8 mW | +33.5 mW |
| **7** | MEM_COMM_BUF2, MEM_SRAM_B2, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +0.8 mW | +45.5 mW | +23.8 mW | +33.5 mW |
| **8** | MEM_COMM_BUF3, MEM_SRAM_B3, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +0.8 mW | +45.5 mW | +23.8 mW | +33.5 mW |
| **9** | MEM_SRAM_B4 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **10** | MEM_SRAM_B5 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **11** | MEM_SRAM_B6 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **12** | MEM_SRAM_B7 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |

#### 5. Serial Execution Baseline
- **Total Makespan**: `46.85824 ms`
- **Session Count**: `24`
- **Peak Power**: `4.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +5.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **2** | MEM_ADC_FIFO1 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +5.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **3** | MEM_ADC_FIFO2 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +5.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **4** | MEM_ADC_FIFO3 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +5.8 mW | +50.0 mW | +25.0 mW | +32.8 mW |
| **5** | MEM_COMM_BUF0 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +6.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **6** | MEM_COMM_BUF1 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +6.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **7** | MEM_COMM_BUF2 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +6.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **8** | MEM_COMM_BUF3 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +6.5 mW | +50.0 mW | +25.0 mW | +33.5 mW |
| **9** | MEM_SEQ_P0 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +6.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **10** | MEM_SEQ_P1 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +6.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **11** | MEM_SEQ_P2 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +6.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **12** | MEM_SEQ_P3 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +6.2 mW | +50.0 mW | +23.2 mW | +35.0 mW |
| **13** | MEM_SRAM_B0 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **14** | MEM_SRAM_B1 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **15** | MEM_SRAM_B2 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **16** | MEM_SRAM_B3 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **17** | MEM_SRAM_B4 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **18** | MEM_SRAM_B5 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **19** | MEM_SRAM_B6 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **20** | MEM_SRAM_B7 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +3.5 mW | +45.5 mW | +25.0 mW | +35.0 mW |
| **21** | MEM_TRIM_RF0 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +6.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **22** | MEM_TRIM_RF1 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +6.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **23** | MEM_TRIM_RF2 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +6.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |
| **24** | MEM_TRIM_RF3 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +6.8 mW | +50.0 mW | +23.8 mW | +35.0 mW |

## 5. Scenario 4: Core Domain Throttled Modeled Cap (5.0 mW Core Cap)

- **Configured Global Power Cap**: `80.0 mW`
- **Configured Domain Caps**: `VDD_CORE`: `5.0 mW`, `VDD_AON`: `2.5 mW`, `VDD_IO_ANA`: `3.0 mW`
- **Controller Exclusivity**: Enforced ($C_c(s) \le 1$ for all controllers)

#### 1. OR-Tools CP-SAT (Exact Production Optimizer)
- **Total Makespan**: `28.83584 ms`
- **Session Count**: `8`
- **Peak Power**: `8.500 mW`
- **Status**: `OPTIMAL` (Solver Status: `OPTIMAL`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_COMM_BUF3, MEM_SRAM_B7, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **2** | MEM_COMM_BUF0, MEM_SEQ_P2, MEM_SRAM_B0 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +72.2 mW | +0.5 mW | +0.7 mW | +1.5 mW |
| **3** | MEM_ADC_FIFO2, MEM_SEQ_P1, MEM_SRAM_B6 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_1 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **4** | MEM_ADC_FIFO0, MEM_SEQ_P3, MEM_SRAM_B1 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **5** | MEM_COMM_BUF1, MEM_SEQ_P0, MEM_SRAM_B3 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 7.800 mW | 4.500 mW | 1.800 mW | 1.500 mW | +72.2 mW | +0.5 mW | +0.7 mW | +1.5 mW |
| **6** | MEM_COMM_BUF2, MEM_SRAM_B2, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SRAM_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **7** | MEM_ADC_FIFO3, MEM_SRAM_B4, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +72.1 mW | +0.5 mW | +1.3 mW | +0.8 mW |
| **8** | MEM_ADC_FIFO1, MEM_SRAM_B5, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.900 mW | 4.500 mW | 1.200 mW | 2.200 mW | +72.1 mW | +0.5 mW | +1.3 mW | +0.8 mW |

#### 2. First-Fit Decreasing (FFD)
- **Total Makespan**: `28.83584 ms`
- **Session Count**: `8`
- **Peak Power**: `8.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_SRAM_B0, MEM_ADC_FIFO0, MEM_SEQ_P0 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **2** | MEM_SRAM_B1, MEM_ADC_FIFO1, MEM_SEQ_P1 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **3** | MEM_SRAM_B2, MEM_ADC_FIFO2, MEM_SEQ_P2 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **4** | MEM_SRAM_B3, MEM_ADC_FIFO3, MEM_SEQ_P3 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **5** | MEM_SRAM_B4, MEM_COMM_BUF0, MEM_TRIM_RF0 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **6** | MEM_SRAM_B5, MEM_COMM_BUF1, MEM_TRIM_RF1 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **7** | MEM_SRAM_B6, MEM_COMM_BUF2, MEM_TRIM_RF2 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **8** | MEM_SRAM_B7, MEM_COMM_BUF3, MEM_TRIM_RF3 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |

#### 3. Longest Processing Time (LPT)
- **Total Makespan**: `28.83584 ms`
- **Session Count**: `8`
- **Peak Power**: `8.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_SRAM_B0, MEM_ADC_FIFO0, MEM_SEQ_P0 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **2** | MEM_SRAM_B1, MEM_ADC_FIFO1, MEM_SEQ_P1 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **3** | MEM_SRAM_B2, MEM_ADC_FIFO2, MEM_SEQ_P2 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **4** | MEM_SRAM_B3, MEM_ADC_FIFO3, MEM_SEQ_P3 | CTRL_SRAM_0, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **5** | MEM_SRAM_B4, MEM_COMM_BUF0, MEM_TRIM_RF0 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **6** | MEM_SRAM_B5, MEM_COMM_BUF1, MEM_TRIM_RF1 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **7** | MEM_SRAM_B6, MEM_COMM_BUF2, MEM_TRIM_RF2 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **8** | MEM_SRAM_B7, MEM_COMM_BUF3, MEM_TRIM_RF3 | CTRL_SRAM_1, CTRL_ANA_0, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |

#### 4. First-Fit (Catalog Order)
- **Total Makespan**: `28.83584 ms`
- **Session Count**: `8`
- **Peak Power**: `8.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0, MEM_SEQ_P0, MEM_SRAM_B0 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **2** | MEM_ADC_FIFO1, MEM_SEQ_P1, MEM_SRAM_B1 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **3** | MEM_ADC_FIFO2, MEM_SEQ_P2, MEM_SRAM_B2 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **4** | MEM_ADC_FIFO3, MEM_SEQ_P3, MEM_SRAM_B3 | CTRL_ANA_0, CTRL_SEQ_0, CTRL_SRAM_0 | 3 | 3.60448 | 8.500 mW | 4.500 mW | 1.800 mW | 2.200 mW | +71.5 mW | +0.5 mW | +0.7 mW | +0.8 mW |
| **5** | MEM_COMM_BUF0, MEM_SRAM_B4, MEM_TRIM_RF0 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **6** | MEM_COMM_BUF1, MEM_SRAM_B5, MEM_TRIM_RF1 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **7** | MEM_COMM_BUF2, MEM_SRAM_B6, MEM_TRIM_RF2 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |
| **8** | MEM_COMM_BUF3, MEM_SRAM_B7, MEM_TRIM_RF3 | CTRL_ANA_0, CTRL_SRAM_1, CTRL_SEQ_0 | 3 | 3.60448 | 7.200 mW | 4.500 mW | 1.200 mW | 1.500 mW | +72.8 mW | +0.5 mW | +1.3 mW | +1.5 mW |

#### 5. Serial Execution Baseline
- **Total Makespan**: `46.85824 ms`
- **Session Count**: `24`
- **Peak Power**: `4.500 mW`
- **Status**: `FEASIBLE` (Solver Status: `NOT_APPLICABLE`)

| Session | Memory IDs Assigned | Controller IDs Assigned | Count | Duration (ms) | Total Power | Core Pwr | AON Pwr | ANA Pwr | Global HR | Core HR | AON HR | ANA HR |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | MEM_ADC_FIFO0 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +77.8 mW | +5.0 mW | +2.5 mW | +0.8 mW |
| **2** | MEM_ADC_FIFO1 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +77.8 mW | +5.0 mW | +2.5 mW | +0.8 mW |
| **3** | MEM_ADC_FIFO2 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +77.8 mW | +5.0 mW | +2.5 mW | +0.8 mW |
| **4** | MEM_ADC_FIFO3 | CTRL_ANA_0 | 1 | 2.25280 | 2.200 mW | 0.000 mW | 0.000 mW | 2.200 mW | +77.8 mW | +5.0 mW | +2.5 mW | +0.8 mW |
| **5** | MEM_COMM_BUF0 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +78.5 mW | +5.0 mW | +2.5 mW | +1.5 mW |
| **6** | MEM_COMM_BUF1 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +78.5 mW | +5.0 mW | +2.5 mW | +1.5 mW |
| **7** | MEM_COMM_BUF2 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +78.5 mW | +5.0 mW | +2.5 mW | +1.5 mW |
| **8** | MEM_COMM_BUF3 | CTRL_ANA_0 | 1 | 0.90112 | 1.500 mW | 0.000 mW | 0.000 mW | 1.500 mW | +78.5 mW | +5.0 mW | +2.5 mW | +1.5 mW |
| **9** | MEM_SEQ_P0 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +78.2 mW | +5.0 mW | +0.7 mW | +3.0 mW |
| **10** | MEM_SEQ_P1 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +78.2 mW | +5.0 mW | +0.7 mW | +3.0 mW |
| **11** | MEM_SEQ_P2 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +78.2 mW | +5.0 mW | +0.7 mW | +3.0 mW |
| **12** | MEM_SEQ_P3 | CTRL_SEQ_0 | 1 | 0.90112 | 1.800 mW | 0.000 mW | 1.800 mW | 0.000 mW | +78.2 mW | +5.0 mW | +0.7 mW | +3.0 mW |
| **13** | MEM_SRAM_B0 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +0.5 mW | +2.5 mW | +3.0 mW |
| **14** | MEM_SRAM_B1 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +0.5 mW | +2.5 mW | +3.0 mW |
| **15** | MEM_SRAM_B2 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +0.5 mW | +2.5 mW | +3.0 mW |
| **16** | MEM_SRAM_B3 | CTRL_SRAM_0 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +0.5 mW | +2.5 mW | +3.0 mW |
| **17** | MEM_SRAM_B4 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +0.5 mW | +2.5 mW | +3.0 mW |
| **18** | MEM_SRAM_B5 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +0.5 mW | +2.5 mW | +3.0 mW |
| **19** | MEM_SRAM_B6 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +0.5 mW | +2.5 mW | +3.0 mW |
| **20** | MEM_SRAM_B7 | CTRL_SRAM_1 | 1 | 3.60448 | 4.500 mW | 4.500 mW | 0.000 mW | 0.000 mW | +75.5 mW | +0.5 mW | +2.5 mW | +3.0 mW |
| **21** | MEM_TRIM_RF0 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +78.8 mW | +5.0 mW | +1.3 mW | +3.0 mW |
| **22** | MEM_TRIM_RF1 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +78.8 mW | +5.0 mW | +1.3 mW | +3.0 mW |
| **23** | MEM_TRIM_RF2 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +78.8 mW | +5.0 mW | +1.3 mW | +3.0 mW |
| **24** | MEM_TRIM_RF3 | CTRL_SEQ_0 | 1 | 0.45056 | 1.200 mW | 0.000 mW | 1.200 mW | 0.000 mW | +78.8 mW | +5.0 mW | +1.3 mW | +3.0 mW |

## 6. Scenario 5: Core Domain Throttled Infeasible Cap (4.0 mW Core Cap)

- **Configured Global Power Cap**: `80.0 mW`
- **Configured Domain Caps**: `VDD_CORE`: `4.0 mW`, `VDD_AON`: `2.5 mW`, `VDD_IO_ANA`: `3.0 mW`
- **Hardware Specification Conflict**: Every Core SRAM bank (`MEM_SRAM_B0` through `MEM_SRAM_B7`) consumes **$4.500\text{ mW}$ individually**.

### Preflight Rejection Diagnostics by Algorithm:

| Algorithm | Feasibility Status | Solver Status | Sessions | Makespan | Preflight Rejection Diagnostic |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **OR-Tools CP-SAT (Exact Production Optimizer)** | `INFEASIBLE` | `INFEASIBLE` | 0 | 0.00 ms | `Memory MEM_SRAM_B0 requires 4.50 mW, exceeding domain 'VDD_CORE' cap of 4.00 mW.` |
| **First-Fit Decreasing (FFD)** | `INFEASIBLE` | `INFEASIBLE` | 0 | 0.00 ms | `Memory MEM_SRAM_B0 requires 4.50 mW, exceeding domain 'VDD_CORE' cap of 4.00 mW.` |
| **Longest Processing Time (LPT)** | `INFEASIBLE` | `INFEASIBLE` | 0 | 0.00 ms | `Memory MEM_SRAM_B0 requires 4.50 mW, exceeding domain 'VDD_CORE' cap of 4.00 mW.` |
| **First-Fit (Catalog Order)** | `INFEASIBLE` | `INFEASIBLE` | 0 | 0.00 ms | `Memory MEM_SRAM_B0 requires 4.50 mW, exceeding domain 'VDD_CORE' cap of 4.00 mW.` |
| **Serial Execution Baseline** | `INFEASIBLE` | `INFEASIBLE` | 0 | 0.00 ms | `Memory MEM_SRAM_B0 requires 4.50 mW, exceeding domain 'VDD_CORE' cap of 4.00 mW.` |

> [!NOTE]
> All algorithms immediately reject this scenario during preflight validation in $< 0.1\text{ ms}$ without invoking search workers, preventing doomed solver execution.

## 7. Independent Recalculation & Verification Proof

Every single session in this document was independently validated by recalculating properties from `memory_catalog.csv`:
1. **Complete Assignment**: Exactly 24 memories appear in every valid schedule with zero omissions and zero duplicates.
2. **Controller Exclusivity**: $\sum_{m \in s, \text{ctrl}(m)=c} 1 \le 1$ for all controllers $c \in \{\text{CTRL\_SRAM\_0}, \text{CTRL\_SRAM\_1}, \text{CTRL\_SEQ\_0}, \text{CTRL\_ANA\_0}\}$.
3. **Global Power Budget**: $\sum_{m \in s} P_m \le P_{\text{global\_cap}}$ for all sessions.
4. **Domain Power Budget**: $\sum_{m \in s, \text{dom}(m)=d} P_m \le P_{d, \text{cap}}$ for all domains $d \in \{\text{VDD\_CORE}, \text{VDD\_AON}, \text{VDD\_IO\_ANA}\}$.
5. **Session Duration**: $\text{Duration}(s) = \max_{m \in s} t_m$ with floating-point match to microsecond array values.
6. **Total Makespan**: $\text{Makespan} = \sum_{s} \text{Duration}(s)$ exactly matches the reported test time.

---

## 7. Reconciled 8.0 mW Historical Finding Summary

Forensic audit of `transcript_full.jsonl` Line 8245 confirms:
- The actual benchmark script run in Task 9.1 with `Strict (8 mW)` yielded **$28.83584\text{ ms}$ across 8 sessions**.
- The historical figures of $32.44\text{ ms}$ and $31.54\text{ ms}$ appearing in `TECHNIQUE1_IMPLEMENTATION_READINESS.md` Table 3.2 are **officially classified as unverified historical drafting artifacts**.
- The associated session arithmetic was corrected:
  - $8 \times 3.60448 + 4 \times 0.90112 = 32.44032\text{ ms}$, representing **12 sessions** (not 14).
  - $8 \times 3.60448 + 3 \times 0.90112 = 31.53920\text{ ms}$, representing **11 sessions**.
- Under the true $8.000\text{ mW}$ global cap, both CP-SAT and FFD achieve **$28.83584\text{ ms}$ in 8 sessions**, proven optimal under the specified mathematical scheduling model and modeled constraints.