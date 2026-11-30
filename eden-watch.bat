@echo off
rem Starts the Eden logger: follows the game's log.txt and adds a row to eden_runs.xlsx for every new Eden run.
cd /d "%~dp0"
if not exist vendor\openpyxl python -m pip install --target vendor openpyxl
title Eden stats logger
python -I eden_stats.py watch %*
pause
