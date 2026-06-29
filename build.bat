@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  python -m venv .venv
  if errorlevel 1 exit /b 1
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" build.py

echo.
echo Built: %~dp0dist\DevProcessWidget.exe
echo Settings copied to: %~dp0dist\settings.json
pause
