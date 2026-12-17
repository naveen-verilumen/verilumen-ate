# M8 — Historical Ranking Evaluation Audit

> **Audit Date:** 2026-12-16  
> **Scope:** Read-only audit of M1–M7 pipeline and latest regenerated 50-die dataset  
> **Overall Result:** **PASS (with 2 methodological warnings)**

---

## 1. Executive Summary

The M1–M7 synthetic STIL prioritization pipeline and 50-die dataset (`20 PASS`, `30 FAIL`) are internally consistent, reproducible (seed `42`), and free of ground-truth leakage. All `16` automated tests pass (`pytest -v`).

Two methodological warnings are noted:
1. **Binary STIL Relevance:** All `10` STIL files contain latent failures (`112`–`292` each), so binary STIL relevance has `0` negatives (`ROC-AUC` undefined). Failure-count capture is the appropriate STIL-level metric.
2. **Small-Sample Production Sparsity:** Under Production stop-on-first-fail (`30` observed failures, `49,423` `UNKNOWN`), per-pattern observation counts are too sparse for Phase 2 ML training without scaling up die count.

---

## 2. Audit Checklist

| Check | Status | Notes |
| :--- | :---: | :--- |
| 1. Dataset consistency (50 dies, 20 PASS / 30 FAIL, 2,000 pat/die) | **PASS** | Exact match across M2–M5 |
| 2. Ground-truth isolation & zero leakage | **PASS** | `HistoricalRanker` never reads `defect_ground_truth.json` |
| 3. STIL-level evaluation (all 10 files + failure capture) | **WARNING** | Binary relevance has 0 negatives; use failure-count capture |
| 4. Pattern-level evaluation (P@K, R@K, PR-AUC, ROC-AUC) | **PASS** | Verified for both Characterization and Production |
| 5. Production coverage & `UNKNOWN` exclusion | **PASS** | `49,423` `UNKNOWN` excluded; never treated as `PASS`/`FAIL` |
| 6. Smoothing sensitivity ($\alpha=\beta \in \{0.5, 1, 2, 5\}$) | **PASS** | STIL Spearman $\rho = 1.0$; Pattern $\rho \ge 0.950$ |
| 7. Full test suite (`pytest -v`) | **PASS** | `16 passed in 3.81s` |

---

## 3. Dataset Verification

- **Dies:** `50` total (`20 PASS`, `30 FAIL`) in `dataset/defect_ground_truth.json`
- **STIL Structure:** `10` STIL files per die × `200` unique patterns = `2,000` unique patterns per die (zero duplicates)
- **Characterization (`dataset/execution_characterization.json`):** `100,000` executions (`98,075 PASS`, `1,925 FAIL`, `0 UNKNOWN`)
- **Production (`dataset/execution_production.json`):** `50,547 PASS`, `30 FAIL`, `49,423 UNKNOWN` (`UNKNOWN` excluded from all counts)

---

## 4. Ground-Truth Isolation Findings

- [`HistoricalRanker.rank_from_execution_results`](../../src/historical_ranker/ranker.py) reads **only** `execution_*.json` (or parsed M5 log records) and never accesses `defect_ground_truth.json`.
- `max_dies` parameter in [`HistoricalRanker.rank_from_execution_results`](../../src/historical_ranker/ranker.py) restricts aggregation strictly to historical dies available at ranking time.
- [`RankingEvaluator.evaluate`](../../src/ranking_evaluator/evaluator.py) reads `defect_ground_truth.json` **only** to compute post-hoc evaluation metrics.
- [`SyntheticIgxlLogRenderer`](../../src/igxl_log_generator/renderer.py) and [`IgxlLogParser`](../../src/igxl_parser/parser.py) never expose or read `defect_types` or `affected_patterns`.

---

## 5. Corrected STIL-Level Evaluation

All `10` STIL files contain at least one latent failure (`112`–`292` failures per file; `1,925` total latent failures). Because binary STIL relevance (`>= 1` latent failure) is `100%` positive (`10/10`), binary `Precision@K = 1.0` for all `K` and `ROC-AUC` is **undefined** (`n_neg = 0`).

**Failure-Count Capture (Meaningful STIL-Level Metric):**
- **Characterization Top-3 (`STIL_003`, `STIL_001`, `STIL_005`):**
  - Top-1 captures `292 / 1,925` (`15.17%`)
  - Top-3 captures `754 / 1,925` (`39.17%`)
  - Top-5 captures `1,156 / 1,925` (`60.05%`)
- **Production Top-3 (`STIL_003`, `STIL_004`, `STIL_008`):**
  - Top-1 captures `292 / 1,925` (`15.17%`)
  - Top-3 captures `589 / 1,925` (`30.60%`)
  - Top-5 captures `949 / 1,925` (`49.30%`)

---

## 6. Pattern-Level Evaluation

Latent relevant patterns: `1,542` unique patterns across `1,925` latent failures.

| Metric | Characterization | Production |
| :--- | :---: | :---: |
| `Precision@1 / @3 / @5` | `1.0 / 1.0 / 1.0` | `1.0 / 0.6667 / 0.8` |
| `Precision@10 / @20` | `1.0 / 1.0` | `0.7 / 0.75` |
| `Recall@1 / @3 / @5` | `0.000649 / 0.001946 / 0.003243` | `0.000649 / 0.001297 / 0.002594` |
| `Recall@10 / @20` | `0.006485 / 0.012970` | `0.004540 / 0.009728` |
| `PR-AUC` | `0.999863` | `0.408983` |
| `ROC-AUC` | `0.999915` | `0.511800` |

---

## 7. Production Coverage & `UNKNOWN` Analysis

- **Total Production Observations:** `50,547 PASS`, `30 FAIL`, `49,423 UNKNOWN` (`49.42%` unexecuted).
- **`UNKNOWN` Handling:** Excluded from `executions`, `passes`, `failures`, `raw_failure_rate`, and `smoothed_failure_rate` in [`HistoricalRanker`](../../src/historical_ranker/ranker.py).
- **Exposure Bias:** Because Production stops at the first failing pattern, patterns executed later in a die's schedule have fewer observations, creating uneven exposure. However, varied per-die STIL ordering ensures all `10` STIL files receive `1`–`6` observed Production failures.

---

## 8. Smoothing Sensitivity Results

Spearman rank correlation $\rho$ relative to baseline ($\alpha=1.0, \beta=1.0$):

| $(\alpha, \beta)$ | CHAR STIL $\rho$ | PROD STIL $\rho$ | CHAR Pattern $\rho$ | PROD Pattern $\rho$ |
| :---: | :---: | :---: | :---: | :---: |
| `(0.5, 0.5)` | `1.000000` | `1.000000` | `0.999959` | `0.999996` |
| `(1.0, 1.0)` | `1.000000` | `1.000000` | `1.000000` | `1.000000` |
| `(2.0, 2.0)` | `1.000000` | `1.000000` | `0.997945` | `0.999846` |
| `(5.0, 5.0)` | `1.000000` | `1.000000` | `0.950179` | `0.997559` |

---

## 9. Identified Limitations & Risks

1. **Synthetic Data Disclaimer:** Results are from synthetic data and do **not** establish real ATE performance.
2. **Small-Sample Production Sparsity:** With `50` dies and `30` Production failures across `2,000` patterns, most patterns have `0` observed Production failures.
3. **STIL Binary Relevance Degeneracy:** All `10` STIL files have latent failures, making binary STIL `ROC-AUC` undefined.

---

## 10. Phase 1 Baseline Readiness Decision

- **Decision:** **READY TO FREEZE** Phase 1 historical ranking baseline (M1–M7). All `16` tests pass, ground-truth isolation is verified, and `UNKNOWN` handling is exact.

---

## 11. Phase 2 ML Readiness Recommendations

1. **Scale Die Count:** Increase dataset size from `50` dies to `500–1,000+` dies (e.g., `70% PASS / 30% FAIL`) to provide sufficient per-pattern and per-STIL training signal.
2. **Strict Temporal / Die-Level Split:** Split dies chronologically (`train` dies vs. `test` dies) so no future die outcomes leak into historical features.
3. **Benchmark Against M6:** Evaluate all Phase 2 ML models directly against the frozen M6 Beta-smoothed historical baseline.
