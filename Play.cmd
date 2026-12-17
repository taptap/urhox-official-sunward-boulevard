@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
python -B "production\runtime.py" play -demo %*
if errorlevel 1 pause
endlocal
