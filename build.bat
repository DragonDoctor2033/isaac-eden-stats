@echo off
rem Builds dist\eden-stats.exe (needs: python -m pip install pyinstaller; openpyxl in vendor\)
cd /d "%~dp0"
if not exist vendor\openpyxl python -m pip install --target vendor openpyxl
set PYTHONPATH=vendor
python -m PyInstaller --noconfirm --onefile --console --name eden-stats --distpath dist --workpath build --specpath build ^
  --add-data "%~dp0data\eden_data.json;data" --add-data "%~dp0research\item_stats.json;research" ^
  --hidden-import openpyxl --exclude-module numpy --exclude-module pandas --exclude-module PIL ^
  --exclude-module matplotlib --exclude-module tkinter --exclude-module scipy --exclude-module IPython ^
  --exclude-module lxml --exclude-module pytest eden_stats.py
