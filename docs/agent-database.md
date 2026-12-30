# ATE agent data and test time

See the [validation and rollout plan](ate-validation-and-rollout.md) for scope checks, authentication and monitoring.

The 1.1.8 hub and its fourteen companion applications share the SQLAlchemy connection configured by `packages/verilumen_db/session.py`. The development default is `verilumen_ate.db` in the repository root. The packaged app uses its own application data directory. A deployment using PostgreSQL must install the asyncpg driver and supply the same `DATABASE_URL` to the hub, MCP and all companions. Use the existing production TLS settings. Do not put credentials in source control.

## Data flow

At startup the hub creates missing tables, then indexes the approved agent folders in the background. Existing SQLite installations keep their original tables. No reseed is needed. Files are copied into the database, deduplicated by SHA-256 and compressed in 2 MiB chunks. Source directories remain available for agents that load their own data. The first import of raw tester logs can take several minutes. A subsequent scan skips files with the same source, size and modification time. To force a checksum scan from the repository root, run `python -m packages.verilumen_db.catalog`.

| Table | Grain and keys |
| --- | --- |
| ate_artifacts | One distinct file per SHA-256, plus byte length and format-specific counts |
| ate_artifact_chunks | Ordered compressed data keyed by file hash and chunk number |
| ate_datasets | One version per agent, relative source and hash, including role and provenance |
| ate_executions | A saved result with its agent, action, parameters, available scope, timestamp and metrics |
| ate_run_scopes | Verified per-lot and per-wafer metrics for an execution, keyed by run, lot and wafer. Empty dimensions indicate unreported scope or a lot aggregate. |
| ate_execution_files | Links an execution to the available input and output file IDs |
| ate_comparisons | One independent timing comparison identified by a tester run ID or a standalone model result |
| ate_timings | One baseline and optimized pair in integer nanoseconds per comparison, unit, attempt and block, linked to its owner execution |

The file catalog includes the preloaded inputs, caches, supported uploads, derived files and reports in the folders listed in `catalog.ROOTS`. Trained binary weights, source archives duplicating extracted projects, application logs, test fixtures and credentials are outside the catalog. A file count differs from the number of unique inputs because copies can have identical contents. The RA Advisor training input is generated when that companion starts. Extracted counts are summaries. Download a file to inspect its full contents.

Agent capture covers the analysis endpoints listed in `capture.PATHS`. It saves JSON inputs, uploaded files and completed JSON results, including the final Vector Memory stream event. A repeated identical snapshot is reused. Missing lot or wafer IDs stay unknown. A stored result does not establish that its service is currently online. The original agent code still performs its own processing. The ledger supplies durable evidence for subsequent reads. Unsuccessful requests and unfinished streams do not produce timing totals. Responses above the 32 MiB capture limit are logged. Copilot requests and model API keys are outside agent capture. The database and backups contain proprietary tester inputs and should be kept private.

## Using Test Time Optimization

Select a run or import a timing CSV. Agent names in the lower table open saved files and recent results. The arrow opens the agent. Copilot follows the selected comparison for questions about the selected run. Specific agent questions can also retrieve the latest available run of that agent. An explicit lot or wafer has to match the database.

The CSV uses UTF-8 and these column names. This example describes one **demo** execution with two independent blocks. It is for testing the importer only.

```csv
run_id,lot_id,wafer_id,unit_id,attempt,block,agent,baseline_ms,optimized_ms,kind
example01,LOT-A,WFR-A,D1,1,scan,test_time,90,30,demo
example01,LOT-A,WFR-A,D1,1,repair,ra_advisor,10,15,demo
```

The example totals 100 ms baseline and 45 ms optimized, or 55% saved. The repair regression reduces the overall saving. The percentage is calculated from the two totals. Zero baseline makes the percentage unavailable.

- A file contains a single run, lot, wafer and kind. Use a stable globally unique tester run ID and one of `measured`, `estimated` or `demo`. The importer does not authenticate the source's claim that a duration was measured.
- Each unit, attempt and block has one owner. Give serial retests a new attempt number. For simultaneous sites, use one elapsed interval for the whole shared group. Collapse overlapping agent effects into a single final pair. Different block names cannot reveal physical overlap.
- Use the agent IDs `dc_parametric`, `mbist_optimizer`, `scan_chain_diagnosis`, `iddq_opt`, `load_board`, `dtl`, `log_analyzer`, `stil_prioritization`, `shmoo`, `ra_advisor`, `retest`, `stil`, `test_time` and `yield`.
- File limit is 12 MB and 50,000 rows per run. Duplicate slots or a changed payload under an existing run ID are rejected. Replaying the same run does not increase totals.
- Vector Memory uses full and selected pattern durations. RA Advisor uses modeled repair costs. Retest sums the per-event estimates, converts seconds to nanoseconds and checks the result against the reported batch totals. These independent comparisons are never silently added together.
- No test duration is inferred from HTTP latency, pattern count, training time, or fixed ROI assumptions such as Shmoo's 82.8% sampling assumption. A tool without a timing pair can still supply stored results and contribute when a tester CSV provides a pair.

## Read interfaces and checks

The read-only MCP tools are `ate_catalog`, `ate_agent_results` and `ate_test_time` (plus `dataset_id`/`filename` file inspection via `ate_catalog` and `get_results`). The hub exposes the same data through `GET /api/evidence/agents`, `/datasets/{agent}`, `/runs/{agent}`, `/files/{dataset_id}`, `/inspect`, and `/tto` under the `/api/evidence` prefix. The TTO importer uses `POST /api/evidence/tto`. The local frontend proxy forwards desktop authentication. Raw files are served as downloads.

### Inspecting the database via CLI

- Full summary of all tables, wafers, indexed datasets, latest captured agent executions, and TTO timing comparisons:
  ```powershell
  python -m packages.verilumen_db.cli status
  python -m packages.verilumen_db.cli status --agent shmoo
  ```
- Re-scan and checksum-verify bundled agent datasets:
  ```powershell
  python -m packages.verilumen_db.catalog
  ```
- Take a WAL-safe hot SQLite backup before demos or migrations:
  ```powershell
  python -m packages.verilumen_db.cli backup
  ```
- Query `verilumen_ate.db` directly in Python (`sqlite3` shell or built-in module):
  ```powershell
  python -c "import sqlite3; c=sqlite3.connect('verilumen_ate.db'); print(c.execute('SELECT agent, count(*) FROM ate_executions GROUP BY agent').fetchall())"
  python -c "import sqlite3; c=sqlite3.connect('verilumen_ate.db'); print(c.execute('SELECT agent, origin, role, count(*) FROM ate_datasets GROUP BY agent, origin, role').fetchall())"
  python -c "import sqlite3; c=sqlite3.connect('verilumen_ate.db'); print(c.execute('SELECT id, kind, label FROM ate_comparisons ORDER BY created_at DESC').fetchall())"
  ```

Run `python -B tests_agent_ledger.py` and `python -B tests_copilot_security.py` as separate processes for isolated SQLite checks. To deliberately run bundled examples and persist their results, use `python -B scripts/load_agent_examples.py` in a development installation. Append agent IDs to select individual examples. This invokes real agent code and can generate local files or train the RA model. There is no requirement to run examples for production.
