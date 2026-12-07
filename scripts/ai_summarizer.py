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


def build_fallback_card(title: str, author: str, category: str) -> Dict[str, Any]:
    """Tạo thẻ tri thức tạm thời khi chưa có GEMINI_API_KEY để pipeline không bị gián đoạn."""
    script = (
        f"Chào mừng bạn đến với Tủ Sách Tinh Hoa Phạm Hoàng. Hôm nay chúng ta cùng khám phá cuốn sách "
        f"{title} của tác giả {author}, thuộc nhóm chủ đề {category}. "
        f"Cuốn sách này đã được đồng bộ thành công từ kho Sách quý Google Drive vào thư viện của bạn. "
        f"Để hệ thống tự động phân tích sâu và biên soạn trọn vẹn Thẻ tri thức năm phút cùng kịch bản "
        f"tóm tắt chi tiết bằng trí tuệ nhân tạo Gemini, bạn hãy điền khóa GEMINI API KEY vào file cấu hình chấm env "
        f"và chạy lại tiện ích Cập nhật và Xuất bản. Trong thời gian chờ đợi, bạn có thể nhấn nút Mở sách gốc PDF "
        f"ngay trên thẻ sách để đọc trực tiếp toàn văn ấn phẩm gốc trên Google Drive. Chúc bạn có những giờ phút "
        f"đọc sách tĩnh tại, sâu sắc và ứng dụng được nhiều giá trị tinh hoa vào cuộc sống."
    )
    return {
        "core_message": f"Ấn phẩm '{title}' thuộc chủ đề {category} — sẵn sàng mở đọc bản PDF gốc hoặc cập nhật tóm tắt AI khi có GEMINI_API_KEY.",
        "three_line_summary": [
            f"Tác phẩm '{title}' ({author}) đã được đồng bộ từ thư mục Google Drive vào Tủ Sách Tinh Hoa.",
            f"Được xếp vào nhóm chủ đề: {category}.",
            "Bấm 'Mở sách gốc (PDF)' để đọc toàn văn, hoặc cấu hình GEMINI_API_KEY trong file .env để sinh tóm tắt chuyên sâu.",
        ],
        "key_pillars": [
            f"Ấn phẩm thuộc bộ sưu tập tinh tuyển: {title}.",
            f"Tác giả / Nguồn biên soạn: {author}.",
            f"Nhóm chủ đề trọng tâm: {category}.",
            "Hỗ trợ mở đọc trực tiếp bản PDF gốc trên Google Drive chỉ với 1 cú nhấp chuột.",
            "Tự động nâng cấp lên Thẻ tri thức AI đầy đủ ngay khi bổ sung GEMINI_API_KEY.",
        ],
        "immediate_actions": [
            "Nhấn nút 'Mở sách gốc (PDF)' để xem mục lục và đọc chương quan trọng nhất của cuốn sách.",
            "Ghi chú lại 1 ý tưởng tâm đắc nhất và đánh dấu trạng thái 'Đang nghe' hoặc 'Tâm đắc' trên Tủ sách.",
            "Thêm GEMINI_API_KEY vào file .env rồi chạy Cap_Nhat_Va_Xuat_Ban.bat để AI biên soạn bản tóm tắt 5 phút.",
        ],
        "audio_script": script,
        "tags": [category.split("&")[0].strip(), "Sách Tinh Hoa", "PDF Drive"],
    }


def generate_card_with_gemini(
    client: Any,
    model_name: str,
    title: str,
    author: str,
    file_name: str,
    categories: List[str],
    max_retries: int = 3,
) -> Dict[str, Any]:
    categories_bullet = "\n".join(f"- {c}" for c in categories)
    prompt = f"""Bạn là chuyên gia biên tập sách tinh hoa của hệ thống "Tủ Sách Tinh Hoa - Phạm Hoàng".
Hãy phân tích sâu cuốn sách sau và biên soạn "Thẻ tri thức 5 phút" hoàn toàn bằng tiếng Việt chuẩn mực, giàu giá trị thực tiễn:

- Tên sách: {title}
- Tác giả gợi ý: {author}
- Tên file gốc: {file_name}

YÊU CẦU BẮT BUỘC:
1. `category`: Phân loại cuốn sách vào ĐÚNG MỘT trong 5 nhóm chủ đề sau (giữ nguyên từng chữ cái và dấu `&`):
{categories_bullet}
2. `author_verified`: Tên tác giả chính xác của cuốn sách.
3. `core_message`: Thông điệp cốt lõi xuyên suốt cuốn sách trong đúng 1 câu súc tích, truyền cảm hứng mạnh mẽ.
4. `three_line_summary`: Đúng 3 dòng tóm tắt bức tranh tổng thể của cuốn sách (mảng 3 chuỗi).
5. `key_pillars`: Từ 5 đến 7 luận điểm xương sống quan trọng nhất, mỗi luận điểm nêu bật khái niệm cốt lõi và giải thích ngắn gọn dễ hiểu.
6. `immediate_actions`: Đúng 3 hành động thực tiễn, cụ thể để người đọc áp dụng ngay hôm nay.
7. `audio_script`: Kịch bản đọc audio tóm tắt sách dài khoảng 500 - 700 từ bằng tiếng Việt tự nhiên, ấm áp, cuốn hút như một tập podcast "Tủ Sách Tinh Hoa - Phạm Hoàng". Mở đầu bằng lời chào ngắn gọn giới thiệu tên sách và tác giả, dẫn dắt qua các luận điểm cốt lõi kèm ví dụ gần gũi, và khép lại bằng lời nhắn hành động. TUYỆT ĐỐI KHÔNG dùng ký tự markdown (*, #, -, số thứ tự 1. 2.) trong `audio_script` để giọng đọc TTS phát âm mượt mà nhất.
8. `tags`: 3 đến 5 từ khóa chủ đề ngắn gọn.
"""

    last_err: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            interaction = client.interactions.create(
                model=model_name,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": KnowledgeCardSchema.model_json_schema(),
                },
                store=False,
            )
            parsed = KnowledgeCardSchema.model_validate_json(interaction.output_text)
            chosen_cat = normalize_nfc(parsed.category)
            if chosen_cat not in categories:
                chosen_cat = classify_by_keywords(title, chosen_cat, categories)

            return {
                "author": normalize_nfc(parsed.author_verified) or author,
                "category": chosen_cat,
                "tags": [normalize_nfc(t) for t in parsed.tags[:5]],
                "knowledge_card": {
                    "core_message": normalize_nfc(parsed.core_message),
                    "three_line_summary": [normalize_nfc(line) for line in parsed.three_line_summary[:3]],
                    "key_pillars": [normalize_nfc(p) for p in parsed.key_pillars[:7]],
                    "immediate_actions": [normalize_nfc(a) for a in parsed.immediate_actions[:3]],
                    "audio_script": normalize_nfc(parsed.audio_script),
                },
            }
        except Exception as exc:
            last_err = exc
            wait_sec = 2 * attempt
            print(f"  [RETRY {attempt}/{max_retries}] Lỗi gọi Gemini API cho '{title}': {exc}. Thử lại sau {wait_sec}s...")
            time.sleep(wait_sec)

    raise RuntimeError(f"Không thể tóm tắt sách '{title}' sau {max_retries} lần thử: {last_err}")


def load_existing_library() -> Dict[str, Dict[str, Any]]:
    """Đọc dữ liệu checkpoint hiện có từ data/books_library.json theo khóa slug."""
    if not LIBRARY_JSON_PATH.exists():
        return {}
    try:
        data = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
        books = data.get("books", []) if isinstance(data, dict) else data
        by_slug: Dict[str, Dict[str, Any]] = {}
        for b in books:
            slug = b.get("slug")
            if slug:
                by_slug[slug] = b
        return by_slug
    except Exception as exc:
        print(f"[WARN] Không đọc được checkpoint cũ ({exc}), sẽ tạo mới.")
        return {}


def save_library_checkpoint(books_map: Dict[str, Dict[str, Any]], cfg: Dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ordered_books = sorted(books_map.values(), key=lambda b: b.get("order", 9999))
    payload = {
        "project_name": cfg.get("project_name", "Tủ Sách Tinh Hoa - Phạm Hoàng"),
        "drive_folder_name": cfg.get("drive_folder_name", "Sách quý PTBT_THAY TUAN TU TE TU TAM"),
        "categories": cfg.get("categories", DEFAULT_CATEGORIES),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_books": len(ordered_books),
        "books": ordered_books,
    }
    LIBRARY_JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def summarize_books(force: bool = False, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    load_dotenv(ENV_PATH)
    cfg = load_config()
    categories: List[str] = cfg.get("categories", DEFAULT_CATEGORIES)
    model_name: str = os.getenv("GEMINI_MODEL") or cfg.get("gemini_model", "gemini-3.8-flash")

    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    has_real_key = bool(api_key and api_key != "your_gemini_api_key_here")

    existing_map = load_existing_library()

    if RAW_JSON_PATH.exists():
        raw_payload = json.loads(RAW_JSON_PATH.read_text(encoding="utf-8-sig"))
        raw_books = raw_payload.get("books", []) if isinstance(raw_payload, dict) else raw_payload
    else:
        raw_books = list(existing_map.values())

    if not raw_books and existing_map:
        raw_books = list(existing_map.values())

    client = None
    if has_real_key:
        from google import genai
        client = genai.Client(api_key=api_key)
        print(f"[INFO] Đã kết nối Gemini API (model: {model_name}).")
    else:
        print("[INFO] Chưa cấu hình GEMINI_API_KEY trong .env -> Sử dụng dữ liệu checkpoint có sẵn & phân loại thông minh.")

    processed_count = 0
    skipped_count = 0

    for idx, raw_book in enumerate(raw_books, start=1):
        slug = raw_book.get("slug")
        if not slug:
            continue

        existing = existing_map.get(slug, {})
        merged: Dict[str, Any] = {**existing, **raw_book}
        merged["order"] = existing.get("order", idx)
        # Giữ lại author/title chuẩn từ thư viện nếu bản raw chỉ có tên mặc định
        if existing.get("author") and merged.get("author") in ("", "Tủ Sách Tinh Hoa", "Chưa rõ tác giả"):
            merged["author"] = existing["author"]
        if existing.get("title"):
            merged["title"] = existing["title"]
        if existing.get("flipbook_url") and not raw_book.get("flipbook_url"):
            merged["flipbook_url"] = existing["flipbook_url"]
        if existing.get("local_pdf") and not raw_book.get("local_pdf"):
            merged["local_pdf"] = existing["local_pdf"]
            merged["has_local_pdf"] = existing.get("has_local_pdf", True)

        if not force and is_valid_card(existing):
            merged["category"] = existing.get("category") or classify_by_keywords(
                merged["title"], merged.get("category", ""), categories
            )
            merged["knowledge_card"] = existing["knowledge_card"]
            merged["tags"] = existing.get("tags", [])
            merged["ai_generated"] = existing.get("ai_generated", True)
            existing_map[slug] = merged
            skipped_count += 1
            continue

        if limit is not None and processed_count >= limit:
            existing_map[slug] = merged
            continue

        title = merged.get("title", slug)
        author = merged.get("author", "Tủ Sách Tinh Hoa")
        file_name = merged.get("file_name", f"{title}.pdf")

        if client is not None:
            print(f"[AI] ({processed_count + 1}) Đang phân loại & tóm tắt sách: {title} ...")
            try:
                ai_res = generate_card_with_gemini(
                    client=client,
                    model_name=model_name,
                    title=title,
                    author=author,
                    file_name=file_name,
                    categories=categories,
                )
                merged["author"] = ai_res["author"]
                merged["category"] = ai_res["category"]
                merged["tags"] = ai_res["tags"]
                merged["knowledge_card"] = ai_res["knowledge_card"]
                merged["ai_generated"] = True
                merged["summarized_at"] = datetime.now(timezone.utc).isoformat()
                processed_count += 1
            except Exception as exc:
                print(f"[WARN] Gemini API gặp lỗi với '{title}': {exc}. Dùng thẻ dự phòng.")
                cat = classify_by_keywords(title, merged.get("category", ""), categories)
                merged["category"] = cat
                merged["knowledge_card"] = build_fallback_card(title, author, cat)
                merged["tags"] = merged["knowledge_card"].pop("tags", [])
                merged["ai_generated"] = False
        else:
            cat = classify_by_keywords(title, merged.get("category", ""), categories)
            card = build_fallback_card(title, author, cat)
            tags = card.pop("tags", [])
            merged["category"] = cat
            merged["knowledge_card"] = card
            merged["tags"] = tags
            merged["ai_generated"] = False
            processed_count += 1

        existing_map[slug] = merged
        # Lưu checkpoint ngay lập tức sau mỗi cuốn sách
        save_library_checkpoint(existing_map, cfg)

    save_library_checkpoint(existing_map, cfg)
    print(
        f"[OK] Hoàn tất cập nhật {LIBRARY_JSON_PATH} "
        f"(Tổng: {len(existing_map)} cuốn | Giữ checkpoint: {skipped_count} | Xử lý mới: {processed_count})"
    )
    return list(existing_map.values())


def main() -> None:
    parser = argparse.ArgumentParser(description="Phân loại 5 chủ đề & tóm tắt Thẻ tri thức 5 phút bằng Gemini AI")
    parser.add_argument("--force", action="store_true", help="Chạy tóm tắt lại toàn bộ kể cả sách đã có checkpoint")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số lượng sách gọi AI trong một lần chạy")
    args = parser.parse_args()
    summarize_books(force=args.force, limit=args.limit)


if __name__ == "__main__":
    main()
