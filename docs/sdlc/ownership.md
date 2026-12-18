# Module Ownership & Review Responsibilities

This document complements [`.github/CODEOWNERS`](../../.github/CODEOWNERS) and defines who owns architecture, approvals, database security, and releases across **Verilumen ATE Intelligence**.

---

## 1. Roles

| Role | GitHub Handle | Core Responsibilities |
|------|---------------|-----------------------|
| **Lead DevOps / Release Engineer** | `@naveen-verilumen` | Owns `main`, branch rulesets, `CODEOWNERS`, CI/CD pipelines, secret hygiene, `verilumen_db` schema & production TLS/backups, desktop NSIS builds, `@verilumen/ui` design tokens, and final PR merges. |
| **Frontend / Design System Owner** | `@naveen-verilumen` *(assign delegate as team grows)* | Maintains Next.js `tools/ate_frontend` and `packages/verilumen_ui` (`#05080e` Deep Silicon Dark, Vite `6.4.6`, React `19.2.8`, Tailwind `4.3.5`). Blocks CDN font links or drifted Vite/Tailwind versions. |
| **Agent Owners (Per Service)** | Assigned per agent folder in `CODEOWNERS` | Own domain ML logic, agent FastAPI/Express/Flask endpoints, unit tests, and agent UI components inside their service directory. |

---

## 2. Canonical Directory Map (Legacy Folder Paths Preserved)

> **Important:** Some legacy folder names contain historical spellings or nested paths (`Yeild-Adivisor/`, `log analyzer/log analyzer/`). Do **not** rename them ad-hoc — `run_suite.py`, `desktop/scripts/build-windows.ps1`, and CI matrix jobs depend on these paths until a scheduled major refactor.

| Area | Canonical Path | Owner Scope |
|------|---------------|-------------|
| Hub Dashboard & Telemetry API | `tools/ate_frontend/` | DevOps + Frontend Owner |
| Shared Design System & Offline Fonts | `packages/verilumen_ui/` | DevOps + Frontend Owner |
| Relational DB Core & CLI | `packages/verilumen_db/`, `packages/migrations/` | **DevOps / DB Owner only** |
| SPA Static Mount Middleware | `packages/verilumen_spa/` | DevOps |
| Unified Supervisor & MCP Hub | `run_suite.py`, `unified_backend.py`, `mcp_*.py`, `verilumen_secrets.py` | DevOps |
| Desktop Electron / NSIS Installer | `desktop/`, `build_release.ps1` | DevOps |
| DTL Agent | `tools/dtl/` | DTL Owner + DevOps (deps/CI) |
| RA Advisor | `tools/ra_advisor/` | RA Owner + DevOps (deps/CI) |
| Retest Reduction AI | `tools/retest_reduction/` | Retest Owner + DevOps |
| Yield Improvement Advisor | `Yeild-Adivisor/Yeild-Adivisor-main/` | Yield Owner + DevOps |
| Adaptive Scan Log Analyzer | `log analyzer/log analyzer/adaptive_scan_agent/` | Log Analyzer Owner + DevOps (`app.py`, `vite.config.ts`) |
| M-BIST Shmoo ML | `tools/shmoo_ml/` | Shmoo Owner |
| STIL Test-Setup Optimizer | `still/still/` | STIL Owner |
| STIL File Prioritization | `tools/stil_prioritization/` | STIL Prioritization Owner + DevOps (deps/CI) |
| Test Time & Vector Memory Opt | `tools/test_time_opt/` | TTO Owner |
| V93000 Load Board Configurator | `tools/load_board_configurator/` | Load Board Owner + DevOps (deps/CI) |

---

## 3. Escalation & Dual-Approval Rules

Changes to any of the following **must** receive explicit review and approval from the **Lead DevOps Engineer**:

1. `packages/verilumen_db/**` or `packages/migrations/**` (any table, pragma, seed guard, or connection setting).
2. `packages/verilumen_ui/**` or shared `package.json` dependency versions (`vite`, `react`, `tailwindcss`, `lucide-react`, `typescript`, `recharts`, `vitest`).
3. Host bindings, CORS allowlists, `VERILUMEN_AUTH_TOKEN`, `verilumen_secrets.py`, `.github/**`, or `.githooks/**`.
4. Version bumps (`desktop/package.json`, `version.json`, `tools/ate_frontend/src/version.json`) and Git release tags (`v*.*.*`).

---

## 4. Onboarding a New Team Member

When a new engineer joins:
1. Invite their GitHub account to the organization/repo with **Write** access (never **Admin** or **Maintain** for junior/contributor accounts).
2. Map their GitHub handle in [`.github/CODEOWNERS`](../../.github/CODEOWNERS) next to their assigned agent directory.
3. Have them follow [`docs/ONBOARDING_HANDBOOK.md`](../ONBOARDING_HANDBOOK.md) and enable hooks (`git config core.hooksPath .githooks`).
