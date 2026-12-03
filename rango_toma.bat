@echo off
cd /d "%~dp0"
python rango_toma.py %*
if errorlevel 1 pause
