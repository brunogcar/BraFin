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
# [1.0.0.27] NO param() BLOCK, EVER (z.ai's P2 on the 1.0.0.26 round):
# run.bat routes its %* through `powershell -File run.ps1`, and a
# param() block's FIRST POSITIONAL parameter ([int]$Port was the first)
# can bind a stray `--port` POSITIONALLY under the full engine binding
# (reproduced one layer away via -Command: "Cannot convert value
# "--port" to type "System.Int32"" - pwsh 7's -File passes unmatched
# dash-args to $args, but 5.1 is what run.bat actually invokes and its
# binding mode is unverifiable off-Windows). The sdnext reference
# launcher this pair imitates has no param() block at all - it
# hand-parses $args, which is engine-proof by construction. This file
# now does the same: every flag is parsed by hand below, and anything
# this parser does not own rides run.py's own argparse verbatim.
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
#
# [1.0.0.27] THE HAND-PARSED FLAGS (the no-param contract): the rung
# names below answer in EVERY binding mode - both -Port/--port shapes,
# a bare positional port number, -Setup/-SkipSetup for the dependency
# gate - and every token the parser does not recognize rides run.py
# verbatim (run.py's own argparse is the judge: --port=7860 in the
# equals form, --host, --reload, --no-sync all pass straight through).

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Repo

# -- the hand-parsed arg walk (sdnext-style, engine-proof) -----------
$Port = ""
$HostName = ""
$Reload = $false
$NoSync = $false
$Setup = $false
$SkipSetup = $false
$passThrough = @()
$items = @($args)
$k = 0
while ($k -lt $items.Count) {
    $tok = [string]$items[$k]
    $low = $tok.ToLowerInvariant()
    $val = $null
    if ($k + 1 -lt $items.Count) { $val = [string]$items[$k + 1] }
    if (($low -eq "-port" -or $low -eq "--port") -and $val -ne $null -and $val -match "^\d+$") {
        $Port = $val; $k += 2; continue
    }
    if (($low -eq "-hostname" -or $low -eq "--host") -and $val -ne $null -and -not $val.StartsWith("-")) {
        $HostName = $val; $k += 2; continue
    }
    if ($low -eq "-reload" -or $low -eq "--reload")   { $Reload = $true;    $k += 1; continue }
    if ($low -eq "-nosync" -or $low -eq "--no-sync")   { $NoSync = $true;    $k += 1; continue }
    if ($low -eq "-setup" -or $low -eq "--setup")      { $Setup = $true;     $k += 1; continue }
    if ($low -eq "-skipsetup" -or $low -eq "--skip-setup") { $SkipSetup = $true; $k += 1; continue }
    if ($Port -eq "" -and $tok -match "^\d+$") { $Port = $tok; $k += 1; continue }
    $passThrough += $tok; $k += 1
}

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
        # [1.0.0.27] THE STORE-STUB PROBE (claude 1's P2-5 on the
        # 1.0.0.26 round): Get-Command python ALSO succeeds on the
        # Microsoft Store alias stub (a shim that lives on PATH when
        # no real Python is installed) - accepting it made the ladder
        # report "pip install failed" instead of "No Python found",
        # the most misleading verdict for exactly the user who has no
        # Python yet. The bare-name rungs now RUN the candidate
        # (-c "pass") and read the exit code before accepting it -
        # the same probe the py rung always had (the stub exits
        # non-zero / opens the Store, a real interpreter answers 0).
        if (Get-Command $cand.Exe -ErrorAction SilentlyContinue) {
            try {
                & $cand.Exe -c "pass" 2>$null
                if ($LASTEXITCODE -eq 0) { $pyExe = $cand.Exe; break }
            } catch { }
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
if ($Port -ne "")      { $runArgs += @("--port", "$Port") }
if ($HostName)         { $runArgs += @("--host", $HostName) }
if ($Reload)           { $runArgs += "--reload" }
if ($NoSync)           { $runArgs += "--no-sync" }
$runArgs += @($passThrough)

Write-Host "[launcher] run.py $($runArgs -join ' ')"
& $pyExe @pyArgs run.py @runArgs
exit $LASTEXITCODE
