# Phase 12 end-to-end decision trace

This is a walkthrough of one real recommendation for `LOT_1/DIE_04`. Every probability, threshold, and count below was calculated from the live Random Forest fit and the live Naive Bayes tables. It does not change the production policy. The dashboard default remains `ml_adaptive`.

A feature is a number the model is allowed to look at. A probability is a score between 0 and 1. A prior is the belief before the current die has been tested. A node is one question in a tree. A split is that question's cutoff. A leaf is the end of the questions, where the tree states its probability.

## 1. Problem statement

We have 200 scan patterns available for a new die. The objective is to decide which pattern should be executed next. Historical dies are used to create an initial prediction. After patterns are executed on the current die, their PASS/FAIL results are used as evidence to update the ranking.

Random Forest produces the initial belief. Naive Bayes updates that belief using observations from the current die. The adaptive agent chooses the next unexecuted pattern with the highest updated rank.

The forest answers: given historical numbers for this pattern, how likely is the structured-failure class? Naive Bayes answers: given the PASS or FAIL we just saw, should that belief move up or down?

## 2. Input data for LOT_1/DIE_04

Target lot: `LOT_1`. Target die: `DIE_04`.

Historical dies: 53. Candidate patterns: 200. Features: 30. Training rows: 10600, because each of the 53 history dies contributes one row per pattern.

The target column is `structured_pattern_failure`. A value of 1 means that history die has a structured failure on that pattern. A value of 0 means it does not. This is not the same thing as the compare result. The compare result is PASS when `fail_records` is 0 and FAIL when `fail_records` is greater than 0.

Leave-one-die-out means the target die is removed before the features, the forest, and the Naive Bayes tables are built. The other dies in LOT_1 may remain in the history. That is the same boundary the ML Adaptive recommender uses for one catalog die.

The target die's hidden structured-failure labels are not used to train or score the recommendation. They are not a feature, not a training target for this die's rows, and not an input to `recommend_next`. This fit stores 53 history rows in the relationship tables. The saved file `models/phase3/model_config.json` describes an older logistic-regression configuration. The live recommender does not load a saved forest. It refits `forest_pipeline` on the history for the die being scored. This trace does the same refit.

The held-out die has 35 structured-failure patterns in the catalog. That count is reported only so a reader can see the label exists. It was not passed to the forest or the agent.

## 3. Random Forest features

These are the 30 names the imputer and the forest receive, in model order.

A. Pattern identity

- `pattern_id`: The pattern number, 1 through 200.

B. Historical frequency

- `historical_structured_failure_count`: How many history dies have a structured failure on this pattern.
- `historical_structured_failure_rate`: That count divided by the number of history dies.

C. Historical lot information

- `historical_structured_lot_count`: How many distinct history lots contain at least one structured failure on this pattern.

D. Severity

- `historical_mean_fail_records_on_structured_hits`: Average fail-record count on history dies where this pattern was a structured failure.

E. Vector indicators

- `hist_vector_1`: 1 if log-vector id 1 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_2`: 1 if log-vector id 2 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_3`: 1 if log-vector id 3 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_4`: 1 if log-vector id 4 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_5`: 1 if log-vector id 5 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_6`: 1 if log-vector id 6 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_7`: 1 if log-vector id 7 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_8`: 1 if log-vector id 8 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_9`: 1 if log-vector id 9 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_10`: 1 if log-vector id 10 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_11`: 1 if log-vector id 11 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_12`: 1 if log-vector id 12 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_13`: 1 if log-vector id 13 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_14`: 1 if log-vector id 14 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_15`: 1 if log-vector id 15 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_16`: 1 if log-vector id 16 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_17`: 1 if log-vector id 17 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_18`: 1 if log-vector id 18 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_19`: 1 if log-vector id 19 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_20`: 1 if log-vector id 20 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_21`: 1 if log-vector id 21 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_22`: 1 if log-vector id 22 appears on any historical structured hit for this pattern, otherwise 0.
- `hist_vector_23`: 1 if log-vector id 23 appears on any historical structured hit for this pattern, otherwise 0.

F. Same-lot historical features

- `same_lot_historical_structured_failure_count`: Structured-failure count using only other dies from the target die's lot.
- `same_lot_historical_structured_failure_rate`: That same-lot count divided by the number of same-lot history dies.

A median imputer fills a missing number with the training median. For P38, P45, P110, and P100, the imputed row matches the raw feature row, so the values in the next table are the values the trees compare with their thresholds.

## 4. Feature values for the example patterns

| Feature | P38 | P45 | P110 | P100 |
| --- | ---: | ---: | ---: | ---: |
| `pattern_id` | 38 | 45 | 110 | 100 |
| `historical_structured_failure_count` | 3 | 11 | 4 | 5 |
| `historical_structured_failure_rate` | 0.056604 | 0.207547 | 0.075472 | 0.094340 |
| `historical_structured_lot_count` | 3 | 8 | 4 | 5 |
| `historical_mean_fail_records_on_structured_hits` | 69.666667 | 78.181818 | 72.750000 | 65.400000 |
| `hist_vector_1` | 1 | 1 | 1 | 1 |
| `hist_vector_2` | 1 | 1 | 1 | 1 |
| `hist_vector_3` | 1 | 1 | 0 | 1 |
| `hist_vector_4` | 1 | 1 | 1 | 1 |
| `hist_vector_5` | 1 | 1 | 1 | 1 |
| `hist_vector_6` | 1 | 1 | 1 | 1 |
| `hist_vector_7` | 1 | 1 | 1 | 1 |
| `hist_vector_8` | 1 | 1 | 1 | 1 |
| `hist_vector_9` | 1 | 1 | 0 | 1 |
| `hist_vector_10` | 0 | 1 | 0 | 1 |
| `hist_vector_11` | 1 | 1 | 1 | 0 |
| `hist_vector_12` | 0 | 1 | 1 | 1 |
| `hist_vector_13` | 0 | 1 | 1 | 1 |
| `hist_vector_14` | 1 | 1 | 1 | 0 |
| `hist_vector_15` | 1 | 1 | 1 | 1 |
| `hist_vector_16` | 1 | 1 | 1 | 1 |
| `hist_vector_17` | 1 | 1 | 1 | 0 |
| `hist_vector_18` | 1 | 1 | 1 | 1 |
| `hist_vector_19` | 1 | 1 | 1 | 1 |
| `hist_vector_20` | 1 | 1 | 1 | 0 |
| `hist_vector_21` | 1 | 1 | 1 | 1 |
| `hist_vector_22` | 1 | 1 | 1 | 1 |
| `hist_vector_23` | 1 | 1 | 1 | 1 |
| `same_lot_historical_structured_failure_count` | 0 | 1 | 0 | 1 |
| `same_lot_historical_structured_failure_rate` | 0.000000 | 0.200000 | 0.000000 | 0.200000 |

P38's historical count is 3 out of 53, rate 0.056604. P45's count is 11, rate 0.207547. P110's count is 4, rate 0.075472. P100's count is 5, rate 0.094340.

## 5. How one decision tree works

The forest has 100 trees. Each tree asks a sequence of yes/no questions. Sklearn sends the row left when the feature value is less than or equal to the threshold, and right when it is greater. The leaf probability is the tree's class-1 score. Because the forest uses `class_weight=balanced_subsample`, the class totals stored in a leaf are weighted training-row weights, not a count of dies. `n_node_samples` is the unweighted number of training rows that reached that leaf.

The trees below are the actual indexes with the highest, middle, and lowest class-1 probability for P38, plus the highest and lowest for P100. Middle means the tree closest to the median of the 100 P38 probabilities.

### Tree 28

Pattern P38. This is the tree with the highest class-1 probability for P38. Its class-1 probability is 0.921505.

Start

Feature: `historical_structured_lot_count`

Actual P38 value: 3.000000

Tree threshold: 4.500000

Decision: LEFT (node 0)

↓

Feature: `same_lot_historical_structured_failure_count`

Actual P38 value: 0.000000

Tree threshold: 1.500000

Decision: LEFT (node 1)

↓

Feature: `hist_vector_1`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 2)

↓

Feature: `pattern_id`

Actual P38 value: 38.000000

Tree threshold: 13.000000

Decision: RIGHT (node 32)

↓

Feature: `historical_structured_failure_rate`

Actual P38 value: 0.056604

Tree threshold: 0.067308

Decision: LEFT (node 44)

↓

Feature: `hist_vector_14`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 45)

↓

Feature: `same_lot_historical_structured_failure_count`

Actual P38 value: 0.000000

Tree threshold: 0.500000

Decision: LEFT (node 53)

↓

Feature: `hist_vector_13`

Actual P38 value: 0.000000

Tree threshold: 0.500000

Decision: LEFT (node 54)

↓

Leaf node 55

Weighted class 0 = 0.078495

Weighted class 1 = 0.921505

Unweighted training rows in the leaf = 34

Leaf probability = 0.921505

### Tree 32

Pattern P38. This is the tree with the closest to the median class-1 probability for P38. Its class-1 probability is 0.595006.

Start

Feature: `same_lot_historical_structured_failure_rate`

Actual P38 value: 0.000000

Tree threshold: 0.100000

Decision: LEFT (node 0)

↓

Feature: `hist_vector_1`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 1)

↓

Feature: `hist_vector_6`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 69)

↓

Feature: `historical_mean_fail_records_on_structured_hits`

Actual P38 value: 69.666667

Tree threshold: 60.583334

Decision: RIGHT (node 95)

↓

Feature: `historical_structured_failure_count`

Actual P38 value: 3.000000

Tree threshold: 4.500000

Decision: LEFT (node 115)

↓

Feature: `historical_structured_lot_count`

Actual P38 value: 3.000000

Tree threshold: 1.500000

Decision: RIGHT (node 116)

↓

Feature: `hist_vector_5`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 118)

↓

Feature: `historical_structured_lot_count`

Actual P38 value: 3.000000

Tree threshold: 2.500000

Decision: RIGHT (node 122)

↓

Leaf node 124

Weighted class 0 = 0.404994

Weighted class 1 = 0.595006

Unweighted training rows in the leaf = 564

Leaf probability = 0.595006

### Tree 0

Pattern P38. This is the tree with the lowest class-1 probability for P38. Its class-1 probability is 0.000000.

Start

Feature: `hist_vector_1`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 0)

↓

Feature: `historical_structured_failure_count`

Actual P38 value: 3.000000

Tree threshold: 3.500000

Decision: LEFT (node 116)

↓

Feature: `same_lot_historical_structured_failure_count`

Actual P38 value: 0.000000

Tree threshold: 1.500000

Decision: LEFT (node 117)

↓

Feature: `historical_structured_lot_count`

Actual P38 value: 3.000000

Tree threshold: 2.500000

Decision: RIGHT (node 118)

↓

Feature: `hist_vector_19`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 142)

↓

Feature: `hist_vector_3`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 152)

↓

Feature: `hist_vector_10`

Actual P38 value: 0.000000

Tree threshold: 0.500000

Decision: LEFT (node 160)

↓

Feature: `hist_vector_4`

Actual P38 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 161)

↓

Leaf node 163

Weighted class 0 = 1.000000

Weighted class 1 = 0.000000

Unweighted training rows in the leaf = 36

Leaf probability = 0.000000

### Tree 93

Pattern P100. This is the tree with the highest class-1 probability for P100. Its class-1 probability is 0.667487.

Start

Feature: `hist_vector_21`

Actual P100 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 0)

↓

Feature: `historical_structured_failure_rate`

Actual P100 value: 0.094340

Tree threshold: 0.182692

Decision: LEFT (node 50)

↓

Feature: `historical_structured_failure_count`

Actual P100 value: 5.000000

Tree threshold: 4.500000

Decision: RIGHT (node 51)

↓

Feature: `historical_mean_fail_records_on_structured_hits`

Actual P100 value: 65.400000

Tree threshold: 63.775000

Decision: RIGHT (node 89)

↓

Feature: `historical_structured_failure_count`

Actual P100 value: 5.000000

Tree threshold: 5.500000

Decision: LEFT (node 115)

↓

Feature: `hist_vector_6`

Actual P100 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 116)

↓

Feature: `hist_vector_11`

Actual P100 value: 0.000000

Tree threshold: 0.500000

Decision: LEFT (node 118)

↓

Feature: `hist_vector_1`

Actual P100 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 119)

↓

Leaf node 121

Weighted class 0 = 0.332513

Weighted class 1 = 0.667487

Unweighted training rows in the leaf = 32

Leaf probability = 0.667487

### Tree 0

Pattern P100. This is the tree with the lowest class-1 probability for P100. Its class-1 probability is 0.000000.

Start

Feature: `hist_vector_1`

Actual P100 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 0)

↓

Feature: `historical_structured_failure_count`

Actual P100 value: 5.000000

Tree threshold: 3.500000

Decision: RIGHT (node 116)

↓

Feature: `same_lot_historical_structured_failure_rate`

Actual P100 value: 0.200000

Tree threshold: 0.100000

Decision: RIGHT (node 170)

↓

Feature: `hist_vector_9`

Actual P100 value: 1.000000

Tree threshold: 0.500000

Decision: RIGHT (node 212)

↓

Feature: `historical_mean_fail_records_on_structured_hits`

Actual P100 value: 65.400000

Tree threshold: 70.166668

Decision: LEFT (node 226)

↓

Feature: `historical_mean_fail_records_on_structured_hits`

Actual P100 value: 65.400000

Tree threshold: 62.100000

Decision: RIGHT (node 227)

↓

Feature: `historical_structured_failure_count`

Actual P100 value: 5.000000

Tree threshold: 4.500000

Decision: RIGHT (node 235)

↓

Feature: `hist_vector_14`

Actual P100 value: 0.000000

Tree threshold: 0.500000

Decision: LEFT (node 239)

↓

Leaf node 240

Weighted class 0 = 1.000000

Weighted class 1 = 0.000000

Unweighted training rows in the leaf = 72

Leaf probability = 0.000000

## 6. All 100 tree predictions

Each tree's class-1 probability is in `reports/phase12_tree_predictions.csv`. The forest probability is the arithmetic mean of those 100 numbers.

| Pattern | Mean | Min | Median | Max | Std | Trees >= 0.5 | Forest probability |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| P38 | 0.573553 | 0.000000 | 0.595394 | 0.921505 | 0.192735 | 77 / 100 | 0.5735525489 |
| P45 | 0.550532 | 0.000000 | 0.662454 | 0.934988 | 0.311298 | 70 / 100 | 0.5505318207 |
| P110 | 0.549315 | 0.000000 | 0.557840 | 0.867111 | 0.144100 | 73 / 100 | 0.5493153054 |
| P100 | 0.266114 | 0.000000 | 0.276079 | 0.667487 | 0.147479 | 7 / 100 | 0.2661142735 |

P38 class-1 probability by tree index:

| Tree | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0–9 | 0.0000 | 0.5287 | 0.3508 | 0.5387 | 0.2702 | 0.3170 | 0.7231 | 0.6438 | 0.1229 | 0.5822 |
| 10–19 | 0.6826 | 0.7306 | 0.5400 | 0.7369 | 0.7260 | 0.5654 | 0.7908 | 0.5633 | 0.5041 | 0.6234 |
| 20–29 | 0.5966 | 0.5591 | 0.5423 | 0.6655 | 0.2727 | 0.8286 | 0.4536 | 0.5217 | 0.9215 | 0.7590 |
| 30–39 | 0.0000 | 0.7285 | 0.5950 | 0.6975 | 0.8013 | 0.5057 | 0.2742 | 0.5547 | 0.7525 | 0.5619 |
| 40–49 | 0.6276 | 0.8303 | 0.5245 | 0.4877 | 0.6090 | 0.4493 | 0.5309 | 0.6123 | 0.5958 | 0.4007 |
| 50–59 | 0.5554 | 0.6304 | 0.5973 | 0.6238 | 0.3550 | 0.8201 | 0.4262 | 0.4717 | 0.5870 | 0.8084 |
| 60–69 | 0.5236 | 0.5848 | 0.6932 | 0.6468 | 0.5157 | 0.6427 | 0.4300 | 0.0000 | 0.4648 | 0.8597 |
| 70–79 | 0.5392 | 0.6610 | 0.8062 | 0.7538 | 0.6731 | 0.5144 | 0.2026 | 0.5601 | 0.5294 | 0.8762 |
| 80–89 | 0.5556 | 0.6139 | 0.6697 | 0.3823 | 0.5307 | 0.7287 | 0.7844 | 0.7472 | 0.9025 | 0.7949 |
| 90–99 | 0.6014 | 0.3917 | 0.6081 | 0.7410 | 0.7814 | 0.6383 | 0.0000 | 0.4512 | 0.6047 | 0.6744 |

P100 class-1 probability by tree index:

| Tree | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0–9 | 0.0000 | 0.0510 | 0.2829 | 0.4955 | 0.0299 | 0.1158 | 0.4064 | 0.3280 | 0.2629 | 0.5074 |
| 10–19 | 0.2775 | 0.1860 | 0.2648 | 0.2892 | 0.1351 | 0.1859 | 0.0497 | 0.1946 | 0.3989 | 0.3627 |
| 20–29 | 0.0000 | 0.5226 | 0.2637 | 0.2415 | 0.3897 | 0.1729 | 0.3102 | 0.2747 | 0.0000 | 0.1723 |
| 30–39 | 0.2965 | 0.2411 | 0.0217 | 0.3526 | 0.3475 | 0.4403 | 0.3782 | 0.3700 | 0.0000 | 0.1221 |
| 40–49 | 0.3207 | 0.1099 | 0.2500 | 0.3595 | 0.4073 | 0.0000 | 0.1593 | 0.3374 | 0.1534 | 0.0772 |
| 50–59 | 0.0000 | 0.5614 | 0.0872 | 0.2597 | 0.3131 | 0.2454 | 0.0774 | 0.2788 | 0.2623 | 0.2239 |
| 60–69 | 0.2675 | 0.2403 | 0.2240 | 0.3366 | 0.2426 | 0.2478 | 0.3387 | 0.5495 | 0.0000 | 0.2326 |
| 70–79 | 0.2610 | 0.3235 | 0.1738 | 0.0971 | 0.3485 | 0.3208 | 0.4987 | 0.3177 | 0.3365 | 0.3033 |
| 80–89 | 0.3300 | 0.1863 | 0.1298 | 0.2783 | 0.3009 | 0.3055 | 0.3177 | 0.0000 | 0.6167 | 0.5419 |
| 90–99 | 0.4570 | 0.3237 | 0.2225 | 0.6675 | 0.2818 | 0.3980 | 0.2574 | 0.3583 | 0.2956 | 0.4563 |

## 7. How the forest produces the final score

WHAT THE SYSTEM KNOWS

One hundred trees each score P38. No current-die PASS/FAIL has been seen.

CALCULATION

P38 forest probability = (tree 0 + tree 1 + ... + tree 99) / 100 = 57.3552548881 / 100 = 0.5735525489. The forest's own `predict_proba` is 0.5735525489. The difference is -0.000000000000.

P100 forest probability = (tree 0 + tree 1 + ... + tree 99) / 100 = 26.6114273542 / 100 = 0.2661142735. The forest's own `predict_proba` is 0.2661142735. The difference is 0.000000000000.

RESULT

P38 = 0.5735525489, rank 1. P100 = 0.2661142735, rank 160.

WHAT IT MEANS

The published score is not a vote count by itself. It is the average of the 100 leaf probabilities. A tree at 0.9 pulls the average up. A tree at 0.0 pulls it down. P38's average stays above one half because 77 of the 100 trees are at least 0.5. P100 has 7 trees at least 0.5.

## 8. Why P38 ranks above P100

P38 has historical count 3 and rate 0.056604 (3/53). Its forest probability is 0.5735525489 and its rank is 1.

P100 has historical count 5 and rate 0.094340 (5/53). Its forest probability is 0.2661142735 and its rank is 160.

P100 failed more often in the history. A sorter that only used failure frequency would place P100 ahead of P38. This forest does not do that. The extra features, especially same-lot history, severity, lot count, and the vector indicators, change the leaf the row lands in. Frequency is still used. It is just not used as a monotone rule that more failures always mean a higher score.

SHAP was recomputed on this fit for the four focus patterns. A positive contribution pushes the forest output up for that row. A negative contribution pushes it down. These are not causes.

Largest absolute contributions for P38: `historical_structured_failure_rate` 0.0372, `historical_structured_failure_count` 0.0352, `historical_structured_lot_count` 0.0300, `same_lot_historical_structured_failure_count` 0.0234, `same_lot_historical_structured_failure_rate` 0.0209.

Largest absolute contributions for P100: `same_lot_historical_structured_failure_count` -0.0412, `historical_structured_failure_count` -0.0333, `same_lot_historical_structured_failure_rate` -0.0326, `historical_mean_fail_records_on_structured_hits` -0.0326, `historical_structured_failure_rate` -0.0277.

Feature importance, in the next section, says which columns the forest uses often. The local SHAP numbers say how this particular row was pushed up or down. Neither one is a physical cause.

## 9. Feature importance

Importance is the forest's own Gini importance: how often and how strongly a feature is used to separate training rows. A large number means the trees ask about that feature a lot. It does not mean changing that feature in the lab would change a die.

| Group | Importance |
| --- | ---: |
| Vector indicators | 0.343158 |
| Frequency count + rate | 0.221384 |
| Lot features (lot count + same-lot count + same-lot rate) | 0.186713 |
| Severity | 0.140173 |
| pattern_id | 0.108572 |
| Same-lot columns only | 0.102014 |
| historical_structured_lot_count only | 0.084699 |

The full 30-row table is `reports/phase12_feature_importance.csv`.

Strongest single feature: `historical_mean_fail_records_on_structured_hits` at 0.140173.

These group totals are calculated from this fit. The lot group here is `historical_structured_lot_count` plus the two same-lot columns, which is the grouping used when those three were previously discussed together. Same-lot alone and lot-count alone are also listed so they are not hidden inside the total.

## 10. Initial recommendation

At this point no current-die observation has been used. The ranking is the static prior. Rank 1 is the pattern the agent executes first. Ties break toward the smaller pattern id.

| Rank | Pattern | RF probability | Historical count | Historical rate |
| ---: | --- | ---: | ---: | ---: |
| 1 | P38 | 0.5735525489 | 3 | 0.056604 |
| 2 | P45 | 0.5505318207 | 11 | 0.207547 |
| 3 | P110 | 0.5493153054 | 4 | 0.075472 |
| 4 | P101 | 0.5438642752 | 3 | 0.056604 |
| 5 | P79 | 0.5409876845 | 4 | 0.075472 |
| 6 | P57 | 0.5280619201 | 4 | 0.075472 |
| 7 | P72 | 0.5275559749 | 4 | 0.075472 |
| 8 | P144 | 0.5271959827 | 4 | 0.075472 |
| 9 | P117 | 0.5263749139 | 3 | 0.056604 |
| 10 | P86 | 0.5256455427 | 4 | 0.075472 |
| 11 | P166 | 0.5210468040 | 3 | 0.056604 |
| 12 | P173 | 0.5200080087 | 6 | 0.113208 |
| 13 | P196 | 0.5195712127 | 7 | 0.132075 |
| 14 | P187 | 0.5077762912 | 3 | 0.056604 |
| 15 | P28 | 0.5002902258 | 5 | 0.094340 |
| 16 | P123 | 0.5000865215 | 6 | 0.113208 |
| 17 | P150 | 0.4989178808 | 3 | 0.056604 |
| 18 | P82 | 0.4973828864 | 8 | 0.150943 |
| 19 | P105 | 0.4951345250 | 4 | 0.075472 |
| 20 | P16 | 0.4949077481 | 4 | 0.075472 |

The first recommendation is P38.

## 11. Execute the first pattern

The agent recommends P38. The die's stored compare channel for P38 is PASS (`fail_records == 0` is PASS, and `fail_records > 0` is FAIL).

The stored compare channel for P38 is already PASS, so the worked observation is the die's own compare result. It is still applied only after the pattern is selected.

The structured label of P38 on this die is not read. The agent receives only the PASS string.

## 12. Naive Bayes explained

Naive Bayes asks whether the observation we just saw is more common on historical dies where candidate pattern X was a structured failure, or on historical dies where it was not.

The prior is the Random Forest probability, the belief before this observation. The likelihood is how common the observation is under one hypothesis. The likelihood ratio is the structured likelihood divided by the not-structured likelihood. A ratio above 1 favors the structured hypothesis. The log-likelihood ratio is the natural log of that ratio, written LLR. Positive LLR moves the candidate up. Negative LLR moves it down. The posterior is the updated belief. In this code the posterior probability is the sigmoid of `logit(prior) + LLR`.

Log-odds are the logit of a probability: `log(p / (1 - p))`. The sigmoid turns log-odds back into a probability: `1 / (1 + exp(-x))`. Adding evidence in log-odds keeps a strong observation from flattening every score into the same 0.999 number before the ranking is decided. The engine ranks on the log-odds after the first observation and displays the sigmoid.

Laplace smoothing adds 1 to each side of a count so a zero count does not produce a probability of 0 or 1. With smoothing strength 1, a count of `k` out of `n` becomes `(k + 1) / (n + 2)`.

## 13. Exact P110 calculation

WHAT THE SYSTEM KNOWS

P110 Random Forest prior = 0.5493153054. History says P110 is a structured failure on 4 dies and not on 49 dies. The new observation is P38 = PASS. Among the 4 structured dies, P38 was PASS on 4. Among the 49 other dies, P38 was PASS on 19.

CALCULATION

P(P38 PASS | P110 structured) = (4 + 1) / (4 + 2) = 0.8333333333

P(P38 PASS | P110 not structured) = (19 + 1) / (49 + 2) = 0.3921568627

Likelihood ratio = 0.8333333333 / 0.3921568627 = 2.1250000000

Log likelihood ratio = ln(2.1250000000) = 0.7537718024

The relationship table stores the same LLR, 0.7537718024. The manual ratio and the table match.

Prior log-odds = logit(0.5493153054) = 0.1979046336

Updated log-odds = 0.1979046336 + 0.7537718024 = 0.9516764360

Updated probability = sigmoid(0.9516764360) = 0.7214521978

RESULT

P110 moves from 0.5493153054 to 0.7214521978.

WHAT IT MEANS

On the history, a PASS on P38 showed up on every die where P110 was a structured failure, and less often on dies where P110 was not. The likelihood ratio is about 2.125, so this one PASS is evidence for P110, not against it. The forest is not refit. Only this evidence term is added.

## 14. Before and after

Rank before is the static forest rank. Rank after removal is where the pattern would sit if P38 were deleted and nothing else changed. Rank after is the agent's rank among patterns that are still unexecuted, after the Naive Bayes update. A smaller rank is closer to being executed next.

| Pattern | Before | NB evidence (LLR) | After | Rank before | Rank after removal only | Rank after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| P110 | 0.549315 | 0.753772 | 0.721452 | 3 | 2 | 1 |
| P176 | 0.455762 | 0.867917 | 0.666079 | 51 | 50 | 19 |
| P142 | 0.424901 | 0.683578 | 0.594088 | 79 | 78 | 59 |
| P18 | 0.421856 | 0.676974 | 0.589480 | 82 | 81 | 62 |
| P11 | 0.409357 | 0.813433 | 0.609880 | 92 | 91 | 55 |

Among the listed patterns, movement beyond deleting P38: up: P11 from removal-rank 91 to 55, P176 from removal-rank 50 to 19, P18 from removal-rank 81 to 62. Down: none.

## 15. Why the ranking changes

The Random Forest does not change. The historical model does not retrain. The update is:

RF prior log-odds + observed LLR = updated log-odds.

Positive LLR moves a candidate up relative to patterns whose LLR is smaller. Negative LLR moves it down. An LLR near zero barely moves it. Removing P38 also shifts later ranks by one even when the LLR is zero, which is why the table separates removal from the evidence update.

After this PASS, the highest remaining pattern is P110. Its displayed score is 0.7214521978. The new order is different from simply deleting P38 from the old list.

## 16. Several observations

Every result in this table is the die's stored compare channel, read only after the agent selects that pattern. The five observations are P38=PASS, P110=PASS, P45=PASS, P199=PASS, P141=PASS. Each of those patterns has `fail_records` of 0 on LOT_1/DIE_04, so the channel returns PASS. This is not a demonstration that replaces FAIL with PASS. Hidden structured labels are not read.

| Step | Executed | Result | Previous score | LLR on next pattern | New score | Next |
| ---: | --- | --- | ---: | ---: | ---: | --- |
| 1 | P38 | PASS | 0.573553 | 0.753772 | 0.721452 | P110 |
| 2 | P110 | PASS | 0.721452 | 1.219240 | 0.887548 | P45 |
| 3 | P45 | PASS | 0.887548 | 1.455704 | 0.951218 | P199 |
| 4 | P199 | PASS | 0.951218 | 0.851515 | 0.967468 | P141 |
| 5 | P141 | PASS | 0.967468 | 1.264597 | 0.987793 | P68 |

Each row's previous score is the displayed score of the pattern being executed, before it is observed. The new score is the displayed score of the next recommendation after the update. The LLR column is the evidence that observation contributes to the next pattern, not the sum of every observation so far.

## 17. The whole system

```text
Historical data
      |
Feature engineering
      |
Random Forest
      |
Initial probability
      |
Initial ranking
      |
Execute recommended pattern
      |
Observe PASS/FAIL
      |
Naive Bayes
      |
Likelihood ratio
      |
Updated log-odds
      |
Updated probability
      |
New ranking
      |
Next pattern
```

Historical data is the other 53 dies. Feature engineering turns their structured labels, fail records, lot ids, and vector masks into 30 numbers per pattern, without the target die. The Random Forest turns those 30 numbers into one probability per pattern by averaging 100 trees. That probability is the initial ranking. The agent executes the top pattern. The PASS/FAIL result is the only new information. Naive Bayes converts it into a likelihood ratio against every remaining pattern. Adding that ratio to the prior log-odds produces the updated probability. The new ranking picks the next pattern.

## 18. What the Random Forest does

Random Forest answers: based on historical features, how likely is this pattern to belong to the structured-failure class?

It does not read the future result of the target die. It does not retrain after an observation. It does not simply sort by historical failure count. It does not prove a physical cause. A high probability does not guarantee that the pattern will fail on this die.

## 19. What Naive Bayes does

Naive Bayes answers: given what we have already observed on this current die, how should we update our belief about the remaining patterns?

It does not see future results. It does not know the hidden ground truth of unexecuted patterns. It does not retrain the Random Forest. It does not prove a physical cause. It does not replace the Random Forest. The forest probability remains the prior.

## 20. What the agent does

Random Forest supplies the initial belief. Naive Bayes supplies the evidence update. The adaptive engine selects the highest-ranked pattern that has not been executed. The observation becomes the next piece of evidence. Then the engine ranks again.

On this trace, that loop starts at P38 and, after the PASS, continues at P110.

## 21. Limitations

1. The Random Forest probability is not the historical failure frequency. P38's rate is about 0.057 and its forest probability is about 0.574.
2. Feature importance is not causality. It only says the trees used a column to separate training rows.
3. The physical meaning of the 23 vector indicators has not been established. Each `hist_vector_k` is 1 when log-vector id k appears on a historical structured hit. That is a bit in the stored mask, not a demonstrated scan-chain effect.
4. `pattern_id` can carry synthetic sequence artifacts. The trees are allowed to split on the pattern number itself.
5. Naive Bayes associations are historical correlations. A PASS on one pattern being common beside another pattern's structured label is not a physical mechanism.
6. The current Naive Bayes implementation reduces an observed pattern to PASS when `fail_records == 0` and FAIL when `fail_records > 0`.
7. The conditional probabilities are estimated from historical dies only. This die is not one of those 53.
8. Laplace smoothing is used, with one pseudo-count on each side.
9. The hidden structured target of the current die is not given to the recommender.
10. The system is an advisory ranking system. It is not a guarantee that the next pattern will fail.

## 22. What the recommendation is

The system does not make one prediction and stop. It performs sequential decision-making.

Initial forest ranking: execute P38.

After the first observation, P38 = PASS: execute P110. The score is the forest prior plus this one likelihood ratio.

After P38 PASS, then P110 PASS: execute P45. After P38 PASS, then P110 PASS, then P45 PASS: execute P199. After P38 PASS, then P110 PASS, then P45 PASS, then P199 PASS: execute P141. After P38 PASS, then P110 PASS, then P45 PASS, then P199 PASS, then P141 PASS: execute P68.

The pattern recommended next is the highest-ranked unexecuted candidate after the evidence observed so far. On this walkthrough, P38 is first because its average tree probability is the highest of the 200 patterns. P110 is next because, after P38 PASS is added in log-odds, it is the top remaining pattern.
