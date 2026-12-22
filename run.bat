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
REM Usage:  run.bat              (127.0.0.1:8000, WEBUI_PORT aware)
REM         run.bat --port 7860 (run.py's own args ride verbatim)

setlocal
cd /d "%~dp0"

where powershell >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
    exit /b %ERRORLEVEL%
)

REM no PowerShell - the plain ladder (venv first, the py launcher, python)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" run.py %*
    exit /b %ERRORLEVEL%
)
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" run.py %*
    exit /b %ERRORLEVEL%
)
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    py -3 run.py %*
    exit /b %ERRORLEVEL%
)
python run.py %*
exit /b %ERRORLEVEL%
