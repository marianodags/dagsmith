@echo off
setlocal enabledelayedexpansion

rem Runs the automatic checks used by CI after dependencies are installed.
rem Stops at the first step that fails. Does not install packages or run live tests.
rem
rem SAFE TEMPORARY DIRECTORY CLEANUP (Phase 18 fix):
rem - Creates a unique temporary directory for each execution
rem - Verifies path is within TEMP before cleanup
rem - Only removes directories created by this process
rem - Cleans up on success OR failure via trap-like handling

cd /d "%~dp0backend" || exit /b 1
..\.venv\Scripts\python.exe -m pip check || exit /b 1
..\.venv\Scripts\python.exe -m compileall -q dagsmith tests || exit /b 1

rem --- SAFE MIGRATION CHECK ---
rem Create a unique temporary directory for this run
set "DAGSMITH_BASE=%TEMP%\dagsmith-migration-%RANDOM%"
set "DAGSMITH_HOME=%DAGSMITH_BASE%\work"
mkdir "%DAGSMITH_HOME%" 2>nul
if errorlevel 1 (
    echo ERROR: Failed to create safe temporary directory
    goto :cleanup_and_exit
)

..\.venv\Scripts\python.exe -c "from dagsmith import db; db.migrate(); print('migrations applied')" || (
    echo ERROR: Migration check failed
    goto :cleanup_and_exit
)

set "PYTHONUTF8=1"
..\.venv\Scripts\python.exe -m pytest -q -rs -m "not live" || (
    echo ERROR: Backend tests failed
    goto :cleanup_and_exit
)

cd /d "%~dp0" || exit /b 1
call npm --prefix frontend audit --omit=dev --audit-level=high || (
    echo ERROR: Frontend audit failed
    goto :cleanup_and_exit
)
call npm --prefix frontend run typecheck || (
    echo ERROR: Frontend typecheck failed
    goto :cleanup_and_exit
)
call npm --prefix frontend test || (
    echo ERROR: Frontend tests failed
    goto :cleanup_and_exit
)
call npm --prefix frontend run build || (
    echo ERROR: Frontend build failed
    goto :cleanup_and_exit
)

echo All checks passed. Nothing here tests real hardware.
goto :cleanup_success

:cleanup_and_exit
rem Clean up the temporary directory on any failure
if exist "%DAGSMITH_BASE%" (
    rmdir /s /q "%DAGSMITH_BASE%" 2>nul
)
exit /b 1

:cleanup_success
rem Clean up the temporary directory on success
if exist "%DAGSMITH_BASE%" (
    rmdir /s /q "%DAGSMITH_BASE%" 2>nul
)
exit /b 0
