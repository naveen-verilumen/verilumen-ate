# Adaptive Scan Pattern Recommendation Agent

Phase 1 of an adaptive agent that will eventually rank semiconductor scan patterns by predicted failure probability. This phase discovers the supplied scan logs, parses every compare record, validates the dataset, and writes raw pattern, die, and lot observations.

It does not train a model, rank patterns, or run the adaptive loop.

## Dataset

The logs are read from `new logs 1k`, the renamed current directory of the original `logs_by_sv` dataset. `configs/dataset.yaml` sets that root, and `ADAPTIVE_SCAN_RAW_ROOT` overrides it. `data/raw/logs_by_sv` is an obsolete junction and is not opened. This project does not modify those logs and does not import the log-generation code.

`ground_truth.json`, `manifest.json`, and `generation_config.json` are not analysis inputs. Die class (`GOOD` or `FAIL`) comes from the log filename. Failing patterns are counted from compare records.

Observed layout:

- 9 lots, 6 dies each (3 GOOD, 3 FAIL)
- 200 patterns per die
- 23 vectors per pattern
- 234 compare records per vector
- 5,382 compare records per pattern
- 1,076,400 compare records per log

Pattern `p` uses a contiguous cycle block starting at `(p - 1) * 2000016 + 1`. States are only `H` and `L`. A compare record is `PASS` when expected and received match, and `FAIL` when they differ.

## Phase 1 outputs

- `data/processed/pattern_level.csv` — one raw observation per die and pattern
- `data/processed/die_level.csv` and `die_level.json`
- `data/processed/lot_level.csv`
- `data/processed/lot_pattern_frequency.csv` — descriptive frequencies, not model features
- `data/processed/column_roles.json` — separates observations from future features
- `reports/phase1_validation.json`
- `reports/phase1_validation.md`

`pattern_failed` means the pattern contained at least one `FAIL` compare record. That is an observed result. It is not a predicted failure probability, and it is not yet a model target.

## Run

```bash
pip install -r requirements.txt
pytest
python scripts/run_phase1.py
```

## Later phases

Obsolete stubs under `src/features`, `src/ml`, `src/recommendation`, and `src/simulation` still raise `PhaseNotImplemented`. The review API is `create_app()` in `src/api/app.py`.

Phase 5 must rescore the remaining patterns from historical knowledge plus the current die. Removing an executed pattern from a fixed ranking is not enough. The recommendation path must not see a pattern result before that pattern is executed.
