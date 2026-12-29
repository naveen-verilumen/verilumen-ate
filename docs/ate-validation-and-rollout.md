# Verilumen ATE validation and rollout plan

Reviewed on 29 December 2026 in the 1.1.7 main working tree. These steps assume a trusted single-user Windows workstation. Keep the hub, companion services, Ollama and the Next.js proxy on loopback. The current app has no multi-user security boundary.

## Check the local installation

Run from the project root in PowerShell. Keep the suite launcher open and use another window for checks.

```powershell
Set-Location C:\Users\navee\ate-app-main
python -B run_suite.py
```

```powershell
Set-Location C:\Users\navee\ate-app-main
python -B -m packages.verilumen_db.cli status
python -B -m packages.verilumen_db.cli status --agent retest
$base = "http://127.0.0.1:3000/api"
Invoke-RestMethod "$base/ready"
Invoke-RestMethod "$base/mcp/local-model"
Invoke-RestMethod "$base/evidence/agents" | Format-Table agent,inputs,outputs,runs,origin
(Invoke-RestMethod "$base/evidence/runs/yield?lot_id=L001&wafer_id=W01").outputs
(Invoke-RestMethod "$base/evidence/tto?wafer_id=W004").totals
(Invoke-RestMethod "$base/mcp/metrics").counts | Format-Table
```

The commands use the local Next.js proxy. The launcher shares an ephemeral header token with the hub and proxy. A direct protected call on port 8000 needs the matching X-Verilumen-Auth header. Health and readiness are public. For manual starts, set VERILUMEN_AUTH_TOKEN to the same freshly generated, high-entropy value for the hub and Next.js. Keep it out of URLs, command history, browser storage and source control. A blank token denies protected reads. The packaged desktop has its own database and launcher.

The local proxy is a trusted client. Local programs can call it, so the header token alone does not authenticate a person. The legacy login is a viewer profile and issues no user credential. The heartbeat WebSocket sends connection status only. Direct companion ports have their own controls and have not been certified for exposure.

## What the data supports

| Check | Result on this development database |
| --- | --- |
| File inventory | 444 dataset registrations and 351 distinct stored artifacts |
| Captures | 36 result snapshots across ten agents, including 32 marked demo |
| Yield demo | Five lots, 25 lot/wafer groups, 2,500 valid production first attempts and 2,249 passes |
| L001 / W01 | 100 first attempts and 94 passes. Use both identifiers because wafer numbers repeat. |
| Retest demo | Five wafers and 200 events. Baseline 7,125.098512803 s and recommended 4,740.177734255 s. No lot ID supplied. |
| W004 | 39 retest events and estimated savings of 510.01604895 s |
| TTO | Six demo comparisons, three estimates and zero measured comparisons |
| Dashboard scenario | 3,750 ms baseline, 2,590 ms remaining and 1,160 ms saved. Fmax alone saves 300 of 470 ms. |
| Continuity | 192 failed, 71 expected and a limit of 97. Site counts conflict with the block total, so no site or probe-card diagnosis is supported. |

The verification scope is limited to existing artifacts and isolated fixtures. The other eight agents supply run-level results when their records lack verified scope. New captures preserve explicit, consistent IDs. Missing relationships stay unknown. A wafer query must never fall back to a global run. Some older runs lack input links. Do not assign them a current file based on a similar filename.

The test-time chart uses the temporary demo scenario. See Settings → Database & Runs → Recorded runs for comparisons. Actual cumulative time requires one non-overlapping tester export with baseline and optimized values per run, unit, attempt and block. Never add independent estimates, network latency or parallel-site durations as if they form one serial test. Source labels are supplied by the importer and are not a metrology certification.

## Repeatable validation

```powershell
python -B tests_agent_ledger.py
python -B tests_copilot_security.py
python -B tests_ate_integrity.py
Set-Location tools\ate_frontend
node node_modules/typescript/bin/tsc --noEmit --incremental false
node node_modules/next/dist/bin/next build
```

Run each Python test suite in a separate process. All use disposable SQLite. The existing example loader writes demo runs and is unnecessary for these checks. Use the online SQLite backup before migrating. For an existing 1.1.7 ledger, the following additive step creates missing tables and indexes proven subsets. Repeating it leaves existing subset keys intact.

```powershell
python -B -m packages.verilumen_db.cli backup
python -B -m packages.verilumen_db.scopes
```

The backup and database contain raw files. Protect both with Windows user-only permissions and approved encrypted storage. Do not share them in Git or send them for training. Audit logs omit prompts, answers, arguments, tokens and file bodies. The application retains uploaded files and analysis inputs separately from chat. Log redaction does not sanitize the original files. Server access logs and third-party companion logs require a separate retention review.

## Smoke tests for the demo

| Ask Copilot | What to verify |
| --- | --- |
| Why is Vmin 1.45 GHz? | It distinguishes frequency from the demo voltage setting of 0.85 V. |
| What failed on the TTO dashboard? | The demo reports Continuity. |
| Show retest time saved on W004 | It uses 39 pairs and leaves the lot unspecified. |
| Show yield L001 W01 | It reads the 94 passes from 100 attempts. |
| Show measured TTO | It reports missing evidence until a measured pair has been imported. |
| How many rows in Normal_Shmoo_Dataset_500.csv? | The bundled version has 500 rows, 275 PASS and 225 FAIL. |

These expectations describe the checked database snapshot. They should change when you select a different run or import new data. For conflicting file versions, attach the intended one. The legacy WFR-9082 seed contains stale first-pass yield and no first-attempt history, so its FPY is unavailable.

## Monitoring today

- Review the hub process counters for denied requests, unknown tools, blocked and unverified answers, unavailable inference and HTTP errors. They reset on restart. Tool calls and HTTP requests are different layers, so do not add their counts together.
- Under run_suite.py, inspect .suite_logs/hub-audit.jsonl for operation, outcome and elapsed milliseconds. Rotation retains three previous files. Standalone MCP emits metadata to stderr and can use VERILUMEN_AUDIT_DIR for a rotating file. The metrics endpoint covers its own process only.
- The hub starts a local Ollama service when needed, discovers installed chat models and requests a background preload. Set VERILUMEN_OLLAMA_PRELOAD=0 to reduce memory pressure. Models are not downloaded automatically. Service availability and loaded weights are different states. A selected demo block explanation that takes longer than 12 seconds returns the labeled inspector fields. Other model requests can take much longer during cold starts.
- CSV summaries cover the entire stream, with up to 100 inspected columns and numeric summaries for up to 32. Only explicit PASS/FAIL values enter the pass rate. Logs count matching lines, not unique failed devices. STIL and WGL inspection recognizes declarations and vector statements without expanding loops, vendor syntax or includes. Use a representative vendor WGL export before claiming compatibility. The upload limit is 64 MiB. Existing larger files use a temporary spool and checksum verification. Lines over 1 MiB or invalid CSV can be rejected.
- Treat LLM output as advisory. The model cannot execute SQL or choose tools in Copilot. Unit and citation checks reduce unsupported numbers but cannot prove every explanation or relationship. Use direct database results for acceptance decisions. Online mode can send user-entered text and permitted guide/demo context. Do not type customer data into online prompts.

## Planned work in priority order

### 1. Prove production data integrity

1. Obtain a known tester export with serial and parallel segments, specification units, stable IDs, expected per-die duration and first-attempt flags. Reconcile row counts, totals, repeats and retest decisions independently with the test engineer.
2. For each agent, document its input IDs, output IDs, version, timing ownership and whether numbers are measured, estimated or simulated. Add per-agent integration fixtures, including partial, conflicting and failed runs. Keep unknown scope out of joins.
3. Test the same corpus on an isolated PostgreSQL database using asyncpg and certificate-verified TLS. Test concurrent writers, duplicate imports, failed transactions, restore and SQLite-to-PostgreSQL parity. Retain a tested rollback before any cutover.
4. Replace the remaining seed-only business data with approved sources or clearly label its origin. Establish an owner for file retention, quarantine, deletion, audit export and encrypted backups.

### 2. Incident response, least privilege and RBAC proposal

No roles, user sign-in system or incident automation are deployed by this plan.

| Proposed principal | Allowed access | Explicit boundary |
| --- | --- | --- |
| Viewer | Read assigned aggregate results | No raw files or mutations |
| Test engineer | Import data and run analysis for assigned projects | Cannot approve own limit changes |
| Process approver | Review and authorize documented changes | Cannot administer identity or audit storage |
| Security operator | Review audit events and revoke sessions | No default access to die-level files |
| Agent service | Read assigned artifacts and append its own runs | No schema administration or writes to other agents |
| Copilot service | Read curated views for the current user | No arbitrary SQL, shell, source paths or write tools |

Enforce authorization at the server and tool boundary for every operation, including raw downloads, exports, WebSockets and direct agent ports. Derive scope from verified identity. Use a separate migration account and deny unassigned projects. Test cross-project denial and access revocation before enabling shared use.

For an unexpected export, suspected injection, leaked key or inconsistent tester result, the security operator should isolate the affected route, preserve redacted logs and hashes, revoke the affected credential and notify the project owner. The test lead should suspend decisions using suspect runs. Restore a verified snapshot in isolation, reconcile data, rerun denial tests and obtain approval before reopening. Record timeline, impact and remediation. Rehearse with a simulated incident before deployment.

### 3. RAG, evaluation and fine-tuning proposal

- Ingest approved, versioned ATE documents only after access labels and owners are known. Keep retrieved text separate from instructions. Cite page and revision for explanations. Fetch numeric answers from scoped tool results, never from a similar document.
- Freeze a held-out benchmark covering each agent, multi-agent comparisons, units, conflicting scopes, attachments, unanswered queries, prompt injection and sensitive data. Split by lot and source document. Measure exact numeric and unit accuracy, source accuracy, false rejections, unrelated answers, disclosure failures, cold and warm p50/p95 latency, RAM and VRAM.
- Proposed release gates require correct scope and units on every critical numeric case and zero unauthorized reads on the security fixtures. Set latency targets after measuring this GTX 1650 workstation. Run the same cases before and after any model or prompt change.
- Try retrieval and context reduction first. Consider LoRA only for persistent domain-language or routing errors. Train on approved de-identified examples using an authorized GPU environment. Never upload proprietary tester records to a personal notebook. Keep an independently tested baseline and rollback artifact.

### 4. External MCP and local distribution proposal

- Retain local stdio for desktop clients. For remote tools, design a dedicated HTTPS Streamable HTTP MCP gateway with per-client authorization, audience-bound tokens, narrow tool scopes, origin checks, rate limits, revocation and audit correlation. Keep the hub, raw file endpoints, Ollama and database private. Do not publish the Next.js proxy or tunnel local service ports.
- Ship a small signed application installer with a separate optional local runtime/model setup. Discover an existing Ollama installation first. Show model version, license, disk requirement and expected memory use before any download. Verify signed manifests and hashes. Offer a separate approved offline model pack and test install, update, uninstall and rollback on a clean Windows machine.

## Design references

- [NIST SP 800-61 Rev. 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final)
- [OWASP SQL injection prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html)
- [OWASP prompt injection prevention](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)
- [MCP authorization](https://modelcontextprotocol.io/specification/latest/basic/authorization)
