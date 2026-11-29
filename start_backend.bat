@echo off
title JARVIS Backend
echo Starting JARVIS Backend on http://localhost:8000
cd /d "%~dp0backend"
call "..\venv\Scripts\activate.bat"
uvicorn main:app --reload --host 0.0.0.0 --port 8000
pause
