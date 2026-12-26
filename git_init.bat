@echo off
cd /d "%~dp0"
echo === Git setup for JobPilot AI ===
git --version || (echo Git is not installed. & exit /b 1)
if exist .git (echo Repo already exists.) else (git init -b main)
git config user.name >nul 2>nul || git config user.name "Swapnil Gaikwad"
echo Name: & git config user.name
echo Email: & git config user.email
git add .
echo.
echo Files that will go to GitHub:
git status --short
git commit -m "JobPilot AI v1: SQL warehouse, NLP matcher, ML model, conversational assistant"
git log --oneline -1
