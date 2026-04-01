@echo off
setlocal enabledelayedexpansion

echo ====================================================
echo           MEMENTO MORI - WINDOWS SETUP
echo ====================================================

:: 1. Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python was not found. Please install Python and check "Add to PATH".
    pause
    exit /b
)

:: 2. Create Virtual Environment
echo [1/3] Creating virtual environment...
python -m venv venv
if %errorlevel% neq 0 (
    echo [ERROR] Failed to create venv.
    pause
    exit /b
)

:: 3. Install Dependencies
echo [2/3] Installing Pillow (for background image)...
.\venv\Scripts\pip install Pillow --quiet
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install Pillow.
    pause
    exit /b
)

:: 4. Create Startup Shortcut (using a temporary VBScript)
echo [3/3] Adding to Windows Startup...
set "SCRIPT_PATH=%~dp0memento_mori.py"
set "PYTHONW_PATH=%~dp0venv\Scripts\pythonw.exe"
set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "SHORTCUT=%STARTUP_DIR%\MementoMori.lnk"

set "VBS_SCRIPT=%TEMP%\memento_shortcut.vbs"
echo Set oWS = WScript.CreateObject("WScript.Shell") > "%VBS_SCRIPT%"
echo sLinkFile = "%SHORTCUT%" >> "%VBS_SCRIPT%"
echo Set oLink = oWS.CreateShortcut(sLinkFile) >> "%VBS_SCRIPT%"
echo oLink.TargetPath = "%PYTHONW_PATH%" >> "%VBS_SCRIPT%"
echo oLink.Arguments = """%SCRIPT_PATH%""" >> "%VBS_SCRIPT%"
echo oLink.WorkingDirectory = "%~dp0" >> "%VBS_SCRIPT%"
echo oLink.Save >> "%VBS_SCRIPT%"

cscript /nologo "%VBS_SCRIPT%"
del "%VBS_SCRIPT%"

echo.
echo ====================================================
echo   SUCCESS! The clock is now set to start on login.
echo   Check your Startup folder to confirm.
echo ====================================================
echo.
pause