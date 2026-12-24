@echo off
cd /d "%~dp0"

REM Activate Anaconda base environment
call "C:\Users\mega\anaconda3\Scripts\activate.bat" base
if errorlevel 1 goto failed

REM Check server file
if not exist "main.py" goto failed

REM Open Swagger UI after 5 seconds
start "" cmd /c "timeout /t 5 /nobreak >nul & start http://127.0.0.1:8000/docs"

REM Start FastAPI server
python -m uvicorn main:app --host 127.0.0.1 --port 8000

if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo [ERROR] Failed to start FastAPI server.
pause
exit /b 1