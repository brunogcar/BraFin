@echo off
REM run.bat - BraFin's double-click door (the Windows twin of run.ps1).
REM
REM [1.0.0.25] THE LAUNCHERS: the .ps1 carries the ladder (venv
REM discovery, the dependency gate, the arg passthrough); this thin
REM twin just boots it with ExecutionPolicy Bypass so a double click
REM or a bare `run.bat --port 7860` works on any default-locked
REM machine. A machine without PowerShell falls straight to
REM `py -3 run.py` / `python run.py`.
REM
REM [1.0.0.26] PURE ASCII (the run.ps1 parse lesson): this file and
REM run.ps1 are pinned ASCII-only by tests/test_repo_hygiene.py, and
REM .gitattributes checks both out with CRLF (cmd.exe needs CRLF
REM batch files; a zip or an autocrlf=false checkout used to hand it
REM LF ones).
REM
REM [1.0.0.27] THE EXIT-CODE PROPAGATION (deepseek's P2 + openai's
REM P2 on the 1.0.0.26 round): every `exit /b %ERRORLEVEL%` that sat
REM INSIDE a parenthesized block is gone. cmd expands %ERRORLEVEL%
REM when the block is PARSED - i.e. before run.py ever runs - so the
REM fallback rungs answered the PRE-BLOCK errorlevel (the 0 from
REM `where`), and a failed boot reported success to whoever called
REM the launcher (a scheduled task, a shortcut, a CI shell). A bare
REM `exit /b` (no argument) preserves the errorlevel of the LAST
REM command at EXECUTION time - the honest propagation, and the one
REM line the hygiene pin now enforces (no `exit /b %ERRORLEVEL%`
REM anywhere in this file, block or not).
REM
REM Usage:  run.bat              (127.0.0.1:8000, WEBUI_PORT aware)
REM         run.bat --port 7860 (run.py's own args ride verbatim)

setlocal
cd /d "%~dp0"

where powershell >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
    exit /b
)

REM no PowerShell - the plain ladder (venv first, the py launcher, python)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" run.py %*
    exit /b
)
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" run.py %*
    exit /b
)
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    py -3 run.py %*
    exit /b
)
python run.py %*
exit /b
