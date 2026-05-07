@echo off
echo Installing PyInstaller...
call .venv\Scripts\activate.bat
python -m pip install pyinstaller

echo.
echo Compiling Deepfake Detector to an executable...
:: Compile the app. 
:: --noconfirm: overwrite existing build
:: --onedir: creates a folder with the exe (better for big apps with tools)
:: --windowed: hides the console window
:: --add-data: bundles config and tools
pyinstaller --noconfirm --onedir --windowed --name "DeepfakeDetector" --add-data "config.yaml;." --add-data "tools;tools" main.py

echo.
echo Build complete! 
echo You can find the compiled application inside the "dist\DeepfakeDetector" folder.
echo To run it, just double-click "DeepfakeDetector.exe" in that folder.
pause
