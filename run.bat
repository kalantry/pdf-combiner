@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto check_deps

echo Creating virtual environment...
py -3 --version >nul 2>nul
if %errorlevel%==0 (
    py -3 -m venv .venv
) else (
    python -m venv .venv
)
if %errorlevel% neq 0 (
    echo.
    echo Failed to create virtual environment. Install Python 3.9+ and make sure it is on PATH.
    pause
    exit /b 1
)

:check_deps
".venv\Scripts\python.exe" -c "import pymupdf" >nul 2>nul
if %errorlevel% neq 0 (
    echo Installing dependencies from requirements.txt...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
    if %errorlevel% neq 0 (
        echo.
        echo Failed to install dependencies. Check your internet connection and try again.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" app.py
if %errorlevel% neq 0 (
    echo.
    echo pdf-combiner exited with an error.
    pause
    exit /b 1
)
