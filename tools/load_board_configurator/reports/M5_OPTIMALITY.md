# M5 - is the greedy packer optimal?

Exact integer program (OR-Tools CP-SAT) vs the greedy first-fit packer, same constraints (see app/engine/optimal.py).
The greedy result is never replaced; this report only states agreement or the gap.

| Case | Greedy max sites | Exact max sites | Verdict | Sites where greedy uses more slots than found |
|---|---|---|---|---|
| Target, 110-pin demo (cards bought as needed) | 9 | 9 | greedy = optimal | 1, 2, 3, 4, 5, 6, 7, 8, 9 |
| Installed default inventory | 4 | 4 | greedy = optimal | - |
| Installed, edited inventory (more of every card, 1024 slots) | 8 | 8 | greedy = optimal | - |
| Target, device without DDR | 12 | 12 | greedy = optimal | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12 |

## Slots per site count (Target cases)

**Target, 110-pin demo (cards bought as needed)**

| Sites | Greedy slots | Exact slots found | Proven minimal |
|---|---|---|---|
| 1 | 8 | 7 | yes |
| 2 | 10 | 8 | yes |
| 3 | 12 | 11 | yes |
| 4 | 14 | 13 | yes |
| 5 | 20 | 18 | yes |
| 6 | 22 | 20 | yes |
| 7 | 25 | 23 | no (best found in time limit) |
| 8 | 26 | 25 | no (best found in time limit) |
| 9 | 32 | 30 | no (best found in time limit) |

**Target, device without DDR**

| Sites | Greedy slots | Exact slots found | Proven minimal |
|---|---|---|---|
| 1 | 7 | 6 | yes |
| 2 | 8 | 7 | yes |
| 3 | 10 | 9 | yes |
| 4 | 11 | 10 | yes |
| 5 | 17 | 16 | yes |
| 6 | 18 | 17 | yes |
| 7 | 21 | 19 | no (best found in time limit) |
| 8 | 21 | 20 | no (best found in time limit) |
| 9 | 27 | 26 | no (best found in time limit) |
| 10 | 29 | 27 | no (best found in time limit) |
| 11 | 31 | 28 | yes |
| 12 | 31 | 29 | yes |

## How to read this

* Max sites equal = the greedy packer does not under-report the site count for that input (the README's known risk).
* Slots: the greedy packer prefers the slowest eligible card, not the fewest slots, so it can use 1-2 slots more than necessary. This does not change feasibility or the maximum; it matters only for the cost of a Target configuration. Nothing was changed because of it.
* Pairs are placed on one card by both methods; the exact model packs units into cards exactly (maximal patterns), not by a capacity average.
* The model matches planner.plan() constraints. A mismatch would show as 'INCONSISTENT' above; none occurred.
* Card capacities are engineering assumptions (category B): the result is exact for those assumed cards, not for real V93000 hardware.
