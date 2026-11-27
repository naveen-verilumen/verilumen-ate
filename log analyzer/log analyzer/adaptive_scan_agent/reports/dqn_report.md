# Offline Deep Q-Network

Isolated leave-one-die-out experiment. The live dashboard policy is unchanged.

Decision: reject. The paired patterns-to-50% interval does not show a reliable gain over the frozen Random Forest ranking. Keep the production Random Forest policy.

## Configuration

- Network: shared ReLU hidden layer of width 32, one Q value per pattern.
- Gamma 0.99, learning rate 0.001, batch 32.
- Replay capacity 4096, target update every 50 steps.
- Epsilon 1.0 to 0.05 over 2000 steps.
- Episodes per training die: 1. Seed 42.
- Reward: 1.0 * structured_label - 0.01.

The structured label is used only after the action, as the reward, and for scoring a finished order. It is not a state feature.

Paired differences are DQN (or the named baseline) minus frozen Random Forest. The bootstrap resamples dies with replacement and treats them as exchangeable. With 54 dies, and fewer discovery-eligible dies, that interval is approximate and dies in the same lot are not independent.

## Means

| Policy | Patterns to 50% | Precision@10 | Recall@10 | Curve area |
| --- | --- | --- | --- | --- |
| dqn | 97.4444 (n=27) | 0.0796 (n=54) | 0.0455 (n=27) | 0.5045 (n=27) |
| random_forest_static | 86.5926 (n=27) | 0.0889 (n=54) | 0.0508 (n=27) | 0.5465 (n=27) |
| random | 96.1852 (n=27) | 0.1019 (n=54) | 0.0582 (n=27) | 0.5113 (n=27) |
| contextual_bandit | 96.3333 (n=27) | 0.0722 (n=54) | 0.0413 (n=27) | 0.5136 (n=27) |

## Paired difference versus Random Forest

- dqn patterns_to_50pct: mean 10.851851851851851, normal interval [4.7861336607213705, 16.917570042982334], bootstrap interval [4.664814814814815, 16.70462962962963], n 27.
- random patterns_to_50pct: mean 9.592592592592593, normal interval [0.9085829940483876, 18.2766021911368], bootstrap interval [1.1092592592592594, 18.186111111111114], n 27.
- contextual_bandit patterns_to_50pct: mean 9.74074074074074, normal interval [4.6106710423577875, 14.870810439123694], bootstrap interval [4.591666666666667, 14.407407407407407], n 27.

replace_live_policy: false.
