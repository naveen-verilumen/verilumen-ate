# M6 drop-in (advisor integration: wrapper, background job, cache)

Unzip over /content/drive/MyDrive/vl_lbc. New files:
  app/advisor/runner.py        run_advisor(): per-run temp folder, advisor call, folder deleted afterwards (M6.1)
  app/jobs.py                  JobManager: submit_advisor() returns a job id at once; get()/wait(); statuses queued/running/done/failed (M6.2)
  app/cache.py                 make_key() + ResultCache (SHA-256 of pins+rails+cards+config+scenario+sites) (M6.3)
  app/engine/workbooks.py      write_results_workbook / write_dataset_workbook moved unchanged from lb_configurator.py
  app/advisor/__init__.py      empty
  app/advisor/ADVISOR_CHANGES.diff   the edit list (M6.5)
  tests/test_m6_advisor.py     10 checks

ONE FILE IS OVERWRITTEN: app/advisor/loadboard_advisor.py. It is the original advisor with a single changed token on the
lb_kpi line:  id="B"  ->  id=scenario  (so the KPI row says I when the Installed scenario is run). No formula is touched.
If your copy already has this fix, the file is identical in behaviour. See ADVISOR_CHANGES.diff.

Needs M3-M5 and, in app/data/: Tester_Dataset.xlsx, Tester_Results.xlsx, 05_Board_Inputs.xlsx, 06_Past_Boards.xlsx.
Run (takes about 1 minute, the advisor runs several times):
  cd /content/drive/MyDrive/vl_lbc/tools/load_board_configurator
  python -m pytest tests/test_m6_advisor.py -q

Not done here (optional M6.4): vectorising lengths() in the advisor. Not needed for the schedule.
