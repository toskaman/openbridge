@echo off
title OpenBridge - keep this window open while you use it (close it to quit)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run\run.ps1" %*
if errorlevel 1 (
    echo.
    echo OpenBridge could not start. See the message above.
    pause
)
