@echo off
REM run.bat — BraFin's double-click door (the Windows twin of run.ps1).
REM
REM [1.0.0.25] THE LAUNCHERS the .ps1 carries the ladder (venv discovery, the
REM dependency gate, the arg passthrough); this thin twin just boots it
REM with ExecutionPolicy Bypass so a double click or a bare
REM `run.bat --port 7860` works on any default-locked machine. A machine
REM without PowerShell falls straight to `py -3 run.py` / `python run.py`.
REM
REM Usage:  run.bat              (127.0.0.1:8000, WEBUI_PORT aware)
REM          run.bat --port 7860 (run.py's own args ride verbatim)

setlocal
cd /d "%~dp0"

where powershell >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
    exit /b %ERRORLEVEL%
)

REM no PowerShell — the plain ladder (venv first, the py launcher, python)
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
