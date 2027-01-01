@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0"
if errorlevel 1 goto path_error
title Mercenaries Tactics
set "PYGAME_HIDE_SUPPORT_PROMPT=1"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "VENV_PY=.venv\Scripts\python.exe"
set "REINSTALL="

if not exist "main.py" goto missing_files
if not exist "requirements.txt" goto missing_files
if not exist "tools\check_python.py" goto missing_files

if /i "%~1"=="--reinstall" goto reinstall
goto find_venv

:reinstall
if not "%~2"=="" goto usage_error
set "REINSTALL=1"
if exist ".venv" rmdir /s /q ".venv"
if exist ".venv" goto venv_error

:find_venv
if exist "%VENV_PY%" goto check_venv
echo [INFO] Creating a Python 3.10+ virtual environment...
where python.exe >nul 2>&1
if errorlevel 1 goto try_py
python.exe tools\check_python.py >nul 2>&1
if errorlevel 1 goto try_py
python.exe -m venv ".venv"
if errorlevel 1 goto venv_error
goto check_venv

:try_py
where py.exe >nul 2>&1
if errorlevel 1 goto python_error
py.exe -3 tools\check_python.py >nul 2>&1
if errorlevel 1 goto python_error
py.exe -3 -m venv ".venv"
if errorlevel 1 goto venv_error

:check_venv
if not exist "%VENV_PY%" goto venv_error
"%VENV_PY%" tools\check_python.py >nul 2>&1
if errorlevel 1 goto venv_error
"%VENV_PY%" -c "import pygame" >nul 2>&1
if not errorlevel 1 goto launch
echo [INFO] Installing game dependencies...
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto install_error
"%VENV_PY%" -c "import pygame" >nul 2>&1
if errorlevel 1 goto install_error

:launch
echo [INFO] Starting Mercenaries Tactics...
if defined REINSTALL goto launch_reinstall
"%VENV_PY%" main.py %*
set "RC=%ERRORLEVEL%"
goto finished

:launch_reinstall
"%VENV_PY%" main.py
set "RC=%ERRORLEVEL%"
goto finished

:missing_files
echo [ERROR] Game files are missing. Extract or clone the entire repository.
goto failed

:python_error
echo [ERROR] Python 3.10 or newer is required.
echo Install Python from https://www.python.org/downloads/ and enable PATH.
goto failed

:venv_error
echo [ERROR] Could not create or use .venv.
echo Run start_game.cmd --reinstall to recreate the environment.
goto failed

:install_error
echo [ERROR] Could not install game dependencies. See pip output above.
goto failed

:usage_error
echo [ERROR] Use --reinstall by itself, or pass normal game arguments.
goto failed

:failed
set "RC=1"

:finished
if "%RC%"=="0" goto done
echo [ERROR] Launch failed with exit code %RC%.
if not defined CI pause

:done
popd
endlocal & exit /b %RC%

:path_error
echo [ERROR] Could not open the game directory.
if not defined CI pause
endlocal & exit /b 1
