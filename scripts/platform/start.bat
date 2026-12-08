@echo off
title ProvenanceHub Platform Runner
setlocal enabledelayedexpansion

:: ==============================================================================
:: ProvenanceHub Platform - Windows Startup Script
:: Starts Platform API (FastAPI + MCP) and Web Console (Vite React)
:: Flags: -b / --background (run headless), --no-browser (skip opening browser)
:: ==============================================================================

set "REPO_ROOT=%~dp0..\.."
for %%I in ("%REPO_ROOT%") do set "REPO_ROOT=%%~fI"
cd /d "%REPO_ROOT%"

echo ============================================================
echo           Starting ProvenanceHub Platform
echo ============================================================
echo.

:: 1. Parse flags
set "BG_MODE=false"
set "NO_BROWSER=false"
:parse_args
if "%~1"=="" goto :args_done
if /I "%~1"=="-b" set "BG_MODE=true"
if /I "%~1"=="--background" set "BG_MODE=true"
if /I "%~1"=="--no-browser" set "NO_BROWSER=true"
shift
goto :parse_args
:args_done

:: 2. Python environment check
if exist "%REPO_ROOT%\.venv\Scripts\python.exe" (
    set "PYTHON_BIN=%REPO_ROOT%\.venv\Scripts\python.exe"
    echo [INFO] Using virtual environment: .venv
) else if exist "%REPO_ROOT%\venv\Scripts\python.exe" (
    set "PYTHON_BIN=%REPO_ROOT%\venv\Scripts\python.exe"
    echo [INFO] Using virtual environment: venv
) else (
    where python >nul 2>&1
    if !ERRORLEVEL! EQU 0 (
        set "PYTHON_BIN=python"
        echo [INFO] Using system Python from PATH.
    ) else (
        echo [ERROR] Python 3 not found in PATH or .venv.
        echo Please setup virtual environment: python -m venv .venv ^&^& .venv\Scripts\pip install -e ".[dev]"
        exit /b 1
    )
)

:: 3. Node.js & npm check
where npm >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] npm not found in PATH. Please install Node.js and npm.
    exit /b 1
)

:: 4. Install frontend dependencies if missing
if not exist "%REPO_ROOT%\services\web_ui\node_modules\" (
    echo [INFO] Installing Web Console dependencies (npm install)...
    pushd "%REPO_ROOT%\services\web_ui"
    call npm install
    popd
)

:: 5. Ensure runtime directories & .env exist
if not exist "%REPO_ROOT%\logs" mkdir "%REPO_ROOT%\logs"
if not exist "%REPO_ROOT%\.pids" mkdir "%REPO_ROOT%\.pids"
if not exist "%REPO_ROOT%\.env" (
    if exist "%REPO_ROOT%\.env.example" (
        copy "%REPO_ROOT%\.env.example" "%REPO_ROOT%\.env" >nul
        echo [INFO] Created .env from .env.example.
    )
)

:: 6. Check & configure database connectivity
"%PYTHON_BIN%" -c "import socket, sys; s = socket.socket(); s.settimeout(1); sys.exit(0 if s.connect_ex(('127.0.0.1', 5432)) == 0 else 1)" >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    echo [OK] PostgreSQL detected on port 5432.
    if not defined DATABASE_URL set "DATABASE_URL=postgresql+asyncpg://postgres:postgres_dev_secret@localhost:5432/platform_db"
) else (
    echo [INFO] PostgreSQL not active on port 5432. Using local SQLite: platform.db
    if not defined DATABASE_URL set "DATABASE_URL=sqlite+aiosqlite:///platform.db"
)

:: 7. Initialize database schema and default records
echo [INFO] Initializing database schema and default records...
"%PYTHON_BIN%" "%REPO_ROOT%\scripts\init_local_db.py"

:: 8. Clean up previous session before starting
call "%REPO_ROOT%\scripts\platform\stop.bat" --quiet >nul 2>&1

:: 9. Launch Services and record PIDs
if "%BG_MODE%"=="true" (
    echo [INFO] Launching Platform API in background (port 8336)...
    powershell -NoProfile -Command "$p = Start-Process -FilePath '%PYTHON_BIN%' -ArgumentList '-m','uvicorn','services.platform_api.src.main:app','--host','0.0.0.0','--port','8336' -WorkingDirectory '%REPO_ROOT%' -RedirectStandardOutput '%REPO_ROOT%\logs\platform_api.log' -RedirectStandardError '%REPO_ROOT%\logs\platform_api.err.log' -WindowStyle Hidden -PassThru; Set-Content -Path '%REPO_ROOT%\.pids\api.pid' -Value $p.Id"

    echo [INFO] Launching Web Console in background (port 3336)...
    powershell -NoProfile -Command "$p = Start-Process -FilePath 'npm.cmd' -ArgumentList 'run','dev','--','--host','0.0.0.0','--port','3336' -WorkingDirectory '%REPO_ROOT%\services\web_ui' -RedirectStandardOutput '%REPO_ROOT%\logs\web_ui.log' -RedirectStandardError '%REPO_ROOT%\logs\web_ui.err.log' -WindowStyle Hidden -PassThru; Set-Content -Path '%REPO_ROOT%\.pids\web.pid' -Value $p.Id"
) else (
    echo [INFO] Launching Platform API console window (port 8336)...
    start "ProvenanceHub-API" cmd /k "title ProvenanceHub-API (Port 8336) && cd /d "%REPO_ROOT%" && "%PYTHON_BIN%" -m uvicorn services.platform_api.src.main:app --host 0.0.0.0 --port 8336"

    echo [INFO] Launching Web Console window (port 3336)...
    start "ProvenanceHub-WebConsole" cmd /k "title ProvenanceHub-WebConsole (Port 3336) && cd /d "%REPO_ROOT%\services\web_ui" && npm run dev -- --host 0.0.0.0 --port 3336"
)

:: 10. Health check wait loop
echo [INFO] Waiting for Platform API to become ready...
set "API_READY=false"
for /l %%i in (1,1,20) do (
    "%PYTHON_BIN%" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8336/healthz', timeout=1)" >nul 2>&1
    if !ERRORLEVEL! EQU 0 (
        set "API_READY=true"
        goto :api_ready
    )
    timeout /t 1 /nobreak >nul
)

:api_ready
if "%API_READY%"=="true" (
    echo [OK] Platform API is healthy!
) else (
    echo [WARNING] Platform API is taking longer than expected. Check logs\platform_api.log
)

:: 11. Check companion infrastructure status
set "RUSTFS_STATUS=Offline (Start via: make infra-up)"
"%PYTHON_BIN%" -c "import socket, sys; sys.exit(0 if socket.socket().connect_ex(('127.0.0.1', 9000)) == 0 else 1)" >nul 2>&1
if !ERRORLEVEL! EQU 0 set "RUSTFS_STATUS=Online (http://localhost:9000)"

set "MLFLOW_STATUS=Offline (Start via: make infra-up)"
"%PYTHON_BIN%" -c "import socket, sys; sys.exit(0 if socket.socket().connect_ex(('127.0.0.1', 5000)) == 0 else 1)" >nul 2>&1
if !ERRORLEVEL! EQU 0 set "MLFLOW_STATUS=Online (http://localhost:5000)"

set "LAKEFS_STATUS=Offline (Start via: make infra-up)"
"%PYTHON_BIN%" -c "import socket, sys; sys.exit(0 if socket.socket().connect_ex(('127.0.0.1', 8005)) == 0 else 1)" >nul 2>&1
if !ERRORLEVEL! EQU 0 set "LAKEFS_STATUS=Online (http://localhost:8005)"

set "GITLAB_STATUS=Offline (Start via: make gitlab-up)"
"%PYTHON_BIN%" -c "import socket, sys; sys.exit(0 if socket.socket().connect_ex(('127.0.0.1', 8929)) == 0 else 1)" >nul 2>&1
if !ERRORLEVEL! EQU 0 set "GITLAB_STATUS=Online (http://localhost:8929)"

:: 12. Summary
echo.
echo ============================================================
echo           ProvenanceHub Platform is Ready!
echo ============================================================
echo   Web Console:     http://localhost:3336
echo   Platform API:    http://localhost:8336
echo   MCP Endpoint:    http://localhost:8336/api/v1/mcp
echo   Swagger Docs:    http://localhost:8336/docs
echo ------------------------------------------------------------
echo   Companion Engines:
echo   Storage (RustFS): %RUSTFS_STATUS%
echo   Data (lakeFS):    %LAKEFS_STATUS%
echo   MLflow:           %MLFLOW_STATUS%
echo   GitLab:           %GITLAB_STATUS%
echo ------------------------------------------------------------
echo   Stop Command:    scripts\platform\stop.bat
echo ============================================================
echo.

if "%BG_MODE%"=="false" if "%NO_BROWSER%"=="false" (
    start http://localhost:3336
)
