@echo off
rem Starts the Eden logger. Needs Python 3 and the openpyxl package (installed on first run if missing).
cd /d "%~dp0"
python -c "import openpyxl" 2>nul || python -m pip install --user openpyxl
title Eden stats
python eden_stats.py %*
pause
