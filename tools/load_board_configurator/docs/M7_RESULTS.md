# M7 results (measured, 8 sites, Target scenario, demo data)

Advisor run on three mappings of the same pin list. Source = `Tester_Results.xlsx` Target sheets (the Brief).

| Mapping | Cards | Slots | Worst SerDes (in) | Laminate | DDR longest (mm) | DDR skew (mm) | Layers | Current (A) |
|---|---|---|---|---|---|---|---|---|
| Source allocation (Brief) | 26 | 28 | 11.87 | LOW-LOSS | 221.6 | 71.6 | 24 | 51.4 |
| Engine, capacity_first (M7.1 baseline) | 24 | 26 | 9.82 | MID-LOSS | 330.2 | 180.2 | 24 | 51.4 |
| Engine, site_affinity | 25 | 27 | 9.88 | MID-LOSS | 214.9 | 64.9 | 24 | 51.4 |

(Source cards/slots from Card_Util_Target: 26 cards, two of them HSIO16 at 2 slots.)

Reading it:
* DDR was the problem. Capacity-first split DDR across cards for 4 of 8 sites. Affinity puts each site's 34 DDR pins on one DIG1G6 card; DDR longest and skew are now 3% and 9% *below* the Brief, and skew is 64% below the baseline.
* SerDes was never the problem. Both engine mappings give a worst SerDes route of about 9.8 in, shorter than the Brief's 11.87 in. That is why the advisor picks MID-LOSS (margin 1.56 dB) instead of the Brief's LOW-LOSS. This is a difference in the good direction, not a gap.
* DDR still breaks the limits the advisor checks (200 mm, 50 mm skew), exactly as the Brief does. Affinity does not fix that; the advisor's optimiser only reorders cards.

Cost of affinity at 8 sites: +1 card and +1 slot against capacity_first (25 vs 24 cards, 27 vs 26 slots), still 1 card/slot below the source allocation. Per-card utilisation is higher: DIG1G6 and DIG200 cards run at 97-98%, so the risk list will show "High utilisation" (Low severity) for them.

Feasibility: for every site count 1-16 (Target), Installed inventory and the HSIO16, DPS and AWG8 single-bottleneck cases, verdicts, limiting resources and explanation text are identical to capacity_first (test 06, 07). At 9 sites affinity would need more than 32 slots, so the plan falls back to capacity_first and says so in `strategy_note` (test 08).

Not measured: the Installed scenario through the advisor with affinity; effect of affinity with real (non-assumed) card capacities.
