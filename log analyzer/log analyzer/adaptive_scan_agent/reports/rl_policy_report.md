# Offline contextual bandit

Isolated leave-one-die-out experiment. The live dashboard policy is unchanged.

Decision: reject. The primary paired patterns-to-50% result does not show a reliable gain over RF static. Reject the bandit for production consideration and keep the live frozen Random Forest ranking.

## Protocol

capture_curve patterns_to_50pct: the 1-based execution step at which ceil(0.5 * N) distinct structured-failure patterns have been executed. N is that die's structured-failure count. Dies with N = 0 are excluded.

Mean of the 200 cumulative structured-failure fractions from cumulative_fraction. Each step's value is the share of that die's structured failures discovered so far. The mean is a discrete normalized area: larger means earlier discovery. Dies with no structured failures have no curve and are excluded.

Normal approximation: mean ± 1.96 * sample standard deviation / sqrt(n), ddof=1. With a few dozen dies this interval is approximate. Overlapping separate policy intervals are not used as a significance test; the paired interval is.

Previously published RF+NB and frequency+NB averages are not recomputed and are not paired with these orders. The archived RF+NB patterns-to-50% figure recorded in scoring_correction is 53.89.

Primary config: hit weight 1, step cost 0.01, seed 42, train epsilon 0.1, eval epsilon 0.
Sensitivity step costs are 0, 0.01, and 0.05. Extra seeds are 43 and 44. None of those cells replaces the primary config.

A full episode's total reward does not depend on order, because every pattern is executed once. Coefficients are the evidence that the linear model used the context. They are not holdout proof.

## Primary means

| Policy | Patterns to 50% | Patterns to first | Precision@10 | Recall@10 | Curve area |
| --- | --- | --- | --- | --- | --- |
| rl | 96.3333 (sd 15.1860, n=27) | 6.2222 (sd 4.9717, n=27) | 0.0722 (sd 0.1123, n=54) | 0.0413 (sd 0.0348, n=27) | 0.5136 (sd 0.0585, n=27) |
| random_forest_static | 86.5926 (sd 17.1784, n=27) | 5.5185 (sd 3.7557, n=27) | 0.0889 (sd 0.1208, n=54) | 0.0508 (sd 0.0330, n=27) | 0.5465 (sd 0.0580, n=27) |
| random | 96.1852 (sd 13.6298, n=27) | 3.4815 (sd 3.0930, n=27) | 0.1019 (sd 0.1296, n=54) | 0.0582 (sd 0.0322, n=27) | 0.5113 (sd 0.0365, n=27) |
| sequential | 99.8519 (sd 1.4061, n=27) | 3.0000 (sd 1.4676, n=27) | 0.0907 (sd 0.0957, n=54) | 0.0519 (sd 0.0113, n=27) | 0.5049 (sd 0.0011, n=27) |
| historical_frequency_static | 114.3704 (sd 16.8481, n=27) | 4.7037 (sd 7.1834, n=27) | 0.1204 (sd 0.1618, n=54) | 0.0688 (sd 0.0436, n=27) | 0.4792 (sd 0.0677, n=27) |

Discovery metrics use 27 dies with at least one structured failure. 27 zero-positive dies are excluded from those metrics and remain in precision.

## Paired difference, RL minus RF static

Negative patterns-to-50% and patterns-to-first differences favor RL. Positive precision, recall, and curve-area differences favor RL.

- patterns_to_50pct: mean 9.74074074074074, 95% interval [4.6106710423577875, 14.870810439123694], RL better 6, ties 0, RF better 21, n 27.
- patterns_to_first: mean 0.7037037037037037, 95% interval [-2.045983764987506, 3.4533911723949133], RL better 14, ties 2, RF better 11, n 27.
- precision_at_10: mean -0.016666666666666666, 95% interval [-0.05014505127821062, 0.01681171794487728], RL better 8, ties 34, RF better 12, n 54.
- recall_at_10: mean -0.009523809523809525, 95% interval [-0.028663124828004455, 0.009615505780385405], RL better 8, ties 7, RF better 12, n 27.
- curve_area: mean -0.032920634920634934, 95% interval [-0.05323410139088533, -0.01260716845038454], RL better 9, ties 0, RF better 18, n 27.

## Sensitivity and seeds

- cost_0.00_seed_42 (not used for selection): RL patterns to 50% 97.85185185185185, paired difference 11.25925925925926.
- cost_0.01_seed_42 (primary): RL patterns to 50% 96.33333333333333, paired difference 9.74074074074074.
- cost_0.05_seed_42 (not used for selection): RL patterns to 50% 94.70370370370371, paired difference 8.11111111111111.
- cost_0.00_seed_43 (not used for selection): RL patterns to 50% 98.25925925925925, paired difference 11.666666666666666.
- cost_0.01_seed_43 (not used for selection): RL patterns to 50% 96.5925925925926, paired difference 10.0.
- cost_0.05_seed_43 (not used for selection): RL patterns to 50% 95.55555555555556, paired difference 8.962962962962964.
- cost_0.00_seed_44 (not used for selection): RL patterns to 50% 100.0, paired difference 13.407407407407407.
- cost_0.01_seed_44 (not used for selection): RL patterns to 50% 98.92592592592592, paired difference 12.333333333333334.
- cost_0.05_seed_44 (not used for selection): RL patterns to 50% 97.66666666666667, paired difference 11.074074074074074.

## Coefficients

Mean weight across folds on the standardized context. This is a training diagnostic.

- rf_score: 0.00018775277609047247
- historical_structured_failure_count: 0.0050136216754072946
- historical_structured_failure_rate: 0.005013621671584685
- same_lot_historical_structured_failure_count: -0.026478472743736308
- same_lot_historical_structured_failure_rate: -0.007430609162359027
- pattern_id: 0.0015731427459448446
- step_fraction: 0.3100625600504773
- compare_fail_fraction: -0.29222394025729287
- mean_rf_score_of_observed_compare_fails: -0.010731504965812466
- mean_historical_rate_of_observed_compare_fails: 0.0015860338623297123

Primary holdout orders identical to RF static: 0 of 54.

## Per-die primary patterns to 50%

| Die | Positives | RL | RF static | Difference |
| --- | --- | --- | --- | --- |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_1_Center DIE_04 | 35 | 122 | 123 | -1 |
| LOT_1_Center DIE_05 | 35 | 83 | 82 | 1 |
| LOT_1_Center DIE_06 | 35 | 115 | 111 | 4 |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_2_Donut DIE_04 | 35 | 111 | 96 | 15 |
| LOT_2_Donut DIE_05 | 35 | 93 | 58 | 35 |
| LOT_2_Donut DIE_06 | 35 | 103 | 76 | 27 |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_3_Edge-Loc DIE_04 | 35 | 75 | 73 | 2 |
| LOT_3_Edge-Loc DIE_05 | 35 | 72 | 62 | 10 |
| LOT_3_Edge-Loc DIE_06 | 35 | 78 | 72 | 6 |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_4_Edge-Ring DIE_04 | 35 | 112 | 113 | -1 |
| LOT_4_Edge-Ring DIE_05 | 35 | 86 | 99 | -13 |
| LOT_4_Edge-Ring DIE_06 | 35 | 70 | 91 | -21 |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_5_Local DIE_04 | 35 | 87 | 93 | -6 |
| LOT_5_Local DIE_05 | 35 | 84 | 63 | 21 |
| LOT_5_Local DIE_06 | 35 | 89 | 87 | 2 |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_6_Near-Full DIE_04 | 35 | 115 | 98 | 17 |
| LOT_6_Near-Full DIE_05 | 35 | 83 | 71 | 12 |
| LOT_6_Near-Full DIE_06 | 35 | 103 | 107 | -4 |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_7_Normal DIE_04 | 35 | 104 | 83 | 21 |
| LOT_7_Normal DIE_05 | 35 | 90 | 63 | 27 |
| LOT_7_Normal DIE_06 | 35 | 108 | 82 | 26 |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_8_Random DIE_04 | 35 | 115 | 113 | 2 |
| LOT_8_Random DIE_05 | 35 | 98 | 79 | 19 |
| LOT_8_Random DIE_06 | 35 | 117 | 93 | 24 |
| DIE_01 | 0 | excluded | excluded |  |
| DIE_02 | 0 | excluded | excluded |  |
| DIE_03 | 0 | excluded | excluded |  |
| LOT_9_Scratch DIE_04 | 35 | 99 | 88 | 11 |
| LOT_9_Scratch DIE_05 | 35 | 84 | 81 | 3 |
| LOT_9_Scratch DIE_06 | 35 | 105 | 81 | 24 |

## Dataset

Structured labels come from the accepted ground-truth sidecar. Compare outcomes come from pattern_level.csv. The default sidecar path remains data/raw/logs_by_sv/ground_truth.json.

Ground truth file: c:\Users\Keerthan\OneDrive\Desktop\log analyzer\new logs 1k\ground_truth.json

## Timing

Forest fit seconds: 212.38941439999326.
Bandit training seconds: 5775.827932400013.
Greedy inference seconds: 84.8021991000196.
Total seconds: 6073.6988869.
