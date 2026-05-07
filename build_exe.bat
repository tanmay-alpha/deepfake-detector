@echo off
echo Setting up environment and installing requirements...
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r requirements.txt >nul 2>&1
python -m pip install pyinstaller >nul 2>&1

echo.
echo Running Setup...
python scripts\setup_project.py

echo.
echo Running Tests...
python -m unittest discover -s tests

echo.
echo Compiling code...
python -m compileall -q main.py core gui utils scripts

echo.
echo Compiling Deepfake Detector to an executable...
set "ADD_DATA=--add-data "config.yaml;.""
if exist "tools" set "ADD_DATA=%ADD_DATA% --add-data "tools;tools""
if exist "models\huggingface" set "ADD_DATA=%ADD_DATA% --add-data "models\huggingface;models\huggingface""

pyinstaller --noconfirm --onedir --windowed --name "DeepfakeDetector" %ADD_DATA% main.py

echo.
echo Build complete! 
echo You can find the compiled application inside the "dist\DeepfakeDetector" folder.
echo To run it, just double-click "DeepfakeDetector.exe" in that folder.
pause
