@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  echo [Guanlan-09] Starting with local .venv...
  .venv\Scripts\python.exe -X utf8 launcher.py
) else (
  echo [Guanlan-09] Starting with system Python...
  python -X utf8 launcher.py
)
pause
