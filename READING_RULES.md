# Quy Tắc Đọc Sách Nói Bắt Buộc — Tủ Sách Tinh Hoa

**Yêu cầu đã lưu vĩnh viễn theo chỉ thị của người dùng (2026-12-19):**

1. **Bỏ qua đọc các tiêu đề & mục lục**:
   - Loại bỏ hoàn toàn các chương/đoạn là **Mục lục** (`Mục lục`, `Table of Contents`, danh sách trang `.... 12`), **trang bìa / thông tin xuất bản / bản quyền / NXB / dịch giả / lời đề tặng ngắn đầu sách**.
   - Bỏ qua các dòng tiêu đề đứng riêng, tiêu đề in hoa ngắn, tên sách hoặc tiêu đề phụ lặp lại trong thân bài.
2. **Chỉ đọc phần nội dung chính**:
   - Giữ trọn vẹn văn phong, câu chuyện và nội dung cốt lõi của sách.
3. **Chỉ giữ lại nội dung chương khi chuyển 1 lần, còn lại đọc tuần tự cho đến hết**:
   - Khi chuyển sang một **chương mới** (kể cả khi chương đó được chia thành nhiều phần `Phần 1, Phần 2, Phần 3...` hoặc `chapters/*.json` tách thành `(Phần 2)`, `(Phần 3)`), chỉ đọc tên chương **đúng 1 lần duy nhất** ở phần đầu tiên của chương đó (không kèm `— Phần 1`, `(~5p)`).
   - Toàn bộ các phần tiếp theo trong cùng chương đó đọc nối tiếp trực tiếp nội dung chính, tuyệt đối không lặp lại tiêu đề chương/phần.

Cấu hình thực thi được lưu đồng thời trong:
- `D:\Projects\TuSach_TinhHoa\config.json` (`studio_audiobook.skip_toc_and_frontmatter`, `skip_inline_titles_in_tts`, `announce_chapter_once`)
- `D:\Projects\TuSach_TinhHoa\data\reading_rules.json`
- `D:\Projects\TuSach_TinhHoa\scripts\studio_audiobook_engine.py` (`prepare_book_parts`)
