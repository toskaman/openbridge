@echo off
chcp 65001 >nul
setlocal
title OpenBridge Installer / Installateur OpenBridge
cd /d "%~dp0"
echo ============================================================
echo   OpenBridge - installation en un double-clic / one click
echo ============================================================
echo   [EN] Installs the DEMO edition by downloading the latest
echo        GitHub release zip - does NOT run this local clone.
echo        To run a local clone directly, double-click:
echo        Start OpenBridge.cmd
echo.
echo   [FR] Installe l'edition DEMO en telechargeant le dernier
echo        zip de release GitHub - n'execute PAS ce clone local.
echo        Pour lancer un clone local directement, double-cliquez :
echo        Start OpenBridge.cmd
echo ============================================================
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12; Invoke-Expression (Invoke-RestMethod -UseBasicParsing 'https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.ps1')"
if errorlevel 1 goto :failed
echo.
echo ============================================================
echo   Installation terminee / Installation complete
echo   OpenBridge should open in your browser now.
echo   OpenBridge doit s'ouvrir dans votre navigateur.
echo ============================================================
pause
exit /b 0
:failed
echo.
echo ============================================================
echo   L'installation a echoue / Installation failed.
echo   Verifiez votre connexion Internet puis relancez ce fichier.
echo   Check your internet connection, then run this file again.
echo   Details: %%LOCALAPPDATA%%\OpenBridge\logs\install-*.log
echo ============================================================
pause
exit /b 1
