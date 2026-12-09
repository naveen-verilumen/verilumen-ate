# Verilumen - ATE: Release & Delta Update Guide

This document describes how to package, publish, and ship delta (differential) auto-updates for **Verilumen - ATE** to end-users without requiring full-app re-downloads.

---

## 1. Versioning Strategy (Single Source of Truth)

Versions follow strict **Semantic Versioning** (`MAJOR.MINOR.PATCH`):
- **PATCH** (`1.1.0` -> `1.1.1`): Bug fixes, telemetry corrections, minor UI adjustments.
- **MINOR** (`1.1.0` -> `1.2.0`): New agent integrations, data schema extensions, feature additions.
- **MAJOR** (`1.1.0` -> `2.0.0`): Architecture overhauls or breaking changes.

The single source of truth is kept in:
- `desktop/package.json` (`"version": "1.1.0"`)
- Synced automatically with `version.json` and the in-app footer/header badges.

---

## 2. How to Build a Release

Run the one-command build script from the repository root:

```powershell
# Using PowerShell:
.\build_release.ps1

# Or double-click / run:
build_release.bat
```

This pipeline automatically:
1. Validates and compiles the Next.js production frontend.
2. Stages the offline Python & Node runtime bundles.
3. Invokes `electron-builder` with NSIS packaging.
4. Generates three release assets in `desktop/dist/`:
   - `Verilumen-ATE-Setup-<version>.exe` (Full per-user offline installer).
   - `Verilumen-ATE-Setup-<version>.exe.blockmap` (Byte-level differential blockmap).
   - `latest.yml` (Metadata hash file that powers delta updates).

---

## 3. How to Publish an Update (e.g. 1.1.1)

### Manual Publishing via GitHub Releases:
1. Update `"version"` in `desktop/package.json` (e.g., from `1.1.0` to `1.1.1`).
2. Run `.\build_release.ps1`.
3. Go to your GitHub repository -> **Releases** -> **Draft a new release**.
4. Set Tag to `v1.1.1` (create tag on publish).
5. Set Release title to `Verilumen - ATE v1.1.1`.
6. Attach all 3 generated files from `desktop/dist/`:
   - `Verilumen-ATE-Setup-1.1.1.exe`
   - `Verilumen-ATE-Setup-1.1.1.exe.blockmap`
   - `latest.yml`
7. Click **Publish release**.

### Automated Publishing via Git Tag:
When you push a tag matching `v*.*.*`:
```bash
git tag v1.1.1
git push origin v1.1.1
```
The included GitHub Actions workflow (`.github/workflows/release.yml`) builds the installer and differential blockmaps on Windows and publishes the release automatically.

---

## 4. How the Delta Auto-Update Works

1. On app startup, `electron-updater` checks the GitHub repository for `latest.yml`.
2. If a higher version exists, `electron-updater` downloads **only the changed chunks** using the `.blockmap` file (typically only 5–30 MB instead of the full ~500 MB installer).
3. The app displays an update dialog:
   ```
   Update Available: A new version of Verilumen - ATE (v1.1.1) has been downloaded.
   Restart now to apply?
   [ Restart to Update ]    [ Later ]
   ```
4. Clicking **Restart to Update** cleanly stops local agent processes and relaunches on the new version.
5. If the user is offline, the update check silently bypasses without blocking the user.

---

## 5. Windows Defender & SmartScreen Guidance

Because this installer is built directly for Windows users, Windows Defender and SmartScreen evaluate executable reputation:

### (a) Production Code Signing (Zero SmartScreen Warnings)
For corporate / production distribution without warnings, sign the executable:
- **Option 1: Standard Certificate (OV or EV):**
  Set environment variables on your build machine before running `build_release.ps1`:
  ```powershell
  $env:CSC_LINK = "C:\path\to\certificate.pfx"     # or base64 string
  $env:CSC_KEY_PASSWORD = "YourCertPassword"
  ```
  `electron-builder` automatically detects these variables and signs the setup executable and uninstaller.
- **Option 2: Microsoft Azure Trusted Signing:**
  Cloud-based HSM code signing requiring no physical USB dongle. Ideal for CI/CD GitHub Actions pipelines.

### (b) Early Testers & Internal Distribution (Unsigned)
When sharing initial builds with colleagues or testers before purchasing a certificate:
1. Windows SmartScreen may show: *"Windows protected your PC"*.
2. Instruct users to click **"More info"** -> **"Run anyway"**.
3. The app will install cleanly into `%LOCALAPPDATA%\Verilumen-ATE` without requiring administrator privileges.

### (c) Submitting False Positives to Microsoft
To eliminate warnings even on unsigned or newly published binaries:
1. Go to the [Microsoft Security Intelligence File Submission Portal](https://www.microsoft.com/en-us/wdsi/filesubmission).
2. Choose **"Software developer"**, upload `Verilumen-ATE-Setup-<version>.exe`, and select **"Incorrectly detected as malware / false positive"**.
3. Microsoft's automated scanner typically approves the binary within a few hours, clearing Defender and SmartScreen definitions worldwide.

---

## 6. Release History, Incident Logs & Verification (`v1.1.4` — 2026-12-09)

### Incident Root-Cause Logs Fixed in `v1.1.4`
Users reported that the packaged Windows desktop application failed to load on clean machines. Investigation of runtime logs (`%APPDATA%\Verilumen - ATE\logs\`) identified three compounding issues:

1. **Missing `greenlet` Async Dependency (`verilumen-ate-frontend-3.log`)**
   - Observed error:
     ```text
     ModuleNotFoundError: No module named 'greenlet'
     ImportError: The SQLAlchemy asyncio module requires that the Python 'greenlet' library is installed.
     ```
   - Fix: Added `greenlet>=3.0.0` and updated `sqlalchemy>=2.0.36` to `sqlalchemy[asyncio]>=2.0.36` in `desktop/requirements-desktop.txt`.

2. **Skipped Dependency Refresh in Reuse Builds (`desktop/scripts/build-windows.ps1`)**
   - When `VL_REUSE_PYTHON=1` was enabled, staged Python skipped `pip install -r requirements-desktop.txt` if `torch` was already present, silently omitting newly added dependencies.
   - Fix: Added `.requirements.sha256` hash validation before skipping installs, removed legacy `npm install --omit=dev` in `test_time_opt`, and expanded the post-pack import gate across 19 critical modules (`fastapi`, `uvicorn`, `jinja2`, `multipart`, `greenlet`, `sqlalchemy.ext.asyncio`, `aiosqlite`, `httpx`, `fastmcp`, `mcp`, `keyring`, `pydantic`, `torch`, `lightgbm`, `xgboost`, `reportlab`, `openpyxl`, `matplotlib`, `psutil`).

3. **Next.js `:3000` OOM, Port Contention & Early Startup Race (`verilumen-standalone-4.log`, `verilumen-dist-8.log`, `verilumen-test-time-opt-1.log`, `supervisor.log`)**
   - Observed errors:
     ```text
     [verilumen-standalone-4.log] FATAL ERROR: Zone Allocation failed - process out of memory
     [verilumen-dist-8.log (:5175) / verilumen-test-time-opt-1.log (:8787)] EADDRINUSE
     [supervisor.log 2026-12-08T10:52:37.764Z] startup failed: Error: ERR_CONNECTION_REFUSED (-102) loading 'http://127.0.0.1:3000/'
     ```
   - Fix: Updated `desktop/supervisor.py` to launch `:8000` and `:3000` (`NODE_OPTIONS="--max-old-space-size=512"`) first, cap BLAS/OpenMP/Torch threads (`=1`), stagger companion startup across the 8000-series FastAPI/Node services, drop the 5 redundant `static_proxy.js` Node listeners (`5173-5177`), enable critical auto-restart (up to 5 restarts/60s), and monitor the parent Electron PID via Win32 `OpenProcess` + `WaitForSingleObject`. Updated `desktop/electron/main.js` to wait on `waitForHttp("http://127.0.0.1:3000/", 180000)` with 5-attempt `win.loadURL` retry and retain legacy ports in `SERVICE_PORTS` cleanup.
   - Also added keyring failure fallback and removed a hardcoded developer CSV path in `tools/shmoo_ml/src/app.py`.

### Release Artifacts & Build Verification (`v1.1.4`)
- Version manifests synchronized to `1.1.4`: `desktop/package.json`, `version.json`, `tools/ate_frontend/src/version.json`, `INSTALL.md`.
- Build command: `.\build_release.ps1` (exited `0`, bundled Python 19-module import check `OK`).
- Built output (`desktop/dist/`):
  - `Verilumen-ATE-Setup-1.1.4.exe` (`474.38 MB`, `497,422,874` bytes)
  - `Verilumen-ATE-Setup-1.1.4.exe.blockmap` (`496.83 KB`)
  - `latest.yml` (`releaseDate: '2026-12-09T12:28:54.086Z'`, `sha512: XMYqoZ5ndBtMNGGZHRVB8ZHa1JothM390uBtAmFwUC1ADoHAt/1vqTGg589aUbRA6+4uEZL2DSoWEaC7kHeqfw==`)
- Clean packaged runtime verification (`desktop/dist/win-unpacked/Verilumen - ATE.exe`):
  - `supervisor.log` (`2026-12-09T12:49:06.806Z packaged=true`): `Dashboard ready at http://127.0.0.1:3000`, `Demo warmup /api/analysis/demo/load: HTTP 200`, `Demo warmup /api/v1/analysis/demo/load: HTTP 202`.
  - HTTP `200` on `http://127.0.0.1:3000/` and `http://127.0.0.1:8000/api/health` (served by `desktop\dist\win-unpacked\resources\python\python.exe`).
  - `/api/mcp/status?refresh=true`: `all_online: true`, `online_services_count: 8` (`8001–8008`: `dtl`, `retest`, `yield_advisor`, `log_analyzer`, `ra_advisor`, `shmoo`, `stil`, `test_time`), `tools_count: 9`, zero startup failures or tracebacks.
