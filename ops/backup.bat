@echo off
rem Резервное копирование БД ForWay (обёртка над backup.sh для «Планировщика заданий» Windows).
rem Настройка: Планировщик заданий -> Создать задачу -> Ежедневно, время 02:00,
rem действие: этот файл (запускать независимо от входа пользователя).
setlocal
"C:\Program Files\Git\bin\bash.exe" "%~dp0backup.sh" >> "%~dp0..\backups\backup.log" 2>&1
