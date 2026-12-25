@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto check_deps

echo Creating virtual environment...
set "PY_CMD="
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py -3"
) else (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
    if %errorlevel%==0 set "PY_CMD=python"
)

if "%PY_CMD%"=="" (
    echo.
    echo Python 3.9+ was not found on PATH.
    echo Install Python 3.9+ from https://www.python.org/downloads/ ^(not the Microsoft Store stub^) and retry.
    pause
    exit /b 1
)

%PY_CMD% -m venv ".venv"
if %errorlevel% neq 0 (
    echo.
    echo Failed to create virtual environment. Install Python 3.9+ and make sure it is on PATH.
    pause
    exit /b 1
)

:check_deps
".venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)" >nul 2>nul
if %errorlevel% neq 0 (
    echo.
    echo Existing .venv uses Python older than 3.9. Delete .venv and run this script again.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import hashlib, pathlib, pymupdf; h = hashlib.sha256(pathlib.Path('requirements.txt').read_bytes()).hexdigest(); s = pathlib.Path('.venv/.req_stamp'); raise SystemExit(0 if s.is_file() and s.read_text(encoding='utf-8').strip() == h else 1)" >nul 2>nul
if %errorlevel% neq 0 (
    echo Installing dependencies from requirements.txt...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "requirements.txt"
    if %errorlevel% neq 0 (
        echo.
        echo Failed to install dependencies. Check your internet connection and try again.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -c "import hashlib, pathlib; pathlib.Path('.venv/.req_stamp').write_text(hashlib.sha256(pathlib.Path('requirements.txt').read_bytes()).hexdigest(), encoding='utf-8')"
)

".venv\Scripts\python.exe" "app.py" %*
if %errorlevel% neq 0 (
    echo.
    echo pdf-combiner exited with an error.
    pause
    exit /b 1
)
