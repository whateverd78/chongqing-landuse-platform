@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Chongqing Land Use Platform - Stop

echo ============================================================
echo  Chongqing Land Use Platform - One Click Stop
echo ============================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ports=@(5000,5173); $killed=@(); foreach($p in Get-Process cmd -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -like 'Chongqing Land Use*' }){ try { taskkill /PID $p.Id /T /F | Out-Null; $killed += $p.Id } catch {} }; foreach($port in $ports){ Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { if($_ -and ($killed -notcontains $_)){ try { taskkill /PID $_ /T /F | Out-Null; $killed += $_ } catch {} } } }; Start-Sleep -Seconds 2; $left=@(); foreach($port in $ports){ if(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue){ $left += $port } }; if($left.Count -gt 0){ Write-Host ('[WARN] Still listening on ports: ' + ($left -join ', ')); exit 1 } else { Write-Host '[OK] Backend and frontend stopped.'; exit 0 }"

if errorlevel 1 (
  echo.
  echo You can close the Backend/Frontend console windows manually.
  pause
  exit /b 1
)

echo.
echo Done. The Backend/Frontend console windows were closed.
ping -n 5 127.0.0.1 >nul
exit /b 0
