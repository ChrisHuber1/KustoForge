@echo off
rem KustoForge launcher for Windows.
rem First run creates a private .venv next to this file and installs PySide6
rem into it. Later runs just start the app. Nothing is installed system-wide.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo First run: creating .venv ...
    python -m venv .venv || goto :fail
)

".venv\Scripts\python.exe" -c "import PySide6" 2>nul
if errorlevel 1 (
    echo Installing PySide6 into .venv, this takes a minute ...
    ".venv\Scripts\python.exe" -m pip install --retries 8 -r requirements.txt || goto :fail
)

start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:fail
echo.
echo Setup failed. Check that Python 3.10+ is installed and on PATH, then run this again.
pause
exit /b 1
