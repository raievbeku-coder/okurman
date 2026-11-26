@echo off
chcp 65001 >nul
title Okurman
cd /d "%~dp0"
where python >nul 2>nul || (echo Python не найден. Установите Python 3.11+ с python.org и отметьте "Add python.exe to PATH". & pause & exit /b)
if not exist ".venv\Scripts\python.exe" (
  echo Первый запуск: устанавливаю нужные компоненты. Нужен интернет, это займёт 1-2 минуты...
  python -m venv .venv || (pause & exit /b)
  .venv\Scripts\python -m pip install --upgrade pip >nul
  .venv\Scripts\python -m pip install -r requirements.txt || (echo Не удалось установить компоненты. Проверьте интернет. & pause & exit /b)
)
start "" http://localhost:8080
.venv\Scripts\python -c "from server.main import run; run()"
pause
