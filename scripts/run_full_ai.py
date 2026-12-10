#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Trình điều phối 1-Click cho Chay_Toan_Bo_AI.bat (Giải pháp 3: Thư viện Lật Trang 3D Tự Chủ):
1. Quét đệ quy 100% sách PDF từ Google Drive (sync_drive_full.py)
2. Phân loại 6 chủ đề & tóm tắt AI theo lô có checkpoint (ai_orchestrator.py)
3. Sinh giọng đọc MP3 cho các cuốn ưu tiên (tts_generator.py --limit 0 nếu chỉ giữ bản hiện có, hoặc tạo mới nếu truyền)
4. Đóng gói lại index.html & books_data.js (build_web.py)
5. Đẩy cập nhật sạch lên GitHub Pages (deploy_github.py)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BASE_DIR / "scripts"

STEPS = [
    ("1/6", "Quét đệ quy 100% danh sách sách PDF từ Google Drive", ["sync_drive_full.py"]),
    ("2/6", "Phân loại 6 chủ đề & tóm tắt AI theo lô (lưu checkpoint)", ["ai_orchestrator.py", "--batch-size", "15"]),
    ("3/6", "Tách chương PDF thông minh & tiền xử lý văn bản (chapter_splitter.py)", ["chapter_splitter.py", "--max-books", "10"]),
    ("4/6", "Tạo giọng đọc Sách Nói từng chương đồng nhất + BGM 12%", ["chapter_tts_engine.py", "--max-books", "5"]),
    ("5/6", "Đóng gói Website tĩnh index.html & books_data.js (Sách Nói + Sách Lật 3D)", ["build_web.py"]),
    ("6/6", "Kiểm tra bảo mật .gitignore & Xuất bản lên GitHub Pages", ["deploy_github.py"]),
]


def main() -> int:
    print("====================================================================", flush=True)
    print("  TỦ SÁCH TINH HOA - PHẠM HOÀNG | CHẠY TOÀN BỘ AI & XUẤT BẢN 3D", flush=True)
    print("====================================================================", flush=True)

    for step_no, title, args in STEPS:
        print(f"\n[{step_no}] {title}...", flush=True)
        cmd = [sys.executable, "-u", str(SCRIPTS_DIR / args[0])] + args[1:]
        res = subprocess.run(cmd, cwd=str(BASE_DIR))
        if res.returncode != 0:
            print(f"\n[LỖI] Quy trình dừng tại bước [{step_no}] ({args[0]}).", flush=True)
            return res.returncode

    print("\n====================================================================", flush=True)
    print("  [HOÀN TẤT] Đã đồng bộ sách mới & xuất bản thành công lên GitHub Pages!", flush=True)
    print("====================================================================", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
