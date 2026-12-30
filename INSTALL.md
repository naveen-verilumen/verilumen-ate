# VERILUMEN ATE Intelligence — Installation Guide

## Requirements

- Windows 10 or 11 (64-bit)
- ~2 GB free disk space for install
- Internet not required after install

---

## Step 1 — Get the installer

Friends: download the installer from GitHub Releases (do not clone this repo):

**https://github.com/naveen-verilumen/verilumen-ate/releases**

File name: `Verilumen-ATE-Setup-1.1.8.exe`

Developers building locally will also find it at:

```
desktop\dist\Verilumen-ATE-Setup-1.1.8.exe
```

---

## Step 2 — Run the installer

1. Double-click `Verilumen-ATE-Setup-1.1.8.exe`
2. If Windows SmartScreen appears (“Windows protected your PC”), click **More info** → **Run anyway** (app is not code-signed)
3. Choose install location (default suggestion: `C:\VERILUMEN`)
4. Finish the wizard and launch **VERILUMEN ATE Intelligence**

---

## Step 3 — Installed app location

After install, the app is typically here:

```
%LOCALAPPDATA%\Programs\VERILUMEN ATE Intelligence\
```

Example:

```
C:\Users\<YourName>\AppData\Local\Programs\VERILUMEN ATE Intelligence\
```

Shortcuts are created on the **Desktop** and **Start Menu**.

---

## Step 4 — Open the dashboard

There is no login. The app opens the local dashboard automatically. Nothing is sent to the internet.

---

## Step 5 — Try the demo agents

From the dashboard, click any agent card. Demo data loads automatically.

| Agent      | Port  | What it does                         |
|------------|-------|--------------------------------------|
| Hub / Core | 8000  | Telemetry, DB core, Copilot / MCP    |
| Dashboard  | 3000  | Central Next.js ATE Intelligence UI  |
| DTL        | 8001  | Dynamic test limit optimization      |
| Retest AI  | 8002  | Retest reduction                     |
| Yield      | 8003  | Yield improvement advisor            |
| Log Agent  | 8004  | Adaptive scan log analyzer           |
| RA Advisor | 8005  | Memory BIRA/BISR redundancy advisor  |
| SHMOO ML   | 8006  | ML shmoo characterization            |
| STIL Setup | 8007  | STIL IEEE 1450 setup optimizer       |
| Test Time  | 8008  | Vector memory & test time optimizer  |
| STIL Prio  | 8009  | Historical STIL defect prioritization |
| Load Board | 8010  | V93000 load board configurator        |
| DC Param   | 8011  | DC Parametric (B04) TTO optimization  |
| MBIST Opt  | 8012  | Power-aware MBIST scheduling          |
| Scan Diag  | 8013  | Scan chain failure diagnosis (SCDA)   |
| IDDQ Opt   | 8014  | IDDQ quiescent current & settling opt |

---

## Rebuild the installer (developers)

From the project root:

```powershell
.\build_release.ps1
```

Output installer:

```
desktop\dist\Verilumen-ATE-Setup-1.1.8.exe
```

---

## Troubleshooting

| Issue                      | Fix                                                              |
|----------------------------|------------------------------------------------------------------|
| SmartScreen blocks install | Click **More info** → **Run anyway**                             |
| Want to stop setup         | Click **Cancel** on any wizard page (confirms, then exits)       |
| App won’t start            | Close all VERILUMEN windows, then reopen from Start Menu         |
| Demo data missing          | Fully quit and restart the app                                   |
| Old build folders          | Use `desktop\dist\` only; `dist-new` and `dist-fresh` are leftovers |

---

## Uninstall

**Settings → Apps → Installed apps** → search **VERILUMEN ATE Intelligence** → **Uninstall**
