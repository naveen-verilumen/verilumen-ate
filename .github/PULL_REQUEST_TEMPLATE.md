## Summary
<!-- What & why (1–3 bullets). Link the Issue (e.g., Closes #12). -->

## Area
- [ ] Shmoo ML (`tools/shmoo_ml`)
- [ ] DTL (`tools/dtl`)
- [ ] Retest AI (`tools/retest_reduction`)
- [ ] Yield Advisor (`Yeild-Adivisor`)
- [ ] Log Analyzer (`log analyzer`)
- [ ] RA Advisor (`tools/ra_advisor`)
- [ ] STIL Setup (`still`)
- [ ] STIL Prioritization (`tools/stil_prioritization`)
- [ ] Test Time Opt (`tools/test_time_opt`)
- [ ] Load Board Configurator (`tools/load_board_configurator`)
- [ ] Hub / ATE Frontend / Design System (`tools/ate_frontend`, `packages/verilumen_ui`)
- [ ] DevOps / DB / Security / Docs (`packages/verilumen_db`, `.github`, `docs`)

## Checklist
- [ ] Follows Conventional Commits (`feat(...)`, `fix(...)`, `docs(...)`, etc.)
- [ ] Ran `python scripts/pre_push_check.py` cleanly (version sync, secrets, frontend version lock)
- [ ] UI changes use shared tokens & local offline fonts from `@verilumen/ui` (`#05080e` Deep Silicon Dark, no external CDN fonts)
- [ ] Did not downgrade/drift `vite` (`6.4.6`), `react` (`19.2.8`), or `tailwindcss` (`4.3.5`)
- [ ] No secrets, `.env`, customer silicon data, or `verilumen_ate.db` committed
- [ ] No wildcard `allow_origins=["*"]` or unguarded `0.0.0.0` defaults introduced
- [ ] Port registry (`docs/sdlc/port-registry.md`) & DB docs (`packages/verilumen_db/README.md`) updated if schema/ports changed
- [ ] Ran `tsc --noEmit`, `vitest run`, and `npm run build` for every touched frontend
- [ ] Self-review done; DevOps / `CODEOWNER` notified

## Test plan
- [ ] Automated tests & build (`tsc`, `vitest`, `vite build`, `pre_push_check.py`): ...
- [ ] Live local smoke (`python run_suite.py` / `http://127.0.0.1:3000`): ...
