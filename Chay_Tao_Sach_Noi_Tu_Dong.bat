@echo off
chcp 65001 > nul
setlocal
cd /d "D:\Projects\TuSach_TinhHoa"
title Tu Sach Tinh Hoa - Worker Tao Sach Noi Tu Dong 100%% (Edge Neural + BGM 12%%)

echo ============================================================================
echo   TU SACH TINH HOA - PHAM HOANG
echo   Chay tuan tu tao 100%% Sach Noi Edge Neural + Nhac nen thien 12%%
echo   Ho tro tiep tuc tu checkpoint neu tat may giua chung
echo ============================================================================

if not exist ".venv\Scripts\python.exe" (
    echo [LOI] Khong tim thay moi truong Python .venv tai D:\Projects\TuSach_TinhHoa\.venv
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -u "scripts\batch_audiobook_worker.py" %*

echo.
echo [KET THUC] Nhat ky chi tiet duoc luu tai D:\Projects\TuSach_TinhHoa\data\audiobook_worker.log
pause
