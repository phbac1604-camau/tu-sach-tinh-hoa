@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
title Tủ Sách Tinh Hoa - Phạm Hoàng (Cập Nhật ^& Xuất Bản 1-Click)

cd /d "D:\Projects\TuSach_TinhHoa"
set "PY_EXE=D:\Projects\TuSach_TinhHoa\.venv\Scripts\python.exe"

if not exist "%PY_EXE%" (
    echo [INFO] Đang khởi tạo môi trường ảo Python .venv...
    python -m venv .venv
    "%PY_EXE%" -m pip install -r requirements.txt
)

echo ====================================================================
echo   TỦ SÁCH TINH HOA - PHẠM HOÀNG ^| QUY TRÌNH TỰ ĐỘNG 1-CLICK
echo ====================================================================
echo.

echo [1/5] Đồng bộ danh sách sách từ Google Drive / books_raw.json...
"%PY_EXE%" "scripts\sync_drive.py"
if errorlevel 1 goto :error

echo.
echo [2/5] Phân loại 5 chủ đề ^& biên soạn Thẻ tri thức 5 phút (Gemini AI)...
"%PY_EXE%" "scripts\ai_summarizer.py"
if errorlevel 1 goto :error

echo.
echo [3/5] Tạo giọng đọc tiếng Việt Neural MP3 (Edge-TTS)...
"%PY_EXE%" "scripts\tts_generator.py"
if errorlevel 1 goto :error

echo.
echo [4/5] Đóng gói Website tĩnh index.html ^& books_data.js (Zero-CORS)...
"%PY_EXE%" "scripts\build_web.py"
if errorlevel 1 goto :error

echo.
echo [5/5] Kiểm tra bảo mật ^& Xuất bản tự động lên GitHub Pages...
"%PY_EXE%" "scripts\deploy_github.py"
if errorlevel 1 goto :error

echo.
echo ====================================================================
echo   [HOÀN TẤT] Tủ Sách Tinh Hoa đã được cập nhật cục bộ ^& trực tuyến!
echo ====================================================================
if /I not "%~1"=="--nopause" pause
exit /b 0

:error
echo.
echo [LỖI] Quy trình gặp sự cố tại bước trên. Vui lòng xem thông báo chi tiết.
if /I not "%~1"=="--nopause" pause
exit /b 1
