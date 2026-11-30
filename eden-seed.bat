@echo off
rem Manual mode: eden-seed "XK10 E1L2" [--slot N] [--add]
cd /d "%~dp0"
if not exist vendor\openpyxl python -m pip install --target vendor openpyxl
python -I eden_stats.py %*
