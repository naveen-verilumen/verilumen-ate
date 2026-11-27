# Dashboard DQN holdout

Small holdout of DIE_06 from each lot. This is not the 54-fold LODO result. A ranking from the loaded network is not evidence that DQN is better than Random Forest.

Model version: dqn-dashboard-1. Production policy remains Random Forest.

| Policy | Patterns to 50% | Precision@10 | Recall@10 | Discovery-curve area |
| --- | --- | --- | --- | --- |
| DQN | 105.1111 (n=9) | 0.2111 (n=9) | 0.0603 (n=9) | 0.5037 (n=9) |
| Random Forest | 100.8889 (n=9) | 0.1778 (n=9) | 0.0508 (n=9) | 0.4968 (n=9) |
| Random order | 98.4444 (n=9) | 0.1889 (n=9) | 0.0540 (n=9) | 0.5111 (n=9) |

## Paired DQN minus Random Forest

- patterns_to_50pct: mean 4.2222, n=9, normal interval [-8.03878271111455, 16.483227155558993], DQN better 4, tie 0, baseline better 5
- precision_at_10: mean 0.0333, n=9, normal interval [-0.059061952741708876, 0.12572861940837554], DQN better 5, tie 1, baseline better 3
- recall_at_10: mean 0.0095, n=9, normal interval [-0.016874843640488253, 0.035922462688107296], DQN better 5, tie 1, baseline better 3
- curve_area: mean 0.0069, n=9, normal interval [-0.025245297675095726, 0.039086567516365564], DQN better 5, tie 0, baseline better 4

## Paired DQN minus random order

- patterns_to_50pct: mean 6.6667, n=9, normal interval [-3.523029654181717, 16.856362987515052], DQN better 4, tie 0, baseline better 5
- precision_at_10: mean 0.0222, n=9, normal interval [-0.07456033921076974, 0.11900478365521419], DQN better 3, tie 3, baseline better 3
- recall_at_10: mean 0.0063, n=9, normal interval [-0.021302954060219925, 0.03400136675863263], DQN better 3, tie 3, baseline better 3
- curve_area: mean -0.0074, n=9, normal interval [-0.032606346992996346, 0.017844442231091516], DQN better 5, tie 0, baseline better 4
