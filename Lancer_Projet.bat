@echo off
title Antigravity Offline Studio
chcp 65001 >nul
echo ========================================================
echo   🌌 Lancement d'Antigravity Offline Studio...
echo ========================================================
echo.
cd /d "%~dp0"
python server.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERREUR] Impossible de lancer python. Verifiez que Python est installe.
    pause
)
