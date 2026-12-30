# Verilumen ATE delivery checklist

## P0 and P1 local verification

From the repository root, using the suite Python environment, run

```powershell
python -B scripts/check_ate_fixtures.py
python -B scripts/check_ate_guides.py
```

The fixture check creates an in-memory SQLite database. Its twelve synthetic serial pairs exercise the measured import branch, including duplicate replay. They must total 300 ms baseline and 121.5 ms optimized. Demo comparisons stay separate. The PostgreSQL check only compiles tables and indexes. Before sign-off, run the same reconciliation, rollback, duplicate and concurrent-import tests in a disposable PostgreSQL database. Reconcile a measured export with independently supplied run, lot, wafer, attempt count and totals later. Parallel or overlapping intervals require tester wall-clock evidence before summation.

The 11 guides live only in the local ignored directory packages/verilumen_copilot/private_docs. A new checkout needs a separate approved archive. Use the following commands with the actual path to the Drive ZIP.

```powershell
python -B -m packages.verilumen_copilot.retrieval --archive "C:\path\to\guides.zip"
python -B scripts/check_ate_guides.py
```

The import updates recognized names and preserves previously installed guides. The registry and guide checks must be updated for new subjects or renamed files. Restart the suite after code changes. The hub syncs bundled datasets in the background. Keep the new MBIST and DC demo records separate from serial imports.

Smoke-test local Copilot with "What is BIRA in RA Advisor?", "Compare Shmoo and Fmax search" and "Latest stored test time for DC parametric". Check the cited section against the installed Markdown, and the last result against the selected database run. IDDQ has no reference guide yet. A local reference excerpt can be returned when generation times out or citations fail. Never count excerpts as successful inference.

Before claiming latency gains, benchmark the previous and new versions on the same machine, model, data and prompt set. Measure cold start, warm p50/p95, valid generation rate, timeouts, fallback rate, citation correctness and peak memory separately. Include scoped numeric queries, glossary questions, comparisons, injection attempts and absent evidence. Keep logs limited to case IDs, timings and outcomes.

## P2 proposed fine-tuning pilot

1. Build a baseline with RAG enabled first. Label errors as retrieval, missing evidence, unit mismatch, reasoning, formatting or refusal. Resolve missing documents and wrong reads upstream.
2. Confirm training rights for the base model and all examples. Prepare an initial 200 to 500 reviewed cases as a pilot target. Use sanitized or synthetic questions, retrieved passages or structured tool outputs, desired answers and allowed citations. No raw chats, credentials or confidential tester files. Keep operational measurements in the database.
3. Hold out at least 50 additional independent cases. Split by question family, source run and device to avoid near duplicates. Cover cross-agent cases, unknown IDDQ documentation, stale evidence, Vmin versus frequency, demo versus measured time and adversarial instructions.
4. Pin the model revision, tokenizer, chat template, dataset hash and evaluation harness. Start with a small LoRA or 4-bit QLoRA adapter on an approved GPU. For a small model, try a 16 GB GPU first and measure memory with a short sequence and batch size one. Use Colab only with approval for the data. Keep the GTX 1650 laptop for inference and acceptance tests.
5. Compare the adapter with the untuned baseline on the same held-out set. Require exact numerical and unit fidelity on critical cases, no secret disclosure, correct refusals and fewer verified errors at acceptable latency. Test the exported model again on the target laptop. Keep the previous model and a rollback mechanism. Stop if tuning does not justify distribution cost.

## P3 proposed external access and installation

1. Choose the first supported clients, public or private network, service owner and identity provider. Prefer a private staging deployment. Separate external MCP access from desktop administration. Keep Ollama, database and individual agent ports private.
2. Stand up an HTTPS Streamable HTTP MCP endpoint behind a gateway. Configure protected-resource metadata, OAuth 2.1, audience and issuer validation, expiry, approved origins and scoped tool permissions. Use server-side authorization for each dataset and lot. Disable document access externally until sharing is approved.
3. Start with read-only grants. Analysts read permitted runs, operators may later submit approved analyses, administrators manage access. Use separate database service identities. Log request ID, principal, tool, duration and outcome without raw prompts, credentials or file contents.
4. Test two clients against staging. Verify denial for wrong scope, wrong tenant and expired credentials, plus concurrent calls and overload. Assign an incident owner. Rehearse disabling the endpoint, revoking tokens, preserving redacted evidence and rolling back before release.
5. Ship the signed ATE installer separately. Detect Ollama and existing models first. Obtain consent before downloading a missing runtime or model, show expected size, check available space, verify the artifact and run a local readiness check. Offer a separately licensed offline bundle for isolated sites. Test clean install, interrupted download, upgrade, downgrade and uninstall without removing user-owned models.

## References

- [PEFT quantization](https://huggingface.co/docs/peft/en/developer_guides/quantization)
- [MCP transports](https://modelcontextprotocol.io/specification/latest/basic/transports)
- [MCP authorization](https://modelcontextprotocol.io/specification/latest/basic/authorization)
- [Ollama on Windows](https://docs.ollama.com/windows)
