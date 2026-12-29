@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Chongqing Land Use Platform - Launcher

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "FRONTEND=%ROOT%frontend"
set "BROWSER_URL=http://127.0.0.1:5173/map"

echo ============================================================
echo  Chongqing Land Use Platform - One Click Start
echo ============================================================
echo.

if not exist "%BACKEND%\.venv\Scripts\python.exe" (
  echo [ERROR] Backend virtual environment was not found:
  echo         %BACKEND%\.venv\Scripts\python.exe
  echo.
  echo Setup once:
  echo   cd /d "%BACKEND%"
  echo   python -m venv .venv
  echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
  echo.
  pause
  exit /b 1
)

where node >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js was not found in PATH. Please install Node.js 18+.
  pause
  exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
  echo [ERROR] npm was not found in PATH. Please install Node.js 18+.
  pause
  exit /b 1
)

if not exist "%FRONTEND%\node_modules" (
  echo [SETUP] Frontend dependencies not found. Running npm install...
  pushd "%FRONTEND%"
  call npm install --no-audit --no-fund
  if errorlevel 1 (
    echo [ERROR] npm install failed.
    popd
    pause
    exit /b 1
  )
  popd
)

call :port_in_use 5000
if errorlevel 1 (
  echo [START] Backend: Flask on http://127.0.0.1:5000
  start "Chongqing Land Use - Backend" /D "%BACKEND%" cmd /k ".venv\Scripts\python.exe run.py"
) else (
  echo [SKIP] Port 5000 is already listening; reusing the running backend.
)

call :port_in_use 5173
if errorlevel 1 (
  echo [START] Frontend: Vite on http://127.0.0.1:5173
  start "Chongqing Land Use - Frontend" /D "%FRONTEND%" cmd /k "npm run dev -- --host 127.0.0.1"
) else (
  echo [SKIP] Port 5173 is already listening; reusing the running frontend.
)

echo.
echo [WAIT] Waiting for backend /api/health ...
call :wait_url "http://127.0.0.1:5000/api/health" 90
if errorlevel 1 (
  echo [ERROR] Backend did not become ready in time.
  echo         Check the "Chongqing Land Use - Backend" window for errors.
  pause
  exit /b 1
)

echo [OK] Backend is ready.
echo [WAIT] Waiting for frontend ...
call :wait_url "http://127.0.0.1:5173/" 90
if errorlevel 1 (
  echo [ERROR] Frontend did not become ready in time.
  echo         Check the "Chongqing Land Use - Frontend" window for errors.
  pause
  exit /b 1
)

echo [OK] Frontend is ready.
echo.
echo ============================================================
echo  Platform is running:
echo    Map:     %BROWSER_URL%
echo    Backend: http://127.0.0.1:5000/api/health
echo  Keep the Backend/Frontend console windows open while using it.
echo  Close those two windows to stop the platform.
echo ============================================================
echo.
start "" "%BROWSER_URL%"
ping -n 9 127.0.0.1 >nul
exit /b 0

:port_in_use
powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Get-NetTCPConnection -LocalPort %~1 -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }" >nul 2>nul
exit /b %errorlevel%

:wait_url
powershell -NoProfile -ExecutionPolicy Bypass -Command "$deadline=(Get-Date).AddSeconds(%~2); while ((Get-Date) -lt $deadline) { try { $r=Invoke-WebRequest '%~1' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch {}; Start-Sleep -Milliseconds 800 }; exit 1" >nul 2>nul
exit /b %errorlevel%
