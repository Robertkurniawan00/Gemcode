@echo off
setlocal
title GemCode IDE Launcher
echo ========================================================
echo   Launching GemCode IDE...
echo   Default Model: gemini-flash-lite-latest (Multi-Model Ready)
echo ========================================================
echo.

set "PY_CMD=python"
if exist ".venv\Scripts\python.exe" (
    set "PY_CMD=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PY_CMD=venv\Scripts\python.exe"
)

"%PY_CMD%" main.py %*
set "EXIT_CODE=%ERRORLEVEL%"

if %EXIT_CODE% EQU 0 (
    endlocal
    exit /b 0
)

if %EXIT_CODE% EQU 2 (
    endlocal
    exit /b 2
)

echo %* | findstr /I "\-\-cli \-\-headless \-\-browser \-\-help \-h" >nul
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [Notice] Desktop UI window closed or encountered an issue.
    echo Trying fallback to Web Browser mode...
    "%PY_CMD%" main.py --browser %*
    set "EXIT_CODE=%ERRORLEVEL%"
)

if %EXIT_CODE% NEQ 0 (
    pause
)
endlocal
exit /b %EXIT_CODE%
