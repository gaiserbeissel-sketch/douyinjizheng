@echo off
title DouyinMatrixStarter

echo ==========================================
echo    Douyin Matrix Backend Starter
echo ==========================================

set PYTHON_HOME=C:\Program Files\Python311

REM Step 1: Kill port 8000
echo [Step 1] Killing port 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8000') do (
    taskkill /F /PID %%a >nul 2>&1
)

REM Step 2: Kill worker processes
echo [Step 2] Killing worker processes...
taskkill /F /FI "WINDOWTITLE eq *video_worker*" >nul 2>&1
taskkill /F /FI "IMAGENAME eq pythonw.exe" >nul 2>&1
taskkill /F /FI "IMAGENAME eq python.exe" >nul 2>&1

REM Step 3: Wait
timeout /t 1 /nobreak >nul

REM Step 4: Start Backend (visible for debug)
echo [Step 3] Starting backend...
cd /d "%~dp0"
start "Backend-Debug" "%PYTHON_HOME%\python.exe" "backend\main.py"

timeout /t 5 /nobreak >nul

REM Step 5: Start Worker (visible for debug)
echo [Step 4] Starting worker...
start "Worker-Debug" "%PYTHON_HOME%\python.exe" "worker\video_worker.py"

REM Step 6: Wait for services
echo [Step 5] Waiting for services...
ping -n 8 127.0.0.1 >nul

REM Step 7: Check result
curl -s http://127.0.0.1:8000 >nul 2>&1
if not errorlevel 1 (
    echo.
    echo [OK] Services started successfully!
    start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" "http://127.0.0.1:8000"
    exit
) else (
    echo.
    echo [ERROR] Failed to start. Check the debug windows for errors.
    pause
)
