# VERILUMEN ATE Intelligence — Master DevOps & Engineering Leadership Playbook

**Audience:** Lead DevOps Engineer / Project Owner (`@naveen-verilumen`)  
**Repository:** `https://github.com/naveen-verilumen/verilumen-ate.git`  
**Canonical Release Baseline:** `v1.1.3` (`desktop/package.json`)  
**Companion Onboarding Doc (for joining engineers):** [`docs/ONBOARDING_HANDBOOK.md`](ONBOARDING_HANDBOOK.md)

This playbook gives you complete operational, architectural, Git/GitHub, CI/CD, database, security, and team-leadership control over the **VERILUMEN ATE Intelligence** platform, structured like an MNC engineering organization.

---

## Table of Contents
1. [Platform Architecture & Service Map](#1-platform-architecture--service-map)
2. [Standardized Technology Stack (Zero Drift Rule)](#2-standardized-technology-stack-zero-drift-rule)
3. [Complete Git & GitHub Control Setup](#3-complete-git--github-control-setup)
4. [MNC Software Development Lifecycle (SDLC) & Branching](#4-mnc-software-development-lifecycle-sdlc--branching)
5. [Code Review Mastery — What to Check on Every PR](#5-code-review-mastery--what-to-check-on-every-pr)
6. [Database Administration & Security (`verilumen_db`)](#6-database-administration--security-verilumen_db)
7. [Application, Port & Secret Security](#7-application-port--secret-security)
8. [Automated CI/CD & Desktop Release Pipeline](#8-automated-cicd--desktop-release-pipeline)
9. [Day-to-Day Team Management & Task Delegation](#9-day-to-day-team-management--task-delegation)
10. [Incident Response & Recovery Runbooks](#10-incident-response--recovery-runbooks)

---

## 1. Platform Architecture & Service Map

Verilumen ATE is a **multi-agent semiconductor test & yield analytics monorepo** composed of:
1. **Central Control Plane & Hub (`tools/ate_frontend` + `unified_backend.py`)**:
   - **Next.js Shell (`:3000`)**: `tools/ate_frontend/` (`DashboardShell.tsx`, `AgentWorkspace.tsx`, `OptimizationKpiCard.tsx`). Renders Deep Silicon Dark telemetry overview, Test Time (`TTO`) workspace, and embeds all 8 domain agent UIs via controlled `<iframe>` panels.
   - **Hub & Supervisor API (`:8000`)**: `unified_backend.py` wraps `tools/ate_frontend/ate_backend.py` (`FastAPI` + async SQLAlchemy DB core + WebSocket `/ws/test-floor` + Copilot/MCP supervisor). When launched via `python run_suite.py` (`VERILUMEN_UNIFIED=1`), one Python supervisor starts and health-monitors all companion agents and auto-restarts crashed companions every 5 seconds.
   - **MCP Tooling Layer**: `mcp_server.py`, `mcp_router.py`, `mcp_schemas.py`, `mcp_prompts.py`, `mcp_jobs.py` (orchestrated by `test_mcp.py` and `scripts/smoke_unified_mcp.py`).
2. **Shared Internal Packages (`packages/`)**:
   - [`packages/verilumen_ui/`](../packages/verilumen_ui/README.md): **Canonical UI Design System** (`@verilumen/ui`) holding Deep Silicon CSS tokens (`theme.css`), Tailwind v4 `@theme` layer (`tailwind.css`), Recharts/Plotly palettes (`chartTheme.ts`), and 10 offline self-hosted `.woff2` fonts (`Space Grotesk`, `IBM Plex Sans`, `JetBrains Mono`).
   - [`packages/verilumen_db/`](../packages/verilumen_db/README.md): Dual-mode SQLAlchemy 2.0 async core (local SQLite 3.45+ WAL vs cloud PostgreSQL 16 + `asyncpg`).
   - [`packages/verilumen_spa/`](../packages/verilumen_spa/mount.py): Shared FastAPI SPA mount + CSP iframe embedding helper (`frame-ancestors`).
   - [`packages/migrations/`](../packages/migrations/001_init_schema.sql): Baseline SQL DDL snapshot.
3. **Eight Supervised Domain Agents**:
   See [`docs/sdlc/port-registry.md`](sdlc/port-registry.md) for the authoritative port table (`8001`–`8008`, plus dev Vite ports `5173`–`5178`).
4. **Windows Offline Installer Pipeline (`desktop/`, `build_release.ps1`)**:
   - Bundles portable `Python 3.11.9` + `Node 20.18.3` + built Next.js `.next/standalone` + built Vite `dist/` bundles + demo datasets into an Electron/NSIS installer (`desktop/dist/Verilumen-ATE-Setup-<version>.exe`) with delta `.blockmap` + `latest.yml`.

### Legacy Path Discipline (Do Not Rename Ad-Hoc)
Three legacy names exist in the tree (`Yeild-Adivisor/`, `log analyzer/log analyzer/adaptive_scan_agent/`, and deprecated compatibility shim `unified_backend_draft.py`). Multiple scripts (`run_suite.py`, `desktop/scripts/build-windows.ps1`, `.github/workflows/ci.yml`, `scripts/pre_push_check.py`) reference these exact paths. Keep them stable until a dedicated, scheduled major-version migration.

---

## 2. Standardized Technology Stack (Zero Drift Rule)

Previously, agent frontends mixed Vite 5/6/8.2, React 18/19, Tailwind v3/v4, HeadlessUI/Heroicons vs Lucide, and external Google Fonts CDN links. That fragmentation is eliminated and enforced in Git (`scripts/pre_push_check.py` + `.github/workflows/ci.yml`):

| Component | Locked Version / Standard | Where Enforced |
|-----------|---------------------------|----------------|
| **Python (Release / CI Runtime)** | `3.11.9` (`3.11` in CI) | `.github/workflows/ci.yml`, `desktop/scripts/build-windows.ps1` |
| **Node.js (Release / CI Runtime)** | `20.18.3` (`20.18.3` in CI) | `.github/workflows/ci.yml`, `desktop/scripts/build-windows.ps1` |
| **Central Hub UI (`tools/ate_frontend`)** | `next ^15.5.7` (`15.5.7`), `react 19.2.8` | `tools/ate_frontend/package.json` |
| **All 6 Vite Agent SPAs** | **Exact pins (no `^` caret drift):** `vite 6.4.6`, `@vitejs/plugin-react 4.7.0`, `react 19.2.8`, `react-dom 19.2.8`, `react-is 19.2.8`, `tailwindcss 4.3.5`, `@tailwindcss/vite 4.3.5`, `lucide-react 1.31.0`, `recharts 3.11.2`, `clsx 2.1.1`, `typescript 5.9.3`, `vitest 3.2.7` | Checked automatically by `scripts/pre_push_check.py` on every push and PR |
| **Legacy HTML UIs (`shmoo_ml`, `still`)** | Served offline `@verilumen/ui` CSS tokens + `.woff2` fonts via `/vl-ui/` route | `tools/shmoo_ml/src/app.py`, `still/still/dashboard/server.py` |
| **Design Language** | `#05080e` canvas, `#0c121b` panel, `#08101a` deep surface, `#1a2433` borders, `#6bc1f2` cyan / `#6ee7a8` green / `#f2b155` amber / `#f0667a` red, local `Space Grotesk` + `IBM Plex Sans` + `JetBrains Mono` | `packages/verilumen_ui/theme.css`, `tailwind.css`, `fonts.css` |

> **Why Vite `6.4.6` instead of `8.2.x`?** Vite 8 requires Node `>=20.19` / `22.12+` and conflicts with our pinned offline installer runtime `Node 20.18.3`. Do **not** let any developer bump Vite or React without coordinating an installer Node upgrade first.

---

## 3. Complete Git & GitHub Control Setup

Follow [`docs/sdlc/github-setup.md`](sdlc/github-setup.md) step-by-step on `github.com/naveen-verilumen/verilumen-ate` to guarantee **zero unreviewed code ever reaches `main`**:

1. **Permission Hygiene:**
   - Assign joining engineers **Write** access (can create branches and open PRs, **cannot** modify settings or force-push protected branches).
   - Keep **Admin** exclusively for you (`@naveen-verilumen`).
2. **Branch Ruleset (`protect-main` on `main`):**
   - Block deletions & force-pushes.
   - Require linear history + set PR merge button to **Squash and merge** only.
   - Require Pull Request (`>= 1` approval, dismiss stale approvals on new commits, require review from Code Owners via `.github/CODEOWNERS`, require all review comments resolved).
   - Require all 9 CI status checks from `.github/workflows/ci.yml` to pass before merging (`Hygiene, Secrets & Python Checks`, `ATE Frontend (TypeScript + Build)`, all 6 `Agent SPA Build — <name>` jobs, `Express API Syntax Check`), with "Require branches to be up to date before merging" enabled.
3. **Tag Protection (`v*.*.*`):**
   - Only Repository Admin may create/push `v*.*.*` tags, preventing accidental production releases.
4. **GitHub Code Security:**
   - Enable **Dependabot alerts**, **Secret scanning**, and **Push protection** in GitHub Settings → Code security.
5. **Local Git Hook Enforcement:**
   - Every developer clone runs `git config core.hooksPath .githooks`, activating:
     - `.githooks/commit-msg` (blocks malformed non-Conventional commit messages)
     - `.githooks/pre-push` (runs `python scripts/pre_push_check.py`)

### Essential Daily Git Admin Commands

```powershell
# 1. Always verify clean status and hooks before cutting a branch or release
git status
git config --get core.hooksPath   # must print: .githooks

# 2. Inspect a teammate's PR branch safely in a separate worktree (doesn't touch your checkout!)
git fetch origin
git worktree add ../review-pr-42 origin/feat/yield-pareto-filter
cd ../review-pr-42
python scripts/pre_push_check.py
# ...review, build, or run locally...
cd C:\Users\navee\ate-app-main
git worktree remove ../review-pr-42

# 3. Inspect every file changed between main and any feature branch
git diff --stat origin/main...origin/feat/yield-pareto-filter
git log origin/main..origin/feat/yield-pareto-filter --oneline
```

---

## 4. MNC Software Development Lifecycle (SDLC) & Branching

Every change moves through **6 formal gates**:

```
GitHub Issue ─▶ Feature/Fix Branch ─▶ Local Hooks (commit-msg + pre-push)
      ─▶ Draft/Open PR ─▶ Automated CI Matrix ─▶ CODEOWNER Review ─▶ Squash Merge to main ─▶ CHANGELOG + vX.Y.Z Tag
```

### Branch Naming Standard
- `feat/<area>-<short-slug>` — new feature (`feat/dtl-guardband-export`)
- `fix/<area>-<short-slug>` — defect fix (`fix/stil-auto-analyze`)
- `sec/<short-slug>` — security / DB hardening (`sec/cors-loopback-lockdown`)
- `docs/<short-slug>` — docs-only updates (`docs/fresher-onboarding`)
- `chore/<short-slug>` — CI, dependencies, tooling (`chore/ci-node-cache`)
- `hotfix/<issue>-<slug>` — urgent production patch branched directly off `main`

### Commit Standard (Conventional Commits — Enforced by `.githooks/commit-msg`)
Format: `<type>(<scope>): <imperative summary>`  
Types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert` (add `!` before `:` for breaking changes).

### Changelog Discipline (`CHANGELOG.md`)
- Every user-visible PR adds a bullet under `## [Unreleased]` in [`CHANGELOG.md`](../CHANGELOG.md).
- At release time, move `[Unreleased]` entries under `## [X.Y.Z] - YYYY-MM-DD`.

---

## 5. Code Review Mastery — What to Check on Every PR

Never rubber-stamp a PR. Walk through this **6-point review checklist** in GitHub Files Changed before clicking **Approve**:

1. **Scope & Diff Hygiene**
   - Does the PR do one clear job linked to an Issue?
   - Are there accidental edits to unrelated agent folders, stray `.zip`/`.db`/`.env` files, or auto-generated logs?
2. **Frontend Stack & UI Fidelity**
   - Did `scripts/pre_push_check.py` / CI pass?
   - Does any new TSX/CSS component hardcode light backgrounds (`bg-white`, `#f8fafc`, `text-slate-900`) without dark-mode parity, load fonts from `fonts.googleapis.com`, or invent custom colors outside `--bg: #05080e` / `--panel: #0c121b` / `--cyan: #6bc1f2`?
   - Does `?embed=1` or direct iframe embedding inside `http://127.0.0.1:3000` render dark with zero scrollbar clipping or `X-Frame-Options` errors?
3. **Security & Networking**
   - Are new servers bound to `127.0.0.1` by default (never raw `0.0.0.0`)?
   - Does any FastAPI/Express/Flask route set `allow_origins=["*"]` or `cors()`? Reject immediately.
   - Does any SQL query concatenate user strings instead of using SQLAlchemy parameterized queries?
   - Are uploaded files size-bounded and path-traversal-guarded (`Path.relative_to()` / `resolve()`)?
4. **Database & API Contracts**
   - Do database model changes preserve backward compatibility (`nullable=True` or server defaults + forward-only SQL script in `packages/migrations/`)?
   - Did any endpoint rename response JSON keys expected by `tools/ate_frontend` (`ate_backend.py`) or MCP tools (`mcp_router.py`)?
5. **Testing & Build Verification**
   - Check every matrix cell in `.github/workflows/ci.yml`.
   - Ask for test coverage on new business logic (`vitest` / `pytest`) and screenshot/log evidence in the PR template.
6. **Documentation Sync**
   - Port added -> `docs/sdlc/port-registry.md` & `run_suite.py` updated?
   - DB changed -> `packages/verilumen_db/README.md` & `packages/migrations/` updated?

---

## 6. Database Administration & Security (`verilumen_db`)

Core module: `packages/verilumen_db/` (`models.py`, `session.py`, `crud.py`, `seed.py`, `cli.py`).

### Dual-Mode Design
| Environment | `DATABASE_URL` | `VERILUMEN_ENV` | Notes |
|-------------|----------------|-----------------|-------|
| **Local Workstation / Electron** | Unset -> `sqlite+aiosqlite:///.../verilumen_ate.db` (or `%LOCALAPPDATA%\Verilumen - ATE\verilumen_ate.db` when `VERILUMEN_PACKAGED=1`) | `development` | WAL mode enabled (`PRAGMA journal_mode=WAL; busy_timeout=5000; foreign_keys=ON;`). Never commit `.db*` files. |
| **CI / Disposable Test** | `sqlite+aiosqlite:///:memory:` | `development` | Ephemeral; wiped when process exits. |
| **Staging / Production Cloud** | `postgresql+asyncpg://verilumen_app:<pw>@db-host:5432/verilumen_ate?ssl=require` | `staging` or `production` | Connection pool `pool_size=20, max_overflow=10, pool_pre_ping=True`. |

### Guardrails Built Into the Codebase
1. **Production TLS Enforcement (`packages/verilumen_db/session.py`):**
   - When `VERILUMEN_ENV=production`, startup raises `RuntimeError` if a PostgreSQL `DATABASE_URL` omits `ssl` / `sslmode`.
2. **Credential Masking (`mask_database_url()`):**
   - Always format DB URLs through `mask_database_url()` before printing diagnostics — replaces passwords with `***`.
3. **Destructive Reseed Protection (`ate_backend.py` & `packages/verilumen_db/cli.py`):**
   - `VERILUMEN_RESEED=1` and `python -m packages.verilumen_db.cli reseed` wipe 12 seedable tables (`Die`, `Wafer`, `Lot`, KPIs, DTL, events, equipment, users, sites). Both **refuse to run** if `VERILUMEN_ENV` (or `APP_ENV`) is `production` or `staging` unless `VERILUMEN_ALLOW_PROD_RESEED=1` is explicitly injected.
4. **WAL-Safe SQLite Online Backups (`packages/verilumen_db/cli.py`):**
   - Never copy an active `verilumen_ate.db` via raw file copy while WAL mode is open (in-flight WAL frames in `.db-wal` won't be included!). Always snapshot with:
     ```powershell
     python -m packages.verilumen_db.cli backup
     # Writes timestamped consistent snapshot to backups/verilumen_ate_YYYYMMDD_HHMMSSZ.db
     ```

### Production PostgreSQL Hardening Rules (When Deploying Shared Team DB)
1. **Separate DB Roles (Least Privilege):**
   - `verilumen_migrator`: DDL privileges (`CREATE`, `ALTER`) used **only** during controlled schema migrations.
   - `verilumen_app`: Runtime credentials used by `ate_backend.py` — grant **only** `SELECT, INSERT, UPDATE, DELETE` (never `DROP`/`TRUNCATE`/`ALTER`).
   - `verilumen_ro`: Read-only credentials for BI / offline audit queries.
2. **Schema Evolution Discipline:**
   - Local SQLite uses `Base.metadata.create_all` (`init_db()`), which creates *missing* tables cleanly for v1.x. Once production PostgreSQL holds persistent customer silicon runs, introduce versioned forward-only migrations (`packages/migrations/002_*.sql` or **Alembic**) — never drop/recreate production tables.
3. **Automated Encrypted Backups & Pit-In-Time Recovery (PITR):**
   - Enable daily automated encrypted snapshots + WAL archiving on your managed Postgres host (RDS / Neon / Supabase) and test restore quarterly.

---

## 7. Application, Port & Secret Security

1. **Loopback Binding (`127.0.0.1`):**
   - Every agent server (`8000`–`8008`, `3001`) binds to `127.0.0.1` by default so your workstation does not expose internal test APIs onto office Wi-Fi / LAN. Override with `HOST` / `API_HOST` **only** behind an authenticated TLS reverse proxy.
2. **Origin Allowlist CORS:**
   - Every Python (`FastAPI`) and Node (`Express`) service maintains explicit `127.0.0.1`/`localhost` allowlists plus `VERILUMEN_CORS_ORIGINS` for staging domains — never `*`.
3. **API Authentication (`VERILUMEN_AUTH_TOKEN` & `SHMOO_API_KEY`):**
   - `verilumen_secrets.py` stores `SHMOO_API_KEY` inside **Windows Credential Manager** (`keyring` service `verilumen-ate`) and injects it into local untracked MCP config (`mcp_config.json`, `.verilumen/mcp.json`).
   - Rotate compromised or departing-engineer tokens immediately:
     ```powershell
     python verilumen_secrets.py --rotate
     ```
   - Set `VERILUMEN_AUTH_TOKEN` to a high-entropy secret whenever binding beyond local workstation loopback (`ate_backend.py` prints a security warning if `VERILUMEN_ENV=production` without `VERILUMEN_AUTH_TOKEN`).
4. **Iframe Framing Protection (CSP):**
   - Every companion agent sends `Content-Security-Policy: frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000` so external malicious sites cannot frame ATE UIs (clickjacking protection).
5. **Debug Mode Off in Production:**
   - Shmoo ML `tools/shmoo_ml/src/app.py` defaults `FLASK_DEBUG=0` (never expose Werkzeug interactive debugger!).

---

## 8. Automated CI/CD & Desktop Release Pipeline

### Continuous Integration (`.github/workflows/ci.yml`)
Triggered on every Pull Request to `main` and every merge to `main`:
1. **`hygiene-and-python`**: Runs `python scripts/pre_push_check.py` (version sync, gitlink check, forbidden file check, AWS/GitHub/PrivateKey leak scan, `@verilumen/ui` `.woff2` check, frontend exact version lock check across all 6 Vite `package.json`s, `py_compile` on 26 core Python modules, Log Analyzer SPA invariants) + Python DB TLS/reseed security verification.
2. **`ate-frontend`**: Builds Next.js shell (`Node 20.18.3`, `npm ci`, `tsc --noEmit`, `npm run build`).
3. **`vite-agent-frontends` (6 parallel matrix jobs)**: Runs `npm ci`, `tsc --noEmit` (where configured), `vitest run` (`dtl` + `yield`), and `npm run build` across `dtl`, `ra_advisor`, `retest_reduction`, `yield`, `test_time_opt`, `log_analyzer`.
4. **`express-servers-check`**: Runs `node --check` on `tools/test_time_opt/server/index.js` and `tools/retest_reduction/server/index.js`.

### Python Backend Test Suites — Known Suite Quirks (Read Before Running)
During CI design verification, we observed specific behaviors across legacy agent Python test folders:
- **`tools/dtl`**: API/temporal unit tests expect local CSV fixtures under `tools/dtl/data/3 months data/2026-01/...` (`73 failed, 161 passed, 103 skipped` when run without that dataset).
- **`tools/retest_reduction`**: Must be invoked with `PYTHONPATH=tools/retest_reduction` (`python -m pytest retest_ai/tests` from inside `tools/retest_reduction`).
- **`log analyzer`**: Reproducibility audit tests (`test_phase12_decision_trace.py`, `test_rf_audit.py`) assert exact scikit-learn Random Forest probability floats (`262 passed, 10 errors` on newer sklearn versions).
- **`test_mcp.py` & `scripts/smoke_unified_mcp.py`**: Live suite integration tests — require `python run_suite.py` running locally.

### End-to-End Desktop Release SOP (`vX.Y.Z`)
Follow [`RELEASING.md`](../RELEASING.md) & `.github/workflows/release.yml`:
1. Ensure all release PRs are merged to `main` and CI is 100% green.
2. Update `CHANGELOG.md` (promote `[Unreleased]` items into `## [X.Y.Z]`).
3. Run version sync helper (`scripts/prepare_release.ps1` or update `"version"` in `desktop/package.json`, `version.json`, and `tools/ate_frontend/src/version.json`) via a release PR (`chore(release): prepare vX.Y.Z`).
4. Run `python scripts/pre_push_check.py` and optionally build locally via `.\build_release.ps1` (bundles all 6 Vite SPAs via `desktop/scripts/build-windows.ps1`).
5. Tag and push from clean `main` to trigger `.github/workflows/release.yml` (publishes NSIS `.exe` + `.blockmap` + `latest.yml` to GitHub Releases):
   ```powershell
   git checkout main
   git pull --ff-only origin main
   git tag -a vX.Y.Z -m "Release vX.Y.Z"
   git push origin vX.Y.Z
   ```

---

## 9. Day-to-Day Team Management & Task Delegation

When onboarding a multi-engineer team, **partition ownership by service directory** so devs rarely touch the same files concurrently:
1. **Assign one owner per agent** in [`.github/CODEOWNERS`](../.github/CODEOWNERS) (`dtl`, `ra_advisor`, `retest_reduction`, `Yeild-Adivisor`, `log analyzer`, `shmoo_ml`, `still`, `test_time_opt`).
2. **Coordinate shared changes sequentially:** Changes touching `packages/verilumen_ui`, `packages/verilumen_db`, `run_suite.py`, or `tools/ate_frontend` go in small standalone PRs reviewed by DevOps *first*, then agent teams `git rebase origin/main` onto their feature branches.
3. **Weekly Cadence:**
   - **Daily:** Review open PR queue (target <24h turnaround), confirm green CI, ensure `docs/sdlc/port-registry.md` has zero port collisions.
   - **Pre-release / Weekly:** Backup any shared dev/staging DB, audit `git log --oneline`, batch UI/bugfix PRs into `vX.Y.(Z+1)` patch release.
4. **Workspace Hygiene Notice:** Three untracked backup archives (`log analyzer.zip`, `still.zip`, `Yeild-Adivisor.zip`) are ignored by `*.zip` in `.gitignore`. Periodically archive them off the dev machine to save >215 MB disk space.

---

## 10. Incident Response & Recovery Runbooks

### Incident A — Engineer Accidentally Committed Secrets / `.env` / `.db`
1. **Do NOT just run `git rm` and ignore it** — secrets remain in Git history!
2. **Rotate credentials immediately:** `python verilumen_secrets.py --rotate` (and rotate any leaked Postgres / cloud API tokens at the provider).
3. If pushed to a feature branch not yet merged to `main`, delete the remote branch, rewrite history locally with `git filter-repo` (or reset branch before secret commit), re-enable `.githooks`, and verify with `python scripts/pre_push_check.py`.

### Incident B — Broken Merge Landed on `main`
Never `git push --force origin main`. Revert cleanly via PR:
```powershell
git checkout main && git pull --ff-only origin main
git checkout -b fix/revert-broken-pr
git revert -m 1 <merge_or_squash_commit_sha>
git push -u origin fix/revert-broken-pr
# Open PR -> green CI -> Squash merge
```

### Incident C — Agent Service Crashed or Port Hung Locally
1. Check hub status: `GET http://127.0.0.1:8000/api/unified/status` or run `python scripts/smoke_unified_mcp.py`.
2. Restart a single companion via `POST http://127.0.0.1:8000/api/unified/restart/<companion_name>`.
3. Check logs under `.suite_logs/*.log` (gitignored).

### Incident D — Local SQLite Corruption or Bad Schema Experiment
1. Stop `run_suite.py`.
2. Restore latest WAL-consistent backup from `backups/verilumen_ate_*.db` (replacing `verilumen_ate.db`, and remove stale `.db-wal`/`.db-shm`), OR for pure demo dev data only (`VERILUMEN_ENV=development`), reset clean:
   ```powershell
   $env:PYTHONPATH = "packages"
   python -m verilumen_db reseed
   ```
