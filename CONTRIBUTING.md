# Contributing to Verilumen ATE Intelligence

Welcome! Every code change in this repository follows structured SDLC, security, and UI consistency standards so our multi-agent platform stays reliable and maintainable.

Before writing code, read the full guides:
- **New Engineers:** [`docs/ONBOARDING_HANDBOOK.md`](docs/ONBOARDING_HANDBOOK.md)
- **DevOps / Maintainers:** [`docs/MASTER_DEVOPS_GUIDE.md`](docs/MASTER_DEVOPS_GUIDE.md)
- **Module Ownership & Ports:** [`docs/sdlc/ownership.md`](docs/sdlc/ownership.md), [`docs/sdlc/port-registry.md`](docs/sdlc/port-registry.md)

---

## Quick Rules Checklist

1. **Never push directly to `main`.** Always branch from up-to-date `main`:
   - `feat/<area>-<short-slug>` (new feature)
   - `fix/<area>-<short-slug>` (bug fix)
   - `docs/<short-slug>` (documentation)
   - `chore/<short-slug>` (tooling / maintenance)
2. **Enable local Git hooks once after cloning:**
   ```bash
   git config core.hooksPath .githooks
   ```
3. **Follow Conventional Commits:**
   `<type>(<scope>): <imperative summary>` (e.g., `feat(yield): add dark wafer tooltip`).
4. **Keep the Frontend Stack & UI Strictly Standardized:**
   - Do **not** alter pinned versions (`vite 6.4.6`, `react 19.2.8`, `tailwindcss 4.3.5`, `lucide-react 1.31.0`, `typescript 5.9.3`, `recharts 3.11.2`, `vitest 3.2.7`).
   - Do **not** import external CDN fonts (Google Fonts, etc.). Always use `@verilumen/ui` tokens & offline fonts (`#05080e` Deep Silicon Dark).
5. **Security & Secrets:**
   - Never commit `.env`, `mcp_config.json`, `*.db`, real API keys, or customer silicon files.
   - Never bind services to `0.0.0.0` by default or set `allow_origins=["*"]`.
6. **Verify Before Opening a PR:**
   - Run `python scripts/pre_push_check.py`.
   - Run `npx tsc --noEmit`, `npx vitest run` (if tests exist), and `npm run build` in every modified frontend.
   - Confirm `/health` and your agent tab work inside `http://127.0.0.1:3000` via `python run_suite.py`.
