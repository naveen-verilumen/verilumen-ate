# Phase 7 online agent evaluation

This agent has been validated on the project's synthetic dataset. Its measured performance must not be interpreted as demonstrated production semiconductor test-time reduction.

The harness calls `AdaptivePatternAgent.start_new_die`, `recommend_next`, and `observe`. The simulator returns PASS or FAIL for the selected pattern. Structured labels are counted after that call and are not agent inputs.

Historical knowledge for each fold is the existing random-forest pipeline and the Phase 4 Naive Bayes tables, fit on the other 53 dies. Hyperparameters are unchanged.

## Answers

1. On this synthetic dataset, the Phase 6 agent execution order matches the saved forest + Naive Bayes order on 54 of 54 dies.

2. On this synthetic dataset, leave-one-die-out forest + Naive Bayes through the agent reaches patterns-to-50% 53.89, precision at 10 0.348, and mean rank 57.5.

3. On this synthetic dataset, patterns-to-50% is 53.89 for the agent, 86.59 for static forest, 96.19 for random seed 42, and 99.85 for sequential.

4. Every held-out die's first recommendation equals the static forest top pattern and is labeled static_prior.

5. Relative ranking changes, beyond deleting the executed pattern, occur on 54 of 54 dies. The executed sequence differs from the frozen static sequence on 54 dies.

6. Hidden structured labels are applied only after observe, and the unit tests compare agents that see the same PASS/FAIL results with different hidden futures. Those futures are not arguments to observe.

7. The patterns-to-50% difference versus the Phase 5 seed-42 forest + Naive Bayes figure is -0.0000.

8. The online policy and the saved Phase 4/5 forest + Naive Bayes execution order are the same on every die, so the metric gap is floating-point rounding of the same pattern sequence.

9. On patterns-to-50%, adaptation is faster on 25 dies that have structured failures.

10. Tied dies: 1. Slower dies: 1.

11. By step 50, the mean structured-failure count on the 27 positive dies is 18.04 for the agent and 9.96 for static forest. The agent is ahead by 8.07 structured failures on that average.

12. This agent has been validated on the project's synthetic dataset. Its measured performance must not be interpreted as demonstrated production semiconductor test-time reduction. The compare PASS/FAIL signal follows the generated structured-versus-background gap. Phase 7 does not add a service, a dashboard, or a hardware interface.

## Leave-one-die-out metrics

Metrics are macro averages on the 27 dies with structured failures. Patterns-to-50% is the mean number of executed patterns required to reach half of those failures.

| method | P@5 | P@10 | P@20 | R@10 | mean rank | MRR | patterns to 50% |
|---|---:|---:|---:|---:|---:|---:|---:|
| sequential | 0.200 | 0.181 | 0.180 | 0.052 | 100.0 | 0.453 | 99.85 |
| random | 0.237 | 0.204 | 0.206 | 0.058 | 98.7 | 0.504 | 96.19 |
| static_random_forest | 0.163 | 0.178 | 0.183 | 0.051 | 91.7 | 0.321 | 86.59 |
| adaptive_agent | 0.274 | 0.348 | 0.363 | 0.099 | 57.5 | 0.379 | 53.89 |

## Phase 5 comparison

- Phase 5 forest + Naive Bayes patterns to 50%: 53.89
- Phase 7 agent patterns to 50%: 53.89
- Difference, Phase 7 minus Phase 5: -0.0000
- Identical execution orders versus the saved forest + Naive Bayes trace: 54 of 54

## Adaptation

- Dies whose executed sequence differs from static forest: 54
- Dies with a ranking change beyond deletion: 54
- Faster patterns-to-50%: 25
- Tied: 1
- Slower: 1

A relative ranking change is a change in the order of patterns that are still unexecuted. Removing the executed pattern from an otherwise frozen list has a change count of zero.

## Mean structured failures found by step 50

The average is over the 27 dies with structured failures.

- sequential: 8.78
- random: 9.70
- static_random_forest: 9.96
- adaptive_agent: 18.04

## Online checks recorded by the run

- `first_recommendation_matches_static_prior`: True
- `history_excludes_held_out_die`: True
- `no_duplicate_recommendations`: True
- `state_partition_holds_after_every_step`: True

## Artifacts

- `reports/phase7_online_results.json`
- `reports/phase7_online_report.md`
- `reports/phase7_online_predictions.csv`
- `reports/phase7_cumulative_failures.csv`
- `reports/phase7_per_die_results.csv`
- `docs/PHASE7_ONLINE_AGENT_EVALUATION.md`
