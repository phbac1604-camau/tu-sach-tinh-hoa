@echo off
chcp 65001 >nul
setlocal
cd /d "D:\Projects\TuSach_TinhHoa"
set "PY_EXE=D:\Projects\TuSach_TinhHoa\.venv\Scripts\python.exe"
if not exist "%PY_EXE%" (
    python -m venv .venv
    "%PY_EXE%" -m pip install -r requirements.txt
)
"%PY_EXE%" -u "scripts\run_pipeline.py"
set "EXIT_CODE=%ERRORLEVEL%"
if /I not "%~1"=="--nopause" pause
exit /b %EXIT_CODE%
