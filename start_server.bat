@echo off
title ERP Auto-Reorder Portal (Localhost)
cd /d "%~dp0"
echo ==========================================================
echo Starting ERP Auto-Reorder & MR Portal on Localhost...
echo ==========================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0server.ps1"
pause
