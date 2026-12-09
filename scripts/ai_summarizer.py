#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 2: Phân loại 5 chủ đề & Tóm tắt "Thẻ tri thức 5 phút" bằng Gemini AI.
- Đọc danh sách sách từ data/books_raw.json.
- Phân loại mỗi cuốn sách vào đúng 1 trong 5 nhóm chủ đề trong config.json.
- Gọi Gemini API (google-genai SDK hiện đại) sinh Thẻ tri thức 5 phút:
  + Thông điệp cốt lõi (1 câu)
  + Tóm tắt 3 dòng
  + 5-7 Luận điểm xương sống
  + 3 Hành động áp dụng ngay
  + Kịch bản đọc audio (~500-700 từ, văn phong truyền cảm tiếng Việt)
- Lưu checkpoint liên tục sau từng cuốn sách vào data/books_library.json để không bao giờ chạy trùng.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
ENV_PATH = BASE_DIR / ".env"
DATA_DIR = BASE_DIR / "data"
RAW_JSON_PATH = DATA_DIR / "books_raw.json"
LIBRARY_JSON_PATH = DATA_DIR / "books_library.json"

DEFAULT_CATEGORIES = [
    "Tư duy & Tâm lý hành vi",
    "Kinh doanh & Chiến lược",
    "Bán hàng & Nghệ thuật thuyết phục",
    "Phát triển bản thân & Năng suất",
    "Tâm hồn & Lẽ sống",
]


class KnowledgeCardSchema(BaseModel):
    author_verified: str = Field(
        description="Tên tác giả chuẩn xác của cuốn sách (nếu biết rõ), hoặc giữ nguyên tên tác giả đầu vào."
    )
    category: str = Field(
        description="Phải chọn chính xác 1 trong 5 chủ đề được cung cấp."
    )
    core_message: str = Field(
        description="Thông điệp cốt lõi xuyên suốt cuốn sách gói gọn trong đúng 1 câu sâu sắc, đắt giá."
    )
    three_line_summary: List[str] = Field(
        description="Tóm tắt tinh túy cuốn sách trong đúng 3 dòng ngắn gọn, rõ ràng (mảng gồm 3 chuỗi)."
    )
    key_pillars: List[str] = Field(
        description="Từ 5 đến 7 luận điểm xương sống quan trọng nhất của cuốn sách, trình bày súc tích, dễ nhớ."
    )
    immediate_actions: List[str] = Field(
        description="Đúng 3 hành động thực tế người đọc có thể áp dụng ngay vào công việc và cuộc sống hôm nay."
    )
    audio_script: str = Field(
        description=(
            "Kịch bản đọc audio tiếng Việt tự nhiên, truyền cảm, mạch lạc khoảng 500 đến 700 từ "
            "(không dùng ký hiệu markdown như *, #, gạch đầu dòng; viết thành các đoạn văn trôi chảy "
            "để bộ đọc giọng nói Neural TTS phát âm mượt mà như podcast)."
        )
    )
    tags: List[str] = Field(
        description="3 đến 5 từ khóa ngắn gọn đặc trưng của cuốn sách."
    )


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "project_name": "Tủ Sách Tinh Hoa - Phạm Hoàng",
        "gemini_model": "gemini-3.8-flash",
        "categories": DEFAULT_CATEGORIES,
    }


def normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def classify_by_keywords(title: str, existing_category: str, categories: List[str]) -> str:
    """Phân loại dự phòng thông minh theo từ khóa khi chưa cấu hình GEMINI_API_KEY."""
    if existing_category in categories:
        return existing_category

    t = normalize_nfc(title).lower()
    rules = [
        (
            "Bán hàng & Nghệ thuật thuyết phục",
            ["thôi miên", "ngôn từ", "bán hàng", "thuyết phục", "đàm phán", "chốt", "khách hàng", "copywriting", "giao tiếp", "đắc nhân tâm"],
        ),
        (
            "Kinh doanh & Chiến lược",
            ["bí ngô", "kinh doanh", "chiến lược", "khởi nghiệp", "doanh nghiệp", "quản trị", "lãnh đạo", "tài chính", "đầu tư", "marketing", "thương hiệu"],
        ),
        (
            "Tư duy & Tâm lý hành vi",
            ["tư duy", "nhanh và chậm", "tâm lý", "hành vi", "phi lý trí", "não bộ", "ra quyết định", "thiên kiến", "logic", "phản biện"],
        ),
        (
            "Tâm hồn & Lẽ sống",
            ["lẽ sống", "tâm hồn", "hạnh phúc", "bình an", "tỉnh thức", "thiền", "chữa lành", "nhà giả kim", "ý nghĩa", "tử tế", "từ tâm"],
        ),
        (
            "Phát triển bản thân & Năng suất",
            ["đánh thức", "phi thường", "thói quen", "năng suất", "kỷ luật", "tập trung", "mục tiêu", "thành công", "bản thân", "học tập"],
        ),
    ]
    for cat, keywords in rules:
        if cat in categories and any(kw in t for kw in keywords):
            return cat

    return categories[3] if len(categories) > 3 else categories[0]


def is_valid_card(book: Dict[str, Any]) -> bool:
    card = book.get("knowledge_card")
    if not isinstance(card, dict):
        return False
    if book.get("ai_generated") is False:
        return False
    required = ["core_message", "three_line_summary", "key_pillars", "immediate_actions", "audio_script"]
    for key in required:
        val = card.get(key)
        if not val:
            return False
    return len(card.get("audio_script", "").split()) >= 120


def summarize_books(force: bool = False, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Ủy quyền sang bộ điều phối phân tích PDF chuyên sâu 2 tầng (không dùng fallback khuôn mẫu)."""
    from ai_orchestrator import load_config as _load_cfg, load_library_books, orchestrate_deep_analysis

    rc = orchestrate_deep_analysis(force=force, limit=limit)
    if rc != 0:
        raise RuntimeError(f"Quy trình phân tích AI dừng với mã lỗi {rc} (không dùng văn mẫu thay thế).")
    books_map = load_library_books(_load_cfg())
    return list(books_map.values())


def main() -> None:
    parser = argparse.ArgumentParser(description="Phân tích 6 chủ đề & tóm tắt chuyên sâu từ PDF gốc bằng Gemini AI")
    parser.add_argument("--force", action="store_true", help="Chạy phân tích lại toàn bộ kể cả sách đã có checkpoint")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số lượng sách gọi AI trong một lần chạy")
    args = parser.parse_args()
    summarize_books(force=args.force, limit=args.limit)


if __name__ == "__main__":
    main()
