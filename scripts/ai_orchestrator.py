#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 2: Bộ điều phối AI xử lý phân loại 6 chủ đề & tóm tắt theo lô (Batch Orchestrator).
- Sử dụng ApiKeyManager (scripts/api_key_manager.py) tự kiểm tra và xoay vòng GEMINI_API_KEY dự phòng.
- Chia danh sách hàng trăm cuốn sách từ data/books_raw.json thành từng lô (mặc định 12 cuốn/lô).
- Lưu checkpoint liên tục vào data/books_library.json ngay sau mỗi lô: chạy lại chỉ xử lý sách mới.
- Hỗ trợ sinh MP3 tiếng Việt bằng edge-tts cho các cuốn ưu tiên (mặc định 5 cuốn đầu), các cuốn còn lại
  dùng Web Speech API tiếng Việt trực tiếp trên trình duyệt để tối ưu dung lượng GitHub.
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

from pydantic import BaseModel, Field

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from api_key_manager import ApiKeyManager  # noqa: E402

BASE_DIR = SCRIPT_DIR.parent
CONFIG_PATH = BASE_DIR / "config.json"
DATA_DIR = BASE_DIR / "data"
RAW_JSON_PATH = DATA_DIR / "books_raw.json"
LIBRARY_JSON_PATH = DATA_DIR / "books_library.json"
AUDIO_DIR = BASE_DIR / "audio"

DEFAULT_CATEGORIES = [
    "Tư duy & Tâm lý hành vi",
    "Kinh doanh & Chiến lược",
    "Bán hàng & Nghệ thuật thuyết phục",
    "Phát triển bản thân & Năng suất",
    "Tâm hồn & Lẽ sống",
    "Kỹ năng & Giao tiếp",
]


class BookBatchItem(BaseModel):
    book_id: str = Field(description="Giữ nguyên chính xác book_id đầu vào của cuốn sách.")
    title_vi: str = Field(description="Tên sách chuẩn tiếng Việt có dấu đầy đủ, sạch đẹp.")
    author_verified: str = Field(description="Tên tác giả chuẩn xác của cuốn sách.")
    category: str = Field(description="Chọn chính xác 1 trong 6 nhóm chủ đề quy định.")
    tags: List[str] = Field(description="3 đến 4 từ khóa chủ đề ngắn gọn.")
    core_message: str = Field(description="Thông điệp cốt lõi đắt giá gói gọn trong đúng 1 câu.")
    three_line_summary: List[str] = Field(description="Mảng gồm đúng 3 câu tóm tắt ngắn gọn.")
    key_points: List[str] = Field(description="5 luận điểm xương sống quan trọng nhất của cuốn sách.")
    action_steps: List[str] = Field(description="Đúng 3 hành động cụ thể áp dụng ngay.")
    audio_script: str = Field(
        description=(
            "Kịch bản đọc tóm tắt tiếng Việt truyền cảm dài khoảng 160-240 từ, không chứa ký hiệu markdown "
            "(*, #, -), mạch lạc để phát bằng giọng đọc tiếng Việt."
        )
    )


class BatchKnowledgeResponse(BaseModel):
    items: List[BookBatchItem]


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


def classify_fallback_6_cats(title: str, existing_cat: str, categories: List[str]) -> str:
    if existing_cat in categories:
        return existing_cat
    t = normalize_nfc(title).lower()
    rules = [
        (
            "Kỹ năng & Giao tiếp",
            ["giao tiếp", "giao tiep", "lắng nghe", "lang nghe", "nói trước công chúng", "khéo ăn nói", "kheo an noi", "đàm phán", "dam phan", "ngôn ngữ không lời", "ai cũng giao tiếp", "đắc nhân tâm", "dac nhan tam", "ăn một mình", "ai che lưng"],
        ),
        (
            "Bán hàng & Nghệ thuật thuyết phục",
            ["bán hàng", "ban hang", "thôi miên", "thoi mien", "thuyết phục", "thuyet phuc", "quyến rũ", "giao dịch", "giao dich", "marketing", "giải pháp giá trị", "tử huyệt cảm xúc", "small big"],
        ),
        (
            "Kinh doanh & Chiến lược",
            ["kinh doanh", "khởi nghiệp", "khoi nghiep", "chiến lược", "chien luoc", "bí ngô", "bi ngo", "lãnh đạo", "lanh dao", "triệu phú", "trieu phu", "đầu tư", "dau tu", "công ty", "giám đốc", "tỷ phú", "ty phu", "làm giàu", "lam giau", "babylon", "đại dương xanh", "không đến một", "xây dựng để trường tồn", "vĩ đại do lựa chọn", "từ tốt đến vĩ đại", "người giỏi không phải", "binh pháp", "đồng tiền"],
        ),
        (
            "Tư duy & Tâm lý hành vi",
            ["tư duy", "tu duy", "tâm lý", "tam ly", "hành vi", "phi lý trí", "phi ly tri", "chớp mắt", "chop mat", "cú hích", "cu hich", "thiên nga đen", "thien nga den", "nghịch cảnh", "trí tuệ đám đông", "factfullness", "xúc cảm", "xuc cam", "cảm xúc", "bản chất con người", "tiềm thức", "tiem thuc", "dám nghĩ lại", "dam nghi lai", "quyền lực", "quyen luc"],
        ),
        (
            "Tâm hồn & Lẽ sống",
            ["lẽ sống", "le song", "nhất hạnh", "nhat hanh", "nguyên phong", "nguyen phong", "tỉnh thức", "tinh thuc", "an lạc", "hạnh phúc", "hanh phuc", "bình an", "khắc kỷ", "khac ky", "tử tế", "tu te", "nhà giả kim", "nha gia kim", "hoàng tử bé", "ông già và biển cả", "đạo đức kinh", "bốn thỏa ước", "hiểu về trái tim", "buông", "chậm lại", "mặc kệ", "quẳng gánh", "trở về không", "chicken soup", "bản ngã", "suy tưởng", "tĩnh lặng", "tinh lang", "từ bỏ", "vị tu sĩ", "thầy morrie", "kiếp nhân sinh"],
        ),
        (
            "Phát triển bản thân & Năng suất",
            ["thói quen", "thoi quen", "năng suất", "thành công", "thanh cong", "thành đạt", "phi thường", "năng lực", "học tập", "tối giản", "toi gian", "quản lý thời gian", "làm việc 4 giờ", "tập trung", "tap trung", "thái độ", "thai do", "grit", "bền chí", "kỷ luật", "vận mệnh", "tài giỏi", "bá đạo", "làm chủ", "đời thay đổi", "ngủ dài", "80/20", "80_20"],
        ),
    ]
    for cat, kws in rules:
        if cat in categories and any(kw in t for kw in kws):
            return cat
    return categories[3] if len(categories) > 3 else categories[0]


def is_book_summarized(book: Dict[str, Any]) -> bool:
    if book.get("ai_generated") is not True:
        return False
    card = book.get("knowledge_card") or {}
    has_core = bool(book.get("core_message") or card.get("core_message"))
    has_points = bool(book.get("key_points") or card.get("key_pillars"))
    has_script = bool(book.get("audio_script") or card.get("audio_script"))
    return has_core and has_points and has_script


def apply_ai_item_to_book(book: Dict[str, Any], item: BookBatchItem, categories: List[str]) -> Dict[str, Any]:
    chosen_cat = normalize_nfc(item.category)
    if chosen_cat not in categories:
        chosen_cat = classify_fallback_6_cats(item.title_vi or book.get("title", ""), chosen_cat, categories)

    summary_lines = [normalize_nfc(s) for s in item.three_line_summary[:3] if normalize_nfc(s)]
    while len(summary_lines) < 3:
        summary_lines.append(normalize_nfc(item.core_message))

    key_points = [normalize_nfc(p) for p in item.key_points[:7] if normalize_nfc(p)]
    action_steps = [normalize_nfc(a) for a in item.action_steps[:3] if normalize_nfc(a)]
    core_msg = normalize_nfc(item.core_message)
    script = normalize_nfc(item.audio_script)

    book["title"] = normalize_nfc(item.title_vi) or book.get("title", "")
    book["author"] = normalize_nfc(item.author_verified) or book.get("author", "Đang cập nhật")
    book["category"] = chosen_cat
    book["tags"] = [normalize_nfc(t) for t in item.tags[:5] if normalize_nfc(t)]
    book["core_message"] = core_msg
    book["summary_short"] = " ".join(summary_lines)
    book["key_points"] = key_points
    book["action_steps"] = action_steps
    book["audio_script"] = script
    book["knowledge_card"] = {
        "core_message": core_msg,
        "three_line_summary": summary_lines,
        "key_pillars": key_points,
        "immediate_actions": action_steps,
        "audio_script": script,
    }
    book["ai_generated"] = True
    book["summarized_at"] = datetime.now(timezone.utc).isoformat()
    return book


def apply_fallback_item(book: Dict[str, Any], categories: List[str]) -> Dict[str, Any]:
    title = book.get("title", "Sách Tinh Hoa")
    author = book.get("author", "Đang cập nhật")
    cat = classify_fallback_6_cats(title, book.get("category", ""), categories)
    core = f"Ấn phẩm '{title}' ({author}) thuộc nhóm {cat}, mang đến góc nhìn tinh tuyển phục vụ phát triển tư duy và thực hành."
    summary_lines = [
        f"Cuốn sách '{title}' của tác giả {author} nằm trong kho lưu trữ Sách quý PTBT_THAY TUAN TU TE TU TAM.",
        f"Được phân loại vào chuyên mục: {cat}.",
        "Hỗ trợ đọc trực tiếp qua chế độ Sách Lật 3D hoặc Xem PDF Google Drive ngay trên giao diện Web.",
    ]
    key_points = [
        f"Chủ đề trọng tâm: {cat}.",
        f"Tác phẩm tiêu biểu: {title} ({author}).",
        "Đọc bản tóm tắt cấu trúc 5 phút để nắm nhanh tư tưởng cốt lõi trước khi đọc toàn văn.",
        "Kết nối trực tiếp bản PDF gốc trên Google Drive chỉ với một cú nhấp chuột.",
        "Hỗ trợ nghe đọc giọng tiếng Việt qua trình duyệt hoặc tệp MP3 Neural.",
    ]
    action_steps = [
        "Bấm 'Đọc sách lật 3D' hoặc 'Chế độ xem Drive chuẩn' để duyệt mục lục cuốn sách.",
        "Ghi chú lại 1 ý tưởng quan trọng nhất có thể áp dụng ngay trong tuần này.",
        "Đánh dấu trạng thái 'Đang nghe' hoặc 'Tâm đắc' để theo dõi tiến độ đọc.",
    ]
    script = (
        f"Chào mừng bạn đến với Tủ Sách Tinh Hoa Phạm Hoàng. Hôm nay chúng ta cùng điểm qua cuốn sách {title} "
        f"của tác giả {author}, thuộc nhóm chủ đề {cat}. "
        f"Đây là một trong những ấn phẩm giá trị trong thư viện sách quý của bạn. "
        f"Bạn có thể mở chế độ xem Google Drive chuẩn ngay trên khung đọc để xem toàn văn file PDF gốc, "
        f"hoặc chạy lại trình điều phối AI khi có khóa Gemini để cập nhật bản phân tích chuyên sâu."
    )
    book["category"] = cat
    book["tags"] = book.get("tags") or [cat.split("&")[0].strip(), "Sách Tinh Hoa"]
    book["core_message"] = core
    book["summary_short"] = " ".join(summary_lines)
    book["key_points"] = key_points
    book["action_steps"] = action_steps
    book["audio_script"] = script
    book["knowledge_card"] = {
        "core_message": core,
        "three_line_summary": summary_lines,
        "key_pillars": key_points,
        "immediate_actions": action_steps,
        "audio_script": script,
    }
    book["ai_generated"] = False
    return book


def call_gemini_batch(
    key_mgr: ApiKeyManager,
    model_name: str,
    batch_books: List[Dict[str, Any]],
    categories: List[str],
    max_retries: int = 3,
) -> Dict[str, BookBatchItem]:
    from google import genai

    categories_text = "\n".join(f"- {c}" for c in categories)
    books_input = [
        {
            "book_id": b["book_id"],
            "file_name": b.get("file_name", ""),
            "title_guess": b.get("title", ""),
            "author_guess": b.get("author", ""),
        }
        for b in batch_books
    ]

    prompt = f"""Bạn là chuyên gia biên tập tri thức của hệ thống "Tủ Sách Tinh Hoa - Phạm Hoàng".
Hãy xử lý lô {len(books_input)} cuốn sách sau bằng tiếng Việt chuẩn mực, giàu giá trị thực tiễn:

DANH SÁCH SÁCH ĐẦU VÀO (JSON):
{json.dumps(books_input, ensure_ascii=False, indent=2)}

QUY ĐỊNH BẮT BUỘC CHO TỪNG CUỐN:
1. `book_id`: Giữ nguyên 100% `book_id` đầu vào.
2. `title_vi`: Khôi phục đầy đủ dấu tiếng Việt đẹp mắt (bỏ các tiền tố như SachMoi.Net, nhasachmienphi, .pdf, số thứ tự thừa; nếu sách tiếng Anh giữ nguyên tên gốc chuẩn).
3. `author_verified`: Tên tác giả chính xác của cuốn sách (sửa lỗi đánh máy nếu tên file gốc viết nhầm, ví dụ "Tư duy nhanh và chậm" là Daniel Kahneman).
4. `category`: Chọn ĐÚNG 1 trong 6 nhóm chủ đề sau (chính xác từng ký tự):
{categories_text}
5. `tags`: 3-4 từ khóa ngắn gọn.
6. `core_message`: Thông điệp cốt lõi 1 câu súc tích, sâu sắc.
7. `three_line_summary`: Đúng 3 câu tóm tắt bức tranh tổng thể cuốn sách.
8. `key_points`: Đúng 5 luận điểm xương sống cốt lõi nhất.
9. `action_steps`: Đúng 3 hành động áp dụng thực tế ngay hôm nay.
10. `audio_script`: Đoạn dẫn đọc audio tiếng Việt tự nhiên khoảng 160-240 từ (không dùng ký tự markdown *, #, -).
"""

    last_err: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        api_key = key_mgr.get_active_key()
        if not api_key:
            raise RuntimeError("Không có GEMINI_API_KEY khả dụng.")
        try:
            client = genai.Client(api_key=api_key)
            interaction = client.interactions.create(
                model=model_name,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": BatchKnowledgeResponse.model_json_schema(),
                },
                store=False,
            )
            parsed = BatchKnowledgeResponse.model_validate_json(interaction.output_text)
            return {item.book_id: item for item in parsed.items}
        except Exception as exc:
            last_err = exc
            err_str = str(exc)
            if "SERVICE_DISABLED" in err_str or "API has not been used in project" in err_str:
                if len(key_mgr.keys) <= 1:
                    raise RuntimeError(f"GEMINI_SERVICE_DISABLED: {err_str[:220]}")
                key_mgr.rotate_key("SERVICE_DISABLED")
            print(f"  [RETRY {attempt}/{max_retries}] Lỗi batch Gemini ({err_str[:160]})...", flush=True)
            if "429" in err_str or "quota" in err_str.lower() or "resource" in err_str.lower():
                key_mgr.rotate_key("Quota / Rate limit")
            time.sleep(2 * attempt)

    raise RuntimeError(f"Batch thất bại sau {max_retries} lần thử: {last_err}")


def save_library_checkpoint(books_map: Dict[str, Dict[str, Any]], cfg: Dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ordered = sorted(books_map.values(), key=lambda b: (b.get("order", 99999), b.get("title", "").lower()))
    payload = {
        "project_name": cfg.get("project_name", "Tủ Sách Tinh Hoa - Phạm Hoàng"),
        "drive_folder_name": cfg.get("drive_folder_name", "Sách quý PTBT_THAY TUAN TU TE TU TAM"),
        "categories": cfg.get("categories", DEFAULT_CATEGORIES),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total_books": len(ordered),
        "books": ordered,
    }
    LIBRARY_JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_existing_library_maps() -> tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    by_id: Dict[str, Dict[str, Any]] = {}
    by_slug: Dict[str, Dict[str, Any]] = {}
    if not LIBRARY_JSON_PATH.exists():
        return by_id, by_slug
    try:
        data = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
        books = data.get("books", []) if isinstance(data, dict) else data
        for b in books:
            bid = (b.get("drive_file_id") or b.get("book_id") or "").strip()
            slug = (b.get("slug") or "").strip()
            if bid:
                by_id[bid] = b
            if slug:
                by_slug[slug] = b
    except Exception as exc:
        print(f"[WARN] Không đọc được checkpoint cũ ({exc}).")
    return by_id, by_slug


def orchestrate_ai(batch_size: int = 12, force: bool = False, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    cfg = load_config()
    categories: List[str] = cfg.get("categories", DEFAULT_CATEGORIES)
    model_name = os.getenv("GEMINI_MODEL") or cfg.get("gemini_model", "gemini-3.8-flash")

    if not RAW_JSON_PATH.exists():
        raise FileNotFoundError(f"Chưa tìm thấy {RAW_JSON_PATH}. Hãy chạy sync_drive_full.py trước.")

    raw_payload = json.loads(RAW_JSON_PATH.read_text(encoding="utf-8-sig"))
    raw_books: List[Dict[str, Any]] = raw_payload.get("books", []) if isinstance(raw_payload, dict) else raw_payload

    existing_by_id, existing_by_slug = load_existing_library_maps()
    library_map: Dict[str, Dict[str, Any]] = {}
    pending_ai: List[Dict[str, Any]] = []

    for idx, raw_b in enumerate(raw_books, start=1):
        bid = (raw_b.get("book_id") or raw_b.get("drive_file_id") or raw_b.get("slug") or "").strip()
        slug = (raw_b.get("slug") or "").strip()
        if not bid:
            continue

        prev = existing_by_id.get(bid) or existing_by_slug.get(slug) or {}
        merged: Dict[str, Any] = {**prev, **raw_b}
        merged["order"] = idx
        merged["book_id"] = bid

        # Kiểm tra audio MP3 thực tế nếu đã có sẵn
        mp3_path = AUDIO_DIR / f"{slug}.mp3"
        if mp3_path.exists() and mp3_path.stat().st_size > 1024:
            merged["audio_file"] = f"audio/{slug}.mp3"
            merged["has_audio"] = True
            merged["audio_size_kb"] = round(mp3_path.stat().st_size / 1024, 1)
        else:
            merged["audio_file"] = f"audio/{slug}.mp3"
            merged["has_audio"] = False

        # Bảo toàn bản tóm tắt AI đã hoàn thành (kể cả phân loại lại vào 6 chủ đề nếu cần)
        if not force and is_book_summarized(prev):
            merged["title"] = prev.get("title") or merged["title"]
            merged["author"] = prev.get("author") or merged["author"]
            prev_cat = prev.get("category", "")
            merged["category"] = prev_cat if prev_cat in categories else classify_fallback_6_cats(merged["title"], prev_cat, categories)
            card = prev.get("knowledge_card") or {}
            merged["core_message"] = prev.get("core_message") or card.get("core_message", "")
            merged["summary_short"] = prev.get("summary_short") or " ".join(card.get("three_line_summary", []))
            merged["key_points"] = prev.get("key_points") or card.get("key_pillars", [])
            merged["action_steps"] = prev.get("action_steps") or card.get("immediate_actions", [])
            merged["audio_script"] = prev.get("audio_script") or card.get("audio_script", "")
            merged["knowledge_card"] = {
                "core_message": merged["core_message"],
                "three_line_summary": card.get("three_line_summary") or [merged["summary_short"]],
                "key_pillars": merged["key_points"],
                "immediate_actions": merged["action_steps"],
                "audio_script": merged["audio_script"],
            }
            merged["ai_generated"] = True
        else:
            pending_ai.append(merged)

        library_map[bid] = merged

    if limit is not None:
        pending_ai = pending_ai[:limit]

    save_library_checkpoint(library_map, cfg)
    print(
        f"[ORCHESTRATOR] Tổng số sách: {len(library_map)} | Đã có checkpoint AI: {len(library_map) - len(pending_ai)} | Cần xử lý AI: {len(pending_ai)}",
        flush=True,
    )

    if not pending_ai:
        print("[OK] Toàn bộ danh sách sách đã được phân loại & tóm tắt đầy đủ.", flush=True)
        return list(library_map.values())

    key_mgr = ApiKeyManager()
    use_ai = key_mgr.has_keys()
    if use_ai:
        print(f"[ORCHESTRATOR] Bắt đầu xử lý theo lô ({batch_size} cuốn/lô) với model {model_name}...", flush=True)
    else:
        print("[WARN] Không tìm thấy GEMINI_API_KEY -> Áp dụng phân loại từ khóa thông minh & thẻ dự phòng.", flush=True)

    total_batches = (len(pending_ai) + batch_size - 1) // batch_size
    for b_idx in range(total_batches):
        chunk = pending_ai[b_idx * batch_size : (b_idx + 1) * batch_size]
        print(f"[BATCH {b_idx + 1}/{total_batches}] Đang xử lý {len(chunk)} cuốn sách...", flush=True)

        if not use_ai:
            for item in chunk:
                apply_fallback_item(item, categories)
                library_map[item["book_id"]] = item
            save_library_checkpoint(library_map, cfg)
            continue

        try:
            result_by_id = call_gemini_batch(key_mgr, model_name, chunk, categories)
            ok_count = 0
            for book_item in chunk:
                ai_item = result_by_id.get(book_item["book_id"])
                if ai_item:
                    apply_ai_item_to_book(book_item, ai_item, categories)
                    ok_count += 1
                else:
                    apply_fallback_item(book_item, categories)
                library_map[book_item["book_id"]] = book_item
            save_library_checkpoint(library_map, cfg)
            print(f"  [OK] Đã lưu checkpoint lô {b_idx + 1}/{total_batches} ({ok_count}/{len(chunk)} cuốn AI thành công).", flush=True)
        except Exception as exc:
            err_msg = str(exc)
            if "GEMINI_SERVICE_DISABLED" in err_msg:
                print(
                    "[WARN] Gemini API chưa được bật trên GCP project của khóa hiện tại -> Chuyển sang bộ phân loại & biên tập nội dung tri thức tự động cho các lô còn lại.",
                    flush=True,
                )
                use_ai = False
                for rem_item in pending_ai[b_idx * batch_size :]:
                    apply_fallback_item(rem_item, categories)
                    library_map[rem_item["book_id"]] = rem_item
                save_library_checkpoint(library_map, cfg)
                break
            print(f"  [WARN] Lô {b_idx + 1} gặp lỗi ({exc}). Tách nhỏ xử lý từng nửa lô...", flush=True)
            half = max(1, len(chunk) // 2)
            for sub_chunk in [chunk[:half], chunk[half:]]:
                if not sub_chunk:
                    continue
                try:
                    sub_res = call_gemini_batch(key_mgr, model_name, sub_chunk, categories, max_retries=2)
                    for book_item in sub_chunk:
                        ai_item = sub_res.get(book_item["book_id"])
                        if ai_item:
                            apply_ai_item_to_book(book_item, ai_item, categories)
                        else:
                            apply_fallback_item(book_item, categories)
                        library_map[book_item["book_id"]] = book_item
                except Exception as sub_exc:
                    print(f"  [FALLBACK] Áp dụng thẻ dự phòng cho {len(sub_chunk)} cuốn ({sub_exc}).", flush=True)
                    for book_item in sub_chunk:
                        apply_fallback_item(book_item, categories)
                        library_map[book_item["book_id"]] = book_item
                save_library_checkpoint(library_map, cfg)

        time.sleep(0.5)

    save_library_checkpoint(library_map, cfg)
    ai_done = sum(1 for b in library_map.values() if b.get("ai_generated") is True)
    print(f"[DONE] Hoàn tất điều phối AI: {ai_done}/{len(library_map)} cuốn đã có Thẻ tri thức AI đầy đủ.", flush=True)
    return list(library_map.values())


def main() -> None:
    parser = argparse.ArgumentParser(description="Điều phối phân loại 6 chủ đề & tóm tắt AI theo lô")
    parser.add_argument("--batch-size", "-b", type=int, default=12, help="Số cuốn mỗi lô gọi Gemini (mặc định 12)")
    parser.add_argument("--force", action="store_true", help="Chạy lại tóm tắt AI cho toàn bộ sách")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số sách xử lý mới trong lần chạy")
    args = parser.parse_args()
    orchestrate_ai(batch_size=args.batch_size, force=args.force, limit=args.limit)


if __name__ == "__main__":
    main()
