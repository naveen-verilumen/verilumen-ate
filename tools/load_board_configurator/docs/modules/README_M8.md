# LBC M8 - ML evaluation and fast scoring (optional module)

This zip adds files only. It overwrites nothing, and `loadboard_advisor.py` is not touched.

| File | Step | What it does |
|---|---|---|
| `app/ml/evaluate.py` | M8.1 | Repeated 5-fold CV on the 40 past boards. Every model is shown next to a baseline (training-fold mean, or base rate) with skill vs baseline. |
| `app/ml/decision.py` | M8.2 | Fixed switch rule and the text for PROGRESS.md. |
| `app/ml/fastcost.py` | M8.3 | `optimise_slots_fast()`: same search as the advisor's `optimise_slots()`, scoring done in numpy. Opt-in, not wired in. |
| `scripts/m8_report.py` | all | Writes `reports/` (CSV tables, `M8_DECISION.md`, `m8_profile.txt`). About 45 s. |
| `tests/test_m8_ml.py` | M15 | 9 checks. |
| `reports/` | | Output of my run. Re-run it on your copy. |

Copy the folders into `app/` (so you get `app/ml/`), `scripts/`, `tests/`, `reports/`.
Needs in `app/data`: 05, 06, Tester_Dataset, Tester_Results. Needs `app/advisor/loadboard_advisor.py`.

Run: `python -m pytest tests/test_m8_ml.py -q` then `python scripts/m8_report.py`

## Result (my sandbox, synthetic data)
* Every model beats its baseline. SI/PI risk models gain 32-45 % in Brier score over the base rate.
* Ridge beats the random forest on Layers and Cost, and gradient boosting beats logistic regression on PI.
  Not adopted: the history was made by near-linear formulas, so this mostly reflects the generator.
  Ridge also has no p10/p90 range, and switching would change the Brief that M6 reproduces.
* GPU / neural net: not justified (40 rows < 1000).
* `optimise_slots_fast`: same card order, socket map and cost as the original, about 17-25x faster (0.1-0.2 s vs 3-4 s). A GPU would not help.
* Not done: wiring the fast search into the advisor (that is the optional M6.4 change), and any model swap.
