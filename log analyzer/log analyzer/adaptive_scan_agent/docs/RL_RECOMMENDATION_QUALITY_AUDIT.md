# RL Recommendation Quality Audit

Audit of the saved contextual-bandit and DQN evaluations. No model was retrained, and no production ranking code or existing report was changed.

The live recommender was not executed. `src/api` and `src/recommendation` do not import either RL agent. `RandomForestLiveAgent.recommend_next` returns `source="random_forest"`. This audit therefore checks stored evaluation orders, not live dashboard output.

## Executive Summary

Both agents produced complete, well-formed recommendation orders for all 54 held-out dies. Those orders are valid scan sequences. They are not, on the saved evidence, better than a seeded random order at finding structured failures, and they are slower than the frozen Random Forest ranking.

The contextual bandit is a ridge-regression bandit. At evaluation time its next choice does not change when an observed pass/fail result changes, because the history features are copied onto every pattern and the weights are frozen. DQN can change its next choice when history changes, which was shown on small synthetic networks. The trained DQN weights from the 54-fold run were not saved, so that behavior was not confirmed on the policies that produced the report.

Neither agent is ready to replace Random Forest.

| Question | Contextual bandit | DQN |
| --- | --- | --- |
| Valid recommendations | PASS | PASS |
| Better than random ordering | FAIL | FAIL |
| Adapts to observed outcomes | FAIL | PARTIAL |
| Better than Random Forest | FAIL | FAIL |
| Ready for production replacement | FAIL | FAIL |

## Recommendation Validity

Pattern IDs in this catalog are the integers 1 through 200. An order passes only when it is a list of 200 unique IDs covering that set, with no nulls and no values outside the set.

| Source | Orders checked | Passed | Failed |
| --- | --- | --- | --- |
| `reports/dqn_checkpoints/fold_000.json` through `fold_053.json` | 216 (54 dies × DQN, Random Forest, random, and contextual bandit) | 216 | 0 |
| `reports/dqn_results.json` DQN orders | 54 | 54 | 0 |
| `reports/rl_policy_results.json` primary bandit orders and Random Forest orders | 108 | 108 | 0 |

The 54 DQN orders in `dqn_results.json` match the checkpoint orders exactly. The 108 bandit-file orders match the contextual-bandit and Random Forest orders stored in the DQN checkpoints exactly. The 54 random orders in the checkpoints match `random_scores` for the same die index.

Every checkpoint is marked complete. Fold indexes are 0 through 53 once each. Each fold’s die key and lot directory match `reports/dqn_checkpoints/identity.json`. `history_size` is 53 in every DQN checkpoint and every bandit fold. The training-index list itself is not stored, so this confirms the recorded die and the recorded history count, not a replay of the feature matrix.

Every DQN fold records 10,569 learning steps. That is one full pass over 53 training dies of 200 patterns, with learning starting once 32 transitions are stored (`10600 - 31`). Final losses are finite. They range from about 2.31 to about 1196, so the last batch loss is not a stable sign of ranking quality.

No DQN order is identical to the Random Forest, random, or bandit order on any of the 54 dies. No bandit order is identical to the Random Forest order. The RL orders are distinct permutations. Distinctness alone is not evidence that they find failures sooner.

Live-agent output was not part of this check.

## Meaningfulness Versus Random Ordering

Discovery metrics use the 27 dies that have at least one structured failure. The other 27 stay in precision@10 and are excluded from patterns-to-50%, recall@10, and discovery-curve area. Lower patterns-to-50% is better. Higher precision, recall, and curve area are better. Differences below are the RL method minus random. Intervals use the project’s normal approximation, mean ± 1.96 × sample standard deviation / sqrt(n), with the standard deviation using one degree of freedom. They were calculated in this audit from the stored per-die scores. The saved reports do not already contain an RL-versus-random interval.

DQN minus random:

| Metric | Dies where DQN is better / tied / worse | Mean difference | 95% interval | Interval |
| --- | --- | --- | --- | --- |
| Patterns to 50% | 12 / 1 / 14 (n=27) | +1.259 | [−5.150, 7.669] | Crosses zero |
| Precision@10 | 9 / 34 / 11 (n=54) | −0.0222 | [−0.0536, 0.0092] | Crosses zero |
| Recall@10 | 9 / 7 / 11 (n=27) | −0.0127 | [−0.0305, 0.0051] | Crosses zero |
| Discovery-curve area | 13 / 0 / 14 (n=27) | −0.0068 | [−0.0257, 0.0121] | Crosses zero |

DQN does not outperform random ordering. The primary average is slightly worse, the die counts are split, and every interval includes no difference.

Contextual bandit minus random:

| Metric | Dies where the bandit is better / tied / worse | Mean difference | 95% interval | Interval |
| --- | --- | --- | --- | --- |
| Patterns to 50% | 16 / 1 / 10 (n=27) | +0.148 | [−7.350, 7.646] | Crosses zero |
| Precision@10 | 5 / 34 / 15 (n=54) | −0.0296 | [−0.0583, −0.0010] | Entirely below zero |
| Recall@10 | 5 / 7 / 15 (n=27) | −0.0169 | [−0.0328, −0.0010] | Entirely below zero |
| Discovery-curve area | 13 / 0 / 14 (n=27) | +0.0023 | [−0.0253, 0.0298] | Crosses zero |

The bandit is better than random on 16 of 27 dies for the primary metric and worse on 10. Those gaps cancel. The three largest improvements sum to −103 patterns, and the three largest losses sum to +101 patterns, for a net of +4 patterns across all 27 dies. The primary interval runs from about seven patterns better to about eight patterns worse. Precision@10 and recall@10 favor random, and those two intervals do not cross zero.

A valid permutation is not evidence of a useful ranking. Neither saved RL result shows a reliable advantage over the random order on the primary discovery metric.

## Comparison With Random Forest

The same dies, the same pattern count, and the same metric functions are used for Random Forest, random, the bandit, and DQN. The bandit and DQN files agree on the Random Forest averages: 86.5926 patterns to reach 50% (n=27), precision@10 of 0.0889 (n=54), recall@10 of 0.0508 (n=27), and curve area of 0.5465 (n=27).

On patterns to 50%, both RL methods are worse than Random Forest on 21 dies and better on 6, with no ties. The paired mean is +9.741 patterns for the bandit and +10.852 for DQN. Both published intervals lie entirely above zero:

- Bandit, normal interval [4.611, 14.871], n=27.
- DQN, normal interval [4.786, 16.918] and bootstrap interval [4.665, 16.705], n=27.

Curve area also favors Random Forest. The DQN paired mean is −0.0420, with a normal interval [−0.0613, −0.0227]. The bandit paired mean is −0.0329, with a normal interval [−0.0532, −0.0126]. Precision@10 and recall@10 also have worse averages for both RL methods, but those intervals versus Random Forest include no difference, so they are not a separate decisive result.

The primary result is not driven by one die. Random Forest is ahead on 21 of the 27 dies that can be scored.

## Adaptation to Observed Outcomes

### Contextual bandit

The implemented algorithm is a ridge-regression contextual bandit (`RidgeBandit`). It is not Naive Bayes and it is not Q-learning. Training uses epsilon-greedy exploration with epsilon 0.1. The action value is a linear score of ten features. Evaluation calls `act` with epsilon 0 after `freeze`, and `update` then refuses further rewards.

During training, the reward is applied only after `ScanEpisode.step`. The feature row passed to `update` is taken from the pre-action observation. A reward update changes the coefficients, so a later training decision can change. That is learning across training steps.

During evaluation, `rollout` still calls `act` after every revealed compare result, and it checks that the update count did not change. The four history features (step fraction, compare-fail fraction, and the two means over compare failures seen so far) are copied onto every pattern. A change in those features therefore adds the same amount to every pattern’s score. The relative order of the remaining patterns cannot change. A small fixture confirmed this: flipping the one observed result from PASS to FAIL left the full six-pattern ranking unchanged, and a frozen `update` raised `RuntimeError`.

The saved bandit orders are static rankings executed one pattern at a time. They are not a policy whose next recommendation changes because of the latest pass/fail result.

### DQN

DQN is a value-based network with one shared hidden layer, a target network, replay, and a Bellman target of reward plus gamma times the best legal next Q, or the reward alone when the episode is finished. The reward is `1.0 * structured_label - 0.01`, read only after the action. `train_fold` trains on the other 53 dies, then freezes the agent. `rollout` selects actions with the frozen network, forces epsilon to 0, and checks that the learning step count, environment step count, and first-layer weights do not change. Greedy ties break toward the smaller pattern ID.

The state is built only from `PolicyObservation`. It includes which patterns were executed, whether an executed pattern compared as FAIL, and the fraction of the scan completed. Those shared fractions pass through a nonlinear network, so they can change the Q values of patterns that have not been executed. On 20 untrained synthetic networks, flipping one observed result from PASS to FAIL changed the greedy next pattern for 2 networks. A separate fixture also showed that a few Bellman updates change Q values on an unchanged observation, and that a frozen agent refuses to store another transition.

This shows that the DQN mechanism can adapt. It does not show that the 54 trained policies did so, because their weights were not saved. It also does not show that a changed next action improves failure discovery. The saved orders are worse than Random Forest and are not reliably better than random.

## Leakage and Evaluation Integrity

Structured labels are not a field of `PolicyObservation`. `ScanEpisode.step` reads the label only after the chosen pattern is checked, and only to form the reward. Compare results for patterns that have not been selected stay unrevealed. `RidgeBandit.act` and `DQNAgent.act` reject anything other than a `PolicyObservation`.

Held-out rewards are not used to keep training. The bandit rollout requires a frozen policy and asserts that the update count is unchanged. The DQN rollout requires a frozen network and asserts that weights and step counts are unchanged. Holdout scoring is applied to the finished order. Training features for a die are built from the other training dies, and the held-out index is absent from that history before `train_fold` runs.

Focused tests covering this boundary passed: `tests/test_rl_bandit.py`, `tests/test_rl_environment.py`, `tests/test_rl_evaluation.py`, `tests/test_dqn_agent.py`, `tests/test_dqn_environment.py`, and `tests/test_dqn_leakage.py`. The command was `python -m pytest` on those six files. Result: **46 passed in 5.86s**, exit code 0. Those tests use small fixtures. They are not a rerun of either 54-fold evaluation.

This audit did not rebuild the 54 feature matrices from the catalog. The stored history count and the passing leakage tests are the evidence used here.

## Evidence Gaps and Limitations

- Live dashboard recommendations were not requested. There is no live RL agent to sample.
- DQN network weights for the 54 folds were not saved. Adaptation of those specific policies was not replayed.
- The bandit’s within-scan ranking invariance follows from the feature construction. It was confirmed on a six-pattern fixture, not by replaying all 54 saved episodes step by step.
- Training-index lists and feature matrices are not in the result files. Die identity and `history_size` of 53 were checked instead.
- Discovery comparisons use 27 dies. Dies in the same lot are not independent, so the intervals are approximate.
- The last DQN training loss varies widely across folds. It was not used as a quality score.
- The full-episode reward sum does not depend on order, because every pattern is executed once. The per-step reward can still prefer an earlier hit. The saved orders do not show that this produced a better held-out ranking.

## Final Assessment

**Contextual bandit.** The saved orders are valid and are tied to the correct held-out dies. The method does learn a linear score from training rewards, and then freezes it. Once frozen, newly observed pass/fail results do not change the relative order of the remaining patterns. Against random ordering, the primary comparison is inconclusive and the early-scan measures favor random. Against Random Forest, the primary comparison favors Random Forest on 21 of 27 dies. It should not replace the production policy.

**DQN.** The saved orders are valid, complete, and produced by the frozen learned policy rather than by a copy of the Random Forest order. Training uses the implemented reward and Bellman target, and held-out evaluation does not continue learning. The network can change its next choice when history changes, but that was shown on synthetic networks, not on the unsaved 54-fold weights. The saved ranking is not better than random and is worse than Random Forest on the primary metric. It should not replace the production policy.

## Files and checks used

- `reports/dqn_results.json`
- `reports/dqn_report.md`
- `reports/dqn_checkpoints/identity.json`, `status.json`, and `fold_000.json` through `fold_053.json`
- `reports/rl_policy_results.json`
- `reports/rl_policy_report.md`
- `src/rl/bandit.py`, `src/rl/environment.py`, `src/rl/reward.py`, `src/rl/evaluate.py`
- `src/rl_dqn/agent.py`, `src/rl_dqn/state.py`, `src/rl_dqn/train.py`, `src/rl_dqn/evaluate.py`, `src/rl_dqn/network.py`
- `src/recommendation/rf_live.py`
- `src/ml/phase3_eval.py` (`random_scores`)
- Focused tests listed above, 46 passed in 5.86s

The order, die-identity, and per-die comparisons were read from those artifacts with a temporary script that did not write into the project. The 54-fold DQN run and the contextual-bandit run were not repeated.
