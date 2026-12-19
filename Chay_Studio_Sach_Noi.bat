@echo off
chcp 65001 >nul
setlocal
title Tu Sach Tinh Hoa - Studio Karaoke Audiobook Worker (Hoai My ^& Nam Minh)

cd /d "D:\Projects\TuSach_TinhHoa"
echo ============================================================================
echo   TU SACH TINH HOA - STUDIO SACH NOI DONG BO VAN BAN (KARAOKE SYNC 2 GIONG)
echo   Thu muc du an : D:\Projects\TuSach_TinhHoa
echo   Tep ghi nhat ky: D:\Projects\TuSach_TinhHoa\data\studio_worker.log
echo ============================================================================
echo.

if exist "D:\Projects\TuSach_TinhHoa\.venv\Scripts\python.exe" (
    "D:\Projects\TuSach_TinhHoa\.venv\Scripts\python.exe" -u "D:\Projects\TuSach_TinhHoa\scripts\studio_batch_worker.py" --concurrency 3 --deploy-every 1 %*
) else (
    python -u "D:\Projects\TuSach_TinhHoa\scripts\studio_batch_worker.py" --concurrency 3 --deploy-every 1 %*
)

echo.
echo [HOAN TAT] Tien trinh Studio Sach Noi da ket thuc.
pause
