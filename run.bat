@echo off
rem Единый запуск платформы ForWay (обёртка над run.sh).
rem Двойной клик — продакшн-режим на порту 8000. Аргументы пробрасываются: run.bat --dev, run.bat --build, run.bat --port 9000
setlocal
"C:\Program Files\Git\bin\bash.exe" "%~dp0run.sh" %*
if errorlevel 1 (
    echo.
    echo Запуск завершился с ошибкой. См. сообщения выше.
    pause
)
