# 📖 Tủ Sách Tinh Hoa - Phạm Hoàng

Hệ thống thư viện số cá nhân tự động hóa từ kho sách PDF Google Drive (**Sách quý PTBT_THAY TUAN TU TE TU TAM**), biên soạn **Thẻ tri thức 5 phút** bằng Gemini AI, phát **Audio tóm tắt giọng đọc Neural tiếng Việt** và chạy mượt mà trên cả trình duyệt cục bộ (`file://` không lỗi CORS) lẫn **GitHub Pages**.

## 🌟 Tính năng nổi bật
- **5 Nhóm chủ đề cốt lõi**:
  1. Tư duy & Tâm lý hành vi
  2. Kinh doanh & Chiến lược
  3. Bán hàng & Nghệ thuật thuyết phục
  4. Phát triển bản thân & Năng suất
  5. Tâm hồn & Lẽ sống
- **Thẻ tri thức 5 phút**: Thông điệp cốt lõi 1 câu, Tóm tắt 3 dòng, 5–7 Luận điểm xương sống, 3 Hành động áp dụng ngay, Kịch bản Audio 500–700 từ.
- **Trình phát Audio thông minh**: Giọng đọc Neural tiếng Việt (`vi-VN-HoaiMyNeural` / `vi-VN-NamMinhNeural`), tua nhanh ±15 giây, chỉnh tốc độ `0.8x–1.75x`, tự động chuyển bài tiếp theo và dự phòng bằng Web Speech API tiếng Việt.
- **Đọc cục bộ & Trực tuyến đồng nhất**: Mở trực tiếp `index.html` trên máy tính hoặc truy cập qua đường dẫn GitHub Pages.

## 🚀 Quy trình cập nhật sách mới (1-Click)
1. Mở [Google Apps Script](https://script.google.com/), dán mã trong `scripts/apps_script_export.gs` và chạy hàm `exportDriveBooksToJson` để tải file `books_raw.json` về `D:\Projects\TuSach_TinhHoa\`.
2. (Tùy chọn) Điền `GEMINI_API_KEY` vào file `.env` (dựa trên `.env.example`) để AI tự động tóm tắt các đầu sách mới.
3. Nhấp đúp chạy **`Cap_Nhat_Va_Xuat_Ban.bat`** để hệ thống tự động đồng bộ, tóm tắt, tạo MP3, đóng gói lại `index.html` và đẩy lên GitHub Pages.
