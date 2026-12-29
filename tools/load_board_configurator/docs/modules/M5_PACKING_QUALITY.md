# M5 - Packing quality: split engine, exact check, strategy option

## What changed
| Item | Where |
|---|---|
| The API now runs the split modules (planner, sweep, risks, verify, power) instead of `lb_configurator_legacy.py` | new `app/engine/engine_api.py`; one-line change in `app/service.py` |
| Exact integer-programming check of the greedy packer (test/report tool only) | `app/engine/optimal.py`, `scripts/m5_report.py`, `reports/M5_OPTIMALITY.md` |
| Packing strategy selectable (`capacity_first` default, `site_affinity` optional) | request field `strategy`; selector on the Results page |
| Solver kept out of runtime | `requirements-dev.txt` (OR-Tools 9.15.6755 pinned); `requirements.txt` unchanged |

## Rules kept
* Feasibility, maximum sites, status and limiting-resource text never depend on the strategy and never use ML.
* The greedy result is never replaced by the exact one; the exact check only reports "greedy = optimal" or the gap.
* Default strategy is `capacity_first`, so every existing number is unchanged: Target 8 sites = 26/32 slots, resource max 9, socket limit 8; Installed default = 4 sites (first fail 5).

## Strategy behaviour
`site_affinity` is used only when it is feasible and needs no more slots than `capacity_first`. Otherwise the capacity-first plan is returned and `strategy_note` says why (the Results page shows it). `planner_strategy.py` describes the slot rule in its docstring but only checks feasibility; M5 enforces the rule in `engine_api.plan()` without editing that file. On the 110-pin demo at 8 sites site_affinity would need 27 slots against 26, so the capacity-first plan is kept and the note says so.

## Exact check - what it proves
`optimal.py` solves the same problem as `planner.plan()`: eligible card types per pin/pair/rail, exact bin packing of units into cards, slot limit (Target) or inventory (Installed), utility lines. Results in `reports/M5_OPTIMALITY.md`:
* Maximum sites: greedy = optimal for all four inputs (9, 4, 8, 12).
* Slots: in Target runs the greedy packer uses 1-2 slots more than a valid assignment found by the solver, because it prefers the slowest eligible card rather than the fewest slots. This does not change feasibility or the maximum. It is reported, not "fixed".
* All card capacities are engineering assumptions (category B): the result is exact for those assumed cards, not for real V93000 hardware.

## Order dependence of the shortfall text
The `reasons` / `short` lists are what the greedy packer could not place after it ran (units are sorted by how few card types can carry them, then by input order). They are not minimal shortages: a different packing order could leave a different leftover with the same total. Use them as a pointer to the limiting resource, not as the exact number of cards to buy. The exact solver gives the true feasibility answer.

## Using the exact check
```
pip install -r requirements-dev.txt
python scripts/m5_report.py          # about 1-2 minutes, writes reports/M5_OPTIMALITY.md and .csv
python -m pytest tests/test_m5_exact.py -q
```
Without OR-Tools, `test_m5_exact.py` is skipped and the app is unaffected.

## Adding M5 to a project that already has other modules
M5 is already wired into this combined build (see COMBINED_M1_M8.md). The essential change is in `app/service.py`:
```
from app.engine import engine_api as lc      # was: lb_configurator_legacy as lc
```
Optional: pass `strategy=req.strategy` to `lc.analyse(...)`, add `req.strategy` to the cache key `_key(...)`, and add `strategy: Literal["capacity_first","site_affinity"] = "capacity_first"` to `AnalyzeRequest`.

## Tests added
`test_m5_engine_switch.py` (legacy vs split identical on 5 inputs), `test_m5_strategy.py`, `test_m5_api.py`, `test_m5_exact.py` (needs OR-Tools), frontend `m5_strategy.test.tsx`.
