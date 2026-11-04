@echo off
title ERP Auto Reorder System - Health & Functionality Check
echo ======================================================================
echo    ERP Auto Reorder & MR System - Automated Verification Test
echo ======================================================================
echo.
echo Running diagnostic suite with Python 3.12...
"C:\Users\Vikas\AppData\Local\Programs\Python\Python312\python.exe" "%~dp0verify_system.py"
echo.
pause
