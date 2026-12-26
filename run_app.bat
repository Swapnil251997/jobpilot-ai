@echo off
REM JobPilot AI - start the app (run setup_windows.bat once first)
cd /d "%~dp0"
call .venv\Scripts\activate.bat || (echo Run setup_windows.bat first. & pause & exit /b 1)
echo Starting JobPilot AI at http://localhost:8501  (close this window to stop it)
streamlit run app.py
if not "%1"=="nopause" pause
