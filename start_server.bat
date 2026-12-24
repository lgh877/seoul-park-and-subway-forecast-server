@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  set "PYTHON=.venv\Scripts\python.exe"
) else (
  if not defined CONDA_PREFIX if exist "%USERPROFILE%\anaconda3\Scripts\activate.bat" call "%USERPROFILE%\anaconda3\Scripts\activate.bat" base
  set "PYTHON=python"
)
if not defined OMP_NUM_THREADS set OMP_NUM_THREADS=2
if not defined OPENBLAS_NUM_THREADS set OPENBLAS_NUM_THREADS=1
echo User    http://127.0.0.1:8000/user/
echo Admin   http://127.0.0.1:8000/admin/
echo Swagger http://127.0.0.1:8000/docs
start "" /b powershell -NoProfile -Command "for ($i=0; $i -lt 90; $i++) { try { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8000/api/status; if ($r.StatusCode -eq 200) { Start-Process 'http://127.0.0.1:8000/user/'; break } } catch {}; Start-Sleep -Seconds 1 }"
"%PYTHON%" -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
if errorlevel 1 (
  echo [ERROR] Check Python environment and requirements.txt
  pause
  exit /b 1
)
