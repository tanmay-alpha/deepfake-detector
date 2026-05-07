@echo off
setlocal

cd /d "%~dp0"

set "PYTHON_CMD=python"
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.10 or newer and try again.
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating local virtual environment...
  %PYTHON_CMD% -m venv .venv
  if errorlevel 1 exit /b 1
)

call ".venv\Scripts\activate.bat"
echo Installing/upgrading requirements...
python -m pip install --upgrade pip >nul 2>&1
if errorlevel 1 exit /b 1

python -m pip install -r requirements.txt >nul 2>&1
if errorlevel 1 exit /b 1

echo.
echo Running environment checks...
python scripts\check_environment.py

echo.
echo Running setup...
python scripts\setup_project.py

echo.
echo Starting Deepfake Detector...
python main.py
