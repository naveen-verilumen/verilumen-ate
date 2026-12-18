# M4 drop-in (site sweep + maximum-site search)

Unzip over /content/drive/MyDrive/vl_lbc. Adds two files, overwrites nothing:
  tools/load_board_configurator/app/engine/sweep.py      sweep(), sweep_table() moved unchanged + first_failure(), recommend(), explain(), purchase_gap()
  tools/load_board_configurator/tests/test_m4_sweep.py   15 checks (self-contained fixtures)

Needs M3 (app/engine/planner.py). Run:
  cd /content/drive/MyDrive/vl_lbc/tools/load_board_configurator
  python -m pytest tests/test_m4_sweep.py -q

Checks: demo resource max 9 / socket max 8; first failure at 10 on Tester slots; Installed fails at 5 on HSIO16, AWG8, DGT16;
12 requested -> 8 recommended; tests C-F (HSIO16 -> 4, AWG8 -> 4, slots 20 -> 5, power -> 2); purchase gap list.
Note: in Installed mode every owned card takes a slot, so "plentiful" inventory in tests also needs a large slot limit.
