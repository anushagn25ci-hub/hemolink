@echo off
title HEMOLINK
cd /d "%~dp0backend"
if not exist .venv\Scripts\python.exe (
  echo First start: setting up Python packages. This needs internet and takes a few minutes.
  python -m venv .venv || goto :fail
)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto :fail
echo.
echo HEMOLINK is starting at http://localhost:8000
echo Keep this window open. Press Ctrl+C to stop.
start "" /b cmd /c "timeout /t 6 /nobreak >nul & start http://localhost:8000"
.venv\Scripts\python.exe -m uvicorn main:app --port 8000
pause
exit /b
:fail
echo Setup failed. Check that Python is installed and you are online.
pause
