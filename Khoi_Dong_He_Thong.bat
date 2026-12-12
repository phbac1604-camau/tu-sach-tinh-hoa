@echo off
chcp 65001 > nul
title Tu Sach Tinh Hoa - Production System (FastAPI + React)
cd /d "D:\Projects\TuSach_TinhHoa"

echo ====================================================================
echo   KHOI DONG HE THONG TU SACH TINH HOA (BACKEND + FRONTEND)
echo ====================================================================

if not exist "data\tusach_production.db" (
  echo [0/3] Dang khoi tao DB 12 bang va di tru du lieu tu books_library.json...
  ".venv\Scripts\python.exe" -m backend.app.migrate_library
)

echo [1/3] Khoi dong Backend FastAPI + Audio Range Proxy (cong 8000)...
start "TuSach Backend API" /D "D:\Projects\TuSach_TinhHoa" ".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

echo [2/3] Khoi dong Frontend React Vite (cong 5173)...
start "TuSach Frontend UI" /D "D:\Projects\TuSach_TinhHoa\frontend" cmd /c "npm run dev"

timeout /t 4 /nobreak > nul
echo [3/3] Mo trinh duyet tai http://127.0.0.1:5173 ...
start "" "http://127.0.0.1:5173"
echo Hoan tat! Cua so nay co the thu nho hoac dong.
