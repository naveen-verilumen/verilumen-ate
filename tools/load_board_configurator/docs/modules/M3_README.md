# M3 drop-in (planner + pin-to-channel mapper)

Unzip over /content/drive/MyDrive/vl_lbc so the paths line up. It adds only two files and overwrites nothing from M0-M2:

  tools/load_board_configurator/app/engine/planner.py      plan() and _pin_chain(), code moved unchanged from lb_configurator.py
  tools/load_board_configurator/tests/test_m3_planner.py   19 checks (self-contained fixtures)

Needs (already there after M0-M2): app/engine/lb_configurator_legacy.py, app/data/Tester_Dataset.xlsx,
app/data/05_Board_Inputs.xlsx, and empty __init__.py in app/ and app/engine/ (create if missing:
  touch app/__init__.py app/engine/__init__.py ).

Run:
  cd /content/drive/MyDrive/vl_lbc/tools/load_board_configurator
  python -m pytest tests/test_m3_planner.py -q

Done when: all pass. Covers M3.1 SERDES only on HSIO16, M3.2 no duplicate (card,channel) and adjacent pairs,
M3.3 headroom equals the 7 Brief values, M3.4 16 of 32 utility lines at 8 sites, M3.5 26 slots at 8 sites,
and tables equal to the prototype for n = 1, 4, 8, 9, 10, 12.
