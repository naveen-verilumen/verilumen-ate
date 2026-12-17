# M5 drop-in (verifier + risk analyser)

Unzip over /content/drive/MyDrive/vl_lbc. Adds 4 files, overwrites nothing:
  app/engine/verify.py   verify_plan() moved unchanged
  app/engine/risks.py    utilisation(), risk_list() moved unchanged + risk_thresholds(), with_thresholds(), RISK_FIELDS
  app/engine/power.py    power_table() and socket_check() moved unchanged (needed by the risk rules)
  tests/test_m5_verify_risks.py   18 checks

Needs M3 and M4. Run:
  cd /content/drive/MyDrive/vl_lbc/tools/load_board_configurator
  python -m pytest tests/test_m5_verify_risks.py -q

Thresholds (M5.3) live in cfg: util_warn 0.85, rate_margin 0.90, gang_headroom_min 0.20 (from 05 > Board).
Change them there; the risk rules read them at run time.
