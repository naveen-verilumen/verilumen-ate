# V93000 Load Board Configurator

A tool that checks, early in a project, whether a chip's **test pin list fits a tester setup** (Advantest V93000 style), before anyone designs the load board.

Give it a pin list and a tester configuration. It tells you:

- Does the device fit the tester?
- How many devices (sites) can be tested at once, and what limits it (cards, slots, power supplies, utility lines, socket array)?
- Which pin goes to which tester card and channel, and how the power supplies are ganged.
- Which risks exist (no spare capacity, pins near the card speed limit, low power headroom, package current).
- Rough estimates from the original advisor: signal loss, power network, socket, layer count, laminate, cost and lead time.

It comes as a **Python API (FastAPI)** and a **web dashboard (React)** with five pages: Project, Pin list, Tester resources, Results, Report (Excel download).

> **Please read "Data and trust" below before quoting any number.**

---

## Data and trust (important)

| Label | Meaning | Examples |
|---|---|---|
| A | Taken from the supplied project files | Pin names and groups, rail voltages and currents, slots per card |
| B | **Engineering assumption, not a V93000 specification** | Channels per card, card speeds, power-supply channel current, utility lines |
| C | **Synthetic / invented** | The 40 "past boards", the "installed" card inventory, utility pins |

- No file here is real company data, measured hardware data or an official V93000 specification.
- The machine-learning part (layers, cost, lead time, SI/PI risk) is trained on 40 **synthetic** boards. Treat it as a demonstration only. The feasibility decision comes from deterministic checks, never from ML.
- Every API result says `source: "demo"` (built-in data) or `source: "live"` (your uploaded pin list).
- The full list of assumed values is in [`docs/ASSUMPTIONS_REGISTER.md`](docs/ASSUMPTIONS_REGISTER.md).

---

## Quick start in Google Colab

Upload `LBC_combined.zip` to Google Drive, open `Run_in_Colab.ipynb` and run its cells. The dashboard is already built, so Node is not needed.
This copy combines modules M1, M2, M3, M5, M7 and M8: see [`docs/modules/COMBINED_M1_M8.md`](docs/modules/COMBINED_M1_M8.md).

## Quick start on your own computer (VS Code, Windows / Mac / Linux)

You need **Python 3.11 to 3.13** and **Node.js 20 or newer** (the project pins 20.18.3).

```bash
# 1. get the code
git clone <YOUR-REPO-URL>
cd <repo-folder>

# 2. Python side (API)
python -m venv .venv
#   Windows:   .venv\Scripts\activate
#   Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m app.main            # API on http://127.0.0.1:8009

# 3. In a SECOND terminal: the dashboard
cd frontend
npm ci
npm run dev                   # open the address it prints (http://127.0.0.1:5173)
```

Check the API: open http://127.0.0.1:8009/health (should show `{"status":"ok","agent":"load_board_configurator"}`) and http://127.0.0.1:8009/docs (all API routes).

The port can be changed with the environment variable `LBC_PORT`. If you change it, start the dashboard with `LBC_API=http://127.0.0.1:<port> npm run dev`.

## Card catalog, card rules and ganging (M1 + M2 + M3)

Card specs now come from a versioned catalog (`app/data/card_catalog_v1.xlsx`, with a source and a confidence A/B/C for every card), digital pins are placed by rate **and** voltage range with a reason for every placement, and DPS ganging has explicit limits with a per-rail explanation. Defaults reproduce all earlier results. Details: [`docs/modules/README_M1_M2_M3.md`](docs/modules/README_M1_M2_M3.md).

## Using the dashboard

1. **Project:** device name, number of target sites, scenario (Target = buy cards as needed; Installed = fixed card inventory), card catalog profile, digital card preference and DPS ganging ranking.
2. **Pin list:** upload `.xlsx` (sheet `Pins`, optional `Rails`) or `.csv`, or use the built-in demo. Problems are listed as ERROR (blocks the run) or WARNING.
3. **Tester resources:** edit card capacities (each card shows its data confidence), see the card spec catalog with sources, edit the installed inventory.
4. **Results:** status, maximum sites, why a larger count fails, pin-to-channel map, card and power allocation, risks, advisor estimates.
5. **Report:** download everything as an Excel file.

Pin list columns: `Pin_Name`, `Pin_Type` (DIG_IN, DIG_OUT, DIG_IO, CLK, DIFF_P, DIFF_N, ANALOG_IN, ANALOG_OUT, UTILITY), `Group_Port`, `Data_Rate_Mbps`, `Voltage_V`, `Diff_Partner` (optional). Uploads: `.xlsx`, `.csv`, `.tsv`, `.txt`, `.json`, up to 5 MB and 5000 pins; other column names and units are recognised.

## What the demo should show

| Check | Expected |
|---|---|
| Demo pin list | 110 pins, fastest 8000 Mbps |
| 8 sites, Target scenario | Feasible, 26 of 32 tester slots |
| Maximum sites | 9 by resources, 8 by the 4 x 2 socket array, so 8 supported |
| Ask for 12 sites | Recommends 8 and explains why |
| Installed scenario (invented inventory) | 4 sites; first failure at 5 |
| Pin list with defects | Rejected, each defect named |

## Run the tests

Run files one at a time (the whole folder in one go is slow):

```bash
python -m pytest tests/test_pins.py -q
python -m pytest tests/test_m3_planner.py -q
python -m pytest tests/test_m1_catalog.py tests/test_m2_rules.py tests/test_m3_ganging.py -q --import-mode=importlib
python -m pytest tests/test_m9_api.py -q --import-mode=importlib
python -m pytest tests/test_m6_advisor.py tests/test_m7_affinity.py tests/test_m8_ml.py -q
cd frontend && npm test && npx tsc --noEmit && npm run build
```

Some tests run the advisor several times and take about a minute.

## Project layout

```
app/
  main.py, config.py, schemas.py, service.py, runs.py   FastAPI backend
  engine/        pin analyser, planner, site sweep, verifier, risks, geometry-aware packing
  advisor/       original load-board advisor (SI, power, socket, ML) + wrapper
  ml/            optional ML evaluation and fast slot search (not wired into the dashboard)
  data/          input workbooks (sample / synthetic)
frontend/        React + Vite dashboard
tests/           pytest and vitest tests
scripts/         helper scripts
docs/            assumptions register, PROGRESS.md, per-module notes (docs/modules/)
reference/       supplied Brief and Installed report, used by the smoke test
reports/         ML evaluation output
requirements.txt exact Python versions
```

## Known limitations

- The engine packs pins by capacity, not by board geometry. A geometry-aware option (`site_affinity`) exists in the code but is not used by the dashboard yet.
- Optional pin-list columns `Peak_Current_A` and `Connected` (unconnected pins) are implemented in the pin analyser but not yet wired into the dashboard.
- Out of scope: pogo assignment, SmarTest pin configuration, PCB layout and simulation, non-V93000 testers.
- Integration into a larger platform (test-time graph, navigation tab, MCP, process supervision) is deliberately **not** included.
- Results are rough pre-layout estimates, not sign-off.

## Status of this copy
- Tested on Python 3.13 with the pinned requirements. Python 3.11 / 3.12 are supported by the pins but not tested here.
- `app/engine/data_loader.py`, `app/engine/schema_validator.py` and their tests (`test_loader.py`, `test_schema_validator.py`) were not in the files supplied. `test_assumptions.py` and `test_m1_done.py` need them, so they are skipped automatically until those files are added. The API and dashboard do not use them.
- `app/service.py` imports the engine from `lb_configurator_legacy.py`; the split modules (`planner.py`, `sweep.py`, ...) are tested but not yet switched in.
- The dashboard was not inspected in a browser; only type check, unit tests, build and a dev-server start were run.

## Troubleshooting

- `No module named fastapi` (or uvicorn, multipart): run `pip install -r requirements.txt` again, in the same environment you start the API from.
- Dashboard loads but shows errors: the API is not running, or it is on another port (see `LBC_PORT` above).
- `npm ci` fails: check `node --version` (20 or newer).

## Author

<your name> - <your college / email>
