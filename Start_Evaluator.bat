@echo off
title Exam Evaluator - Secure Boot
echo [1/2] Initializing Portable AI Engine...

:: This command ensures the script knows it's running from the USB root
cd /d "%~dp0"

:: Stop any stale Flask server that is still holding port 5000.
:: Without this, Chrome can keep showing output from an older Python process.
echo [2/3] Clearing old server on port 5000...
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /R /C:":5000 .*LISTENING"') do (
    taskkill /PID %%p /F >nul 2>nul
)

:: Launch Umi-OCR silently in background — no wait needed
echo [3/3] Starting Umi-OCR Engine in background...
start "" ".\Engine\Umi-OCR\Umi-OCR_Paddle_v2.1.5\Umi-OCR.exe"

:: Start Flask immediately — browser opens at once, Umi-OCR loads in parallel
echo [4/4] Starting Server and Dashboard...
.\Engine\python.exe .\Backend\server.py

pause