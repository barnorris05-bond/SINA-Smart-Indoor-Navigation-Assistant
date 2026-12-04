@echo off
REM start-windows.bat
REM Launch SINA with Python backend and Electron frontend on Windows

echo Starting SINA on Windows...

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.10+ from python.org
    pause
    exit /b 1
)

REM Check Node
node --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Node.js not found. Install Node.js 22+ from nodejs.org
    pause
    exit /b 1
)

REM Start Python backend in background
echo Starting Python backend...
start /B python main.py --telemetry-port 8765

REM Wait for backend
timeout /t 2 /nobreak >nul

REM Start Electron frontend
echo Starting Electron frontend...
cd frontend
npm run electron:dev

REM Cleanup on exit
taskkill /IM python.exe /F >nul 2>&1