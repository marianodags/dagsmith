@echo off
rem Runs every automatic check. Stops at the first group that fails.
cd /d "%~dp0backend" && ..\.venv\Scripts\python.exe -m pytest -q -m "not live" || exit /b 1
cd /d "%~dp0" && call npm --prefix frontend test || exit /b 1
call npm --prefix frontend run build || exit /b 1
echo All checks passed. Nothing here tests real hardware.
