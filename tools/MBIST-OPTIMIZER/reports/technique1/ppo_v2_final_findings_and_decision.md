# Final PPO V2 Investigation — Findings and Go/No-Go Decision

## 1. Executive Summary

The PPO V2 investigation evaluated whether a reinforcement-learning policy could improve inventory-level MBIST scheduling under experimental power and controller constraints.

The experiments identified three limitations:

1. Sampled action selection does not consistently follow the policy's highest-scoring placement.
2. Session closure competes with placement actions and can produce excessive sessions.
3. PPO placement scores do not rank the longest legal memories as effectively as March-time descending order.

The final placement-ranking investigation found that FFD and LPT achieve 3.175 ms, compared with 4.074 ms for PPO placement-first using the experimentally optimized March coefficient.

**Decision: NO-GO for further PPO V2 training under the current scheduling objective.**

## 2. Key Experimental Findings

### Action selection

The sampled policy produced approximately 10.4 ms makespan.

The placement-first decoder reduced this to 4.074 ms by selecting the highest-scoring legal memory and closing a session only when no legal placement remained.

### Coefficient optimization

A coefficient-only Adam experiment increased the March-time coefficient from 0.000600 to 0.100238.

This optimization used two frozen training rollouts. It did not constitute full-network PPO training.

### Generalization

Thirty fresh evaluation seeds did not demonstrate a meaningful makespan improvement from the increased coefficient.

The coefficient-only optimization therefore did not establish a generalizable sampled-policy improvement.

### Placement ranking

Across 1,200 placement decisions:

- Longest legal memory median rank: 65.
- Top-1 agreement: 3.667%.
- Top-5 agreement: 12.3%.
- Top-10 agreement: 18.1%.
- Mean selected-memory duration deficit: 101.51 µs.

### Final scheduling comparison

| Method | Makespan |
| --- | ---: |
| PPO placement-first | 4.074 ms |
| March-time descending | 3.175 ms |
| FFD | 3.175 ms |
| LPT | 3.175 ms |

The FFD and LPT implementations use the same duration-based ordering for this inventory, although their classical packing procedures can produce different session memberships.

## 3. Feature Ablation Conclusions

The explicit March-time coefficient was responsible for most of the improvement in PPO placement-first scheduling.

Removing the explicit March term increased makespan to 9.428 ms.

Removing capacity features (bits, words, and width) improved placement-first makespan from 4.074 ms to 3.874 ms. Removing memory type, controller identity, or graph edges moved makespan the other way, by a few tenths of a millisecond. No tested ablation achieved the FFD/LPT reference.

The experiments did not establish useful additional ranking information from the PPO contextual features beyond March-time preference.

## 4. Experimental Integrity

- Original PPO checkpoint preserved.
- Checkpoint SHA256 unchanged: `97d55b888d0f93d42bee39e16ae690f50e00526e6fc7e52e2191a1db75db8268`.
- All evaluated schedules covered 1,200 memories exactly once.
- No constraint violations were reported.
- Experimental power cap remains an assumption, not a verified silicon limit.
- No real-chip measurement or production MBIST execution was performed.

## 5. Final Decision

**NO-GO: Do not proceed with another PPO V2 training pilot for the current objective.**

Retain FFD and LPT as the performance benchmarks.

Preserve PPO V2 checkpoints, experiment reports, and coefficient-only findings for future research.

Further reinforcement-learning work should only be proposed if a clearly defined scheduling advantage beyond March-time sorting can be identified and independently evaluated.

## 6. Future Research Direction

Potential future work should investigate a different learning objective, such as predicting memory compatibility, estimating session feasibility, or improving scheduling under more realistic hardware constraints.

Such work must demonstrate measurable value over the deterministic baselines before full training is justified.

## 7. Scope and Limitations

The current software is a study and simulation tool operating on synthetic data. Its results do not establish real-silicon power compliance, fault coverage, MBIST execution time, or production readiness.
