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
    echo then run build_exe.bat from inside the extracted folder.
    pause
    exit /b 1
)

echo Installing build requirements...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo ERROR: Failed to install requirements. See the messages above.
    pause
    exit /b 1
)

echo Building the EXE...
python -m PyInstaller --onefile --collect-all playwright --name PDFDownloader pdf_downloader.py
if not exist dist\PDFDownloader.exe (
    echo ERROR: The EXE was not created. See the PyInstaller messages above.
    pause
    exit /b 1
)

echo.
echo Done: dist\PDFDownloader.exe
echo You can copy dist\PDFDownloader.exe anywhere. On its first run it downloads
echo the Chromium browser automatically (~150 MB, one time only).
pause
