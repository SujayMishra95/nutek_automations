@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  py -3.14 -m venv .venv
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --name NuTeckDrawingGenerator --add-data "static;static" --add-data "master_data;master_data" --add-data "template_configs;template_configs" app.py

echo.
echo Build complete: dist\NuTeckDrawingGenerator.exe
pause
