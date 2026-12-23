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
# [1.0.0.28] the launcher's own flags answer the equals form too
# (-port=7860, --hostname=0.0.0.0 - deepseek's P3-1 + z.ai's P3-3 on
# the 1.0.0.27 round): known -flag=value tokens expand before the
# walk, --hostname/-hostname/--host all map to run.py's --host, and
# unknown tokens keep riding verbatim.

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Repo

# -- the hand-parsed arg walk (sdnext-style, engine-proof) -----------
# [1.0.0.28] THE EQUALS FORM (deepseek's P3-1 on the 1.0.0.27 round):
# `-port=7860` fell through to run.py's argparse, which rejects the
# single-dash equals token (only `--port=7860` parses) - a user typing
# the habit shape got an argparse error instead of a boot. The
# launcher's OWN known flags now expand `-flag=value` into the
# two-token form BEFORE the walk - and ONLY the launcher's own flags:
# an unknown `-x=v` passes through VERBATIM (run.py's argparse is the
# judge of the equals shape; splitting a token the launcher does not
# own would change what run.py sees).
# [1.0.0.30] THE EQUALS FORM IS FOR VALUE FLAGS ONLY (deepseek's
# P3-1 on the 1.0.0.29 round): `-reload=1` used to expand to
# `-reload 1`, the walk set $Reload, and the orphaned `1` then
# matched the bare-port lane with $Port still empty - run.py
# received `--port 1` for a user who typed a boolean flag's
# equals form. The boolean launcher flags now DROP the `=v` tail
# (the flag IS the answer; the tail is muscle memory, never
# data); only the value-taking flags (port - hostname - host)
# expand to two tokens.
$_launcherValueFlags = @(
    "port", "hostname", "host"
)
$_launcherBoolFlags = @(
    "reload", "nosync", "no-sync",
    "setup", "skipsetup", "skip-setup"
)
$_launcherFlags = @($_launcherValueFlags + $_launcherBoolFlags)
$items = @()
foreach ($a in @($args)) {
    $t = [string]$a
    if ($t -match '^(-{1,2})([A-Za-z0-9-]+)=(.*)$' -and
            $_launcherFlags -contains $Matches[2].ToLowerInvariant()) {
        if ($_launcherBoolFlags -contains $Matches[2].ToLowerInvariant()) {
            $items += $Matches[1] + $Matches[2]
        } else {
            $items += $Matches[1] + $Matches[2]
            $items += $Matches[3]
        }
    } else {
        $items += $t
    }
}
$items = @($items)
$Port = ""
$HostName = ""
$Reload = $false
$NoSync = $false
$Setup = $false
$SkipSetup = $false
$passThrough = @()
$k = 0
while ($k -lt $items.Count) {
    $tok = [string]$items[$k]
    $low = $tok.ToLowerInvariant()
    $val = $null
    if ($k + 1 -lt $items.Count) { $val = [string]$items[$k + 1] }
    if (($low -eq "-port" -or $low -eq "--port") -and $val -ne $null -and $val -match "^\d+$") {
        $Port = $val; $k += 2; continue
    }
    # [1.0.0.28] THE HOSTNAME LANE (z.ai's P3-3 on the 1.0.0.27
    # round): the parser owned `-hostname` and `--host` but NOT
    # `--hostname` - the sdnext muscle-memory shape rode through and
    # run.py's argparse (which owns `--host` only) rejected it. All
    # three spellings are the launcher's now, each mapping to run.py's
    # `--host` (one home: the launcher normalizes, run.py keeps a
    # single flag).
    # [1.0.0.30] `-host` joins the lane (deepseek's P3-2): the
    # equals-expansion list owned it, the walk did not - `-host=...`
    # expanded into a token the parser then passed through to
    # run.py's argparse (which knows --host only).
    if (($low -eq "-hostname" -or $low -eq "--hostname" -or $low -eq "--host" -or $low -eq "-host") -and $val -ne $null -and -not $val.StartsWith("-")) {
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
# [1.0.0.28] THE VERSION PROBE (openai's P3-4 on the 1.0.0.27 round):
# the rungs proved only that the interpreter STARTS (`-c "pass"`),
# so the py -3 rung could select any installed 3.x below the
# project's floor, and the .venv rungs were accepted on file
# EXISTENCE alone - a stale 3.9 venv booted into an import-error
# wall (the Windows CI run #23 machine-verified the milder shape:
# the launcher selected the runner's default py -3 instead of the
# interpreter the job had just installed). Every rung now runs the
# SAME probe - sys.version_info >= (3, 11), the project's documented
# floor - and a rung answering the wrong version falls to the next.
# [1.0.0.29] THE LADDER'S OWN EAP WINDOW (z.ai's P2-2 on 1.0.0.28 -
# the run #23 lesson reached the boot line but not the probes): under
# $ErrorActionPreference = "Stop" on Windows PowerShell 5.1, a
# redirected native child's stderr (`2>$null` itself wraps the lines
# as ErrorRecords) turns the FIRST stderr line into a TERMINATING
# error - the `catch { }` swallowed it and the rung was SKIPPED
# without ever reading $LASTEXITCODE. The Store-stub skip is the
# desired verdict; the undesired one is a REAL >=3.11 interpreter
# that prints anything to stderr at startup (a noisy .pth, a
# sitecustomize warning, a deprecation banner - the classic
# broken-but-working install): on such a machine every rung could
# be skipped and the ladder answer "No Python found" - the same
# most-misleading-verdict-for-exactly-the-user-who standard the
# Store-stub fix set. The whole probe ladder + the deps gate ride
# EAP=Continue (the exit code is the truth, `2>$null` just swallows
# the noise); the strict mode returns before the boot (which owns
# its own scoped window below).
$ErrorActionPreference = "Continue"
$VerProbe = "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
$pyExe = $null
$pyArgs = @()
foreach ($cand in @(
    @{ Exe = ".venv\Scripts\python.exe"; Args = @() },
    @{ Exe = "venv\Scripts\python.exe";   Args = @() },
    @{ Exe = "py";   Args = @("-3") },
    @{ Exe = "python3"; Args = @() },
    @{ Exe = "python";  Args = @() }
)) {
    if ($cand.Args.Count -eq 0 -and
        -not (Test-Path -LiteralPath (Join-Path $Repo $cand.Exe))) {
        # [1.0.0.27] THE STORE-STUB PROBE (claude 1's P2-5 on the
        # 1.0.0.26 round): Get-Command python ALSO succeeds on the
        # Microsoft Store alias stub (a shim that lives on PATH when
        # no real Python is installed) - accepting it made the ladder
        # report "pip install failed" instead of "No Python found",
        # the most misleading verdict for exactly the user who has no
        # Python yet. The bare-name rungs RUN the candidate and read
        # the exit code before accepting it - the version probe every
        # rung gets (the stub exits non-zero / opens the Store, a
        # real 3.11+ answers 0).
        if (-not (Get-Command $cand.Exe -ErrorAction SilentlyContinue)) {
            continue
        }
    }
    try {
        & $cand.Exe @($cand.Args) -c $VerProbe 2>$null
        if ($LASTEXITCODE -eq 0) {
            $pyExe = $cand.Exe; $pyArgs = @($cand.Args); break
        }
    } catch { }
}
if (-not $pyExe) {
    $ErrorActionPreference = "Stop"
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
        $ErrorActionPreference = "Stop"
        Write-Host "[launcher] pip install failed - fix the error above and re-run (or pass -SkipSetup to try anyway)." -ForegroundColor Red
        exit 1
    }
} elseif ($depsMissing) {
    $ErrorActionPreference = "Stop"
    Write-Host "[launcher] Dependencies missing and -SkipSetup given - run.py will say the honest word." -ForegroundColor Yellow
}
# [1.0.0.29] the strict mode returns after the gate's verdicts (the
# EAP=Continue window above existed for the PROBES alone - the exit
# code is the truth there, never the stderr noise)
$ErrorActionPreference = "Stop"

# -- the boot - run.py owns every contract (port/env/sync/WAL) -----------
$runArgs = @()
if ($Port -ne "")      { $runArgs += @("--port", "$Port") }
if ($HostName)         { $runArgs += @("--host", $HostName) }
if ($Reload)           { $runArgs += "--reload" }
if ($NoSync)           { $runArgs += "--no-sync" }
$runArgs += @($passThrough)

Write-Host "[launcher] run.py $($runArgs -join ' ')"
# [1.0.0.28] THE EAP-SCOPED BOOT (z.ai's P1-1(b) on the 1.0.0.27
# round, machine-verified by the Windows CI run #23): under
# $ErrorActionPreference = "Stop" on Windows PowerShell 5.1, a
# native child's stderr surfaces as TERMINATING ErrorRecords
# whenever this script's own handles are redirected (CI logs,
# `run.bat > log 2>&1`, a scheduled task) - and run.py prints its
# own [startup] banner to stderr on EVERY boot, so any redirected
# launch died at the FIRST banner line and never reached
# `exit $LASTEXITCODE` (a perfectly healthy boot answered exit 1;
# the observed CI exit 1, not run.py's 2, was this death, not a
# masked code). The boot line alone relaxes EAP: stderr passes
# through untouched (run.py owns it), the launcher's own gates
# above keep the strict mode.
# [1.0.0.30] THE NEVER-STARTED BOOT (deepseek's P2-1 on the
# 1.0.0.29 round): under Continue, a boot that CANNOT start (a
# deleted run.py, an unreadable interpreter path) answers a
# non-terminating CommandNotFoundException and $LASTEXITCODE
# keeps the PREVIOUS native call's code (the probe's or pip's 0)
# - the launcher exited 0 over a boot that never ran. Pre-seeding
# $global:LASTEXITCODE = 1 makes the not-started shape answer 1;
# a boot that RUNS overwrites it with run.py's own code.
$ErrorActionPreference = "Continue"
$global:LASTEXITCODE = 1
& $pyExe @pyArgs run.py @runArgs
$_bootCode = $LASTEXITCODE
$ErrorActionPreference = "Stop"
if ($null -eq $_bootCode) { $_bootCode = 1 }
exit $_bootCode
