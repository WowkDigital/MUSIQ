@echo off
setlocal enabledelayedexpansion

echo ===================================================
echo Starting Photo Aesthetic Analysis Local Server...
echo ===================================================

:: Check for virtual environment in common paths
if exist "venv\Scripts\activate.bat" (
    echo Activating virtual environment from venv...
    call venv\Scripts\activate.bat
) else if exist ".venv\Scripts\activate.bat" (
    echo Activating virtual environment from .venv...
    call .venv\Scripts\activate.bat
) else (
    echo Virtual environment folder not found. Running with global python...
)

:: Check if Python is accessible
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo Error: Python is not installed or not added to system PATH.
    pause
    exit /b 1
)

:: Execute the launcher script
python run.py
if %errorlevel% neq 0 (
    echo Server process closed with error code %errorlevel%
    pause
)

endlocal
