@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not defined MERCENARIES_PYTHON (
    if exist "%~dp0.venv\Scripts\python.exe" (
        set "MERCENARIES_PYTHON=%~dp0.venv\Scripts\python.exe"
    ) else (
        set "MERCENARIES_PYTHON=python"
    )
)
"%MERCENARIES_PYTHON%" --version
if errorlevel 1 (
    echo [ERROR] Python 3.10+ is required. Install Python or set MERCENARIES_PYTHON.
    exit /b 1
)
if not "%~1"=="" set "GODOT_EXE=%~1"
if not defined GODOT_EXE (
    where godot.exe >nul 2>&1
    if not errorlevel 1 set "GODOT_EXE=godot.exe"
)
if not defined GODOT_EXE (
    where godot4.exe >nul 2>&1
    if not errorlevel 1 set "GODOT_EXE=godot4.exe"
)
if not defined GODOT_EXE (
    echo [ERROR] Set GODOT_EXE or pass the full path to the Godot 4.4.1 executable:
    echo start_godot.cmd "C:\Godot\Godot_v4.4.1-stable_win64.exe"
    exit /b 1
)
"%GODOT_EXE%" --path "%~dp0godot"
set "EXIT_CODE=%ERRORLEVEL%"
exit /b %EXIT_CODE%
