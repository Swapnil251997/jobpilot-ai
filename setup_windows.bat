@echo off
REM JobPilot AI - one-click setup for Windows (double-click this file)
cd /d "%~dp0"
echo ============================================
echo   JobPilot AI - setup
echo ============================================

set PY=python
where python >nul 2>nul || set PY=py
%PY% --version || (
  echo.
  echo Python was not found. Install it from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during install, then run this file again.
  pause
  exit /b 1
)

echo.
echo [1/5] Creating virtual environment (.venv)...
if not exist .venv %PY% -m venv .venv
call .venv\Scripts\activate.bat

echo.
echo [2/5] Installing packages (takes a few minutes the first time)...
python -m pip install --upgrade pip --quiet
pip install -e ".[dev]" --quiet || (echo Package install failed. & pause & exit /b 1)

echo.
echo [3/5] Building the sample database...
python -m jobpilot.sample_data

echo.
echo [4/5] Training the shortlist model...
python -m jobpilot.model

echo.
echo [5/5] Running tests...
python -m pytest -q

echo.
echo ============================================
echo   Setup complete. Double-click run_app.bat to open the app.
echo ============================================
if not "%1"=="nopause" pause
