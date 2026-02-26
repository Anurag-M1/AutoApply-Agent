@echo off
setlocal enabledelayedexpansion

echo [1/5] Detecting Python...
set "PYTHON_CMD="
py -3 --version >nul 2>&1
if %errorlevel%==0 (
    set "PYTHON_CMD=py -3"
) else (
    python --version >nul 2>&1
    if %errorlevel%==0 (
        set "PYTHON_CMD=python"
    )
)

if "%PYTHON_CMD%"=="" (
    echo Python 3 was not found in PATH.
    echo Install Python 3 and rerun this script.
    exit /b 1
)

echo [2/5] Checking pip...
%PYTHON_CMD% -m pip --version >nul 2>&1
if not %errorlevel%==0 (
    echo pip is missing. Try: %PYTHON_CMD% -m ensurepip --upgrade
    exit /b 1
)

echo [3/5] Checking Google Chrome...
set "CHROME_OK=0"
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "CHROME_OK=1"
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "CHROME_OK=1"
if %CHROME_OK%==0 (
    echo Google Chrome not found in standard install paths.
    echo Install Chrome from https://www.google.com/chrome/
    exit /b 1
)

echo [4/5] Installing Python packages...
%PYTHON_CMD% -m pip install --upgrade pip setuptools
%PYTHON_CMD% -m pip install undetected-chromedriver selenium pyautogui google-generativeai

echo [5/5] Optional ChromeDriver install...
where winget >nul 2>&1
if %errorlevel%==0 (
    winget install --id Google.ChromeDriver --silent --accept-package-agreements --accept-source-agreements >nul 2>&1
)

echo.
echo Setup complete for Windows.
echo Next steps:
echo 1. Update config files in /config ^(especially secrets.py, search.py, questions.py^).
echo 2. Run dashboard UI ^(recommended^): %PYTHON_CMD% ui_dashboard.py
echo 3. Or run bot directly: %PYTHON_CMD% runAiBot.py
echo.
echo Designed and Developed by Anurag Singh

exit /b 0
