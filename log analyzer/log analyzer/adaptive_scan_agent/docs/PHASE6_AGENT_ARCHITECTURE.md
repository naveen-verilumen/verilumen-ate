# Phase 6 recommendation agent

This agent has been validated on the project's synthetic dataset. Its measured performance must not be interpreted as demonstrated production semiconductor test-time reduction.

Phase 6 does not fit a new model and does not retune the Phase 4 random forest or Naive Bayes update. It wraps that validated scoring path in a reusable inference lifecycle. Phase 5 measured forest + Naive Bayes patterns-to-50% at 53.89 on this synthetic dataset. Phase 6 does not recompute that measurement.

## 1. Purpose

The agent recommends the next scan pattern for one new die, accepts the PASS/FAIL result of the pattern that was executed, and re-ranks the patterns that have not yet run.

```text
Historical data
    -> historical knowledge
    -> static random-forest prior
    -> new die arrives
    -> initial ranking
    -> recommend next pattern
    -> external execution
    -> observe PASS / FAIL
    -> update current-die state
    -> Naive Bayes evidence update
    -> re-rank unexecuted patterns
    -> recommend next pattern
    -> repeat
```

## 2. Historical knowledge

`forest_naive_bayes_history` builds an `AdaptiveHistory` from catalog dies that are allowed to be history.

- Relationship tables are the Phase 4 Laplace-smoothed likelihood ratios. The die being tested is not a row in those tables.
- The static prior is a probability per pattern from the existing random-forest pipeline: 100 trees, max depth 8, min samples per leaf 5, `balanced_subsample`, `random_state=42`.
- For a catalog die, training uses leave-one-die-out features. For a die that is not in the catalog, features are computed from the supplied history only. Same-lot columns use history dies from that lot directory when one is supplied.

`ground_truth.json` is not an agent feature. Historical structured labels enter only through the already validated feature matrix and relationship tables built from history dies.

## 3. Static random-forest prior

Before any observation on the new die, the score of pattern `i` is the forest probability `prior_i`. The first recommendation is the highest probability. Ties break toward the smaller pattern id, which is the Phase 4 rule.

## 4. Adaptive Naive Bayes update

After one or more observations, the ranking value is the Phase 4 score:

```text
logit(static_probability_i) + sum_j likelihood_ratio(observation_j | candidate_i)
```

`ForestNaiveBayesEngine` does not implement that sum itself. It calls `AdaptiveRecommendationEngine` with method `naive_bayes`. That class remains the only scoring implementation. The obsolete `AdaptiveEngine` stub still raises `PhaseNotImplemented`.

The reported `score` is the sigmoid of the log-odds, in `[0, 1]`. Ordering uses the log-odds so large evidence totals do not collapse to identical probabilities.

## 5. Agent state

`AgentDieState` records:

- die id and lot id
- candidate patterns
- executed patterns and unexecuted patterns
- observed PASS/FAIL results
- observed pass patterns and observed failure patterns
- counts of executions, passes, and failures

It does not store ground truth, future pattern results, structured pattern failure, generator profiles, or hidden labels.

## 6. Observation lifecycle

`agent.observe(pattern_id, result)`:

1. Rejects a pattern id that is not a candidate.
2. Rejects a pattern that was already executed.
3. Rejects a result other than `PASS` or `FAIL`.
4. Records the observation on the current-die state.
5. Recomputes adaptive scores for the remaining patterns.

The method accepts only `pattern_id` and `result`. A structured label cannot be passed in.

## 7. Recommendation lifecycle

`agent.start_new_die(die_id, lot_id)` clears the current-die state.

`agent.recommend_next()` returns:

- recommended pattern id
- score
- rank, which is 1 for the pattern to execute next
- number executed and number remaining
- `source`: `static_prior` before any observation, otherwise `naive_bayes_update`
- the top ranked remaining patterns
- a short evidence string
- the number of observations

When no patterns remain, `recommend_next` raises.

## 8. Simulator separation

`PatternSimulator` stands in for the external tester. It stores the generated PASS/FAIL result of every pattern and may store hidden labels for an evaluation harness. `result_for` reveals only the pattern being executed. `run` does this:

```text
recommendation = agent.recommend_next()
result = simulator.result_for(recommendation.pattern_id)
agent.observe(recommendation.pattern_id, result)
```

The agent never receives the simulator, the hidden labels, or the results of patterns that have not been selected.

## 9. Leakage boundary

- The recommendation engine reads the static prior, the historical relationship tables, and PASS/FAIL observations recorded so far.
- Filename `GOOD`/`FAIL` is not an observation.
- `ground_truth.json`, `generation_config.json`, and `manifest.json` are not agent inputs.
- Flipping a hidden label on the simulator does not change the recommendation when the revealed PASS/FAIL results stay the same.
- An unexecuted pattern's result stays on the simulator until that pattern is selected.

## 10. Example execution sequence

The pattern ids below illustrate the lifecycle. They are not hardcoded, and they are not a claim about which pattern this dataset ranks first.

```text
agent = AdaptivePatternAgent(history)
agent.start_new_die(die_id="DIE_NEW", lot_id="LOT_10")

recommendation = agent.recommend_next()
# illustration: pattern 141, source static_prior

agent.observe(pattern_id=141, result="PASS")

recommendation = agent.recommend_next()
# illustration: pattern 142, source naive_bayes_update

agent.observe(pattern_id=142, result="FAIL")

recommendation = agent.recommend_next()
```

Continue until the caller has executed the requested number of patterns, or until every candidate has been executed.

## 11. Limitations

The compare PASS/FAIL observation on these generated logs lines up with the structured-versus-background gap measured in earlier phases. A strong capture number on this synthetic dataset is not a measured reduction in production semiconductor test time.

Phase 6 does not add a dashboard, an HTTP service, a reinforcement-learning policy, or a hardware interface. The caller executes the recommended pattern outside this process and returns only that pattern's PASS/FAIL result.
