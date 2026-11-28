@echo off
title ZENO AI Assistant
cd /d "%~dp0"
echo ========================================================
echo               Starting ZENO AI Assistant
echo ========================================================
echo.
start "" /b ".venv\Scripts\pythonw.exe" zeno_hotkey.pyw
".venv\Scripts\python.exe" main.py
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] ZENO exited with code %errorlevel%.
    pause
)
