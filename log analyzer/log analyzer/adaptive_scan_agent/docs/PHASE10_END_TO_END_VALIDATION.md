# Phase 10 end-to-end validation

Phase 10 validates workflow correctness and agent-state behavior. It is not a replacement for the Phase 7 54-die performance evaluation.

On this synthetic dataset, the counts in the Phase 10 report describe a small workflow validation. They are not a measured reduction in production semiconductor test time.

## 1. Purpose

Confirm that a reviewer can select a policy, start a die, receive a pattern, record PASS or FAIL, receive the next pattern, reset, and finish a small execution without the live agent seeing hidden labels.

## 2. What is being validated

The public path is `start_new_die`, `recommend_next`, and `observe` on `AdaptivePatternAgent`, plus the review API through `TestClient`.

The prior still comes from the Phase 9 policy:

- `frequency_adaptive` uses the clipped historical structured-failure rate.
- `ml_adaptive` uses the existing random-forest probability.
- After an observation, both use the existing update `sigmoid(logit(prior) + likelihood ratio)`.

The validation code calls that agent. It does not implement a second ranking formula.

## 3. What is not being re-evaluated

Phase 10 does not train a model, refit the published 54-die benchmark, or replace Phase 5, Phase 7, the scoring-correction results, or the Phase 9 policy comparison. A catalog walk here stops after 20 recommendations on one die.

## 4. Test scenarios

| scenario | what it checks |
|---|---|
| Frequency, no observations | First pattern is the highest historical structured-failure frequency. Count and rate match the history. No observation is applied. |
| ML, no observations | First pattern is the forest prior. The model prior is labeled separately from the historical rate. |
| PASS | The observed pattern leaves the candidate list, and the remaining order is not static order with that pattern deleted. |
| FAIL | The observed pattern leaves the candidate list, the adaptive update changes a score, and the policy stays put. |
| Several observations | Three recommend/observe steps produce three unique patterns. |
| Finished synthetic die | All 4 patterns are observed and the next recommendation is refused. |
| Reset | Both policies return to an empty execution and the original first pattern. |
| Policy isolation | An observation on ML Adaptive does not change the Frequency Adaptive session for the same die, or the reverse. |
| Session isolation | `LOT_1/DIE_04` and `LOT_2/DIE_01` keep separate observations under Frequency Adaptive. |
| Leakage | Flipping an in-memory hidden label does not change the recommendation. |
| Determinism | The same history and the same revealed observations produce the same sequence. |

The frequency example uses an in-memory history of 53 dies in which one pattern failed on 15 dies and another failed on 10. The agent ranks 15/53 first. On the real `LOT_1/DIE_04` history there is no pattern with count 10. The highest count is 15 (`P81`), and the next count is 11 (`P45`). `P81` is rank 1 and `P45` is rank 2.

## 5. Agent execution lifecycle

```text
select policy
→ build the existing history
→ start_new_die
→ recommend_next
→ reveal only that pattern's observation
→ observe(PASS or FAIL)
→ recommend_next
→ repeat until the scenario stops
```

For the metric walks, the harness converts the hidden structured label into the observation after the recommendation has been made:

```text
structured label 1 → FAIL
structured label 0 → PASS
```

The agent receives only that PASS or FAIL string. The harness, not the agent, counts whether the recommended pattern was a structured failure.

The review API's existing simulator is separate. It still reveals stored compare results. The Phase 10 API checks post PASS or FAIL themselves. They do not send structured labels.

## 6. Policy isolation

Two sessions for `LOT_1/DIE_04` were started, one `ml_adaptive` and one `frequency_adaptive`. Their first patterns were `P38` and `P81`. A PASS on the ML session left the frequency session at zero observations and on `P81`. A later FAIL on the frequency session left the ML session at one observation.

## 7. Session isolation

Frequency Adaptive sessions for `LOT_1/DIE_04` and `LOT_2/DIE_01` were started in one API process. Observing the first die left the second die at zero observations. Observing the second die left the first die at one observation.

## 8. Leakage boundaries

The held-out die is excluded when the history is built. Hidden structured labels stay in an in-memory array owned by the harness. Flipping one unobserved label in that array left the ML recommendation on `P38`.

The agent state keys are the executed pattern ids, the unexecuted pattern ids, and PASS/FAIL for executed patterns only. A new session timeline is empty. `POST /api/session/start` with a `ground_truth` field returns HTTP 400 and the detail `The request includes a field the API does not accept.` Response keys do not include `structured_pattern_failure`, `ground_truth`, `failed_patterns`, or `die_label`.

## 9. Reset behavior

After three PASS observations, reset cleared `executed_patterns`, set the observation flag back to false, and restored the first pattern: `P81` for Frequency Adaptive and `P38` for ML Adaptive. The policy string was unchanged.

## 10. Determinism

Replaying the same prepared history, the same die, and the same observation sequence matched:

- the 4-step synthetic execution
- 20 Frequency Adaptive steps on `LOT_1/DIE_04`
- 20 ML Adaptive steps on `LOT_1/DIE_04`

The replay uses the history object already built for that process. It does not refit the forest between runs.

## 11. API validation

`POST /api/session/start` was called with `ml_adaptive`, with `frequency_adaptive`, and with `policy` omitted. The omitted request selected `ml_adaptive`. Recommendation, observe, state, and reset continued to report the policy chosen at start.

`policy: something_invalid` returned HTTP 400 with `Policy must be ml_adaptive or frequency_adaptive.`

## 12. Dashboard contract validation

The start payload consumed by the dashboard includes `policy`, `policy_name`, `pattern_id`, `rank`, `adaptive_score`, `historical_structured_failure_count`, `historical_structured_failure_rate`, `history_die_count`, `observations_applied`, and `explanation`.

Labels:

- ML Adaptive prior: `Model Prior`
- Frequency Adaptive prior: `Historical Frequency Prior`
- Both: `Adaptive Score`, `Historical Structured-Failure Count`, `Historical Structured-Failure Rate`

On `LOT_1/DIE_04` the ML model prior displays as `0.574`. The historical rate beside it displays as `3 / 53 dies (5.66%)`. The frequency prior displays as `0.283`, and its rate displays as `15 / 53 dies (28.30%)`.

A component test renders the frequency labels, the count-over-dies rate, and the frequency column heading from a session payload. The browser itself was not clicked.

## 13. Results

Every Phase 10 check passed. Measured workflow counts, labeled Phase 10 workflow validation:

| walk | recommendations | unique | duplicates | remaining | structured failures discovered | first discovery step | at 5 | at 10 | at 20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Synthetic frequency, finished | 4 | 4 | 0 | 0 | 2 | 1 | — | — | — |
| `LOT_1/DIE_04` frequency, 20 steps | 20 | 20 | 0 | 180 | 5 | 9 | 0 | 1 | 5 |
| `LOT_1/DIE_04` ML, 20 steps | 20 | 20 | 0 | 180 | 5 | 6 | 0 | 4 | 5 |

The two catalog rows are prefixes of one die. They are not leave-one-die-out averages and they are not a comparison against Phase 7.

## 14. Limitations

The validation set is `LOT_1/DIE_04`, `LOT_2/DIE_01`, a 4-pattern synthetic die, and a 2-pattern frequency example. Catalog execution stops at 20 of 200 patterns. The structured-label-to-PASS/FAIL mapping is used only by this harness after a recommendation. It does not change the compare simulator or the Naive Bayes formula. A new forest fit in another process can move the last bit of a probability because the forest uses all cores; a replay inside one process uses the same fitted history and matched exactly. No hardware was executed.
