# GitHub Repository, Rulesets & CI Governance Setup

This guide explains how **@naveen-verilumen** configures GitHub so nobody can push broken code, bypass PR reviews, commit secrets, or push directly to `main`.

---

## 1. Repository Coordinates

- **Remote (`origin`):** `https://github.com/naveen-verilumen/verilumen-ate.git`
- **Protected Default Branch:** `main`
- **CI Workflow:** [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)
- **Release Workflow:** [`.github/workflows/release.yml`](../../.github/workflows/release.yml)

---

## 2. Recommended GitHub Branch Protection / Ruleset on `main`

In GitHub → **Settings → Rules → Rulesets → New branch ruleset**:

- **Ruleset Name:** `protect-main`
- **Enforcement Status:** `Active`
- **Bypass List:** Repository Admin **only** (never add developers or deploy bots for normal PRs; uncheck self-bypass during normal daily work so CI catches your mistakes too).
- **Target Branches:** Include default branch (`main`).

Enable these rules:
1. **Restrict deletions** & **Block force pushes** — preserves immutable audit history.
2. **Require linear history** — keeps `main` clean (use **Squash and merge** on PRs).
3. **Require a pull request before merging**:
   - Required approvals: **1** (or **2** when a senior reviewer + DevOps co-review)
   - Dismiss stale pull request approvals when new commits are pushed: **ON**
   - Require review from Code Owners (`.github/CODEOWNERS`): **ON**
   - Require conversation resolution before merging: **ON**
   - Allowed merge methods: **Squash** (clean single commit per PR matching Conventional Commits).
4. **Require status checks to pass before merging** (strict — require branches to be up to date before merging):
   Select every job from `.github/workflows/ci.yml`:
   - `Hygiene, Secrets & Python Checks`
   - `ATE Frontend (TypeScript + Build)`
   - `Agent SPA Build — dtl`
   - `Agent SPA Build — ra_advisor`
   - `Agent SPA Build — retest_reduction`
   - `Agent SPA Build — yield`
   - `Agent SPA Build — test_time_opt`
   - `Agent SPA Build — log_analyzer`
   - `Express API Syntax Check`

---

## 3. Repository Security Settings (GitHub Settings → Code security)

Enable:
- **Dependency graph** & **Dependabot alerts**
- **Secret scanning** & **Push protection** (blocks accidental commits containing tokens/keys before they ever hit GitHub)
- **Actions permissions:** Allow only trusted GitHub Actions + Pin or audit third-party actions (`softprops/action-gh-release`, `actions/checkout`, `actions/setup-node`, `actions/setup-python`).

---

## 4. Tag Protection Rules (for Releases)

Create a tag ruleset targeting `v*.*.*`:
- Restrict creation/update/deletion to **Repository Admin (`@naveen-verilumen`) only**.
- Because pushing `v*.*.*` triggers `.github/workflows/release.yml` (which publishes installers to GitHub Releases), only DevOps may create version tags.

---

## 5. Local Developer Enforcement

GitHub Rulesets guard the remote server; local hooks guard developer workstations before code even leaves their machine:

```bash
git config core.hooksPath .githooks
```

This activates:
- [`.githooks/pre-push`](../../.githooks/pre-push) → runs `python scripts/pre_push_check.py` (version sync, secret leak scan, tracked `.db`/`.env` guard, frontend `vite`/`react`/`tailwind` version lock verification, offline `.woff2` font verification, Python `py_compile`, Log Analyzer SPA markers).
- [`.githooks/commit-msg`](../../.githooks/commit-msg) → validates Conventional Commits format.
