@echo off
cd /d "%~dp0"
git add .
git status --short
git commit -m "%~1"
git push
git log --oneline -3
