# V93000 Load Board Configurator

A tool that checks, early in a project, whether a chip's **test pin list fits a tester setup** (Advantest V93000 style), before anyone designs the load board.

Give it a pin list and a tester configuration. It tells you:

- Does the device fit the tester?
- How many devices (sites) can be tested at once, and what limits it (cards, slots, power supplies, utility lines, socket array)?
- Which pin goes to which tester card and channel, and how the power supplies are ganged.
- Which risks exist (no spare capacity, pins near the card speed limit, low power headroom, package current).
- Rough estimates from the advisor: signal loss, power network, socket, layer count, laminate, cost and lead time.

It is a **Python API (FastAPI)** and a **web dashboard (React)** with five pages: Project, Pin list, Tester resources, Results, Report (Excel download).

> **Please read "Data and trust" below before quoting any number.**

---

## Data and trust (important)

| Label | Meaning | Examples |
|---|---|---|
| A | From the supplied project files or a cited public source | Pin names and groups, rail voltages and currents, some published card figures |
| B | **Engineering assumption, not a confirmed specification** | Channels per card, card speeds, power-supply channel current, utility lines |
| C | **Synthetic / invented** | The 40 "past boards", the "installed" card inventory, utility pins, cost weights |

- The data is demo data, not measured hardware data.
- The `default` card profile uses 7 **stand-in cards**, not real products. The `exa_scale_reference` profile uses Advantest product names, but several of its values are assumptions. Do not present either as real V93000 capacity.
- The package and board values come from the demo device and **stay the same when you upload another device**.
- The machine-learning estimates (layers, cost, lead time, SI/PI risk) are trained on 40 **synthetic** boards. Treat them as a demonstration only. The feasibility decision comes from deterministic checks, never from ML.
- Every API result says `source: "demo"` (built-in data) or `source: "live"` (your pin list).
- Assumed values are listed in [`docs/ASSUMPTIONS_REGISTER.md`](docs/ASSUMPTIONS_REGISTER.md).

---

## Run it inside the Verilumen suite

From the repository root, after the setup in the onboarding handbook:

```powershell
python run_suite.py
```

Open http://127.0.0.1:3000 and choose the Load Board Configurator from the Agents menu.

## Run it on its own

You need **Python 3.11 to 3.13** and **Node.js 20.18.3**. From `tools/load_board_configurator`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.main            # API on http://127.0.0.1:8009

# In a second terminal
cd frontend
npm ci
npm run dev                   # open the address it prints
```

> `requirements.txt` pins `numpy==2.5.3`, which needs Python 3.12 or newer. On Python 3.11, `numpy==2.4.6` was used for testing.

Check the API at http://127.0.0.1:8009/health and http://127.0.0.1:8009/docs. The port can be changed with `LBC_PORT`; then start the dashboard with `LBC_API` set to the same address.

## Using the dashboard

1. **Project:** device name, target sites, scenario (Target = buy cards as needed; Installed = fixed inventory), card catalog profile, digital card preference and DPS ganging ranking.
2. **Pin list:** open a built-in sample or upload a file. Check the column mapping, add power rails if the file has none, and review the issues. ERROR blocks the run; WARNING does not.
3. **Tester resources:** edit card capacities, inventory, tester slots and utility lines; see the card catalog with its sources.
4. **Results:** run the check, choose capacity-first or site-affinity packing, and see status, maximum sites, the site sweep, pin-to-channel map, card and power allocation, risks and advisor estimates.
5. **Report:** read the risks and download the Excel report.

Settings and uploads are not saved: refreshing the browser resets the settings, and restarting the server forgets uploads and results.

## Pin list files

Columns: `Pin_Name`, `Pin_Type` (DIG_IN, DIG_OUT, DIG_IO, CLK, DIFF_P, DIFF_N, ANALOG_IN, ANALOG_OUT, UTILITY), `Group_Port`, `Data_Rate_Mbps`, `Voltage_V`, `Diff_Partner` (optional).

- Formats: `.xlsx` (sheet `Pins`, optional `Rails`), `.csv`, `.tsv`, `.txt`, `.json`. Up to 5 MB and 5000 pins.
- Common alternative column names and units are recognised. Some missing values are guessed and flagged; check them in the preview.

## What the demo should show

| Check | Expected |
|---|---|
| Demo pin list | 110 pins, fastest 8000 Mbps |
| 8 sites, Target scenario | Feasible, 26 of 32 tester slots |
| Maximum sites | 9 by resources, 8 by the 4 x 2 socket array |
| Ask for 12 sites | Recommends 8 and explains why |
| Installed scenario (invented inventory) | 4 sites |
| Pin list with defects | Rejected, each defect named |

## Known issues

Blank cells in uploaded files are not handled correctly:

- A blank `Pin_Type` can fail with "Internal error".
- A blank `Pin_Name` can be accepted as a pin called `nan`.
- A blank `Group_Port` can create a group called `NAN`.
- A blank `Diff_Partner` on one side of a pair can give false errors.

**Workaround:** fill every cell, and check the preview before running.

## Known limitations

- Card selection from new specifications is partial: the dashboard cannot upload a catalog, and automatic TDC download is not built.
- No "what to reduce to gain one more site" recommendation yet.
- A power gang cannot span several cards.
- `GET /api/tto/optimization` is a placeholder.
- Out of scope: pogo assignment, SmarTest pin configuration, PCB layout and simulation, non-V93000 testers.
- Results are rough pre-layout estimates, not sign-off.

## Run the tests

From `tools/load_board_configurator`:

```powershell
python -m pytest -q
cd frontend
npx tsc --noEmit
npx vitest run
npm run build
```

Last run (29 December 2026, Python 3.11.9, numpy 2.4.6): 283 Python tests passed, 1 skipped; 19 frontend tests passed. The Python tests take about 8 minutes.

## Project layout

```
app/
  main.py, config.py, schemas.py, service.py, runs.py   FastAPI backend
  catalog/       card catalog loading and checking
  ingest/        reading and cleaning uploaded files
  engine/        pin checks, planner, ganging, site sweep, verifier, risks, packing
  advisor/       load-board advisor (SI, power, socket, ML)
  ml/            evaluation code, not used by the dashboard
  data/          demo input workbooks and samples
frontend/        React + Vite dashboard
tests/           Python tests
scripts/         helper scripts
docs/            assumptions register and module notes
reference/       Brief and report used by tests
reports/         evaluation output
```

## Author

manasajhr
