# Needed before production use (cannot be done in software alone)
| Item | Owner | Done when |
|---|---|---|
| Settle curves on 300 dies; retune rule and 20 ms comparison | Test engineering | Within 50 nA on 99.9%, or criterion restated |
| Noise check, 50 dies x 10 and open socket | Test engineering | Under 30 nA (1 sigma) |
| Settle detection, 4 readings, I6, I7 in the tester program | Test engineering | Runs on tester |
| IJTAG broadcast write (8,000 to 1,000 vectors) | DFT | Network supports it, verified |
| ATPG re-selection of 2 vectors and coverage report | DFT | Stuck-at >= 85%, bridge >= 80% |
| ISB moved to end of B02, handoff | Test engineering | ISB readings unchanged |
| Delta limit (1.0 uA is 5.0 sigma on the uploaded dataset) | Product quality | Set from golden lots |
| Golden lots (3) and A/B split (2) | Test engineering, quality | Guide pass conditions met |
| T8 switched decoupling | Load board | Next board revision |
| IDDQ limit 15 vs 50 uA; port 8011; data in public repo | Owners | Decided in writing |
