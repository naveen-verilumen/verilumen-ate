# Phase 1 validation

Status: **pass**

Phase 1 discovers the scan logs, parses every compare record, validates the geometry, and writes raw pattern observations. It does not train a model and does not recommend a scan order.

Dataset root: `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\logs_by_sv`

Die class comes from the filename (`GOOD` or `FAIL`). Failing patterns are counted from compare records. `ground_truth.json` is not read.

## Inventory

- Lots: 9
- Dies: 54
- GOOD dies: 27
- FAIL dies: 27

## Geometry

- Patterns per die: 200
- Vectors per pattern: 23
- Records per vector: 234
- Records per pattern: 5382
- Records per log: 1076400
- Cycle stride: 2000016

## Parser validation

- Logs scanned: 54
- Logs passed: 54
- Logs failed: 0
- Compare records accepted: 58125600
- Pattern rows: 10800
- FAIL dies with the expected failing-pattern count: 27 / 27

`pattern_failed` is the observed raw result. It is not a predicted failure probability.

## Observed failures

- GOOD dies: 27 dies, 200–200 patterns with at least one FAIL record, 1039–1107 FAIL records per die. These are background mismatches. The die class remains GOOD.
- FAIL dies with exactly the expected failing-pattern count: 27 / 27

## Lot summary

Counts below that use every die include GOOD-die background mismatches. FAIL-die counts use only dies labeled FAIL.

- LOT_1_Center: 6 dies (3 GOOD, 3 FAIL); 16 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class
- LOT_2_Donut: 6 dies (3 GOOD, 3 FAIL); 17 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class
- LOT_3_Edge-Loc: 6 dies (3 GOOD, 3 FAIL); 11 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class
- LOT_4_Edge-Ring: 6 dies (3 GOOD, 3 FAIL); 9 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class
- LOT_5_Local: 6 dies (3 GOOD, 3 FAIL); 10 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class
- LOT_6_Near-Full: 6 dies (3 GOOD, 3 FAIL); 18 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class
- LOT_7_Normal: 6 dies (3 GOOD, 3 FAIL); 15 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class
- LOT_8_Random: 6 dies (3 GOOD, 3 FAIL); 18 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class
- LOT_9_Scratch: 6 dies (3 GOOD, 3 FAIL); 14 patterns fail on more than one FAIL die; 200 patterns fail on more than one die of either class

## Cross-lot pattern behavior

- Patterns failing on FAIL dies in more than one lot: 190
- Patterns whose FAIL-die failure is unique to one die: 4
- Patterns failing in more than one lot, including GOOD-die background: 200
- Patterns whose observed failure, including background, is unique to one die: 0

Lot frequencies in `lot_pattern_frequency.csv` describe the full sample. They are not features for a later model.

## Outputs

- pattern_level: `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\adaptive_scan_agent\data\processed\pattern_level.csv`
- die_level: `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\adaptive_scan_agent\data\processed\die_level.csv`
- die_level_json: `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\adaptive_scan_agent\data\processed\die_level.json`
- lot_level: `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\adaptive_scan_agent\data\processed\lot_level.csv`
- lot_pattern_frequency: `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\adaptive_scan_agent\data\processed\lot_pattern_frequency.csv`
- column_roles: `C:\Users\Keerthan\OneDrive\Desktop\log analyzer\adaptive_scan_agent\data\processed\column_roles.json`
