# Offline Deep Q-Network

This is an experiment. The live dashboard still ranks with the frozen Random Forest prior in `RandomForestLiveAgent`. `src/rl_dqn` is not imported by the API or the React app. It does not replace the ridge contextual bandit in `src/rl`, and it does not rewrite `reports/rl_policy_results.json` or `reports/rl_policy_report.md`.

The earlier offline policy is a ridge contextual bandit, not a Naive Bayes log-odds update. Naive Bayes remains the separate offline agent in `AdaptivePatternAgent`.

## Question

Can a Deep Q-Network, trained only on other dies, order the 200 patterns of a held-out die so that structured failures show up earlier than the frozen Random Forest ranking?

## Algorithm

The implementation is a value-based DQN:

- A shared-weight network maps each pattern's state row through one ReLU hidden layer to a scalar Q value. The same weights score all 200 patterns. This is still one discrete action per pattern, not a linear reward model and not a forest.
- A target network is a delayed copy of those weights.
- Experience replay stores encoded observations, the chosen action, the scalar reward, and the next observation.
- The Bellman target is `reward` on a terminal step and `reward + gamma * max legal Q_target(next)` otherwise.
- Training uses Adam on the mean squared Bellman error. Gradients are clipped. Non-finite loss or gradients raise.
- Exploration is epsilon-greedy during training only. A linear schedule decays epsilon from 1.0 to 0.05. Evaluation forces epsilon to 0.
- The target network is copied from the online network every 50 learning steps, and again at freeze.
- Ties in greedy selection break toward the smaller pattern id.
- Checkpoints are NumPy `.npz` files. No PyTorch or TensorFlow dependency is added. NumPy is already required by the project, and the network is small enough that a second deep-learning stack is not justified.

Primary configuration: seed 42, gamma 0.99, learning rate 0.001, batch 32, replay 4096, hidden width 32, one training episode per training die, reward `1.0 * structured_label - 0.01`.

## State and what it must not contain

The state is built only from `PolicyObservation`:

- Executed-pattern mask.
- Compare-FAIL bit, which is 0 until that pattern has been executed.
- Observed mask.
- Standardized RF score, historical structured-failure rate, and same-lot rate.
- Pattern id scaled by the pattern count.
- Step fraction and compare-FAIL fraction.

Standardization is fit on the pre-execution rows of the training dies and then frozen. The held-out die is not in that fit.

The structured label is not a state column. `act` rejects anything that is not a `PolicyObservation`. After `freeze`, `learn` and `remember` raise, so a holdout reward cannot change weights.

## Reward limitation

The reward is immediate and myopic. Executing every pattern makes the sum of rewards depend only on how many structured failures the die has, not on order. The network can learn from the per-step reward, and the state already contains the frozen RF score and the historical rate. A policy that simply prefers a high RF score among the remaining patterns reproduces the production ranking. Observed compare FAILs can change later Q values, but nothing in this reward pays for information that only helps a future step beyond the discounted immediate label. With one pass over about 53 dies, a gain over the frozen ranking is not something to expect. A measured gain still would not deploy the network.

## Leakage controls

For each leave-one-die-out fold:

1. The holdout index is removed from history.
2. Training-die RF scores use the existing `cross_fit_scores` path, so a training die is scored by a forest fit on other training dies.
3. Historical features use `features_for_patterns`, which rejects a die inside its own history.
4. The holdout forest is the existing `forest_pipeline` fit on the training partition only. Hyperparameters are unchanged.
5. The DQN is frozen before the holdout rollout. The rollout discards rewards.
6. Held-out labels score the finished order. They are not passed to `act`.

The ridge bandit is not retrained. If `reports/rl_policy_results.json` is present, its saved primary orders are scored again with the same metric functions.

## Metrics

The same helpers as the bandit report are used: `capture_curve` for patterns to 50 percent, `ranking_at_k` for precision and recall at 10, and the mean of `cumulative_fraction` for curve area. Dies with no structured failures stay in precision and are excluded from discovery metrics.

Paired difference is the candidate minus the frozen Random Forest order on the same die. The report gives the existing normal interval and a paired bootstrap percentile interval (dies resampled with replacement). Those dies are not independent inside a lot, and 54 dies is a small sample, so neither interval is a license to switch production.

`replace_live_policy` is false. If the patterns-to-50 bootstrap interval lies entirely below zero, the status is `follow_up_only`. Otherwise it is `reject`.

## Run

```bash
python -m pytest -q tests/test_dqn_agent.py tests/test_dqn_environment.py tests/test_dqn_leakage.py tests/test_dqn_evaluation.py
python scripts/run_dqn_lodo.py
```

`--max-folds N` writes `reports/dqn_smoke_results.json` and is not a full comparison. A completed run writes `reports/dqn_results.json` and `reports/dqn_report.md`. The catalog is loaded through the configured dataset root. The obsolete raw-data junction is not opened.

Each full-run fold is written under `reports/dqn_checkpoints/` as soon as that fold finishes. A later `python scripts/run_dqn_lodo.py` skips those files and reruns a fold that has no valid completed record. The October 26 console log is not a checkpoint. A directory whose `identity.json` does not match the current dataset, seed, or reward stops the run instead of mixing results.
