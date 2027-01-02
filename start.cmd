@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Dagsmith Python environment is missing. Follow the setup steps in README.md first.
  pause
  exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
  echo Node.js and npm are required to build the updated frontend.
  pause
  exit /b 1
)

if not exist "frontend\node_modules\vite\bin\vite.js" (
  echo Frontend dependencies are missing. Run: npm --prefix frontend ci
  pause
  exit /b 1
)

echo Building the updated Dagsmith frontend...
call npm --prefix frontend run build
if errorlevel 1 (
  echo Frontend build failed. Dagsmith was not started.
  pause
  exit /b 1
)

echo Starting Dagsmith. The browser will open automatically.
cd /d "%~dp0backend"
"..\.venv\Scripts\python.exe" -m dagsmith
pause
