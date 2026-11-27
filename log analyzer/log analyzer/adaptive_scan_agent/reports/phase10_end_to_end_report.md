# Phase 10 end-to-end validation

Phase 10 validates workflow correctness and agent-state behavior. It is not a replacement for the Phase 7 54-die performance evaluation.

On this synthetic dataset, the figures below describe a small workflow validation. They are not a measured reduction in production semiconductor test time, and they do not come from hardware execution.

Overall result: pass.

## Scenarios

- Primary catalog die: LOT_1 / DIE_04.
- Second catalog die: LOT_2 / DIE_01.
- Synthetic 4-pattern die for PASS, FAIL, repeated recommendations, and a finished execution.
- In-memory 53-die frequency example with structured-failure counts 15 and 10.

Policies tested: `ml_adaptive` and `frequency_adaptive`.

## Checks

| check | result |
|---|---|
| frequency_no_observations | pass |
| ml_no_observations | pass |
| pass_adaptation | pass |
| fail_adaptation | pass |
| multiple_observations | pass |
| reset | pass |
| policy_isolation | pass |
| session_isolation | pass |
| leakage | pass |
| api | pass |
| dashboard_contract | pass |
| agent_state | pass |
| determinism | pass |

## Workflow metrics

These counts are labeled Phase 10 workflow validation. They are not a new 54-die benchmark.

### synthetic_complete

- Policy: `frequency_adaptive`.
- Recommendations: 4.
- Unique recommendations: 4.
- Duplicate recommendations: 0.
- Observed patterns: 4.
- Remaining patterns: 0.
- Structured failures discovered: 2.
- First structured-failure step: 1.

### catalog_frequency_prefix

- Policy: `frequency_adaptive`.
- Recommendations: 20.
- Unique recommendations: 20.
- Duplicate recommendations: 0.
- Observed patterns: 20.
- Remaining patterns: 180.
- Structured failures discovered: 5.
- First structured-failure step: 9.
- Cumulative structured failures after 5 recommendations: 0.
- Cumulative structured failures after 10 recommendations: 1.
- Cumulative structured failures after 20 recommendations: 5.

### catalog_ml_prefix

- Policy: `ml_adaptive`.
- Recommendations: 20.
- Unique recommendations: 20.
- Duplicate recommendations: 0.
- Observed patterns: 20.
- Remaining patterns: 180.
- Structured failures discovered: 5.
- First structured-failure step: 6.
- Cumulative structured failures after 5 recommendations: 0.
- Cumulative structured failures after 10 recommendations: 4.
- Cumulative structured failures after 20 recommendations: 5.

## Policy results

Frequency Adaptive first recommends P81 with historical count 15 / 53.
On LOT_1/DIE_04, count 15 (P81) ranks 1, ahead of count 11 (P45, rank 2).
The in-memory example ranks the 15/53 pattern ahead of the 10/53 pattern.
ML Adaptive first recommends P38. Its model prior is 0.573553 and its historical rate is 0.056604. Frequency monotonicity is not imposed.

## Leakage, reset, isolation, and replay

- Leakage check: pass.
- Reset check: pass.
- Session isolation: pass.
- Policy isolation: pass.
- Deterministic replay: pass.
- API check: pass.
- Dashboard contract: pass.
