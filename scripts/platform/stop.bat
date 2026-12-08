@echo off
title ProvenanceHub Platform - Stop Script
setlocal enabledelayedexpansion

:: ==============================================================================
:: ProvenanceHub Platform - Windows Stop Script
:: Terminates Platform API and Web Console processes by PID and listening ports
:: ==============================================================================

set "REPO_ROOT=%~dp0..\.."
for %%I in ("%REPO_ROOT%") do set "REPO_ROOT=%%~fI"
cd /d "%REPO_ROOT%"

set "QUIET=false"
if /I "%~1"=="--quiet" set "QUIET=true"

if "%QUIET%"=="false" (
    echo ============================================================
    echo          Stopping ProvenanceHub Platform...
    echo ============================================================
    echo.
)

:: 1. Terminate tracked PIDs from .pids\*.pid
for %%F in (api.pid web.pid) do (
    if exist "%REPO_ROOT%\.pids\%%F" (
        set /p TARGET_PID=<"%REPO_ROOT%\.pids\%%F"
        if defined TARGET_PID (
            if "%QUIET%"=="false" echo [INFO] Stopping %%F (PID: !TARGET_PID!)...
            taskkill /F /T /PID !TARGET_PID! >nul 2>&1
        )
        del /f /q "%REPO_ROOT%\.pids\%%F" >nul 2>&1
    )
)

:: 2. Terminate named console windows (foreground mode)
taskkill /FI "WINDOWTITLE eq ProvenanceHub-API*" /F /T >nul 2>&1
taskkill /FI "WINDOWTITLE eq ProvenanceHub-WebConsole*" /F /T >nul 2>&1

:: 3. Free ports 8336 (API) and 3336 (Web Console) if still bound
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8336 ^| findstr LISTENING 2^>nul') do (
    taskkill /F /T /PID %%a >nul 2>&1
)
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :3336 ^| findstr LISTENING 2^>nul') do (
    taskkill /F /T /PID %%a >nul 2>&1
)

if exist "%REPO_ROOT%\.pids" del /f /q "%REPO_ROOT%\.pids\*.pid" >nul 2>&1

if "%QUIET%"=="false" (
    echo.
    echo ============================================================
    echo      [OK] ProvenanceHub Platform has been shut down.
    echo ============================================================
    echo.
)
