@echo off
rem Starts the Eden logger: follows the game's log.txt and adds a row to eden_runs.xlsx for every new Eden run.
cd /d "%~dp0"
if not exist vendor\openpyxl python -m pip install --target vendor openpyxl
python -I -c "import PIL" 2>nul || if not exist vendor\PIL python -m pip install --target vendor pillow
title Eden stats logger
python -I eden_stats.py watch %*
pause
