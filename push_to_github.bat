@echo off
title Push to GitHub (erp-auto-mr-system)
cd /d "%~dp0"

echo ==========================================================
echo  Pushing ERP Auto-Reorder Project to GitHub
echo  Target: https://github.com/vikasshettybagodi/erp-auto-mr-system.git
echo ==========================================================

:: Add Git to PATH if not already present
set "PATH=%LOCALAPPDATA%\Programs\Git\cmd;%LOCALAPPDATA%\Programs\Git\bin;C:\Program Files\Git\cmd;%PATH%"

echo [1/5] Initializing Git repository...
if not exist ".git" (
    git init
    git branch -M main
)

echo [2/5] Setting remote repository origin...
git remote remove origin >nul 2>nul
git remote add origin https://github.com/vikasshettybagodi/erp-auto-mr-system.git

echo [3/5] Staging files...
git add .

echo [4/5] Committing changes...
git commit -m "feat: complete ERP inventory auto-reorder & auto MR engine with Supabase integration"

echo [5/5] Pushing to GitHub (main branch)...
git push -u origin main

if %errorlevel% equ 0 (
    echo.
    echo ==========================================================
    echo  SUCCESS! Your code is now live on GitHub:
    echo  https://github.com/vikasshettybagodi/erp-auto-mr-system
    echo ==========================================================
) else (
    echo.
    echo [NOTE] If a browser window opens for GitHub sign-in, please approve the login to complete the push.
)

pause
