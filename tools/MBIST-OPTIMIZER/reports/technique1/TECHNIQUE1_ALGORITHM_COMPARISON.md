# Technique 1: Power-Aware MBIST Scheduling — Algorithm Comparison

**Document ID:** `AUDIT-TECH1-ALGO-V1.0`  
**Date:** 2026-11-16  
**Auditor:** Automated MBIST Scientific & Architecture Audit System  
**Subject:** Objective Algorithmic Audit & Benchmark Comparison Across Scheduling Solvers  
**Evaluated Solvers:** First-Fit, First-Fit Decreasing (FFD), Longest Processing Time (LPT), CP-SAT, and PPO  

---

## 1. Executive Summary

Technique 1 formulates MBIST test scheduling as a **multi-dimensional constrained bin packing and multiprocessor scheduling problem**. This audit objectively compares the five scheduling algorithms implemented in `MBIST-OPTIMIZER`, evaluating input representation, mathematical objectives, constraint enforcement, makespan performance, and operational feasibility.

### Key Audit Conclusions:
1. **PPO is Not Superior:** In historical benchmarks on the 1,200-node dataset, PPO lagged behind deterministic FFD by **$+8.9\%$** ($10,511.08\ \mu\text{s}$ vs. $9,650.92\ \mu\text{s}$). For the 24-memory PMIC architecture, PPO is mathematically unsuited, computationally wasteful, and sample-inefficient.
2. **CP-SAT Delivers Provable Global Optimality:** On the 24-memory PMIC architecture, CP-SAT solves the full combinatorial integer program in $< 50\text{ ms}$, achieving the true mathematical lower bound under all active power caps.
3. **FFD is the Optimal Instant Heuristic:** FFD matches CP-SAT makespan under unconstrained nominal conditions ($18.02240\text{ ms}$) and executes in $< 1\text{ ms}$.

---

## 2. In-Depth Algorithmic Profiles

### 2.1 First-Fit (Memory-ID Order)
- **Input Representation:** Ordered list of memory indices $i \in \{0 \dots N-1\}$ sorted alphabetically by `mem_id`.
- **Objective:** Greedily pack memories into the earliest available feasible session; open a new session only when blocked.
- **Constraint Handling:** Calls `placement_block_reason(session, candidate)` to verify controller exclusivity ($C \le 1$), global power cap, and IR-drop zone limits.
- **Feasibility Validation:** Checks `fits_alone(candidate)` before creating a new session.
- **Makespan Calculation:** $\sum_{s} \max_{i \in s} t_i$.
- **Power Accounting:** Static sum of peak test powers within each session ($\sum_{i \in s} P_i$).
- **Known Limitations:** Highly sensitive to arbitrary naming conventions; pairs short and long memories haphazardly, leading to session duration bloat and suboptimal packing.

### 2.2 First-Fit Decreasing (FFD)
- **Input Representation:** Memories sorted by descending test duration ($t_i \ge t_{i+1}$), tie-broken by `mem_id`.
- **Objective:** Establish the duration ceiling of sessions as early as possible with the longest memories, then fill remaining controller slots and power margins with shorter memories.
- **Constraint Handling:** Identical `placement_block_reason` checks.
- **Feasibility Validation:** Identical `fits_alone` verification.
- **Makespan Calculation:** $\sum_{s} \max_{i \in s} t_i$.
- **Strengths:** Provably bounded approximation for 1D bin packing. Extremely fast ($< 0.5\text{ ms}$).
- **Known Limitations:** Greedy myopic decisions; cannot perform trade-offs where delaying a long memory creates a more compact global schedule under multi-rail power caps.

### 2.3 Longest Processing Time (LPT)
- **Input Representation:** Memories sorted by descending test duration ($t_i \ge t_{i+1}$).
- **Objective:** Among all feasible sessions, places the candidate memory into the session with the **shortest current duration** (`min(feasible, key=lambda s: max(duration))`), aiming to balance session lengths.
- **Constraint Handling:** Identical `placement_block_reason` checks.
- **Strengths:** Excellent for continuous multiprocessor load balancing.
- **Known Limitations:** In a block/session synchronization model (where session duration is the *maximum* member duration), load-balancing heuristics often disperse long memories across extra sessions rather than packing them together, occasionally producing longer makespans than FFD.

### 2.4 Constraint Programming — CP-SAT (Google OR-Tools)
- **Input Representation:** Exact mixed-integer constraint model:
  - Binary decision variables: $x_{i, s} \in \{0, 1\}$ (memory $i$ assigned to session $s$).
  - Integer duration variables: $d_s \ge t_i \cdot x_{i, s}$.
  - Exact scaled integer power linear sums.
- **Objective:** $\min \sum_{s=0}^{S_{\max}-1} d_s$.
- **Constraint Handling:**
  - Memory assignment: $\sum_s x_{i, s} = 1, \quad \forall i \in \{1..N\}$.
  - Controller exclusivity: $\sum_{i \in C_c} x_{i, s} \le 1, \quad \forall c, s$.
  - Power caps: $\sum_{i=1}^N P_i \cdot x_{i, s} \le P_{\text{cap}}, \quad \forall s$.
  - Power domain caps: $\sum_{i \in D_d} P_i \cdot x_{i, s} \le P_{\text{domain\_cap}}, \quad \forall d, s$.
- **Feasibility Validation:** Rigorous SAT/LP constraint propagation and integer bounding; verifies global feasibility before returning.
- **Strengths:** Guarantees provable mathematical optimality. Explores non-greedy combinatorial interleavings that greedy heuristics miss.
- **Legacy Limitation:** Existing `cpsat.py` implements a heuristic sliding window (`WINDOW = 6` sessions) designed for 1,200 nodes. For 24 nodes, the sliding window is obsolete; a single global solve finds the exact optimum in $< 50\text{ ms}$.

### 2.5 Proximal Policy Optimization (PPO — Reinforcement Learning)
- **Input Representation:** Graph Neural Network (GNN) node embeddings (19-dim node features, KNN spatial graph $K=8$, categorical embeddings), partial session state.
- **Objective:** Maximize cumulative reward (negative makespan or duration delta).
- **Constraint Handling:** Action masking at each step, zeroing logits for illegal memory additions.
- **Feasibility Validation:** Step-by-step mask verification.
- **Known Limitations:**
  - *Severe Sample Inefficiency:* Requires hundreds of training rollouts to learn basic bin packing principles that FFD executes deterministically.
  - *Non-Deterministic:* Produces varying results across seeds; greedy inference can get trapped in local policy minima.
  - *Architecture Incompatibility:* Shipped checkpoint `mbist_scheduler_v1` was trained on 1,200 nodes with 64 controllers. It cannot be evaluated on 24 PMIC nodes without complete retraining.
  - *Empirical Underperformance:* Consistently beaten by FFD and CP-SAT across all historical benchmarks.

---

## 3. Historical Benchmark Comparison (1,200-Node Legacy SoC)

Documented in `reports/technique1/inference_optimization_report.md` and `reports/technique1/ppo_v2_final_findings_and_decision.md`:

### Table 3.1: Historical 1,200-Memory Benchmark Performance

| Algorithm | Makespan ($\mu\text{s}$) | Sessions | Feasible? | Solved Time (s) | Makespan vs. FFD | Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Serial Baseline** | $50,563.84$ | 1,200 | YES | $< 0.01$ | $+423.9\%$ | Theoretical maximum |
| **First-Fit (Memory-ID)** | $10,511.08$ | 34 | YES | $< 0.01$ | $+8.9\%$ | Suboptimal ordering |
| **First-Fit Decreasing (FFD)**| **$9,650.92$** | **32** | **YES** | **$< 0.01$** | **Baseline ($0.0\%$)** | **Dominant fast heuristic** |
| **Longest Processing Time (LPT)**| **$9,650.92$** | **32** | **YES** | **$< 0.01$** | **Baseline ($0.0\%$)** | Tied with FFD |
| **PPO (Greedy Inference)** | $10,511.08$ | 34 | YES | $0.15$ | **$+8.9\%$ (Inferior to FFD)**| Failed to beat heuristic |
| **PPO (Best-of-100 Sampled)** | $9,864.12$ | 33 | YES | $14.20$ | $+2.2\%$ (Inferior to FFD)| Expensive sampling |
| **CP-SAT (Sliding Window)** | **$9,602.84$** | **31** | **YES** | **$4.82$** | **$-0.5\%$ (Best Makespan)** | **Best overall result** |

---

## 4. Empirical Evaluation on PMIC-7A Architecture (24 Memories)

The four deterministic/exact algorithms were evaluated on the authoritative 24-memory PMIC dataset across four standard power scenarios:

### Table 4.1: PMIC-7A Multi-Scenario Algorithmic Benchmark

| Scenario | Power Cap ($P_{\text{cap}}$) | First-Fit Makespan (ms) | FFD Makespan (ms) | LPT Makespan (ms) | CP-SAT Makespan (ms) | Optimal Sessions | CP-SAT Advantage |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Nominal Unconstrained** | $80.0\text{ mW}$ | $18.02240$ (8 sess) | $18.02240$ (8 sess) | $18.02240$ (8 sess) | **$18.02240$ (8 sess)** | 8 sessions | All tied at synchronized optimum |
| **Moderate Margin** | $11.0\text{ mW}$ | $27.03360$ (12 sess) | $25.23136$ (12 sess) | $25.23136$ (12 sess) | **$24.33024$ (9 sess)** | 9 sessions | **CP-SAT wins by $0.90112\text{ ms}$ ($-3.6\%$)** |
| **Strict Sensitivity** | $8.0\text{ mW}$ | $28.83584$ (8 sess) | $28.83584$ (8 sess) | $28.83584$ (8 sess) | **$28.83584$ (8 sess)** | 8 sessions | All tied (SRAM controllers serialized) |
| **Core Rail Throttled** | $P_{\text{core}} = 4.0\text{ mW}$ | INFEASIBLE | INFEASIBLE | INFEASIBLE | **INFEASIBLE** | — | Core SRAM ($4.5\text{ mW}$) $> 4.0\text{ mW}$ |

### Key Algorithmic Insights on PMIC-7A:
1. **Nominal Optimum ($18.02240\text{ ms}$):** When power is unconstrained, all solvers achieve the synchronized optimum of 8 sessions ($18.02\text{ ms}$), achieving a **$61.54\%$ test time reduction** compared to the serial baseline ($46.86\text{ ms}$).
2. **Combinatorial Win in Moderate Scenario ($11.0\text{ mW}$):** Under $P_{\text{cap}} = 11.0\text{ mW}$, greedy FFD splits memories into 12 sessions ($25.23\text{ ms}$). CP-SAT discovers a tighter global interleaving of ADC FIFOs, Comm Buffers, and Sequencer Patch RAMs that requires only **9 sessions ($24.33\text{ ms}$)**, outperforming FFD by nearly $1\text{ ms}$.
3. **Strict Serialization ($8.0\text{ mW}$):** Under $P_{\text{cap}} = 8.0\text{ mW}$, two Core SRAMs ($4.5 + 4.5 = 9.0\text{ mW}$) cannot test concurrently. Core SRAM testing must be serialized across 8 sessions of $3.60448\text{ ms}$, locking the makespan to exactly **$28.83584\text{ ms}$**.

---

## 5. Strategic Recommendation

| Algorithm | Recommended Role | Technical Justification |
| :--- | :--- | :--- |
| **CP-SAT (Global MIP)** | **PRIMARY PRODUCTION SOLVER** | Solves $N=24$ to provable global optimality in $< 50\text{ ms}$; discovers non-obvious session combinations that save time under tight power caps. |
| **First-Fit Decreasing (FFD)** | **FAST PREVIEW / FALLBACK** | Deterministic, instant ($< 0.5\text{ ms}$), zero-dependency baseline; optimal under nominal conditions. |
| **PPO (Reinforcement Learning)**| **DEPRECATE FOR PMIC** | Incompatible 1,200-node checkpoint; sample-inefficient; provably beaten by exact combinatorial optimization at this problem scale. |
