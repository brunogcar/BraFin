# run.ps1 - BraFin's PowerShell launcher (the Windows door to run.py).
#
# [1.0.0.26] THE ASCII DISCIPLINE (claude 1's P1, reproduced by the
# user: "Missing closing '}' in statement block" at the elseif): run.bat
# calls `powershell` (Windows PowerShell 5.1), which reads a BOM-LESS
# script as ANSI/cp1252 - a UTF-8 em dash (E2 80 94) decoded as cp1252
# carries the 0x94 byte, a typographic quote that TERMINATES the string
# early and breaks the whole file's parse before anything runs. This
# file is now PURE ASCII (pinned by tests/test_repo_hygiene.py: any
# future em dash/ellipsis fails the suite), so the encoding of the
# reader can no longer matter. Same round: the py -3 rung of the
# ladder kept exe and args in ONE string ("py -3"), which PowerShell
# treats as a command literally NAMED "py -3" - the rung now keeps
# $pyExe and $pyArgs separate and every invocation splats them.
#
# [1.0.0.25] THE LAUNCHERS (the user's ask: "like on
# https://github.com/vladmandic/sdnext i think we can add .ps1 and .bat
# to launch run.py - but also be inspired by installer.py, launch.py and
# webui.py"): the sdnext launcher vocabulary, BraFin's own contracts -
#
#   - VENV DISCOVERY (launch.py's own dance): .venv\Scripts\python.exe,
#     then venv\Scripts\python.exe, then `py -3`, then python - the
#     first interpreter that answers wins, the repo root pins the cwd;
#   - THE DEPENDENCY GATE (installer.py's own move): uvicorn is probed
#     BEFORE the boot - a missing dependency auto-installs from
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
# The .bat twin calls this script (ExecutionPolicy Bypass - a double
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

# -- the interpreter ladder (launch.py's own) ---------------------------
# [1.0.0.26] exe and args live in SEPARATE variables: a two-word rung
# (py -3) joined into one string made PowerShell look for a command
# literally named "py -3" - with $ErrorActionPreference = "Stop" that
# aborted the launcher on any machine that reached the rung without
# a .venv (claude 1's P2). Every call below splats @pyArgs.
$pyExe = $null
$pyArgs = @()
foreach ($cand in @(
    @{ Exe = ".venv\Scripts\python.exe"; Args = @() },
    @{ Exe = "venv\Scripts\python.exe";   Args = @() },
    @{ Exe = "py";   Args = @("-3") },
    @{ Exe = "python3"; Args = @() },
    @{ Exe = "python";  Args = @() }
)) {
    if ($cand.Args.Count -eq 0) {
        if (Test-Path -LiteralPath (Join-Path $Repo $cand.Exe)) {
            $pyExe = $cand.Exe; break
        }
        if (Get-Command $cand.Exe -ErrorAction SilentlyContinue) {
            $pyExe = $cand.Exe; break
        }
    } else {
        try {
            & $cand.Exe @($cand.Args) -c "pass" 2>$null
            if ($LASTEXITCODE -eq 0) {
                $pyExe = $cand.Exe; $pyArgs = @($cand.Args); break
            }
        } catch { }
    }
}
if (-not $pyExe) {
    Write-Host "[launcher] No Python found (looked for .venv, venv, py -3, python3, python)." -ForegroundColor Red
    Write-Host "[launcher] Install Python 3.11+ or create a venv:  python -m venv .venv"
    exit 1
}
$pyLabel = (@($pyExe) + $pyArgs) -join " "
Write-Host "[launcher] Python: $pyLabel"

# -- the dependency gate (installer.py's own) -----------------------------
# [1.0.0.26] the probe rides try/catch: under $ErrorActionPreference =
# "Stop" a native command's redirected stderr can surface as a
# terminating NativeCommandError on Windows PowerShell 5.1 - a noisy
# import error must read "missing dependency", never kill the launcher.
$depsMissing = $false
try {
    & $pyExe @pyArgs -c "import uvicorn, fastapi" 2>$null
    if ($LASTEXITCODE -ne 0) { $depsMissing = $true }
} catch {
    $depsMissing = $true
}

if ($Setup -or ($depsMissing -and -not $SkipSetup)) {
    if ($Setup) {
        Write-Host "[launcher] Installing requirements.txt (forced)..."
    } else {
        Write-Host "[launcher] Dependencies missing - installing requirements.txt (first run)..."
    }
    & $pyExe @pyArgs -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[launcher] pip install failed - fix the error above and re-run (or pass -SkipSetup to try anyway)." -ForegroundColor Red
        exit 1
    }
} elseif ($depsMissing) {
    Write-Host "[launcher] Dependencies missing and -SkipSetup given - run.py will say the honest word." -ForegroundColor Yellow
}

# -- the boot - run.py owns every contract (port/env/sync/WAL) -----------
$runArgs = @()
if ($Port -gt 0)      { $runArgs += @("--port", "$Port") }
if ($HostName)        { $runArgs += @("--host", $HostName) }
if ($Reload)          { $runArgs += "--reload" }
if ($NoSync)          { $runArgs += "--no-sync" }
$runArgs += @($args)

Write-Host "[launcher] run.py $($runArgs -join ' ')"
& $pyExe @pyArgs run.py @runArgs
exit $LASTEXITCODE
