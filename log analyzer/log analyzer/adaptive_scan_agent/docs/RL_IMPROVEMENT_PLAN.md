# Reinforcement Learning Improvement Plan

Planning note only. Nothing in this document has been implemented. Random Forest remains the production ranking policy. The completed contextual-bandit and DQN results stay as they are.

Facts below come from `docs/RL_RECOMMENDATION_QUALITY_AUDIT.md` and from the current source. Statements marked as hypotheses are not established results.

## Executive Summary

Both experimental policies already return valid 200-pattern orders. Neither finds structured failures reliably sooner than a random order, and both are slower than the frozen Random Forest on the primary measure.

The clearest implementation gap is not a missing algorithm. Both agents can see previous compare results, but those results do not describe each remaining pattern differently.

- In the ridge bandit, the four history columns are copied onto every pattern. After the weights are frozen, a new pass/fail result cannot change which remaining pattern ranks first.
- In DQN, an unexecuted pattern’s compare bit stays zero. The only value that changes for every remaining pattern, when one result flips from pass to fail, is a single shared fail fraction. A synthetic check changed the chosen action in 2 of 20 untrained networks.

The smallest useful experiment is one extra per-pattern feature, built only from information already on the policy observation, that differs across remaining patterns after a compare failure is seen. A changed next action would show adaptation. It would not, by itself, show better failure discovery. That still has to be measured against the saved Random Forest and random baselines, on a small fixture first.

A second, separate gap is reproducibility. `DQNAgent.save` can write network weights, but the 54-fold run did not call it. A future evaluation should write weights into a new directory. It must not alter `reports/dqn_checkpoints/`.

## Evidence from the Current Audit

These points are verified and are the starting point:

- Stored evaluation orders contain 200 unique pattern IDs from 1 through 200. The audit checked 216 checkpoint orders, 54 DQN report orders, and 108 bandit-file orders. None failed.
- Neither method shows a reliable gain over random ordering on patterns required to reach 50% of structured failures. Both confidence intervals include no difference.
- Both methods are worse than frozen Random Forest on that metric for 21 of 27 dies with structured failures, and better for 6. The paired intervals lie entirely on the side of Random Forest being faster.
- The contextual bandit is a ridge-regression bandit (`RidgeBandit`). It is not Naive Bayes and it is not Q-learning.
- Its frozen remaining-pattern order does not change when a newly observed pass/fail outcome arrives.
- DQN changed its selected action in 2 of 20 synthetic-network checks when one observed result flipped.
- The trained DQN weights from the completed 54-fold evaluation were not saved.
- The live dashboard uses Random Forest. `src/api` and `src/recommendation` do not import either RL agent.
- `reports/rl_policy_results.json`, `reports/rl_policy_report.md`, `reports/dqn_results.json`, `reports/dqn_report.md`, and `reports/dqn_checkpoints/` must remain unchanged.

Published primary averages, for reference: Random Forest 86.5926, contextual bandit 96.3333, DQN 97.4444 patterns to 50% (n=27). Precision@10, recall@10, and discovery-curve area also favor Random Forest on average. Discovery metrics exclude the 27 dies with no structured failures. Precision@10 uses all 54.

## Main Issues and Their Likely Causes

### 1. Bandit scores cannot be reordered by new observations

**Fact.** `RidgeBandit.feature_matrix` builds six per-pattern columns from the observation’s static fields and the pattern id. It then builds four history values — step fraction, compare-fail fraction, and two means over compare failures seen so far — and copies that same four-value vector onto every row (`src/rl/bandit.py`). The score is a dot product with one frozen coefficient vector. Adding the same number to every score cannot change the ranking. Evaluation calls `act` with epsilon 0 after `freeze`, and `update` then raises.

**Fact.** Training does change the coefficients, because `update` runs on the pre-action feature row and the post-action reward. That learning happens before the holdout scan. It does not make the frozen scan responsive to new compare results.

**Hypothesis.** A column that is different for each remaining pattern, and that depends on which patterns have already compared as failures, would let the frozen linear score change its ranking. Whether that ranking finds structured failures sooner is unknown.

### 2. DQN history reaches remaining patterns only as a shared number

**Fact.** `encode_state` sets `compare_fail` to 1 only on a pattern whose compare result is already FAIL. Unexecuted patterns keep `compare_fail` at 0 and `observed` at 0. `step_fraction` and `compare_fail_fraction` are written onto every row with `np.full` (`src/rl_dqn/state.py`). Structured labels are not in the state.

**Fact.** If the same pattern has been executed, a pass-versus-fail history changes the executed row’s compare bit and the shared fail fraction. Remaining rows differ only by that shared fail fraction. The network can still change their Q values, because a ReLU hidden layer mixes that shared number with each pattern’s own static features. The audit observed an action change in 2 of 20 untrained seeds, which fits a weak effect rather than a missing action mask. Legal actions already exclude executed patterns, and greedy selection uses the learned Q values.

**Fact.** The completed run used one episode per training die, batch size 32, and 10,569 learning steps per fold. The sum of rewards over a full pass does not depend on order (`src/rl/reward.py`). The per-step reward still depends on whether the chosen pattern was a structured failure. Final batch losses were finite but ranged from about 2.31 to about 1196.

**Hypothesis.** More episodes or a different hidden width might change how well the current features are fit. They would not give remaining patterns a distinct description of the failures already seen. That feature gap is the direct explanation of the weak history sensitivity. The loss range is a separate training-quality question, not evidence for a new reward.

**Fact, not a proposed change.** Replay, the target network, gradient clipping, and epsilon decay are implemented and covered by unit tests. Nothing in the audit shows that they are the reason the next action usually stays the same.

### 3. Held-out separation is already in place

**Fact.** The reward is computed inside `ScanEpisode.step` after the action is accepted. `act` accepts only a `PolicyObservation`, which has no structured-label field. Holdout rollout requires a frozen policy and checks that bandit updates, or DQN weights and step counts, do not change. Training history for a fold excludes the held-out die. Existing leakage tests passed in the audit (46 tests, 5.86 seconds).

No change is recommended to loosen that boundary. Future history-sensitivity tests must keep using compare results that the environment has already revealed, not labels for patterns that have not been chosen.

### 4. The evaluated DQN policies cannot be reloaded

**Fact.** `DQNAgent.save` writes weights, state-norm statistics, step counts, hidden width, seed, gamma, and `STATE_FEATURES` to an `.npz` file. `load` restores them and marks the agent frozen. `load` does not compare the saved feature names with the current code. `run_lodo` and `save_completed_fold` store metrics and orders only. The 54 fold files therefore cannot reproduce the Q values that created their orders.

## Smallest Recommended Changes

Do not start with a new algorithm, a new reward, or a production integration. Each change below is a hypothesis until the tests in the next section pass.

### Change 1 — One per-pattern history feature for the bandit

**Problem.** Frozen bandit rankings ignore the difference between a pass and a fail on the latest pattern.

**Smallest change.** Add one feature column in `RidgeBandit.feature_matrix` that is not constant across patterns. A concrete candidate, using only fields already on `PolicyObservation`, is the absolute difference between a pattern’s own historical rate and the mean historical rate of patterns already observed as compare failures. Before any compare failure, set the column to zero. Do not use structured labels. Do not unfreeze the holdout policy, and do not train on holdout rewards.

Keep the existing ten columns and the existing reward for the first experiment, so the only new behavior is this column. Put the new run in a new experiment directory. The old ridge results remain the baseline.

**Modules, if later approved.** `src/rl/bandit.py` (`FEATURE_NAMES` and `feature_matrix`). Tests in `tests/test_rl_bandit.py`. No change to `src/recommendation/rf_live.py`.

**Why it might help.** The linear score could then prefer remaining patterns that resemble, or differ from, the compare failures already seen. That is adaptation of the selected action, not proof of earlier discovery.

**Inexpensive test.** Two observations, same remaining pattern IDs, same static vectors, one with a revealed compare failure and one with a pass. Assert the new column differs across patterns, the score shift is not the same for every pattern, and, with a nonzero weight on that column, the greedy action changes. Also assert that a frozen `update` still raises.

**How to measure success.** First, the action changes. Later, on a small held-out fixture, compare patterns-to-50%, precision@10, recall@10, and curve area with the current bandit, random order, and Random Forest using `score_order` and the existing paired-difference helper. A changed action with a worse discovery curve is a failed experiment.

**Risks.** The new column can overfit the training dies. Compare failure is not the structured-failure label, so the feature may track the wrong outcome. Changing `FEATURE_NAMES` makes old bandit checkpoints incompatible; they must not be overwritten or mixed in.

### Change 2 — The same kind of column in the DQN state

**Problem.** Remaining-pattern rows barely change when history changes, so the greedy action usually does not change.

**Smallest change.** Add one column in `encode_state`, using the same definition as Change 1, still taken only from `PolicyObservation`. Do not change gamma, the reward, the hidden width, the replay size, the target-update interval, or epsilon for this first experiment. Bump the checkpoint protocol and state-feature list so old result files cannot be loaded as if they used the new state.

**Modules, if later approved.** `src/rl_dqn/state.py`. `DQNAgent.save` / `load` only far enough to reject a feature-name mismatch. Tests in `tests/test_dqn_environment.py` and `tests/test_dqn_agent.py`.

**Why it might help.** Each remaining pattern would carry its own summary of the compare failures already seen, so Q values would not depend on a single shared fraction to change the ranking.

**Inexpensive test.** The 20-seed pass-versus-fail check from the audit, repeated on the new state. Record how often the greedy action changes. Also assert that flipping a structured label that was never executed does not change the state or the action. This second assert is the leakage check. The first assert is only an adaptation check.

**How to measure success.** The action should change on more of the synthetic seeds than 2 of 20, without reading unexecuted labels. Discovery quality is judged only by the later paired comparison, not by the action-change count.

**Risks.** A feature that changes the action often can still hurt discovery. Non-finite historical rates must stay handled as they are now, by the existing finite-value fill, or the replay buffer will reject the transition. This plan does not claim the 2-of-20 rate will rise by a specific amount.

### Change 3 — Save the trained DQN policy beside new results

**Problem.** The completed evaluation cannot be reloaded for an action-level audit.

**Smallest change.** After a future fold freezes its agent, call the existing `DQNAgent.save` into a new directory, for example `reports/dqn_policy_artifacts_v2/`, together with the fold index, die identity, seed, config, and feature-name list. Teach `load` to refuse a file whose feature names or hidden width do not match the running code. Do not write into `reports/dqn_checkpoints/`, and do not backfill weights for the completed run. Those weights are gone.

**Modules, if later approved.** `src/rl_dqn/agent.py` for the feature-name check. `src/rl_dqn/evaluate.py` or the runner, only for a new experiment path. `src/rl_dqn/checkpoints.py` only if the new experiment needs a new identity field. Existing checkpoint files stay byte-for-byte.

**Why it might help.** A later audit can load the exact weights and compare two observation histories without retraining.

**Inexpensive test.** Train a tiny agent, save it, load it into a fresh agent, and assert the Q vector matches on a fixed observation. Assert that a file saved with a different feature list fails to load.

**Risks.** Saving weights does not improve recommendations. Mixing a new weight file with an old result JSON would misstate which policy produced the order. The identity check is there to prevent that.

### Changes that are not recommended yet

- Unfreezing the bandit on the holdout die and updating it with structured-label rewards. That would use held-out labels for learning.
- Replacing the reward with compare pass/fail. The current reward module states that compare pass/fail is not the target. There is no evidence this substitution improves structured-failure discovery.
- Adding episodes, widening the network, or changing epsilon before the state column is tested. Those are possible later hypotheses if Change 2 adapts the action but the small discovery comparison is still poor. They are not the evidenced cause of the flat history response.
- Connecting either agent to the dashboard.

## Focused Tests for Each Change

Run these with the existing pytest layout and small fixtures. Do not call `scripts/run_rl_lodo.py` or `scripts/run_dqn_lodo.py`.

| Test | What a pass means | What it does not mean |
| --- | --- | --- |
| Order length, uniqueness, and IDs 1..200 | The recommendation is a valid catalog permutation | The order finds failures early |
| A second call with the chosen ID removed rejects that ID and does not repeat it | Executed patterns stay masked | The policy used the compare result |
| Same remaining IDs, pass history versus fail history, different scores and a different greedy action | The policy responds to observed history | Discovery improved |
| Flipping labels for patterns that are still unexecuted leaves the action unchanged | Hidden future labels are not in the decision | The training code is free of every other leak |
| After `step`, the observation shows that pattern’s compare result, the reward equals `1.0 * label - 0.01`, and unexecuted labels are still absent | Reward and state update only for the chosen pattern | The reward shape is optimal |
| Save, then load, and the Q values match; a mismatched feature list is rejected | The saved policy can be audited | The loaded policy is better than Random Forest |
| Held-out index absent from the training history; holdout rollout does not change weights or bandit update counts | Evaluation is separated from training | The 54 old folds were recomputed |
| `score_order` plus the existing paired summary against random and Random Forest on the same dies | Discovery quality on that fixture | A production decision |

Existing tests already cover several of these rows for the current code: `tests/test_rl_bandit.py`, `tests/test_rl_environment.py`, `tests/test_rl_evaluation.py`, `tests/test_dqn_agent.py`, `tests/test_dqn_environment.py`, `tests/test_dqn_leakage.py`, and `tests/test_dqn_checkpoints.py`. New tests should be added beside them when a change is implemented. They should not replace the leakage tests.

## Experimental Acceptance Criteria

A response to history and a better scan are different results. Both are required before a new full leave-one-die-out run is even proposed.

**Mechanism gate, on fixtures only**

- The new per-pattern column changes across remaining patterns after a compare failure.
- The greedy action changes between a pass history and a fail history on a fixture where that column can affect the score.
- Unexecuted structured labels do not change the action.
- Orders are 200 unique valid IDs when the fixture uses the real pattern count, and executed IDs are not chosen again.
- A saved DQN file reloads to the same Q values, and a feature mismatch is rejected.

**Small discovery gate, still not the 54-die run**

Use a temporary directory and the existing metric functions. A six-die synthetic catalog, or one real fold with the test’s tiny forest stand-in, is enough for this gate. Score the new policy, the current policy behavior, random ordering, and Random Forest on the same dies.

Continue only if all of the following are true:

- No leakage assertion failed.
- The new orders are valid.
- Policy weights for any DQN fold in this probe were saved in the new directory and reloaded to the same holdout order.
- On patterns to 50%, the new policy is not worse than the current RL policy on that same small set. “Not worse” means the paired mean is less than or equal to zero (new minus current), or the small set has too few discovery-eligible dies to compute the metric, in which case the probe must be enlarged rather than treated as a success.
- The probe report states precision@10, recall@10, and curve area even if they are not the gate. A gain on one of those with a loss on patterns-to-50% is not a reason to continue.

This gate does not require beating Random Forest. The published 54-die result is the bar for the full run, not for the fixture.

**Full-evaluation gate**

Approve a new 54-die run only after the two gates above, and only in a new output directory. The run must keep Random Forest and random orders on the same dies, use the existing metric definitions and paired intervals, save each fold’s result and any DQN weights immediately, and refuse a final report if any die is missing. It must not overwrite the current bandit or DQN reports or checkpoints.

Even a favorable full run would not change the live policy. Replacing Random Forest would be a separate decision, and only if the new paired patterns-to-50% interval lies entirely below zero against Random Forest. The current decision rule already works that way. This plan does not weaken it.

## Phased Roadmap

### Phase 1 — Diagnostics and tests, no behavior change required to start

- Keep the current implementations and artifacts untouched while the new tests are written against today’s code, so the bandit test documents the current constant score shift and the DQN test documents the current rare action change.
- Add the save/load feature-name expectation to the test plan before any weight file is written.
- Do not modify `src/recommendation/rf_live.py`, the API, the datasets, or the existing reports.

### Phase 2 — Two controlled feature experiments

- Implement Change 1 and Change 2 only after Phase 1 tests describe the current behavior.
- Run the mechanism tests, then the small discovery probe in a new directory.
- Save DQN weights for that probe with Change 3.
- Stop if the action changes but patterns-to-50% gets worse on the probe. Record that outcome. Do not tune the reward or the network size in the same step to force a better number.

### Phase 3 — Full evaluation only if the probe clears the gate

- One new leave-one-die-out run, new files only, with per-fold persistence and saved DQN weights.
- Compare with the frozen Random Forest and random baselines already defined in `src/rl/evaluate.py`.
- Leave the published results in place so the old and new runs can be compared.
- Do not deploy the winner. Random Forest stays in production unless a later, separate decision says otherwise.

## Risks and Unresolved Questions

- A history-sensitive order may be worse than the current static order. The audit already showed that a distinct permutation is not a better scan.
- Compare failures and structured failures are different targets. A feature built from compare failures can move the policy toward the wrong event.
- The 2-of-20 DQN result used untrained networks. It is evidence about the state, not a measurement of the unsaved 54-fold policies. Those policies cannot be retested.
- It is unknown whether one episode per die is too little training once a more informative column exists. That question stays closed until Change 2 has been measured.
- The wide DQN loss range is unexplained at the level of individual folds. It is not, by itself, a reason to change the loss or the optimizer.
- Dies that share a lot are not independent. A small probe can look encouraging and still fail on the full 54.
- Old and new feature lists must not be scored as if they were the same experiment.

## Production Boundary

Random Forest remains the production ranking policy. This plan does not modify `src/recommendation/rf_live.py`, the live dashboard, or session behavior. It does not connect the bandit or DQN to production. It does not change datasets, labels, or ground truth. It does not overwrite `reports/rl_policy_results.json`, `reports/rl_policy_report.md`, `reports/dqn_results.json`, `reports/dqn_report.md`, or `reports/dqn_checkpoints/`. It does not rerun `scripts/run_rl_lodo.py` or `scripts/run_dqn_lodo.py`, and it does not retrain the completed models.

Reinforcement learning stays an offline experiment. No proposed change in this plan should be described as an improvement until the tests above have been run and the measurements agree.
