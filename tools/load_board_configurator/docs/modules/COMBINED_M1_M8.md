# Combined build: M1, M2, M3, M5, M7, M8

Merged from the four module zips, with the original LBC_share.zip as the common base.

- M1 is the version that came with M2 and M3. The separate, earlier M1 zip has a different catalog file layout and is not included.
- The API runs the split engine (M5). The M2, M3 and M7 logic was copied into planner.py, risks.py and verify.py, and the
  site_affinity packer and exact solver now use the same card and ganging rules.
- lb_configurator_legacy.py holds the same planner logic. A change to one must be made in both;
  tests/test_merge_all_modules.py compares them.
- Fixed: site_affinity (M5) could put more pins on a card than it has channels and still report the plan as feasible.
- site_affinity applies only with the cheapest_first card preference; otherwise the capacity_first plan is kept.
- Not built: M4, M6, M9, M10, M11.
