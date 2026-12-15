@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Сначала запустите run_windows.bat для установки окружения.
  pause
  exit /b 1
)
call ".venv\Scripts\activate.bat"
python scripts\export_catboost_figures.py
pause
