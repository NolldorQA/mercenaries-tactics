@echo off
rem =====================================================================
rem   BATTLE BROTHERS - прототип (Python + pygame)
rem   Запуск игры двойным щелчком.
rem
rem   Что делает этот файл:
rem     1. находит установленный Python;
rem     2. находит файл игры (main.py / game.py / единственный .py);
rem     3. при первом запуске создаёт .venv и ставит pygame
rem        (или зависимости из requirements.txt);
rem     4. запускает игру и показывает ошибки, если они есть.
rem
rem   Ключи:  start_game.cmd --reinstall   - пересоздать .venv и зависимости
rem =====================================================================
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title Battle Brothers - prototype
cd /d "%~dp0"
set "PYGAME_HIDE_SUPPORT_PROMPT=1"

echo.
echo  ============================================================
echo    BATTLE BROTHERS  -  прототип
echo    Папка: %CD%
echo  ============================================================
echo.

rem ---------------------------------------------------------------------
rem  1. Поиск Python
rem ---------------------------------------------------------------------
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY ( where python  >nul 2>nul && set "PY=python" )
if not defined PY ( where python3 >nul 2>nul && set "PY=python3" )
if defined PY ( %PY% -c "import sys" >nul 2>nul || set "PY=" )

if not defined PY (
    echo  [ОШИБКА] Python не найден в системе.
    echo.
    echo  Установите Python 3.10+ с https://www.python.org/downloads/
    echo  и при установке обязательно отметьте "Add python.exe to PATH".
    echo  После установки запустите этот файл снова.
    echo.
    start "" "https://www.python.org/downloads/"
    pause
    exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if errorlevel 1 (
    echo  [ОШИБКА] Нужен Python 3.10 или новее, найден более старый.
    %PY% -V
    echo.
    pause
    exit /b 1
)
for /f "delims=" %%V in ('%PY% -V 2^>^&1') do set "PYVER=%%V"
echo  Python : !PYVER!

rem ---------------------------------------------------------------------
rem  2. Поиск файла игры
rem ---------------------------------------------------------------------
set "MAIN="
for %%F in (main.py game.py run.py app.py battle_brothers.py battle.py prototype.py) do (
    if not defined MAIN if exist "%%~F" set "MAIN=%%~F"
)
if not defined MAIN (
    set /a COUNT=0
    for %%F in (*.py) do (
        set /a COUNT+=1
        set "LAST=%%~F"
    )
    if "!COUNT!"=="1" set "MAIN=!LAST!"
)
if not defined MAIN (
    for /d %%D in (src game battle_brothers prototype) do (
        if not defined MAIN (
            for %%F in (main.py game.py run.py) do (
                if not defined MAIN if exist "%%~D\%%~F" (
                    cd /d "%~dp0%%~D"
                    set "MAIN=%%~F"
                )
            )
        )
    )
)
if not defined MAIN (
    echo.
    echo  [ОШИБКА] Не найден файл игры. Положите start_game.cmd в папку
    echo  с .py-файлами прототипа. Найденные файлы Python:
    echo.
    dir /b *.py 2>nul
    echo.
    pause
    exit /b 1
)
echo  Игра   : !MAIN!
echo.

rem ---------------------------------------------------------------------
rem  3. Окружение .venv + зависимости (только при первом запуске)
rem ---------------------------------------------------------------------
set "VENV=%CD%\.venv"
set "VPY=%VENV%\Scripts\python.exe"

if /i "%~1"=="--reinstall" (
    if exist "%VENV%" (
        echo  Удаляю старое окружение .venv ...
        rmdir /s /q "%VENV%"
    )
)

if exist "%VPY%" goto :check_pygame

echo  Первый запуск: создаю изолированное окружение .venv ...
%PY% -m venv "%VENV%" >nul 2>nul
if not exist "%VPY%" (
    echo  [ВНИМАНИЕ] Не удалось создать .venv, использую системный Python.
    set "VPY=%PY%"
    goto :install_sys
)

if exist "requirements.txt" (
    echo  Ставлю зависимости из requirements.txt ...
    "%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt
) else (
    echo  Ставлю pygame ...
    "%VPY%" -m pip install --disable-pip-version-check -q pygame
)
goto :check_pygame

:install_sys
if exist "requirements.txt" (
    %PY% -m pip install --disable-pip-version-check -q --user -r requirements.txt
) else (
    %PY% -m pip install --disable-pip-version-check -q --user pygame
)

:check_pygame
if /i "!VPY!"=="%PY%" (
    %PY% -c "import pygame" >nul 2>nul
) else (
    "%VPY%" -c "import pygame" >nul 2>nul
)
if errorlevel 1 (
    echo  Доустанавливаю pygame ...
    if /i "!VPY!"=="%PY%" (
        %PY% -m pip install --disable-pip-version-check -q --user pygame
    ) else (
        "%VPY%" -m pip install --disable-pip-version-check -q pygame
    )
)

rem ---------------------------------------------------------------------
rem  4. Запуск
rem ---------------------------------------------------------------------
echo.
echo  Запускаю игру... Закройте окно игры или нажмите Ctrl+C здесь.
echo  ------------------------------------------------------------
echo.
if /i "!VPY!"=="%PY%" (
    %PY% "!MAIN!"
) else (
    "%VPY%" "!MAIN!"
)
set "RC=!ERRORLEVEL!"

if not "!RC!"=="0" (
    echo.
    echo  ------------------------------------------------------------
    echo  [ОШИБКА] Игра завершилась с кодом !RC!.
    echo  Текст ошибки выше. Частые причины:
    echo    - не хватает пакета: start_game.cmd --reinstall
    echo    - нет файлов ассетов рядом с .py
    echo    - опечатка в коде прототипа
    echo  ------------------------------------------------------------
    echo.
    pause
)
endlocal
exit /b 0

