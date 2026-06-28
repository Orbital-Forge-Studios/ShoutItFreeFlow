@echo off
setlocal enabledelayedexpansion

echo ##########################################
echo #    ShoutIt Free Flow - Installation    #
echo ##########################################
echo.

:: 1. Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Please install Python 3.10+ and add it to PATH.
    pause
    exit /b
)

:: 2. Setup Backend Venv
echo [1/3] Setting up Python virtual environment...
if not exist "backend\venv" (
    python -m venv backend\venv
)

echo [2/3] Installing backend dependencies...
"backend\venv\Scripts\python.exe" -m pip install --upgrade pip
"backend\venv\Scripts\python.exe" -m pip install -r backend\requirements.txt

:: 3. Post-Install Fixes (pywin32)
echo [3/3] Running Windows integration fixes...
"backend\venv\Scripts\python.exe" "backend\venv\Scripts\pywin32_postinstall.py" -install -silent

:: 4. Frontend Setup (Optional/Auto)
if exist "frontend\package.json" (
    npm --version >nul 2>&1
    if %errorlevel% neq 0 (
        echo [WARNING] Node.js/npm not found. Skipping frontend dependency install.
        echo [INFO] If you need to develop the frontend, install Node.js first.
    ) else (
        echo [INFO] Frontend detected. Attempting npm install...
        cd frontend && npm install && cd ..
    )
)

echo.
echo ##########################################
echo #       Installation Complete!         #
echo #   Run Local_Whisper_Flow.cmd to start  #
echo ##########################################
pause
