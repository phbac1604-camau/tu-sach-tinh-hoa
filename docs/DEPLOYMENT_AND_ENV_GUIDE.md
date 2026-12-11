# Hướng dẫn Cấu hình Môi trường & Vận hành Production

## 1. Biến môi trường bắt buộc trong `.env` (hoặc GitHub Secrets / Cloud Run Secrets)

- **`DATABASE_URL`**: Chuỗi kết nối PostgreSQL / Supabase (`postgresql+psycopg://postgres:<PASS>@db.<REF>.supabase.co:5432/postgres`).
  - *Mặc định nếu để trống*: Hệ thống tự động tạo và đồng bộ đủ 12 bảng trên SQLite cục bộ (`data/tusach_production.db`) với WAL mode.
  - Khi chạy lần đầu trên Supabase, áp dụng file migration SQL chuẩn tại [`database/migrations/001_init_schema.sql`](../database/migrations/001_init_schema.sql).
- **`GEMINI_API_KEY`** & **`GEMINI_MODEL`**: Key từ Google AI Studio (bảo đảm API `generativelanguage.googleapis.com` đã bật trên project) và tên model cấu hình qua `.env` (mặc định `gemini-2.5-flash`).
- **`GOOGLE_DRIVE_CREDENTIALS_JSON`**: Đường dẫn tới `credentials.json` OAuth2 (đi kèm `token.json` khi đồng bộ/upload audio vào thư mục riêng tư `DRIVE_AUDIO_FOLDER_NAME` — tuyệt đối không commit lên Git).
- **Neural TTS & Audio**:
  - `TTS_VOICE=vi-VN-HoaiMyNeural`, `TTS_RATE=-8%`, `TTS_PITCH=-3Hz`, `TTS_VOLUME=+0%`
  - Hệ thống khóa cứng giọng Hoài My (`vi-VN-HoaiMyNeural`), không tự đổi sang giọng Edge khác khi gặp lỗi. Chỉ dùng Azure Speech khi `AZURE_SPEECH_ENABLED=true` và có đủ `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`.
- **Cost Guard**: `DAILY_COST_LIMIT_USD=5.0`, `MONTHLY_COST_LIMIT_USD=50.0`, `MAX_BOOKS_PER_RUN=1`.

## 2. Chạy trên Windows (1-Click)
- **`Khoi_Dong_He_Thong.bat`**: Khởi động Backend FastAPI (`http://127.0.0.1:8000`) + Frontend React (`http://127.0.0.1:5173`) và mở trình duyệt tự động.
- **`Chay_Pipeline_Sach_Noi.bat`**: Chạy di trú dữ liệu & xử lý sách tiếp theo trong hàng đợi 14 trạng thái.

## 3. Tự động hóa GitHub Actions & Google Cloud Run Jobs
- Workflow `.github/workflows/book_pipeline.yml` tự động chạy lúc **04:00 sáng** (`0 21 * * *` UTC) và kiểm tra/chạy lại lúc **06:00 sáng** (`0 23 * * *` UTC) giờ Việt Nam.
- Với các tác vụ xử lý lô PDF dày cần RAM/CPU cao hơn GitHub Actions, sử dụng `backend/Dockerfile` và `scripts/deploy_cloud_run.ps1` để chạy trên Google Cloud Run Jobs.
