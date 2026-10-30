@echo off
echo ========================================
echo   ForWay Platform - Server Launcher
echo ========================================
echo.
echo Starting server on http://0.0.0.0:8000
echo.
echo Local access:   http://localhost:8000
echo Network access: http://192.168.21.229:8000
echo.
echo Press Ctrl+C to stop the server
echo ========================================
echo.
python manage.py runserver 0.0.0.0:8000
pause