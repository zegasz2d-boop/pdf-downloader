@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python is not installed or not on PATH.
    echo Install it from https://www.python.org/downloads/ and check "Add python.exe to PATH" during setup.
    pause
    exit /b 1
)

if not exist requirements.txt (
    echo ERROR: requirements.txt not found next to this script.
    echo Extract the ENTIRE ZIP first ^(right-click the ZIP, Extract All^),
    echo then run this file from inside the extracted folder.
    pause
    exit /b 1
)

echo Installing requirements (first run only)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium

echo.
if "%~1"=="" (
    python pdf_downloader.py
) else (
    python pdf_downloader.py "%~1"
)
pause
