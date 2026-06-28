@echo off
setlocal

echo Cleaning up previous sessions...
taskkill /F /IM llama-server.exe /T 2>nul
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000') do taskkill /F /PID %%a /T 2>nul
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8080') do taskkill /F /PID %%a /T 2>nul

echo Starting Local Whisper Flow (Unified Base)...

"backend\venv\Scripts\python.exe" "backend\engine.py"
pause
