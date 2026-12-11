@echo off
chcp 65001 > nul
title Tu Sach Tinh Hoa - Chay Pipeline Sach Noi 14 Trang Thai
cd /d "D:\Projects\TuSach_TinhHoa"

set PYTHONPATH=D:\Projects\TuSach_TinhHoa
echo ====================================================================
echo   CHAY PIPELINE SACH NOI & TRI THUC 15 MUC (CHECKPOINT + COST GUARD)
echo ====================================================================
".venv\Scripts\python.exe" -m backend.app.workers.cli_runner --migrate %*
echo.
pause
