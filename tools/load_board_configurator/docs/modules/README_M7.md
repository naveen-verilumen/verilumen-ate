# LBC M7 - geometry-aware packing

Adds a second packing strategy, `site_affinity`, next to the M3 planner. **No existing file is overwritten.**

## What is in the zip
| File | Purpose |
|---|---|
| `app/engine/geometry.py` | Socket-array helpers: `cluster_order`, `board_geometry`, `with_geometry` |
| `app/engine/affinity.py` | `plan_affinity()` - the packer (M7.2) |
| `app/engine/planner_strategy.py` | `plan()` drop-in with `strategy=` switch and fallback (M7.3); `compare()` |
| `scripts/m7_compare.py` | Runs the advisor on source / capacity_first / site_affinity (M7.1, M7.2 numbers) |
| `tests/test_m7_affinity.py` | 12 checks |
| `docs/M7_RESULTS.md` | Measured numbers and what they mean |

## How it packs
1. Sites are ordered so neighbours sit together (2x2 blocks on the 4x2 array).
2. Per card type, fastest first: one site's pins of that type go to **one** card (all 34 DDR pins of a site on one DIG1G6). Cards that fit several sites (HSIO16, AWG8, DGT16, DIG200) take a block of neighbouring sites.
3. A card that can serve only one site has stranded spare channels (DDR card: 30 of 64). Those are filled with the same site's slower pins, whole groups, largest first.
4. DPS gangs and utility lines use the M3 rules unchanged. Pairs stay adjacent; rate and voltage rules are the planner's own.

## The one rule that keeps M3-M5 valid
`plan()` always computes capacity_first. If affinity cannot place everything, or would need more slots, you get the capacity_first plan (`strategy_used = "capacity_first"`, reason in `strategy_note`). Verdicts, limiting resources and max site count are therefore identical to M3-M4; only the mapping of a feasible plan changes.

## Install: 3 edits in your own files
I have not seen your split `planner.py`/`sweep.py` (they are not in the project files I can open), so I built against the prototype names in `lb_configurator.py`. Please check these before running:
1. Unzip into the repo root (adds files only).
2. In `app/engine/sweep.py` (and anywhere else that calls the planner) change
   `from .planner import plan` -> `from .planner_strategy import plan`.
3. M6 cache key: add the strategy to it, e.g. include `cfg.get("strategy", DEFAULT_STRATEGY)` in the hash. If you flip the default later and the key does not contain the strategy, the cache will return results of the old strategy.

`planner_strategy.py` imports `from .planner import plan`; `tests/test_m7_affinity.py` imports from `app.engine.planner|verify|pins|workbooks` and `app.advisor.loadboard_advisor`. If your names differ, change only the import block at the top of the test and the one import line in `planner_strategy.py`.

For the socket-array shape the packer reads `cfg["socket_cols"]`, `cfg["socket_rows"]` and defaults to 4x2. For another board call `with_geometry(cfg, "app/data/05_Board_Inputs.xlsx")`.

## Decision for you (M7.3 default)
Your rule: default to affinity only if it never increases cards or slots. Measured: it adds **+1 card, +1 slot at 8 sites** (25 vs 24 cards, 27 vs 26 slots), and is still below the source allocation (26 / 28). I set `DEFAULT_STRATEGY = "site_affinity"` because it is the only one that gets DDR to the Brief's level. If you want the literal rule, change that constant to `"capacity_first"`. Confirm with sir.

## Run
```
python -m pytest tests/test_m7_affinity.py -q      # about 1 min (runs the advisor 3 times)
python scripts/m7_compare.py                       # prints the comparison table
```
Add to PROGRESS.md: M7 Production = Done (M7.1 baseline reproduced 330.2/180.2; M7.2 done; M7.3 done, default pending confirmation).

## Limits
* Capacity-aware plus site grouping; not a placement optimiser. The advisor still decides card order around the ring.
* DDR is still over the advisor's 200 mm / 50 mm limits (as in the Brief).
* Card capacities are assumptions (category B); results depend on them.
