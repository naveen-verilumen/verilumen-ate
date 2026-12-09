# VERILUMEN ATE Intelligence — Consolidated Engineer Onboarding Handbook

**Audience:** Joining Software / ML / Frontend Engineers  
**Lead DevOps & Repo Owner:** `@naveen-verilumen` ([`docs/sdlc/ownership.md`](sdlc/ownership.md))  
**Repository:** `https://github.com/naveen-verilumen/verilumen-ate.git`

This is the **single consolidated onboarding guide** for Verilumen ATE Intelligence. It covers workstation setup, all dependency files (`requirements*.txt` & `package.json`), building **TTO-block ML agents** (MBIST, PLL, Continuity, Fmax, Fsearch, etc.), wiring new **navigation tabs + clickable TTO graph navigation**, **MCP connection requirements**, Git/PR workflow, and security rules.

---

## 1. Linked Documents & Dependency Files Index

Review these repository files as part of onboarding (everything needed is linked here):

| Category | File Path | Purpose |
|----------|-----------|---------|
| **Quick Checklist** | [`CONTRIBUTING.md`](../CONTRIBUTING.md) | Commit, hook, UI, security, and PR summary checklist |
| **Repo Overview** | [`README.md`](../README.md) | High-level monorepo map |
| **Module Ownership** | [`docs/sdlc/ownership.md`](sdlc/ownership.md) & [`.github/CODEOWNERS`](../.github/CODEOWNERS) | Who owns each directory & what requires DevOps co-review |
| **Service & Port Registry** | [`docs/sdlc/port-registry.md`](sdlc/port-registry.md) | Authoritative localhost ports (`3000`, `8000`–`8008`, `5173`–`5178`) & `/health` paths |
| **GitHub Rules & CI** | [`docs/sdlc/github-setup.md`](sdlc/github-setup.md) & [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | Branch protection & CI jobs every PR must pass |
| **PR & Release Docs** | [`.github/PULL_REQUEST_TEMPLATE.md`](../.github/PULL_REQUEST_TEMPLATE.md), [`CHANGELOG.md`](../CHANGELOG.md), [`INSTALL.md`](../INSTALL.md) | PR template, `[Unreleased]` notes, end-user install guide |
| **Design System** | [`packages/verilumen_ui/README.md`](../packages/verilumen_ui/README.md) | `@verilumen/ui` tokens, Tailwind v4 theme, offline `.woff2` fonts, chart theme |
| **Database Core** | [`packages/verilumen_db/README.md`](../packages/verilumen_db/README.md) & [`packages/migrations/001_init_schema.sql`](../packages/migrations/001_init_schema.sql) | SQLite WAL / PostgreSQL 16 async ORM, seeding, backups |
| **Env Template** | [`.env.example`](../.env.example) | Copy to untracked `.env` locally |
| **Python Requirements (Core)** | [`tools/ate_frontend/requirements.txt`](../tools/ate_frontend/requirements.txt), [`requirements-mcp.txt`](../requirements-mcp.txt), [`tools/test_time_opt/requirements.txt`](../tools/test_time_opt/requirements.txt) | Hub FastAPI/DB deps, FastMCP (`4.1.8`) deps, TTO FastAPI deps |
| **Python Requirements (Existing Agents)** | `tools/dtl/requirements.txt`, `tools/retest_reduction/retest_ai/requirements.txt`, `tools/shmoo_ml/requirements.txt`, `still/still/dashboard/requirements.txt`, `log analyzer/log analyzer/adaptive_scan_agent/requirements.txt`, `Yeild-Adivisor/Yeild-Adivisor-main/pyproject.toml`, `desktop/requirements-desktop.txt` | Service-specific ML & packaging dependencies |

> **Rule for new agents:** Every new Python agent must include its own pinned `requirements.txt` inside its agent directory (e.g., `tools/<your_agent>/requirements.txt`) and must **not** modify `requirements-mcp.txt` or another agent's `requirements.txt` without DevOps approval.

---

## 2. Platform Map & Existing Ports

VERILUMEN ATE Intelligence runs a central Next.js dashboard (`:3000`) + FastAPI Unified Hub (`:8000`) supervising independent FastAPI agent subprocesses (`:8001`–`:8008`):

| Service / Agent | Port | Tech Stack | Directory Path |
|-----------------|------|------------|----------------|
| **Central Hub UI** | `3000` | Next.js `15.5.7` + React `19.2.8` + Tailwind v4 | `tools/ate_frontend/` |
| **Unified Hub & DB API** | `8000` | FastAPI + SQLAlchemy 2.0 + WS + MCP | `unified_backend.py`, `tools/ate_frontend/ate_backend.py` |
| **DTL** | `8001` | FastAPI + Vite SPA | `tools/dtl/` |
| **Retest Reduction AI** | `8002` | FastAPI + Vite SPA + Plotly | `tools/retest_reduction/` |
| **Yield Advisor** | `8003` | FastAPI + Vite SPA | `Yeild-Adivisor/Yeild-Adivisor-main/` |
| **Adaptive Log Analyzer** | `8004` | FastAPI + Vite SPA | `log analyzer/log analyzer/adaptive_scan_agent/` |
| **RA Advisor** | `8005` | FastAPI + Vite SPA | `tools/ra_advisor/` |
| **MBIST Shmoo ML** | `8006` | FastAPI + `/vl-ui/` tokens | `tools/shmoo_ml/` |
| **STIL Setup Optimizer** | `8007` | FastAPI + `/vl-ui/` tokens | `still/still/dashboard/` |
| **Test Time Opt (TTO)** | `8008` | FastAPI + Vite SPA | `tools/test_time_opt/` |
| **New Junior / TTO-Block Agents** | `8009+` *(assigned by DevOps)* | FastAPI + Vite SPA (`mount_spa`) | `tools/<agent_name>/` |

> **Important:** Never rename existing directories (`Yeild-Adivisor/`, `log analyzer/log analyzer/`) — CI and launcher scripts depend on them.

---

## 3. First-Time Workstation Setup

Install exact baseline tools before cloning:
- **Git:** `2.43+`
- **Python:** `3.11.9` (CI runs `3.11`; `3.11`–`3.13` supported locally)
- **Node.js:** `20.18.3` LTS (matches CI & Windows installer runtime)

```powershell
# 1. Clone the repository
git clone https://github.com/naveen-verilumen/verilumen-ate.git
cd verilumen-ate

# 2. MANDATORY: Enable local Git hooks immediately!
#    Validates commit messages (.githooks/commit-msg) and runs safety checks before push (.githooks/pre-push).
git config core.hooksPath .githooks

# 3. Create untracked .env from template (never commit secrets)
Copy-Item .env.example .env

# 4. Create a Python virtual environment and install Hub + MCP + TTO baseline deps
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r tools/ate_frontend/requirements.txt
pip install -r requirements-mcp.txt
pip install -r tools/test_time_opt/requirements.txt
# Also install your assigned agent's requirements.txt if extending an existing module

# 5. Initialize local Shmoo API secret in Windows Credential Manager
python verilumen_secrets.py --init

# 6. Initialize & seed local SQLite dev database (verilumen_ate.db)
$env:PYTHONPATH = "packages"
python -m verilumen_db seed
Remove-Item Env:PYTHONPATH

# 7. Install Next.js hub dependencies & verify build
cd tools/ate_frontend
npm ci
npm run build
cd ../..

# 8. Launch the full unified platform and verify http://127.0.0.1:3000
python run_suite.py
```

---

## 4. Mandatory Frontend Stack & `@verilumen/ui` Rules

Every Vite agent SPA shares **identical pinned versions** and the **Deep Silicon Dark** (`#05080e`) design system modeled after `tools/ate_frontend/`. `scripts/pre_push_check.py` and CI **fail immediately** if any version drifts.

### 4.1 Exact Pinned Packages (All Vite SPAs — No `^` Carets)

| Package | Required Exact Version | Rule |
|---------|------------------------|------|
| `vite` | `6.4.6` | Never downgrade to Vite 5 or bump to Vite 8 (breaks Node `20.18.3`) |
| `@vitejs/plugin-react` | `4.7.0` | Required Vite React plugin |
| `react` / `react-dom` / `react-is` | `19.2.8` | Matches Next.js `tools/ate_frontend` |
| `tailwindcss` / `@tailwindcss/vite` | `4.3.5` | CSS-first Tailwind v4. **No** `tailwind.config.js` or `postcss.config.js` |
| `lucide-react` | `1.31.0` | Only allowed icon library |
| `recharts` | `3.11.2` | Standard React charting library |
| `clsx` | `2.1.1` | Conditional class helper |
| `typescript` | `5.9.3` | Zero `tsc --noEmit` errors |
| `vitest` | `3.2.7` | Unit test runner (with `@testing-library/react` `16.3.0`) |

### 4.2 Design System Rules (`packages/verilumen_ui/`)

1. Alias `@verilumen/ui` to `packages/verilumen_ui` in your `vite.config.ts`.
2. **Colors:** Background `#05080e` (`--bg`), panels `#0c121b` (`--panel`), recessed surfaces `#08101a` (`--panel-2`), borders `#1a2433` (`--line`), cyan `#6bc1f2`, pass `#6ee7a8`, warn `#f2b155`, fail `#f0667a`.
3. **Offline Fonts Only:** Use bundled `.woff2` fonts (`Space Grotesk`, `IBM Plex Sans`, `JetBrains Mono`). **Never** add `<link href="https://fonts.googleapis.com...">`.
4. **Tailwind v4 CSS:** Import `@import "@verilumen/ui/tailwind.css";`. Never write unlayered `* { margin: 0; padding: 0; }`.
5. **Embed Mode Dark Parity:** Default `<html class="dark" data-theme="dark">` and force dark mode when `?embed=1` is present.
6. **Charts:** Use `packages/verilumen_ui/chartTheme.ts` (`VL_COLORS`, `VL_RECHARTS_TOOLTIP`, `VL_RECHARTS_AXIS`).

---

## 5. Building & Integrating TTO-Block Agents (MBIST, PLL, Continuity, Fmax, Fsearch, etc.)

Unlike the original 8 standalone domain agents, new junior models target **specific Test Time Optimization (TTO) test blocks** defined in `tools/ate_frontend/src/lib/testTimeData.ts`:

- **Target TTO Block IDs (`TEST_BLOCKS`):** `continuity` (`B01`), `leakage` (`B02`), `iddq` (`B03`), `dc_parametric` (`B04`), `scan_atpg` (`B05`), `mbist` (`B06`), `func_vmin` (`B07`), `func_vmax` (`B08`), `pll_lock` (`B09`), `adc_linearity` (`B10`), `trim_fuse` (`B11`), `fmax_search` (`B12`), or dedicated hardware setup blocks such as `load_board_configurator`.

### 5.1 Model Training & Artifact Rules (Smooth Git Push)

1. Train your block-level model locally on your feature branch (`feat/<block>-<slug>`).
2. **File-size & artifact guard:** `scripts/pre_push_check.py` blocks any tracked file **> 50 MB** and blocks `.db`, `.db-wal`, `.db-shm`, `.env`, and `mcp_config.json`.
   - Keep raw training datasets, large logs, and oversized `.pt` / `.pkl` checkpoints outside Git (gitignored or in external artifact storage), or keep serialized inference weights lightweight (`< 50 MB`, ideally `< 10 MB`).
   - Always ship deterministic demo/fallback behavior so `python run_suite.py` works offline without external training files.

### 5.2 FastAPI + Vite SPA Service Structure

Build each TTO-block agent under `tools/<agent_id>/` following the suite pattern:
- **Backend (`FastAPI`):**
  - Bind strictly to `127.0.0.1` on the port assigned to you in `docs/sdlc/port-registry.md` (e.g., `8009+`).
  - Expose `GET /health` returning `{"status": "ok", "agent": "<agent_id>"}` (HTTP `200`).
  - Expose a TTO metrics endpoint (e.g., `GET /api/tto/optimization` / `POST /api/analyze`) returning `block_id`, `baseline_ms`, `optimized_ms`, `saved_ms`, `escape_risk_ppm`, and `source` (`"live"` | `"demo"`).
  - Restrict CORS to explicit suite `127.0.0.1` / `localhost` origins (never `allow_origins=["*"]`).
  - Include `Content-Security-Policy: frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000` so the dashboard can embed your UI in an `<iframe>`.
  - Mount your built Vite SPA (`frontend/dist`) using `mount_spa` from `packages/verilumen_spa/mount.py` **after** all `/api/*` routes.
- **Process Supervision (Co-reviewed by DevOps):**
  - Register your agent in `docs/sdlc/port-registry.md`, `unified_backend.py` (`specs`), and `run_suite.py` (`SERVICE_PORTS`).

### 5.3 Appearing as a Switchable Tab/Window in the Navigation Bar

To appear in the main navigation bar (`Agents` drawer) and render inside the dashboard tab/window:
1. **`tools/ate_frontend/src/lib/agentEmbedUrls.ts`**: Add `<agent_id>: loop(<assigned_port>)` to `AGENT_EMBED_URLS`.
2. **`tools/ate_frontend/src/components/dashboard/DashboardShell.tsx`**:
   - Add `"<agent_id>"` to `TabType`.
   - Add `{ id: "<agent_id>", name: "<Display Name>", icon: <LucideIcon> }` in alphabetical order to `AGENTS` (powers the `Agents` left navigation drawer).
   - Add the header title, optional Copilot quick-action button, and `AGENT_EMBED_URLS.<agent_id>` mapping in the `<iframe>` view (plus an optional external open-in-new-window button if needed).

### 5.4 Displaying Optimized Time in the TTO Graph & Click-to-Navigate

In the **Test Time (`TTO`)** tab (`tools/ate_frontend/src/components/testtime/TestTimeAnalyticsView.tsx` + `tools/ate_frontend/src/lib/testTimeData.ts`):
1. **Display Time Optimized by Your Agent in the Graph:**
   - The **"Test time by block"** horizontal bar chart renders each block's `baselineMs`, active `currentRemainingMs` (solid cyan), and **removed/optimized time** `currentSavedMs` (red hatched bar + `(-X)` ms readout).
   - Update your target block entry in `TEST_BLOCKS` (`testTimeData.ts`) — or fetch live values from your agent's `/api/tto/optimization` endpoint — so `calcSavedMs(escapeRiskBudget)`, `nominalSavedMs`, `optimizationMechanism`, `correlatedAgents`, and `evidence` reflect the exact milliseconds optimized by your model.
2. **Navigate to Your Agent on Graph Click:**
   - `DashboardShell.tsx` already listens globally for `switchSuiteTab`:
     ```ts
     window.dispatchEvent(
       new CustomEvent("switchSuiteTab", { detail: { tab: "<agent_id>" } })
     );
     ```
   - Wire clicking your block bar in `TestTimeAnalyticsView.tsx` (or clicking the agent badge inside `TestTimeAnalyticsView.tsx` / `BlockDetailModal.tsx`) to dispatch `switchSuiteTab` with your `<agent_id>` (or open `AGENT_EMBED_URLS.<agent_id>` in a new window when requested), so opening the **Test Time (TTO)** tab and clicking the block navigates straight to your agent!

---

## 6. MCP Connection Requirements (For New Agents)

To expose your agent to both the in-dashboard **AI Copilot** (`mcp_llm_agent.py`) and external IDEs (**Cursor / Claude Desktop / Antigravity**) via **FastMCP 4.1.8** (`mcp_server.py`):

1. **Agent-Side Prerequisites (You Provide):**
   - `GET /health` returning HTTP `200` JSON on `127.0.0.1:<port>`.
   - Structured JSON analysis endpoint(s) with deterministic schema (`status`, `source`, `block_id`, `baseline_ms`, `optimized_ms`, `saved_ms`, `escape_risk_ppm`, etc.) — never return HTML on API routes.
   - Zero hardcoded secrets (if an API key is needed, resolve via `verilumen_secrets.py`).
2. **Hub & MCP Server Registration (Co-reviewed / Merged by `@naveen-verilumen`):**
   - **`requirements-mcp.txt`:** `fastmcp==4.1.8`, `mcp==2.3.0`, `keyring==25.7.0`, `httpx==0.28.1`, `pydantic==2.13.5`.
   - **`mcp_schemas.py`:** Add `"<agent_id>"` to `AgentName = Literal[...]` and add Pydantic bounds-validated parameters to `RunAnalysisParams`.
   - **`mcp_server.py`:**
     - Add `"<agent_id>": ("http://127.0.0.1:<port>", "/health")` to `SERVICE_REGISTRY` & `SERVICE_PORTS`.
     - Add `"<agent_id>"` to `VALID_UI_TABS` (enables `floor_action(action="focus_ui_tab")`).
     - Wire dispatch handlers in `run_analysis` / `get_results` and persist snapshots to `mcp_snapshots` in `verilumen_ate.db`.
   - **`mcp_prompts.py`:** Add grounded engineering scenario prompt(s) if cross-domain correlation is needed.
   - **`mcp_llm_agent.py`:** Add your agent + port summary to `ATE_SYSTEM_INSTRUCTION` and add your block/domain terms (e.g., `pll`, `continuity`, `fmax`, `fsearch`, `load board`) to `_ATE_DOMAIN_KEYWORDS` so `evaluate_ate_scope()` accepts user prompts for your agent.
   - **`mcp_router.py`:** Add offline deterministic fallback template + `DOMAIN_KEYWORDS`.
   - **`tools/ate_frontend/ate_backend.py`:** Add your service health check to `GET /api/mcp/status`.

---

## 7. Smooth Git & PR Workflow

Never push directly to `main`. GitHub protects `main` and requires PR approval + all CI checks green.

```powershell
# 1. Start from latest clean main
git checkout main
git pull --ff-only origin main

# 2. Create a descriptive branch
#    feat/<block-or-agent>-<task>  |  fix/<area>-<task>  |  docs/<topic>
git checkout -b feat/pll-lock-tto-optimizer

# 3. Verify your frontend builds cleanly (if your agent has a Vite SPA)
cd tools/<your_agent>/frontend
npx tsc --noEmit
npx vitest run      # if tests exist
npm run build
cd ../../..

# 4. Run the repo gatekeeper check before committing/pushing
python scripts/pre_push_check.py

# 5. Commit using Conventional Commits (enforced by .githooks/commit-msg)
git add <your-changed-files>
git commit -m "feat(pll-opt): add PLL lock time reduction model and TTO block wiring"

# 6. Push branch (automatically runs .githooks/pre-push)
git push -u origin feat/pll-lock-tto-optimizer
```

### Keeping Your Branch Up to Date
```powershell
git fetch origin
git rebase origin/main
```

### Opening Your Pull Request
1. Open a PR targeting `main` on GitHub and complete [`.github/PULL_REQUEST_TEMPLATE.md`](../.github/PULL_REQUEST_TEMPLATE.md).
2. Attach a screenshot showing both your new agent tab and the TTO graph navigation/savings.
3. Add a bullet under `## [Unreleased]` in [`CHANGELOG.md`](../CHANGELOG.md).
4. Wait for all CI checks to pass and `@naveen-verilumen` / your `CODEOWNER` to approve and **Squash and merge**.

---

## 8. Security & Database Hygiene (Non-Negotiable)

1. **Secrets Never Touch Git:** Never commit `.env`, `.env.local`, `mcp_config.json`, `.verilumen/`, `*.db*`, or real customer silicon dumps.
2. **Loopback-First (`127.0.0.1`):** Bind every server to `127.0.0.1` by default; never `0.0.0.0` or `debug=True`.
3. **Strict CORS & CSP:** Never `allow_origins=["*"]`. Always preserve `CSP: frame-ancestors 'self' http://127.0.0.1:3000 http://localhost:3000`.
4. **Database (`packages/verilumen_db/`):** Use async SQLAlchemy parameterized queries only. Never run `reseed` outside local `development`. Take WAL-safe backups before DB experiments:
   ```powershell
   $env:PYTHONPATH = "packages"
   python -m verilumen_db backup
   ```
5. **Pre-PR Checklist:**
   - `git config --get core.hooksPath` returns `.githooks`.
   - `python scripts/pre_push_check.py` exits `0`.
   - Modified frontends pass `npx tsc --noEmit` and `npm run build`.
   - `python run_suite.py` launches cleanly at `http://127.0.0.1:3000`: your agent tab opens from the navigation bar, and clicking your block in the **Test Time (TTO)** graph shows your optimized time and navigates to your agent.
