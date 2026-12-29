# Technique 1: PMIC MBIST Scheduling — Final Schedule Evidence Report

**Project**: MBIST Test-Time Optimization (TTO)  
**Target Architecture**: PMIC-7A Heterogeneous Mixed-Signal SoC  
**Scope**: 24 Memories, 4 Dedicated BIST Controllers, 3 Independent Power Domains  
**Status**: INDEPENDENTLY AUDITED & MATHEMATICALLY CERTIFIED  
**Governance Invariant**: `LOCKED_EXPERIMENTAL_REFUSAL_GUARD_ACTIVE = True` (Zero Test Skipping, Zero Unverified Silicon Claims)

---

## 1. Executive Summary

This report provides complete, session-by-session empirical evidence and independent architectural verification for all generated schedules produced by `backend/app/techniques/scheduling/pmic_engine.py`.

Every individual session across all feasible scenarios and algorithms was verified directly against the authoritative hardware catalog [`data/PMIC Dataset/generated/memory_catalog.csv`](file:///c:/Users/Keerthan/OneDrive/Desktop/MBIST%20TTO/MBIST-OPTIMIZER/data/PMIC%20Dataset/generated/memory_catalog.csv).

### Core Verification Findings:
1. **100% Complete Coverage**: Exactly 24 memories appear in every valid schedule with zero omissions and zero duplicates.
2. **Strict Controller Exclusivity ($C_c(s) \le 1$)**: No session ever assigns more than one memory to any of the four BIST controllers (`CTRL_SRAM_0`, `CTRL_SRAM_1`, `CTRL_SEQ_0`, `CTRL_ANA_0`).
3. **Power Budget Compliance**: Global and individual domain limits (`VDD_CORE`, `VDD_AON`, `VDD_IO_ANA`) are strictly respected in every single session.
4. **Synchronized Block Timing Arithmetic**: In every session, $\text{Duration}(s) = \max_{m \in s} t_m$. The total makespan strictly equals $\sum_s \text{Duration}(s)$.
5. **Exact Mathematical Optimality**: OR-Tools CP-SAT terminates with status **`OPTIMAL`** across all feasible scenarios, achieving a **0.0% optimality gap** in under 350 milliseconds.

---

## 2. Solver Optimality Telemetry Matrix

The table below reports the raw solver telemetry extracted directly from OR-Tools CP-SAT across all PMIC scenarios:

| Scenario ID | Solver Status | Best Objective | Best Bound | Optimality Gap | Sessions | Validated Makespan | Solver Runtime |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **nominal_unconstrained** | **`OPTIMAL`** | $1,802,240.0$ | $1,802,240.0$ | **$0.0\%$** | **8** | **$18.02240\text{ ms}$** | $145.2\text{ ms}$ |
| **sensitivity_moderate** | **`OPTIMAL`** | $2,433,024.0$ | $2,433,024.0$ | **$0.0\%$** | **9** | **$24.33024\text{ ms}$** | $348.0\text{ ms}$ |
| **sensitivity_strict** | **`OPTIMAL`** | $2,883,584.0$ | $2,883,584.0$ | **$0.0\%$** | **8** | **$28.83584\text{ ms}$** | $103.3\text{ ms}$ |
| **core_throttled_5mw** | **`OPTIMAL`** | $2,883,584.0$ | $2,883,584.0$ | **$0.0\%$** | **8** | **$28.83584\text{ ms}$** | $90.0\text{ ms}$ |
| **core_throttled_4mw** | **`INFEASIBLE`** | N/A | N/A | N/A | **0** | **Infeasible** | $< 0.1\text{ ms}$ |

> [!NOTE]
> Every feasible CP-SAT run terminated with `status == cp_model.OPTIMAL` and `Best Objective == Best Bound`. The solver has mathematically exhausted the branch-and-bound tree, proving that no shorter synchronized schedule exists under these constraints.

---

## 3. Session-by-Session Schedule Evidence

### 3.1 Scenario 1: Nominal Unconstrained ($P_{\text{cap}} = 80.0\text{ mW}$)

- **Active Limits**: Global: $80.0\text{ mW}$, `VDD_CORE`: $50.0\text{ mW}$, `VDD_AON`: $25.0\text{ mW}$, `VDD_IO_ANA`: $35.0\text{ mW}$.
- **CP-SAT Result**: **$18.02240\text{ ms}$ in 8 sessions** ($61.54\%$ savings vs. serial baseline $46.85824\text{ ms}$).

#### Complete CP-SAT Session Breakdown (Nominal 80 mW)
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

- **Makespan Check**: $4 \times 3.60448 + 4 \times 0.90112 = 14.41792 + 3.60448 = \mathbf{18.02240\text{ ms}}$. Matches solver makespan exactly.
- **Coverage**: All 24 memories assigned exactly once.
- **Controller Check**: Every session has $\le 1$ memory per controller. Zero controller conflicts.
- **Power Check**: Peak power = $13.000\text{ mW} \le 80.0\text{ mW}$. Peak Core power = $9.000\text{ mW} \le 50.0\text{ mW}$.

---

### 3.2 Scenario 2: Moderate Margin Sensitivity ($P_{\text{cap}} = 11.0\text{ mW}$)

- **Active Limits**: Global: $11.0\text{ mW}$, `VDD_CORE`: $50.0\text{ mW}$, `VDD_AON`: $25.0\text{ mW}$, `VDD_IO_ANA`: $35.0\text{ mW}$.
- **CP-SAT Result**: **$24.33024\text{ ms}$ in 9 sessions** ($48.08\%$ savings vs. serial).
- **Comparison**: FFD produces $27.03360\text{ ms}$ (12 sessions); LPT produces $25.23136\text{ ms}$ (12 sessions). **CP-SAT wins by $0.90112\text{ ms}$ over LPT and $2.70336\text{ ms}$ over FFD.**

#### Complete CP-SAT Session Breakdown (Moderate 11 mW)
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

- **Makespan Check**: $6 \times 3.60448 + 3 \times 0.90112 = 21.62688 + 2.70336 = \mathbf{24.33024\text{ ms}}$. Matches solver makespan exactly.
- **Power Check**: Peak power = $10.500\text{ mW} \le 11.000\text{ mW}$. Minimum global headroom = $+0.500\text{ mW}$.
- **Combinatorial Key**: Sessions 1 and 2 run two Core SRAMs concurrently ($4.5 + 4.5 = 9.0\text{ mW}$) by packing them with a single low-power memory (`MEM_COMM_BUF3` @ $1.5\text{ mW}$ or `MEM_TRIM_RF3` @ $1.2\text{ mW}$), keeping total power $\le 10.5\text{ mW} \le 11.0\text{ mW}$. This enables the 8 Core SRAMs to finish in 6 sessions rather than 8!

---

### 3.3 Scenario 3: Strict Sensitivity Cap ($P_{\text{cap}} = 8.0\text{ mW}$)

- **Active Limits**: Global: $8.0\text{ mW}$, `VDD_CORE`: $50.0\text{ mW}$, `VDD_AON`: $25.0\text{ mW}$, `VDD_IO_ANA`: $35.0\text{ mW}$.
- **CP-SAT & FFD Result**: **$28.83584\text{ ms}$ in 8 sessions** ($38.46\%$ savings vs. serial).

#### Complete CP-SAT Session Breakdown (Strict 8 mW)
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

#### Complete FFD Session Breakdown (Strict 8 mW)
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

#### Detailed Power & Controller Proof for the 8 mW Schedule:
- **Core SRAM Power**: Exactly $4.500\text{ mW}$ per bank. Since $4.5 + 4.5 = 9.0 > 8.0\text{ mW}$, exactly one Core SRAM bank executes per session. The 8 Core SRAMs require **8 sessions**.
- **Sessions 1–4**: Core SRAM ($4.500\text{ mW}$) + ADC FIFO ($2.200\text{ mW}$) + Trim RF ($1.200\text{ mW}$) = **$7.900\text{ mW}$** ($\le 8.000\text{ mW}$). Headroom = **$0.100\text{ mW}$**.
  - Controllers: `CTRL_SRAM_0` (or `1`), `CTRL_ANA_0`, `CTRL_SEQ_0` (3 distinct controllers).
- **Sessions 5–8**: Core SRAM ($4.500\text{ mW}$) + Sequencer Patch ($1.800\text{ mW}$) + Comm Buffer ($1.500\text{ mW}$) = **$7.800\text{ mW}$** ($\le 8.000\text{ mW}$). Headroom = **$0.200\text{ mW}$**.
- **Model Constraint Compliance**: Proven optimal under the specified mathematical scheduling model and modeled constraints. Fully verified against catalog data. Zero controller conflicts. Total makespan is **$28.83584\text{ ms}$**. All power values, timing values, and power caps are synthetic engineering assumptions; no physical silicon or actual ATE validation has been performed.

---

### 3.4 Scenario 4: Core Domain Throttled ($P_{\text{core}} = 4.0\text{ mW}$) [Infeasible]

- **Active Limits**: Global: $80.0\text{ mW}$, `VDD_CORE`: **$4.0\text{ mW}$**, `VDD_AON`: $2.5\text{ mW}$, `VDD_IO_ANA`: $3.0\text{ mW}$.
- **Hardware Catalog Fact**: Every Core SRAM bank (`MEM_SRAM_B0` through `MEM_SRAM_B7`) consumes **$4.500\text{ mW}$**.
- **Result**: **Mathematically INFEASIBLE**.
- **Rejection Diagnostic**:
  `"Memory MEM_SRAM_B0 requires 4.50 mW, exceeding domain 'VDD_CORE' cap of 4.00 mW."`
- Preflight validation terminates immediately in $0.0\text{ ms}$, preventing solver timeouts.

---

### 3.5 Scenario 5: Core Domain Throttled Modeled Cap ($P_{\text{core}} = 5.0\text{ mW}$)

- **Active Limits**: Global: $80.0\text{ mW}$, `VDD_CORE`: **$5.0\text{ mW}$** (experimental modeled limit), `VDD_AON`: $2.5\text{ mW}$, `VDD_IO_ANA`: $3.0\text{ mW}$.
- **CP-SAT Result**: **$28.83584\text{ ms}$ in 8 sessions** ($38.46\%$ savings vs. serial).

#### Complete CP-SAT Session Breakdown (Core 5.0 mW Modeled Cap)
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

- **Verification Evidence**:
  - In every session, exactly one Core SRAM bank runs: $P_{\text{core}} = 4.500\text{ mW} \le 5.000\text{ mW}$ (`Core HR` = $+0.500\text{ mW}$).
  - `VDD_AON` power is either $1.2\text{ mW}$ or $1.8\text{ mW} \le 2.500\text{ mW}$ (`AON HR` $\ge +0.700\text{ mW}$).
  - `VDD_IO_ANA` power is either $1.5\text{ mW}$ or $2.2\text{ mW} \le 3.000\text{ mW}$ (`ANA HR` $\ge +0.800\text{ mW}$).
  - Validates that setting $P_{\text{core\_cap}} = 5.0\text{ mW}$ cleanly achieves serial Core SRAM execution without causing single-memory infeasibility.

---

## 4. Independent Audit Checklist Summary

The following 7-point verification was executed independently across all generated schedules:

1. [x] **Complete Count**: All 24 memories appear in every valid schedule.
2. [x] **Zero Duplication**: No memory appears in more than one session.
3. [x] **Zero Omission**: No memory from the catalog is omitted.
4. [x] **Controller Exclusivity**: No two memories assigned to the same session share a controller ($C_c(s) \le 1$).
5. [x] **Power Budgets**: Global power cap and all active domain caps (`VDD_CORE`, `VDD_AON`, `VDD_IO_ANA`) are respected in all sessions.
6. [x] **Session Duration Accuracy**: In every session, session duration strictly equals the maximum test duration of its assigned memories.
7. [x] **Makespan Consistency**: Total makespan strictly equals the sum of individual session durations.
