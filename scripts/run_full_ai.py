#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Trình điều phối 1-Click cho Chay_Toan_Bo_AI.bat (Giải pháp Vbee AIVoice + Sách Lật 3D Toàn Văn):
1. Quét đệ quy 100% sách PDF từ thư mục Google Drive (sync_drive_full.py)
2. Phân loại 6 chủ đề & tóm tắt AI chuyên sâu theo lô có checkpoint (ai_orchestrator.py)
3. Trích xuất ảnh bìa gốc & tách toàn bộ sách thành các tập cân đối Tập 1..N (End) (chapter_splitter.py — không giới hạn số cuốn)
4. Khóa giọng Vbee theo chủ đề & chuyển đổi toàn bộ 100% tập sang MP3 Vbee + BGM thiền 12% (chapter_tts_engine.py — không giới hạn)
5. Đóng gói Website tĩnh index.html & books_data.js chuẩn UTF-8 (build_web.py)
6. Kiểm tra bảo mật .gitignore, đồng bộ Drive nếu >450MB & xuất bản GitHub Pages (deploy_github.py)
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
    ("2/6", "Phân loại 6 chủ đề & tóm tắt AI chuyên sâu (lưu checkpoint)", ["ai_orchestrator.py", "--batch-size", "15"]),
    ("3/6", "Trích xuất bìa gốc & tách tập toàn bộ kho sách PDF", ["chapter_splitter.py"]),
    ("4/6", "Chuyển đổi 100% các tập sang giọng Vbee AIVoice đồng nhất + BGM thiền 12%", ["chapter_tts_engine.py"]),
    ("5/6", "Đóng gói Website tĩnh index.html & books_data.js", ["build_web.py"]),
    ("6/6", "Kiểm tra bảo mật .gitignore, đồng bộ Drive (>450MB) & Xuất bản GitHub Pages", ["deploy_github.py"]),
]


def main() -> int:
    print("====================================================================", flush=True)
    print("  TỦ SÁCH TINH HOA - PHẠM HOÀNG | VBEE AIVOICE + SÁCH LẬT 3D", flush=True)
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
