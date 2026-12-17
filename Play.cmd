@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
python -B "production\runtime.py" play
if errorlevel 1 pause
endlocal
