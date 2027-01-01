@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo [TypeShen] First run: creating virtual environment...
  python -m venv .venv || goto :err
  ".venv\Scripts\python.exe" -m pip install -U pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :err
)
rem Use "run.bat debug" to run with a console window and see logs
if /i "%1"=="debug" (
  ".venv\Scripts\python.exe" -m typeshen
  pause
) else (
  start "" ".venv\Scripts\pythonw.exe" -m typeshen
)
exit /b 0

:err
echo [TypeShen] Installation failed. Please make sure Python 3.10+ is installed.
pause
exit /b 1
