@echo off
setlocal enabledelayedexpansion

echo ====================================================
echo           MEMENTO MORI - WINDOWS SETUP
echo ====================================================
echo.

cd /d "%~dp0"

:: ---------------------------------------------------------------
:: 1. Locate Python
:: ---------------------------------------------------------------
set "PY_CMD="
python --version >nul 2>&1
if %errorlevel% equ 0 set "PY_CMD=python"
if not defined PY_CMD (
    py -3 --version >nul 2>&1
    if !errorlevel! equ 0 set "PY_CMD=py -3"
)
if not defined PY_CMD (
    echo [ERROR] Python was not found.
    echo         Install Python 3.10+ from python.org and tick "Add python.exe to PATH".
    pause
    exit /b 1
)
echo [1/5] Found Python:
%PY_CMD% --version

:: ---------------------------------------------------------------
:: 2. Virtual environment (reused if it already exists)
:: ---------------------------------------------------------------
if exist "venv\Scripts\pythonw.exe" (
    echo [2/5] Reusing existing virtual environment.
) else (
    echo [2/5] Creating virtual environment...
    %PY_CMD% -m venv venv
    if !errorlevel! neq 0 (
        echo [ERROR] Failed to create the virtual environment.
        echo         If Python was installed from the Microsoft Store, reinstall it
        echo         from python.org instead - the Store build restricts venv creation.
        pause
        exit /b 1
    )
)

set "VENV_PY=%~dp0venv\Scripts\python.exe"
set "VENV_PYW=%~dp0venv\Scripts\pythonw.exe"
if not exist "%VENV_PY%" (
    echo [ERROR] Virtual environment looks incomplete - "%VENV_PY%" is missing.
    echo         Delete the "venv" folder and run this installer again.
    pause
    exit /b 1
)

:: ---------------------------------------------------------------
:: 3. Dependencies
:: ---------------------------------------------------------------
echo [3/5] Installing dependencies (Pillow, screeninfo)...
"%VENV_PY%" -m pip install --upgrade pip --quiet
"%VENV_PY%" -m pip install Pillow screeninfo --quiet
if %errorlevel% neq 0 (
    echo [WARN] Could not install one or more optional packages.
    echo        The app still runs: Pillow only adds the background image,
    echo        screeninfo only improves multi-monitor placement.
)

:: ---------------------------------------------------------------
:: 4. Verify the app is actually healthy before registering it
:: ---------------------------------------------------------------
echo [4/5] Verifying installation...
"%VENV_PY%" memento_mori.py --check
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] The self-check failed - see the messages above.
    echo         Startup registration was skipped so a broken app is not
    echo         launched on every login. Fix the problems and re-run this file.
    pause
    exit /b 1
)

:: ---------------------------------------------------------------
:: 5. Register for login via the app itself
::    (writes HKCU\...\Run and clears any old Startup-folder shortcut,
::     so there is exactly one launch mechanism instead of two)
:: ---------------------------------------------------------------
echo [5/5] Registering to start at login...
"%VENV_PYW%" memento_mori.py --install
if %errorlevel% neq 0 (
    echo [ERROR] Could not register the startup entry.
    pause
    exit /b 1
)

echo.
echo ====================================================
echo   SUCCESS - Memento Mori will start on login.
echo.
echo   Right-click the widget for: new fate, quotes file,
echo   reload quotes, auto-fit height, log file, quit.
echo.
echo   To remove:  venv\Scripts\pythonw.exe memento_mori.py --uninstall
echo   To inspect: venv\Scripts\python.exe  memento_mori.py --status
echo ====================================================
echo.

echo Starting Memento Mori...
start "" "%VENV_PYW%" memento_mori.py

pause
