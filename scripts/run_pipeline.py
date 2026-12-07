#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Trình điều phối trọn quy trình 1-Click chuẩn UTF-8 cho Cap_Nhat_Va_Xuat_Ban.bat:
1. Đồng bộ Google Drive / books_raw.json
2. Phân loại 5 chủ đề & tóm tắt AI (Gemini)
3. Tạo giọng đọc tiếng Việt MP3 (Edge-TTS)
4. Đóng gói index.html & books_data.js (Zero-CORS)
5. Xuất bản & cập nhật tự động lên GitHub Pages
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
    ("1/6", "Đồng bộ danh sách sách từ Google Drive / books_raw.json", "sync_drive.py"),
    ("2/6", "Phân loại 5 chủ đề & biên soạn Thẻ tri thức 5 phút (Gemini AI)", "ai_summarizer.py"),
    ("3/6", "Tạo giọng đọc tiếng Việt Neural MP3 (Edge-TTS)", "tts_generator.py"),
    ("4/6", "Liên kết PDF & chuyển đổi Sách Lật 3D (Flipbook)", "flipbook_converter.py"),
    ("5/6", "Đóng gói Website tĩnh index.html & books_data.js (Zero-CORS)", "build_web.py"),
    ("6/6", "Kiểm tra bảo mật & Xuất bản tự động lên GitHub Pages", "deploy_github.py"),
]


def main() -> int:
    print("====================================================================", flush=True)
    print("  TỦ SÁCH TINH HOA - PHẠM HOÀNG | QUY TRÌNH TỰ ĐỘNG 1-CLICK", flush=True)
    print("====================================================================", flush=True)

    for step_no, title, script_name in STEPS:
        print(f"\n[{step_no}] {title}...", flush=True)
        script_path = SCRIPTS_DIR / script_name
        res = subprocess.run([sys.executable, "-u", str(script_path)], cwd=str(BASE_DIR))
        if res.returncode != 0:
            print(f"\n[LỖI] Quy trình dừng tại bước [{step_no}] ({script_name}).", flush=True)
            return res.returncode

    print("\n====================================================================", flush=True)
    print("  [HOÀN TẤT] Tủ Sách Tinh Hoa đã được cập nhật cục bộ & trực tuyến!", flush=True)
    print("====================================================================", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
