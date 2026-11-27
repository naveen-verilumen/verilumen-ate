<#
.SYNOPSIS
  Prepare a Verilumen - ATE release version bump, sync manifests, and run local verification.

.EXAMPLE
  .\scripts\prepare_release.ps1 -Version 1.1.3
  .\scripts\prepare_release.ps1 -Version 1.1.3 -BuildInstaller
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^\d+\.\d+\.\d+$')]
    [string]$Version,

    [switch]$BuildInstaller
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root

try {
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "  PREPARING RELEASE: v$Version" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan

    # 1. Update single source of truth: desktop/package.json
    $pkgPath = Join-Path $Root "desktop\package.json"
    $raw = Get-Content $pkgPath -Raw -Encoding utf8
    $updated = [regex]::Replace($raw, '("version"\s*:\s*")[^"]+(")', "`${1}$Version`${2}", 1)
    [System.IO.File]::WriteAllText($pkgPath, $updated, [System.Text.UTF8Encoding]::new($false))

    # 2. Sync version.json and tools/ate_frontend/src/version.json
    $verObj = [ordered]@{
        version     = $Version
        appName     = "Verilumen - ATE"
        releaseName = "Verilumen-ATE-Setup-$Version.exe"
    }
    $verJson = ($verObj | ConvertTo-Json -Depth 4) + "`n"
    [System.IO.File]::WriteAllText((Join-Path $Root "version.json"), $verJson, [System.Text.UTF8Encoding]::new($false))
    [System.IO.File]::WriteAllText((Join-Path $Root "tools\ate_frontend\src\version.json"), $verJson, [System.Text.UTF8Encoding]::new($false))
    Write-Host "[OK] Synced version $Version across desktop/package.json, version.json, and frontend src/version.json" -ForegroundColor Green

    # 3. Run Python pre-push hygiene + syntax check
    python (Join-Path $Root "scripts\pre_push_check.py")
    if ($LASTEXITCODE -ne 0) { throw "pre_push_check.py failed" }

    # 4. Run frontend TypeScript check
    Push-Location (Join-Path $Root "tools\ate_frontend")
    try {
        npx tsc --noEmit
        if ($LASTEXITCODE -ne 0) { throw "TypeScript check failed" }
    } finally {
        Pop-Location
    }
    Write-Host "[OK] Frontend TypeScript check passed" -ForegroundColor Green

    # 5. Optional full Windows NSIS installer build
    if ($BuildInstaller) {
        & (Join-Path $Root "build_release.ps1")
    }

    Write-Host "`nNext steps to publish v${Version}:" -ForegroundColor Cyan
    Write-Host "  1. Update CHANGELOG.md (move [Unreleased] to [$Version])"
    Write-Host "  2. git add desktop/package.json version.json tools/ate_frontend/src/version.json CHANGELOG.md"
    Write-Host "  3. git commit -m `"feat: release v$Version`""
    Write-Host "  4. git push origin main"
    Write-Host "  5. git tag v$Version && git push origin v$Version  # triggers .github/workflows/release.yml"
} finally {
    Pop-Location
}
