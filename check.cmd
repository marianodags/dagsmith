@echo off
setlocal
rem Runs the automatic checks used by CI after dependencies are installed.
rem Stops at the first step that fails. Does not install packages or run live tests.

cd /d "%~dp0backend" || exit /b 1
..\.venv\Scripts\python.exe -m pip check || exit /b 1
..\.venv\Scripts\python.exe -m compileall -q dagsmith tests || exit /b 1

set "DAGSMITH_HOME=%TEMP%\dagsmith-migration-check"
if exist "%DAGSMITH_HOME%" rmdir /s /q "%DAGSMITH_HOME%" || exit /b 1
..\.venv\Scripts\python.exe -c "from dagsmith import db; db.migrate(); print('migrations applied')" || exit /b 1

set "PYTHONUTF8=1"
..\.venv\Scripts\python.exe -m pytest -q -rs -m "not live" || exit /b 1

cd /d "%~dp0" || exit /b 1
call npm --prefix frontend audit --omit=dev --audit-level=high || exit /b 1
call npm --prefix frontend run typecheck || exit /b 1
call npm --prefix frontend test || exit /b 1
call npm --prefix frontend run build || exit /b 1

echo All checks passed. Nothing here tests real hardware.
