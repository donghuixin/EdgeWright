@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
cd /d "%~dp0"
set "EW_WORK=%~f1"
if not defined EW_WORK set "EW_WORK=%~dp0.edgewright\workbench"
where python.exe >nul 2>&1
if errorlevel 1 (
  py -3 -m edgewright serve --open -w "%EW_WORK%"
) else (
  python -m edgewright serve --open -w "%EW_WORK%"
)
if errorlevel 1 pause
