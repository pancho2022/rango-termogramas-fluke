@echo off
cd /d "%~dp0"
python seleccionar.py %*
if errorlevel 1 pause
