@echo off
title JARVIS v3.0 — Starting Offline Desktop Assistant
echo.
echo  =============================================
echo   J.A.R.V.I.S  v3.0  (Offline-First Windows)
echo  =============================================
echo.
echo  [1/3] Starting Backend (port 8000)...
start "JARVIS Backend" cmd /k "cd /d "%~dp0backend" && ..\venv\Scripts\activate && uvicorn main:app --reload --host 127.0.0.1 --port 8000"

timeout /t 3 /nobreak > nul

echo  [2/3] Starting Frontend HUD (port 3000)...
start "JARVIS Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev"

timeout /t 3 /nobreak > nul

echo  [3/3] Starting Windows System Tray Launcher...
start "JARVIS Tray" /min cmd /c "cd /d "%~dp0backend" && ..\venv\Scripts\activate && python tray_launcher.py"

echo  Opening JARVIS Cockpit...
start http://localhost:3000

echo.
echo  JARVIS v3.0 is running!
echo   HUD:     http://localhost:3000
echo   Backend: http://127.0.0.1:8000
echo.
pause
