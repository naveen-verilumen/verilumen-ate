# Plan modules M7 (universal ingestion) and M8 (sample library)

Note: "M7"/"M8" here follow the improvement plan. Older files named test_m7_affinity.py / test_m8_ml.py use an earlier numbering.

## Added
- app/ingest/ : reader, mapper, normalise, infer, pipeline
- app/data/samples/ (6 lists + manifest.json), scripts/make_samples.py
- Routes: POST /api/pinlist/{id}/mapping, POST /api/pinlist/{id}/rails, GET /api/samples, POST /api/samples/{id}/load, GET /api/template.csv
- POST /api/pinlist/validate?strict=true keeps the pre-M7 behaviour
- Pin-list page: library, drag and drop, column mapping, rails editor, charts, preview, recent lists
- Report sheet Input_Mapping
- colab_start.py and a one-cell Run_in_Colab.ipynb; the built dashboard is in frontend/dist and served by the API

## Changed behaviour
- A list without rails no longer borrows DEMO-SOC-A rails (unless its pin names are exactly the demo's). Power is reported as not checked.
- .tsv, .txt and .json are now accepted (tests/test_m9_api.py test_05 updated: it used .txt as the rejected type).
- Engine: an empty rail table now gives an empty rail map with column names (lb_configurator_legacy.py, lb_configurator.py, planner.py).

## Not done
- Column mappings are not remembered after the server restarts.
- Inventory presets on the Tester resources page (optional in the plan).
- Sample "defects" is newly made (4 mistakes, 4 messages); the plan's original 6-message file was not in the supplied code.
- Default data rates in app/ingest/infer.py are assumptions for DFT to confirm.
