# run.ps1 — BraFin's PowerShell launcher (the Windows door to run.py).
#
# [1.0.0.25] THE LAUNCHERS (the user's ask: "like on
# https://github.com/vladmandic/sdnext i think we can add .ps1 and .bat
# to launch run.py — but also be inspired by installer.py, launch.py and
# webui.py"): the sdnext launcher vocabulary, BraFin's own contracts —
#
#   - VENV DISCOVERY (launch.py's own dance): .venv\Scripts\python.exe,
#     then venv\Scripts\python.exe, then `py -3`, then python — the
#     first interpreter that exists wins, the repo root pins the cwd;
#   - THE DEPENDENCY GATE (installer.py's own move): uvicorn is probed
#     BEFORE the boot — a missing dependency auto-installs from
#     requirements.txt (the sdnext first-run experience, measured set);
#     -Setup forces the install, -SkipSetup forbids it;
#   - ARG PASSTHROUGH: everything beyond the named flags rides run.py's
#     own argparse (--port/--host/--reload/--no-sync keep their names).
#
# Usage:
#   .\run.ps1                     # 127.0.0.1:8000 (WEBUI_PORT aware)
#   .\run.ps1 -Port 7860 -Reload  # custom port + dev mode
#   .\run.ps1 -Setup              # (re)install requirements.txt
#   .\run.ps1 -NoSync             # skip the startup freshness walk
#
# The .bat twin calls this script (ExecutionPolicy Bypass — a double
# click boots the app); python-level knobs live in .env (WEBUI_PORT,
# WEBUI_DATA_ROOT) exactly as README documents.

param(
    [int]$Port = 0,
    [string]$HostName = "",
    [switch]$Reload,
    [switch]$NoSync,
    [switch]$Setup,
    [switch]$SkipSetup
)

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Repo

# ── the interpreter ladder (launch.py's own) ──────────────────────────────
$py = $null
foreach ($cand in @(
    @(".venv\Scripts\python.exe"),
    @("venv\Scripts\python.exe"),
    @("py", "-3"),
    @("python3"),
    @("python")
)) {
    if ($cand.Length -eq 1 -and (Test-Path -LiteralPath (Join-Path $Repo $cand[0]))) {
        $py = $cand[0]; break
    }
    if ($cand.Length -eq 1 -and (Get-Command $cand[0] -ErrorAction SilentlyContinue)) {
        $py = $cand[0]; break
    }
    if ($cand.Length -eq 2) {
        try {
            & $cand[0] $cand[1] -c "pass" 2>$null
            if ($LASTEXITCODE -eq 0) { $py = "$($cand[0]) $($cand[1])"; break }
        } catch { }
    }
}
if (-not $py) {
    Write-Host "[launcher] No Python found (looked for .venv, venv, py -3, python3, python)." -ForegroundColor Red
    Write-Host "[launcher] Install Python 3.11+ or create a venv:  python -m venv .venv"
    exit 1
}
Write-Host "[launcher] Python: $py"

# ── the dependency gate (installer.py's own) ────────────────────────────────
$depsMissing = $false
& $py -c "import uvicorn, fastapi" 2>$null
if ($LASTEXITCODE -ne 0) { $depsMissing = $true }

if ($Setup -or ($depsMissing -and -not $SkipSetup)) {
    if ($Setup) {
        Write-Host "[launcher] Installing requirements.txt (forced)…"
    } else {
        Write-Host "[launcher] Dependencies missing — installing requirements.txt (first run)…"
    }
    & $py -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[launcher] pip install failed — fix the error above and re-run (or pass -SkipSetup to try anyway)." -ForegroundColor Red
        exit 1
    }
} elseif ($depsMissing) {
    Write-Host "[launcher] Dependencies missing and -SkipSetup given — run.py will say the honest word." -ForegroundColor Yellow
}

# ── the boot — run.py owns every contract (port/env/sync/WAL) ──────────────
$runArgs = @()
if ($Port -gt 0)      { $runArgs += @("--port", "$Port") }
if ($HostName)        { $runArgs += @("--host", $HostName) }
if ($Reload)          { $runArgs += "--reload" }
if ($NoSync)          { $runArgs += "--no-sync" }
$runArgs += @($args)

Write-Host "[launcher] run.py $runArgs"
& $py run.py @runArgs
exit $LASTEXITCODE
