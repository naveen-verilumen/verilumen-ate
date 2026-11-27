# Final engineering audit

Audit date: 2026-10-22. Branch `main`, commit `c23a005` (`Add semiconductor scan pattern prioritization agent`). This file is the only file added by the audit. Production ranking code was not edited. The offline RL script was not rerun. Nothing was staged or committed.

## Repository state

Commands run from `adaptive_scan_agent` after `cmd /c echo shell-ok` exited 0.

| Command | Exit | Result |
| --- | --- | --- |
| `git status --short` | 0 | 21 modified paths and 9 untracked paths (listed below) |
| `git diff --check` | 0 | No whitespace errors. Git printed CRLF warnings for six working-copy files |
| `git diff --stat` | 0 | 21 files, +213 / −93 |
| `git log -5 --oneline` | 0 | Only `c23a005` |
| `git diff --stat --` the live ranking files named below | 0 | Only `src/ml/phase3_data.py` (+6 / −4) |

`src/recommendation/rf_live.py`, `src/recommendation/recommender.py`, `src/api/sessions.py`, `src/api/dashboard.py`, and `src/ml/phase3_eval.py` have no diff against `HEAD`. The `phase3_data.py` change is catalog path resolution (`resolve_ground_truth` / `reject_obsolete_junction`). It does not change feature names or the forest.

Modified, and part of the uncommitted handover set:

- Dataset root and junction refusal: `configs/dataset.yaml`, `src/utils/config.py`, `src/ml/phase3_data.py`, `src/discovery/inventory.py`, `src/ingestion/dataset_loader.py`, `src/specification/phase2_analysis.py`, plus fingerprint callers `src/evaluation/rf_audit.py`, `src/evaluation/phase12_trace.py`, `src/evaluation/hybrid_policy.py`, and the two PDF scripts.
- Docs touched for the renamed root: `README.md`, `docs/DATA_DISCOVERY_REPORT.md`, `docs/ML_TARGET_SPEC.md`.
- Phase 10 harness and obsolete live-test expectations: `src/evaluation/phase10_end_to_end.py`, `tests/test_phase8_dashboard.py`, `tests/test_phase9_policy.py`, `tests/test_phase10_end_to_end.py`, `tests/test_api_sessions.py`, `tests/test_data_discovery.py`, `tests/test_new_die_production.py`.

Untracked, and also part of the handover set:

- `src/ml/dataset_paths.py`, `tests/test_dataset_paths.py`
- `src/rl/`, `scripts/run_rl_lodo.py`, `docs/RL_POLICY.md`, `tests/test_rl_environment.py`, `tests/test_rl_bandit.py`, `tests/test_rl_evaluation.py`
- `reports/rl_policy_report.md`, `reports/rl_policy_results.json`

There is no `reports/rl_policy_run_status.json`. The current script writes that file; the completed reports on disk were produced before that field existed. Do not delete or regenerate them to add a run id.

`git diff --check` warnings (not failures) name `docs/DATA_DISCOVERY_REPORT.md`, `docs/ML_TARGET_SPEC.md`, `src/discovery/inventory.py`, `src/ml/phase3_data.py`, `src/specification/phase2_analysis.py`, and `tests/test_data_discovery.py`.

## Production architecture and ranking flow

The live session does not load a saved Random Forest file. `models/phase3/model_config.json` describes the older logistic model (`initial-static-logistic-v1`). `models/phase4/adaptive_config.json` records an offline Naive Bayes selection. Neither file is the live ranker. No Random Forest `.joblib` was found under `models/`.

Live flow:

1. `POST /api/session/start` or `POST /api/session/start-new-die` (`src/api/app.py`) builds a `LiveSession` (`src/api/sessions.py`).
2. `CatalogBackend.history_for_die` (`src/api/dashboard.py`) fits a prior and keeps the tested die out of the history rows. `history_for_new_die` fits on every catalog die and does not take a holdout index.
3. `ml_adaptive` (the default) calls `forest_static_ranking`. `frequency_adaptive` calls `frequency_static_ranking`. Both return `RandomForestLiveHistory`.
4. The session copies that object with `live_history_from_prior` and constructs `RandomForestLiveAgent`. Relationship tables on an injected history are ignored.
5. `recommend_next` calls `rank_patterns` (`src/recommendation/phase4_engine.py`) on the stored prior and the unexecuted pattern ids. Highest score is rank 1. Ties break toward the smaller pattern id (`np.lexsort((ids, -values))`).
6. `observe` records PASS or FAIL on `AgentDieState` and returns. The method does not read or write the prior, does not refit the forest, and does not apply Naive Bayes. The next recommendation is the same order with the executed id removed. PASS and FAIL produce the same remaining order.
7. `StartSessionRequest` and `StartNewDieRequest` set `extra="forbid"`, so a client cannot attach `ground_truth` or future labels. The compare simulator, when present, reveals only the pattern the agent just selected. The ranker does not receive `catalog.label` for the die under test.

Forest used by `forest_static_ranking`, from `forest_pipeline` in `src/ml/phase3_eval.py`:

- `sklearn.pipeline.Pipeline`: median `SimpleImputer`, then `RandomForestClassifier`.
- 100 trees, `max_depth=8`, `min_samples_leaf=5`, `class_weight="balanced_subsample"`, `random_state=42` (`RANDOM_SEED`), `n_jobs=-1`.
- Score is `predict_proba` for class 1 (`positive_probabilities` / `fit_predict`). There is no scaler on this pipeline. The scaler belongs to `logistic_pipeline` in `src/ml/static_model.py`.

Features from `feature_columns(include_same_lot=True)` in `src/ml/phase3_data.py` (30 columns):

- `pattern_id`
- `historical_structured_failure_count`
- `historical_structured_failure_rate`
- `historical_structured_lot_count`
- `historical_mean_fail_records_on_structured_hits`
- `hist_vector_1` through `hist_vector_23`
- `same_lot_historical_structured_failure_count`
- `same_lot_historical_structured_failure_rate`

The target those historical features are built from is `structured_pattern_failure`: 1 when the pattern id is in that history die's `failed_patterns` list. Compare FAIL (`fail_records > 0`) is not that target. The live observation the tester sends is compare PASS/FAIL, and it only removes a pattern.

`frequency_adaptive` does not fit a forest. Its prior is `clip_frequency_prior` of the historical structured-failure rate, then the same frozen `rank_patterns` order. It is not a Naive Bayes update.

`AdaptivePatternAgent` (`src/recommendation/recommender.py`) still requires `AdaptiveHistory` and still applies the offline Naive Bayes update (`logit(prior) + likelihood ratio`). `RandomForestLiveAgent` rejects anything that is not `RandomForestLiveHistory`. Phase 10 uses the live agent for catalog and API checks and the offline agent only for the synthetic adaptive checks. `src/recommendation/policies.py` still describes `build_history` as forest or frequency plus Naive Bayes. The live dashboard does not call `build_history`.

`src/api` does not import `src/rl`.

## Offline RL experiment

This is a ridge contextual bandit, not DQN, not logistic regression, and not the live forest.

- Algorithm: `RidgeBandit` in `src/rl/bandit.py`. Action value is the predicted immediate reward of one remaining pattern. Linear model `A = alpha I + X'X`, `b = X'r`, `alpha = 1.0`. Weights are `solve(A, b)`.
- Training: epsilon-greedy with epsilon 0.1. After `freeze`, evaluation uses epsilon 0 and `update` raises.
- Reward (`src/rl/reward.py`): `hit_weight * structured_label - step_cost`. Primary values are hit weight 1.0 and step cost 0.01. A full episode executes all 200 patterns, so the sum of rewards does not depend on order. The learner uses the per-step reward.
- Context (10 features): RF score, historical structured-failure count and rate, same-lot count and rate, numeric `pattern_id` (not one-hot), step fraction, compare-FAIL fraction, and the mean RF score and mean historical rate of compare FAILs already observed. Static features are standardized from the training rows only.
- Leakage controls in `src/rl/evaluate.py`: leave-one-die-out; training dies are cross-fit in two groups of at least two so a training die is not scored by a forest fit on its own labels; the holdout forest and the RF-static baseline use one `forest_pipeline` fit on the full training partition; `PolicyObservation` is the only object `act` accepts; the structured label is read inside `ScanEpisode.step` after the action.
- The Naive Bayes log-odds update remains the offline `AdaptivePatternAgent` path. It is not this bandit. The logistic model remains `logistic_pipeline` and is not the bandit and not the live ranker. The RF static baseline is the same frozen forest score, ranked once, with no bandit update.

Decision rule: if the primary paired patterns-to-50% interval (RL minus RF static) lies entirely below 0, status is `follow_up_only`. Otherwise status is `reject`. `replace_live_policy` is always false. Sensitivity costs 0, 0.01, and 0.05 and seeds 42, 43, and 44 are reported and are not used to pick a winner.

### Existing measured result

Source: `reports/rl_policy_results.json` and `reports/rl_policy_report.md`. Not recomputed in this audit.

- Algorithm field: `ridge contextual bandit`.
- Primary config: `cost_0.01_seed_42`.
- Decision: `rl_for_production = reject`, `live_policy = random_forest`, `replace_live_policy = false`.
- Patterns to 50% (n=27): RL mean 96.3333 (sd 15.1860), RF static mean 86.5926 (sd 17.1784). Paired RL−RF mean 9.74074074074074, 95% interval [4.6106710423577875, 14.870810439123694]. RL better on 6 dies, RF better on 21.
- Precision@10 (n=54): paired mean −0.016666666666666666, interval [−0.05014505127821062, 0.01681171794487728].
- Curve area (n=27): paired mean −0.032920634920634934, interval entirely below 0 (RF earlier).
- Timing in the report: forest 212.38941439999326 s, bandit training 5775.827932400013 s, inference 84.8021991000196 s, total 6073.6988869 s.
- Recorded ground-truth file: `c:\Users\Keerthan\OneDrive\Desktop\log analyzer\new logs 1k\ground_truth.json`.

The production decision is to keep the frozen Random Forest ranking.

## Dataset location and safe configuration

- Raw logs: sibling directory `new logs 1k`, configured as `raw_root: ../new logs 1k` in `configs/dataset.yaml`.
- Override the directory with `ADAPTIVE_SCAN_RAW_ROOT`. Override the sidecar file with `ADAPTIVE_SCAN_GROUND_TRUTH` or `scripts/run_rl_lodo.py --ground-truth`.
- Processed table stays at `data/processed/pattern_level.csv`.
- `src/ml/dataset_paths.py` refuses a path whose parts are the obsolete `data/raw/logs_by_sv` junction. Callers must use `raw_dataset_root` / `resolve_ground_truth` and must not list or resolve that junction.
- Pairing is strict (`DatasetPairingError`). The RL script calls `verify_ground_truth` against `reports/phase2_target_analysis.json` before `run_lodo`.

## Tests

Previously reported in this working session on 2026-10-22. **Not rerun for this audit.**

```text
python -m pytest -q --tb=line
```

Reported result: **234 passed in 34.45s, exit 0.**

Staged commands reported in the same session, also not rerun here:

- `python -m pytest tests/test_phase10_end_to_end.py -q --tb=short` — 14 passed in 10.37s, exit 0
- `python -m pytest tests/test_api_sessions.py tests/test_phase8_dashboard.py tests/test_phase9_policy.py tests/test_data_discovery.py tests/test_new_die_production.py -q --tb=short` — 33 passed in 54.71s, exit 0
- `python -m pytest tests/test_dataset_paths.py tests/test_rl_environment.py tests/test_rl_bandit.py tests/test_rl_evaluation.py -q --tb=line` — 41 passed in 4.98s, exit 0

`pyproject.toml` sets `pythonpath = ["src"]` and `requires-python = ">=3.11"`. Frontend Vitest (`frontend/package.json` script `test`) was not run.

## Relevant files and entry points

| Role | Path |
| --- | --- |
| API | `src/api/app.py`, `src/api/sessions.py`, `src/api/schemas.py`, `src/api/dashboard.py` |
| Live ranker | `src/recommendation/rf_live.py` |
| Tie break | `rank_patterns` in `src/recommendation/phase4_engine.py` |
| Forest definition | `forest_pipeline` in `src/ml/phase3_eval.py` |
| Features and catalog | `src/ml/phase3_data.py` |
| Offline Naive Bayes | `src/recommendation/recommender.py` |
| Dashboard start | `python scripts/run_dashboard.py` (127.0.0.1:8000) |
| Offline bandit | `src/rl/bandit.py`, `src/rl/reward.py`, `src/rl/environment.py`, `src/rl/evaluate.py` |
| Offline runner | `python scripts/run_rl_lodo.py` |
| Bandit write-up | `docs/RL_POLICY.md` |
| Measured bandit output | `reports/rl_policy_report.md`, `reports/rl_policy_results.json` |

## Setup grounded in repository files

```text
pip install -r requirements.txt
python -m pytest -q
python scripts/run_dashboard.py
```

`requirements.txt` lists `pyyaml`, `pytest`, `numpy`, `scikit-learn`, `fastapi`, `uvicorn`, and `httpx`. The dashboard UI is `frontend/` (`npm` scripts `dev`, `build`, `test` in `frontend/package.json`). The port the Vite dev server uses was not rechecked in this audit.

To reproduce the bandit report, install the same requirements and run `python scripts/run_rl_lodo.py` with the configured sidecar. That command was not run for this audit. A full run took about 6074 seconds in the existing report. Do not replace `reports/rl_policy_results.json` or `reports/rl_policy_report.md` unless a new completed run is intentional.

## Known limitations and suggested future work

- The live forest is refit in memory when a die history is built. There is no checked-in RF weight file, so two machines only match if the catalog, scikit-learn version, and `random_state=42` match. Pinning the scikit-learn version and saving the fitted pipeline per session would make a handover replay exact. That is future work; it was not done here.
- `frequency_adaptive` is a static rate ranking under the same frozen agent. `policies.py` and several phase docs still say both policies apply Naive Bayes after each observation. The code does not.
- The bandit reward uses the structured label after the action. Production does not provide that label online, which is why the experiment does not update the live policy.
- Same-lot features need other dies from that lot in the training history. A brand-new lot does not have them. The live forest has the same limit.
- The logs are synthetic. Compare mismatches are not the structured-failure target. Published pattern-to-50% figures are not a production test-time claim.
- All ranking, dataset-path, RL, and test-contract work since `c23a005` is uncommitted. Handover should commit it in reviewable groups. This audit did not commit.
- `reports/rl_policy_report.md` still says the default sidecar path remains `data/raw/logs_by_sv/ground_truth.json`, while the next line records the `new logs 1k` file that was actually used. The current script note no longer says that. Leave the report as the measured artifact.

## Documentation inconsistencies

- `README.md` still opens as Phase 1 only: it says the project does not train a model or rank patterns, says later packages raise `PhaseNotImplemented`, and tells the reader to run `pytest` rather than `python -m pytest`. The review API, live forest, and bandit now exist. The dataset-root paragraph in the same file is current.
- `docs/PHASE6_AGENT_ARCHITECTURE.md` and `docs/PHASE9_POLICY_SELECTION.md` describe a live Naive Bayes re-rank after PASS/FAIL and name `forest_naive_bayes_history` as the dashboard prior. The live session uses `RandomForestLiveAgent` and does not re-rank.
- `docs/PHASE9_POLICY_SELECTION.md` display text still says "Random Forest historical model + adaptive Naive Bayes evidence". That string is still the `MLAdaptivePolicy.description` in `policies.py`. The live score source returned by the API is `random_forest`.
- `docs/DATA_DISCOVERY_REPORT.md` has a current note at the top. The body below it still describes measurements taken through the old junction. Treat the body as historical.
- `reports/rl_policy_report.md` dataset paragraph contradicts the ground-truth path recorded in the same file and the note in the current `scripts/run_rl_lodo.py`.
- `docs/RL_POLICY.md` matches the current bandit code and the decision not to deploy. It is the accurate offline write-up.
- `models/phase4/adaptive_config.json` selects Naive Bayes on a logistic prior (patterns-to-50% about 56.70). That is an archived offline comparison, not the live forest and not the bandit result (RL 96.33 vs RF static 86.59).
