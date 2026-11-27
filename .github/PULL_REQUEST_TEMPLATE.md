## Summary
<!-- What & why (1–3 bullets). Link the Issue. -->

## Area
- [ ] Shmoo ML
- [ ] Yield
- [ ] Retest / STIL
- [ ] ATE Frontend / backend
- [ ] MCP / Copilot / Test-time
- [ ] DevOps / orchestration / DB
- [ ] Docs only

## Checklist
- [ ] No secrets committed (`.env`, API keys, customer data)
- [ ] Port registry updated if a new port was claimed
- [ ] `/health` still works for touched services
- [ ] Did not break `run_suite.py` startup for unrelated agents
- [ ] DB schema changes documented (`packages/verilumen_db/README.md`)
- [ ] Demo / template mode still works if Copilot touched
- [ ] Self-review done; CODEOWNER notified

## Test plan
- [ ] Local smoke: …
- [ ] Screenshots / curl health output (optional)
