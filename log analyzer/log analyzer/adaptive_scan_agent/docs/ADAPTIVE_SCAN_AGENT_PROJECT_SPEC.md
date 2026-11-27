# Adaptive Scan Pattern Recommendation Agent

## Project Contract

| | |
|---|---|
| Project | Adaptive Scan Pattern Recommendation Agent |
| Location | `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\adaptive_scan_agent` |
| Document | `docs/ADAPTIVE_SCAN_AGENT_PROJECT_SPEC.md` |
| Status | Initial contract |
| Version | 1.0 |
| Authority | This document is the project contract. Implementation must follow it. |

This contract freezes the problem, terminology, architecture, safety boundaries, and evaluation strategy. It does **not** choose an ML algorithm, define pattern failure from an unverified rule, or adopt dataset counts.

Illustrative numbers in examples (for example, 200 patterns or 35 failing patterns) are examples of the problem shape only. They are not findings about the supplied logs.

Any code already present in the repository is not an amendment to this contract. If that code disagrees with the logs or with this document, the discrepancy must be recorded and this contract explicitly revised before the architecture changes.

Future work must not casually change:

- the core problem
- the DIE × PATTERN target
- the meaning of adaptive ranking
- the data hierarchy
- the safety boundaries
- the evaluation objective

If the logs make an assumption impossible, stop and document the discrepancy here before changing the architecture. Do not silently redefine the problem.

---

## 1. Problem statement

Semiconductor scan test can expose many patterns for one die. A conventional flow may run those patterns in a fixed order. After some dies from the same population have been tested, the logs may already show which patterns tend to fail and which tend to pass.

The problem is:

> Given historical scan logs from previously tested dies, learn the relationship between die context, pattern behavior, and observed failures, and use only information available at recommendation time to rank patterns for the next die.

The question the system must answer is:

> Which patterns should we run first on this die?

The ranking means: patterns with stronger historical evidence of being informative or higher-risk should be executed earlier. It does **not** mean those patterns are guaranteed to fail.

The agent recommends execution priority. It does not change the patterns themselves.

The agent is not trying to predict whether the entire die will fail. A die-level risk score is not a sufficient product. The decision is which pattern to run next, so the unit of prediction and ranking is **DIE × PATTERN**.

---

## 2. Project objective

Build an **adaptive scan pattern prioritization agent** that:

1. Learns from historical scan logs.
2. Produces an initial ranked execution order for a target die before that die’s pattern results are known.
3. After some of those patterns are actually executed, uses the newly observed target-die results together with historical evidence to re-rank the patterns that have not yet been executed.
4. Explains each priority with a score and a reason grounded in available evidence.
5. Is evaluated by how early real pattern failures are found, compared with fixed, random, and historical-frequency baselines.

The final output of the system is a **pattern ranking / recommended execution order**, with supporting scores. The first engineering objective is to find important or failing patterns earlier than an uninformed order. A reduction in total test time is not assumed. It must be demonstrated experimentally before it is claimed.

If the logs do not support a reliable ranking, the system must report insufficient evidence rather than force a model to look good.

---

## 3. Scope

The system is an advisory analyzer and recommender.

In scope:

- Inspecting raw scan logs and recording their actual structure.
- Parsing logs into a canonical dataset that preserves raw evidence.
- Validating identity, pattern, vector, compare, and pass/fail semantics against the logs.
- Building a DIE × PATTERN representation once those semantics are proven.
- Learning a score of the form “predicted pattern-failure probability” or an equivalent ranking score.
- Initial ranking from historical evidence only.
- Adaptive re-ranking after observed results on the target die.
- Comparison against the baselines in this contract.
- A later API or UI only after the ranking method has been evaluated.

The agent may recommend pattern priority. That is the only action in scope.

---

## 4. Non-goals

The system is not:

- a scan-pattern generator
- an ATPG engine
- a scan-chain repair system
- an ATE controller
- a test-limit optimizer
- a DTL agent
- a yield root-cause agent
- a replacement for engineering sign-off
- an automatic production controller

The agent does not:

- modify scan patterns or scan chains
- modify ATE limits, tester configuration, voltage, timing, or process recipes
- automatically stop production
- automatically remove or disable patterns
- delete or rewrite raw logs
- treat a die-level fail/pass label as a substitute for pattern ranking
- claim that a high score is a guaranteed failure

---

## 5. Core terminology

Terms below are reserved. Implementation must use them with these meanings.

| Term | Meaning |
|---|---|
| Raw log | The unmodified scan-test file. Source of truth. |
| Derived feature | A value computed from raw logs. It must not overwrite the raw log. |
| Observed result | A pass/fail or mismatch fact reconstructed from a log after the failure rule has been validated. |
| Prediction | A model output about a pattern that has not yet been used as a known result for that prediction. |
| Recommendation | A ranked execution priority derived from predictions and the rules in this contract. |
| Pattern | One named scan pattern applied to a die. It is not a vector and not a single compare. |
| Vector | A sub-unit of a pattern, using whatever identifier the logs actually use. The word “vector” must not be silently treated as a physical scan chain until the logs show that meaning. |
| Compare record | One expected-versus-received comparison inside a pattern. |
| Pattern failure | The validated DIE × PATTERN outcome defined in section 9. Not assumed in this contract. |
| Historical evidence | Observations from dies other than the target, or from target-die patterns that have already been executed at the current decision point. |
| Target die | The die for which a ranking is being produced. |
| Initial ranking | The order produced before any pattern result on the target die is revealed to the ranker. |
| Adaptive re-ranking | A new order of the remaining patterns after one or more target-die results have been observed. |
| Score | A numeric priority signal, preferably a predicted failure probability. A score is not a guarantee. |
| Insufficient evidence | An explicit outcome when the data cannot support a reliable ranking. |
| Baseline | A non-ML ordering defined in section 15, used before any claim of improvement. |

Language rule: say **predicted failure probability** or **recommended priority**. Do not say a pattern will fail, or that a failure is guaranteed.

---

## 6. Data hierarchy

The canonical dataset, once the logs have been parsed and validated, must be able to represent four levels. Field names are conceptual until Phase 1 records the real names.

### Level 1 — Die

Physical and test context for one tested die. Candidate concepts: lot, wafer, die, site, coordinates, equipment, timestamps. Only fields present in the logs may be stored.

### Level 2 — Pattern

One row per die and pattern. Candidate concepts: canonical `pattern_id`, pattern sequence or name, and the observed pattern result. This is the level at which the supervised target and the ranking both operate.

### Level 3 — Vector

Units that belong to a pattern. Candidate concepts: vector identifier and whatever vector-level fields the log actually contains. Vector identity is not pattern identity.

### Level 4 — Compare record

The smallest comparison stored by the log. Candidate concepts: pattern, vector, signal or channel if present, expected value, received value, mismatch indicator, and any explicit status.

Rules:

- Raw evidence is preserved until its meaning is established. Do not drop a field because it is inconvenient.
- Derived features, predictions, and recommendations are stored separately from raw log data.
- No derived result may overwrite a raw log.
- Counts of dies, patterns, vectors, and compares are measurements to be validated. They are not constants of this contract.

---

## 7. Physical identity

A die must be identified by the full identity the logs support. `die_id` alone is not sufficient if the same die label can recur across lots or wafers.

Conceptual identity, until the logs say otherwise:

```text
(lot_id, wafer_id, die_id)
```

Phase 1 must document the identity that is actually present, including whether wafer identity exists as a wafer id, as coordinates, or not at all. Uniqueness must be tested, not assumed. If two logs collide under the proposed key, stop and record the collision. Do not invent a wafer id or a uniqueness rule that the files do not support.

Filename labels, folder names, and any sidecar index are hints. They are not a substitute for identity fields inside the log unless Phase 1 shows they are consistent with the log and documents that decision.

---

## 8. Pattern identity

Every pattern has one stable canonical `pattern_id` for the life of the project.

If the log also has a pattern name, a filename token, or a sequence number, those may be retained as aliases. One of them must be chosen as canonical during Phase 1 and then kept unchanged.

Do not confuse:

- `pattern_id` — the pattern being ranked
- pattern sequence — the order in which a pattern appeared, if the log has such an order
- vector index — a unit inside a pattern

A pattern may contain many vectors. Aggregating vectors up to a pattern is a documented reduction, not a renaming of the vector as the pattern.

The same canonical id must mean the same pattern on every die. If that stability cannot be shown, stop and document the discrepancy.

---

## 9. Failure definition principles

This contract does **not** define the bit-level or pattern-level failure rule. That rule must be derived from the logs and written down before any dataset, baseline, or model uses it.

Required chain, once evidenced:

```text
compare records
    → vector mismatches
    → pattern result
```

Principles that already bind the project:

1. Do not invent a failure rule that the logs do not support.
2. If the log has an explicit pattern or compare status, test it against expected-versus-received values. Record whether the explicit status is trustworthy.
3. Distinguish, when the logs contain them:
   - expected mismatch
   - don’t-care / `X`
   - actual mismatch
   - valid compare
   - invalid or missing compare
4. An `X` or don’t-care bit is not automatically a failure.
5. Do not map `X` to 0 or 1.
6. If a supplied dataset has already removed `X`, document that as a property of the supply, not as a parser that deleted `X`.
7. A pattern-level target of failed versus not-failed must be reconstructed from this validated rule. Filename labels such as GOOD or FAIL are not, by themselves, the pattern target.
8. The raw observation and the later ML target must stay distinguishable. Phase 1 records what the log showed. It does not rename that observation as a model label until the target definition is accepted.

Until that write-up exists, no training and no ranking experiment may treat a column as “pattern failed.”

---

## 10. ML problem definition

After the DIE × PATTERN target is reliable, the learning problem is:

```text
P(pattern failure | die context, pattern, historical evidence)
```

or an equivalent ranking score used only to order patterns.

Allowed model families, to be chosen later from evidence rather than popularity:

- binary classification with probabilities
- probability estimation
- a ranking model
- pairwise ranking
- learning-to-rank

Deep learning is not the default. It requires a demonstrated reason after simpler models have been measured.

The model must emit a score that can order patterns, preferably a probability. Class labels alone are not enough for ranking.

Algorithm choice happens only after Phases 1–4 have established the logs, the failure rule, and the target. This contract does not select logistic regression, forests, boosting, or any other algorithm.

---

## 11. Initial ranking

Stage A runs before any target-die pattern result is visible to the ranker.

```text
Historical logs
    → model or baseline
    → score for every available pattern on the target die
    → recommended execution order
    → execute high-priority patterns first
```

The initial ranking may use:

- outcomes on previously tested dies
- die context that is known before pattern execution
- pattern identity and historical pattern behavior
- other fields Phase 1 has shown are present and available before execution

The initial ranking must not use:

- the target die’s pattern results
- aggregates that include the target die’s pattern results
- the order in which the target die’s failures will eventually appear

Output shape, conceptually:

```text
Target die: <full physical identity>

Rank   Pattern   Score   Reason
1      <id>      <score> <evidence available before execution>
2      ...
```

The reason must match the information the ranker was allowed to see. “High historical failure probability” is an acceptable kind of reason. “This pattern fails on the target die” is not an acceptable reason for the initial ranking.

---

## 12. Adaptive ranking

Stage B is the adaptive component. After one or more patterns have been executed on the target die:

```text
Observed results of executed target-die patterns
    + historical evidence
    → updated scores for patterns not yet executed
    → new recommended order
```

Requirements:

- Re-ranking may use results only from patterns already executed on that die.
- Results of patterns not yet executed remain hidden.
- The observed result must be able to change the relative order of the remaining patterns.
- Removing an executed pattern from a frozen list is not adaptive re-ranking.
- Adaptive updates must not be described as if the initial ranking had already known those results.

Chronology during evaluation:

```text
Initial ranking          uses historical dies only
Execute a revealed set   simulator or tester shows those results
Re-rank                  may use that revealed set
Execute the next set
Repeat
```

The evaluation layer may hold the full log so it can reveal a result when a pattern is “executed.” The ranker must not read ahead in that log.

---

## 13. Leakage rules

The following are leakage if used to score a pattern at a moment when that information would not yet exist:

- that pattern’s result on the target die
- any later pattern’s result on the target die
- failure counts or rates computed with the target die included
- features built from the full-dataset aggregate of the row being predicted
- a ranking or metric that was tuned on the same outcomes used to report success
- a random split that places dies from the same physical group on both sides when the deployment case is a new lot, wafer, or die

Split policy is not frozen as “random by row.” Phase 1 must say which grouping fields exist (lot, wafer, die, equipment, coordinates). The split used for reported metrics must match the decision the system claims to support, such as ranking patterns on a die whose results are still unknown. Die-level or lot-level holdout is the default expectation until the logs show a better grouping. Row-wise shuffling of DIE × PATTERN records is not an acceptable reported split.

Historical features for a die must be computed from other dies, or from earlier executed patterns on that die during an adaptive step. They must not be computed from the label of the pattern being scored.

---

## 14. Evaluation principles

Accuracy alone is not the product metric. The product question is whether important or failing patterns are reached earlier.

Metrics to define precisely once the failure rule and the pattern inventory are known:

- Precision@K
- Recall@K
- Hit@K
- failure capture@K (fraction of a die’s failing patterns found in the first K executed patterns)
- cumulative failure-capture curve
- normalized ranking quality
- patterns examined until first failure, when failures exist
- patterns required to capture 50%, 75%, and 90% of a die’s failing patterns, when that count of failures exists
- comparison with fixed order, random order, and historical failure-frequency order

Reported numbers must name the split, the K values, and whether the ranking was initial-only or adaptive. An adaptive curve must not be compared with a baseline as if both had the same information.

Do not change labels, splits, features, the failure definition, or the metric to improve a reported number. If the evidence is weak, report insufficient evidence.

A shorter total test is a separate claim. It is not implied by an earlier capture curve.

---

## 15. Baselines

No ML result may be presented as an improvement until these baselines exist on the same dies, the same failure definition, and the same information constraints.

### Baseline 1 — Fixed order

The original pattern order from the log or from the canonical pattern sequence. This is the conventional “run them in the predefined order” comparator.

### Baseline 2 — Historical failure frequency

Rank patterns by how often they failed on historical dies that the ranker is allowed to see. Ties need a documented, non-oracle rule. This baseline does not use target-die results in the initial ranking. An adaptive variant may be added later only if it obeys section 12, and it must be labeled as adaptive rather than as this baseline.

### Baseline 3 — Random order

A seeded random permutation of the available patterns. The seed strategy must be recorded so the comparison can be repeated.

The ML ranker, and any adaptive ranker, must beat the relevant baseline on the capture metrics in section 14 before the project claims a gain. A win on accuracy with no earlier capture is not the goal.

---

## 16. Safety boundaries

This is an advisory analysis system.

Allowed:

- read raw logs
- write derived datasets, models, reports, and recommendations outside the raw log tree
- recommend an execution priority
- state uncertainty or insufficient evidence

Forbidden:

- modifying, regenerating, or “repairing” raw logs
- deleting or rewriting source logs to make validation pass
- modifying ATE programs, scan patterns, scan chains, limits, voltage, timing, or tester configuration
- automatically disabling patterns or stopping production
- using future target-die results in an initial prediction
- presenting a score as a guaranteed failure
- inventing metadata, failure causes, or don’t-care semantics that the logs do not contain

Production use of a recommendation requires a separate engineering authorization. This repository does not grant that authorization.

---

## 17. Implementation phases

Work proceeds in order. A later phase does not start by quietly redefining an earlier one.

| Phase | Name | Work |
|---|---|---|
| 1 | Project discovery | Inspect the real logs. Record structure, identity, patterns, vectors, compares, statuses, `X` handling, timestamps, and equipment fields. |
| 2 | Parser | Parse every supplied log into canonical records. Preserve raw evidence. Report malformed input. Do not repair it. |
| 3 | Validation | Prove log, die, pattern, vector, compare, identity, and failure counts. Record mismatches instead of editing logs. |
| 4 | DIE × PATTERN dataset | Build the pattern-level table and the documented failure target. Separate observed results from features available before execution. |
| 5 | Baselines | Fixed order, random order, and historical failure frequency, with the leakage rules applied. |
| 6 | Feature engineering | Features from fields that Phase 1 showed are real and that section 13 allows. |
| 7 | ML model | Choose and train candidate models only after the target is reliable. Compare them with the baselines. |
| 8 | Ranking engine | Turn scores into a full order of unexecuted patterns, with reasons. |
| 9 | Adaptive feedback | Update current-die state from executed results and re-rank the remainder. |
| 10 | Evaluation | Report capture curves and the other metrics against baselines under a chronological protocol. |
| 11 | API / UI | Expose the validated recommender. Not earlier. |

Phase 1 of this contract is discovery and a written log anatomy. It is not model training and not a recommendation demo.

---

## 18. Open questions

These must be answered from the raw logs and written into a discovery note before parser semantics, targets, or models depend on them. This contract deliberately does not answer them.

1. What is the exact byte and line structure of a log, including header, body, and trailer?
2. Which fields identify lot, wafer, die, site, and coordinates, and which of those are absent?
3. Does `die_id` repeat across lots or wafers? What composite key is unique?
4. How is a pattern named, and is that name stable across dies?
5. Is there a pattern sequence distinct from the pattern id?
6. How many patterns, vectors, and compare records does each log contain? Do those counts vary?
7. What does the log’s vector field refer to? Is it a scan chain, a cycle group, or only an identifier?
8. What is a compare record’s expected value, received value, signal, cycle, and status?
9. Are `X` or other don’t-care tokens present? If absent, were they never in this supply?
10. Is there an IGNORE or equivalent non-compare status?
11. Does explicit PASS/FAIL agree with expected-versus-received?
12. What rule turns compare mismatches into a vector result and a pattern result?
13. Are mismatches on a nominally good die background behavior, a different failure class, or the same pattern-failure event? The logs must decide this. The contract does not.
14. Which timestamps, tester names, and program identifiers exist, and are they constant or informative?
15. Which sidecar files exist, and are they allowed as evidence or only as non-authoritative indexes?
16. What physical grouping should hold out for an honest split: lot, wafer, die, or something the logs show more clearly?
17. Are there enough failing and passing pattern outcomes, with stable pattern ids, to estimate a ranking, or is the honest result insufficient evidence?

Until these are answered, implementation must not hard-code pattern counts, vector counts, compare counts, or a failure formula.

---

## 19. Acceptance criteria

### Phase 1 — Project discovery

- A discovery note lists every log field that was actually observed.
- Identity, pattern, vector, and compare concepts are mapped to those fields or explicitly marked absent.
- The `X` / don’t-care situation is described from the files.
- Open questions in section 18 are each marked answered or still blocking.
- No model is trained. No recommendation is issued.

### Phase 2 — Parser

- Every supplied log is parsed, or the parser returns an explicit error for that file.
- Malformed records are reported with location. They are not rewritten into valid records.
- Raw logs on disk are unchanged.
- Canonical records can be traced back to file, line, and the original tokens.

### Phase 3 — Validation

- Die, pattern, vector, and compare counts are measured and checked for completeness, duplication, gaps, and overlap.
- Identity uniqueness is tested under the documented key.
- Explicit status and expected-versus-received are compared, and disagreements are listed.
- Validation failure does not trigger regeneration or editing of the logs.

### Phase 4 — DIE × PATTERN dataset

- There is one row per observed die and canonical pattern.
- The pattern result column is produced only by the documented failure rule.
- Columns are marked as identifier, raw observation, pre-execution feature, or current-die observation.
- The target column is not copied into a feature for that same row.

### Phase 5 — Baselines

- Fixed, random, and historical-frequency orders are reproducible.
- Initial baseline rankings do not read the target die’s pattern results.
- Capture@K and the cumulative capture curve are computed for each baseline.

### Phase 6 — Feature engineering

- Every feature cites a raw field or a documented aggregate.
- No feature uses a forbidden future result.
- Historical aggregates used for a die exclude that die’s unscored results.

### Phase 7 — ML model

- The chosen model family is justified after the baselines, not before the data are understood.
- Scores are probabilities or another documented ranking score.
- Reported metrics use the approved split.
- If the model does not beat the baselines, the result is reported without adjustment of labels or metrics.

### Phase 8 — Ranking engine

- Every unexecuted pattern receives a rank, a score, and a reason.
- The order is the order of the scores, with a documented tie-break.
- Wording does not state that a pattern will fail.

### Phase 9 — Adaptive feedback

- A simulation or live step reveals only the executed pattern’s result.
- Recomputed scores can change the order of the remaining patterns.
- A test or worked example shows an order change that is not explained by simple deletion of the executed pattern.
- The ranker still cannot read unexecuted results.

### Phase 10 — Evaluation

- The same dies and failure definition are used for fixed, random, historical-frequency, static ML, and adaptive ML comparisons, as far as each method is in scope.
- Metrics from section 14 are reported with K and with the information regime (initial versus adaptive).
- Insufficient evidence is allowed as a published conclusion.

### Phase 11 — API / UI

- The service or interface calls the validated ranker.
- It does not add a second, undocumented failure rule or a path that mutates tester state.
- Users can see score, rank, and the advisory limitation.

---

## 20. Final architecture

This is the intended direction. Phases implement it in order. This document does not implement it.

```text
┌──────────────────────────┐
│      RAW SCAN LOGS       │
└────────────┬─────────────┘
             ↓
┌──────────────────────────┐
│       LOG PARSER         │
└────────────┬─────────────┘
             ↓
┌──────────────────────────┐
│  CANONICAL LOG DATASET   │
│                          │
│  Die → Pattern → Vector  │
│               → Compare  │
└────────────┬─────────────┘
             ↓
┌──────────────────────────┐
│  PATTERN FAILURE MODEL   │
│  DIE × PATTERN score     │
└────────────┬─────────────┘
             ↓
┌──────────────────────────┐
│ INITIAL PATTERN RANKING  │
│ historical evidence only │
└────────────┬─────────────┘
             ↓
       EXECUTE PATTERNS
             ↓
┌──────────────────────────┐
│ OBSERVE TARGET-DIE       │
│ RESULTS                  │
│ revealed results only    │
└────────────┬─────────────┘
             ↓
┌──────────────────────────┐
│   ADAPTIVE RE-RANKING    │
│   remaining patterns     │
└────────────┬─────────────┘
             ↓
┌──────────────────────────┐
│  NEXT PATTERN PRIORITY   │
└──────────────────────────┘
```

Supporting pieces, each bound by the leakage and safety rules:

- **Canonical store** holds parsed evidence and is separate from raw files.
- **Pattern failure model** scores DIE × PATTERN rows. It does not score only the die.
- **Ranking engine** sorts unexecuted patterns by score and attaches reasons.
- **Target-die state** stores executed pattern ids and their observed results.
- **Simulator / evaluation harness** may read the full result table solely to reveal the next executed pattern and to compute metrics. Prediction code must not import that future view.
- **Baselines** sit beside the model and are reported with it.
- **API / UI** is a front for the ranker after Phase 10, and it cannot modify tester or pattern assets.

Information partitions:

```text
RAW LOG DATA
    ≠ DERIVED FEATURES
    ≠ ML PREDICTIONS
    ≠ RECOMMENDATIONS
```

Initial ranking reads historical knowledge only. Adaptive ranking reads historical knowledge plus the current die’s already observed results. Neither partition reads the target pattern’s own future result.

---

## Contract revision

A change to the problem, the target, adaptive ranking, the data hierarchy, safety, or the evaluation objective requires a new version of this file and a short note of what changed and why the logs required it. Implementation prompts do not override this document by implication.
