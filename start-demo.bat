@echo off
chcp 65001 >nul
title Okurman DEMO
cd /d "%~dp0"
set OKURMAN_DATA=%~dp0data-demo
set OKURMAN_PORT=8081
if not exist ".venv\Scripts\python.exe" (echo Сначала один раз запустите start.bat & pause & exit /b)
.venv\Scripts\python -m server.seed
start "" http://localhost:8081
.venv\Scripts\python -c "from server.main import run; run()"
pause
