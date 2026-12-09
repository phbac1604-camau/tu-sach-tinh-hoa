#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quản lý & xoay vòng khóa GEMINI_API_KEY chuẩn bảo mật cho Tủ Sách Tinh Hoa - Phạm Hoàng.
- Tự động đọc khóa từ biến môi trường, file .env (GEMINI_API_KEY, GEMINI_API_KEYS, GEMINI_API_KEY_1..N).
- Hỗ trợ kiểm tra tính hợp lệ, xoay vòng khóa dự phòng khi gặp giới hạn quota/429 và cập nhật khóa vào .env nếu cần.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

PLACEHOLDER_KEYS = {
    "",
    "your_gemini_api_key_here",
    "your_api_key_here",
}


class ApiKeyManager:
    """Quản lý danh sách GEMINI_API_KEY và xoay vòng khóa dự phòng an toàn."""

    def __init__(self, env_path: Path = ENV_PATH) -> None:
        self.env_path = env_path
        load_dotenv(self.env_path, override=False)
        self.keys: List[str] = self._discover_keys()
        self.index: int = 0
        self.failed_indices: set[int] = set()

    def _discover_keys(self) -> List[str]:
        found: List[str] = []

        def _add(raw: Optional[str]) -> None:
            if not raw:
                return
            for part in re.split(r"[,;\s]+", raw.strip()):
                k = part.strip()
                if k and k not in PLACEHOLDER_KEYS and k not in found:
                    found.append(k)

        _add(os.getenv("GEMINI_API_KEY"))
        _add(os.getenv("GEMINI_API_KEYS"))
        for i in range(1, 20):
            _add(os.getenv(f"GEMINI_API_KEY_{i}"))
            _add(os.getenv(f"GEMINI_BACKUP_KEY_{i}"))

        return found

    def has_keys(self) -> bool:
        return len(self.keys) > 0

    def mask_key(self, key: str) -> str:
        if len(key) <= 10:
            return "***"
        return f"{key[:6]}...{key[-4:]}"

    def get_active_key(self) -> Optional[str]:
        if not self.keys:
            return None
        for offset in range(len(self.keys)):
            idx = (self.index + offset) % len(self.keys)
            if idx not in self.failed_indices:
                self.index = idx
                return self.keys[idx]
        # Nếu tất cả đều từng gặp lỗi tạm thời, reset để thử lại từ đầu
        self.failed_indices.clear()
        self.index = 0
        return self.keys[0]

    def rotate_key(self, reason: str = "") -> Optional[str]:
        if len(self.keys) <= 1:
            return self.get_active_key()
        self.failed_indices.add(self.index)
        old_masked = self.mask_key(self.keys[self.index])
        self.index = (self.index + 1) % len(self.keys)
        new_key = self.get_active_key()
        if new_key:
            print(
                f"[KEY_MANAGER] Xoay vòng khóa ({old_masked} -> {self.mask_key(new_key)})"
                + (f" | Lý do: {reason}" if reason else ""),
                flush=True,
            )
        return new_key

    def verify_active_key(self) -> bool:
        key = self.get_active_key()
        if not key:
            print("[KEY_MANAGER] Chưa phát hiện GEMINI_API_KEY hợp lệ trong .env hoặc biến môi trường.")
            return False
        try:
            from google import genai
            client = genai.Client(api_key=key)
            model = os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"
            resp = client.models.generate_content(
                model=model,
                contents="Trả lời đúng 1 từ: OK",
            )
            ok = bool((resp.text or "").strip())
            print(f"[KEY_MANAGER] Khóa {self.mask_key(key)} hoạt động bình thường với {model}.")
            return ok
        except Exception as exc:
            print(f"[KEY_MANAGER] Kiểm tra khóa {self.mask_key(key)} gặp lỗi: {exc}")
            return False


if __name__ == "__main__":
    mgr = ApiKeyManager()
    print(f"Tổng số GEMINI_API_KEY khả dụng: {len(mgr.keys)}")
    if mgr.has_keys():
        mgr.verify_active_key()
