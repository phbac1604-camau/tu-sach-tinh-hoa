#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 2 (Nâng cấp Phân Tích Chuyên Sâu 2 Tầng - 2-Pass Deep Reader Orchestrator):
- Tích hợp pdf_deep_reader.py (PyMuPDF + Google Drive / temp_pdfs + tự xóa tạm)
  và Gemini File API (upload trực tiếp PDF scan < 500 ký tự).
- Tầng 1: Bóc tách Hồ sơ Tinh hoa Độc bản (BookBlueprint: Nghịch lý mở đầu, cấu trúc chương,
  3-5 Khái niệm/Mô hình đặc trưng, 2-3 Thí nghiệm/Câu chuyện thực tế, 2-3 Trích dẫn nguyên văn).
- Tầng 2: Biên tập Kịch bản Âm thanh Chuyên gia (900-1.200 từ, ~6-8 phút), CẤM sáo rỗng chung chung,
  điều chỉnh giọng điệu theo nhóm chủ đề và tối ưu dấu câu ngắt nghỉ cho Neural TTS.
- Lưu checkpoint liên tục vào data/books_library.json sau TỪNG cuốn; không ghi đè dữ liệu tốt bằng bản sáo rỗng nếu API lỗi.
"""

from __future__ import annotations

import argparse
import json
import os
import re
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
from pdf_deep_reader import (  # noqa: E402
    PdfExtractionResult,
    acquire_pdf_for_book,
    extract_structured_pdf,
)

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

BANNED_CLICHES = [
    "chào mừng bạn đến với",
    "cuốn sách này rất hay và ý nghĩa",
    "hy vọng qua cuốn sách này bạn sẽ",
]


class ConceptModel(BaseModel):
    name: str = Field(description="Tên khái niệm, mô hình hoặc công thức đặc trưng kèm thuật ngữ gốc.")
    explanation: str = Field(description="Giải thích súc tích, dễ hiểu và vai trò trong cuốn sách.")


class CaseStudyItem(BaseModel):
    title: str = Field(description="Tên thí nghiệm, câu chuyện hoặc tình huống điển hình.")
    detail_and_lesson: str = Field(description="Nêu rõ nhân vật, bối cảnh cụ thể và bài học rút ra.")


class BookBlueprint(BaseModel):
    title_vi: str = Field(description="Tên sách chuẩn tiếng Việt có dấu đầy đủ, sạch đẹp.")
    author_verified: str = Field(description="Tên tác giả chính xác của cuốn sách.")
    category: str = Field(description="Chọn chính xác 1 trong 6 nhóm chủ đề quy định.")
    tags: List[str] = Field(description="3 đến 5 từ khóa chuyên đề riêng của cuốn sách.")
    core_paradox_or_problem: str = Field(description="Vấn đề cốt lõi hoặc nghịch lý gai góc mà tác giả đặt ra ngay đầu sách.")
    chapter_structure: List[str] = Field(description="Cấu trúc xương sống theo từng phần hoặc từng chương thực tế của sách.")
    unique_concepts_models: List[ConceptModel] = Field(
        description="3 đến 5 Khái niệm, Mô hình, Quy luật hoặc Công thức ĐẶC TRƯNG chỉ có ở cuốn sách này."
    )
    case_studies_experiments: List[CaseStudyItem] = Field(
        description="2 đến 3 Thí nghiệm khoa học, câu chuyện thực tế hoặc ví dụ điển hình nhất trong sách."
    )
    memorable_quotes: List[str] = Field(description="2 đến 3 Câu trích dẫn đắt giá nguyên văn từ cuốn sách.")


class ExpertBookEdition(BaseModel):
    core_message: str = Field(description="Thông điệp cốt lõi đắt giá gói gọn trong 1 câu sắc sảo, không chung chung.")
    three_line_summary: List[str] = Field(description="Đúng 3 câu tóm tắt bám sát nội dung thực tế và cấu trúc chương của sách.")
    key_points: List[str] = Field(description="5 đến 7 luận điểm xương sống gắn liền từng chương hoặc mô hình cụ thể.")
    action_steps: List[str] = Field(description="Đúng 3 hành động cụ thể gắn với tình huống công việc, quản lý hoặc đời sống.")
    audio_script: str = Field(
        description=(
            "Kịch bản đọc thu âm chuyên sâu dài 900 đến 1200 từ (~6-8 phút), mở đầu trực tiếp bằng nghịch lý hoặc "
            "câu chuyện đắt giá của sách, CẤM mở đầu/kết thúc sáo rỗng, không chứa markdown (*, #, -), tối ưu dấu câu ngắt nghỉ."
        )
    )


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "project_name": "Tủ Sách Tinh Hoa - Phạm Hoàng",
        "gemini_model": "gemini-2.5-flash",
        "categories": DEFAULT_CATEGORIES,
    }


def normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def clean_tts_punctuation(text: str) -> str:
    cleaned = re.sub(r"[*#_`~>]+", " ", normalize_nfc(text))
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def get_tone_guidance(category: str) -> str:
    if category in {"Tâm hồn & Lẽ sống", "Tư duy & Tâm lý hành vi"}:
        return (
            "Sắc thái giọng điệu: Trầm ấm, sâu lắng, chiêm nghiệm và đồng cảm; dẫn dắt người nghe tự soi chiếu "
            "vào tâm lý và trải nghiệm nội tâm của chính mình."
        )
    return (
        "Sắc thái giọng điệu: Sắc bén, giàu năng lượng, thẳng thắn và thực chiến; nhấn mạnh đòn bẩy tư duy, "
        "hệ thống đo lường và khả năng triển khai ngay trong công việc, kinh doanh, bán hàng hoặc lãnh đạo."
    )


def is_book_deeply_analyzed(book: Dict[str, Any]) -> bool:
    if book.get("deep_analyzed") is not True:
        return False
    bp = book.get("book_blueprint") or {}
    has_models = bool(bp.get("unique_concepts_models"))
    has_cases = bool(bp.get("case_studies_experiments"))
    has_quotes = bool(bp.get("memorable_quotes"))
    script_words = len((book.get("audio_script") or "").split())
    return has_models and has_cases and has_quotes and script_words >= 450


def _call_gemini_structured(
    key_mgr: ApiKeyManager,
    model_name: str,
    contents: Any,
    schema_cls: type[BaseModel],
    max_retries: int = 3,
) -> BaseModel:
    from google import genai
    from google.genai import types

    last_err: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        api_key = key_mgr.get_active_key()
        if not api_key:
            raise RuntimeError("Không có GEMINI_API_KEY khả dụng.")
        try:
            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema_cls,
                    temperature=0.35,
                ),
            )
            raw_json = (resp.text or "").strip()
            if not raw_json:
                raise RuntimeError("Gemini trả về phản hồi rỗng.")
            return schema_cls.model_validate_json(raw_json)
        except Exception as exc:
            last_err = exc
            err_str = str(exc)
            if "SERVICE_DISABLED" in err_str or "API_KEY_SERVICE_BLOCKED" in err_str or "API has not been used in project" in err_str:
                if len(key_mgr.keys) <= 1:
                    raise RuntimeError(f"GEMINI_SERVICE_DISABLED: {err_str[:240]}")
                key_mgr.rotate_key("SERVICE_DISABLED / API blocked")
            elif "429" in err_str or "quota" in err_str.lower() or "resource" in err_str.lower():
                key_mgr.rotate_key("Quota / Rate limit")
            print(f"  [RETRY {attempt}/{max_retries}] Lỗi Gemini API: {err_str[:180]}", flush=True)
            time.sleep(2 * attempt)

    raise RuntimeError(f"Gemini thất bại sau {max_retries} lần thử: {last_err}")


def run_pass1_blueprint(
    key_mgr: ApiKeyManager,
    model_name: str,
    book: Dict[str, Any],
    extraction: PdfExtractionResult,
    pdf_path: Optional[Path],
    categories: List[str],
) -> BookBlueprint:
    from google import genai

    cats_str = "\n".join(f"- {c}" for c in categories)
    title_hint = book.get("title", "")
    author_hint = book.get("author", "")
    file_name = book.get("file_name", "")

    base_prompt = f"""Bạn là Chuyên gia Phân tích Sách chuyên sâu của "Tủ Sách Tinh Hoa - Phạm Hoàng".
Hãy đọc thật kỹ nội dung thực tế của cuốn sách dưới đây và bóc tách **Hồ sơ Tinh hoa Độc bản (Book Blueprint)** bằng tiếng Việt chuẩn mực:

THÔNG TIN NHẬN DIỆN BAN ĐẦU:
- Tên file gốc: {file_name}
- Tên sách gợi ý: {title_hint}
- Tác giả gợi ý: {author_hint}

DANH MỤC 6 CHỦ ĐỀ HỢP LỆ (CHỌN CHÍNH XÁC 1 NHÓM):
{cats_str}

YÊU CẦU TẦNG 1 (BẮT BUỘC BÁM SÁT NỘI DUNG SÁCH THỰC TẾ, KHÔNG CHUNG CHUNG):
1. `core_paradox_or_problem`: Nêu rõ vấn đề gai góc, câu hỏi lớn hoặc nghịch lý mà tác giả đặt ra ngay phần mở đầu.
2. `chapter_structure`: Liệt kê mạch cấu trúc thực tế theo các Phần/Chương trọng tâm của sách.
3. `unique_concepts_models`: Trích xuất 3–5 Khái niệm, Mô hình, Quy luật hoặc Công thức ĐẶC TRƯNG chỉ có ở cuốn sách này (ghi đúng thuật ngữ gốc nếu có kèm giải thích dễ hiểu).
4. `case_studies_experiments`: Trích xuất 2–3 Thí nghiệm khoa học, câu chuyện thực tế hoặc ví dụ điển hình nhất được tác giả kể trong sách (phải nêu rõ nhân vật, bối cảnh cụ thể và bài học rút ra).
5. `memorable_quotes`: Trích xuất 2–3 câu trích dẫn nguyên văn đắt giá nhất từ nội dung sách.
"""

    if extraction.needs_gemini_file_upload and pdf_path is not None and pdf_path.exists():
        api_key = key_mgr.get_active_key()
        if not api_key:
            raise RuntimeError("Không có GEMINI_API_KEY khả dụng để upload PDF scan.")
        client = genai.Client(api_key=api_key)
        uploaded = client.files.upload(file=str(pdf_path))
        try:
            deadline = time.time() + 180
            while getattr(uploaded.state, "name", "") == "PROCESSING" and time.time() < deadline:
                time.sleep(3)
                uploaded = client.files.get(name=uploaded.name)
            return _call_gemini_structured(
                key_mgr,
                model_name,
                [uploaded, base_prompt + "\n\nHãy đọc trực tiếp các trang bên trong file PDF đính kèm."],
                BookBlueprint,
            )  # type: ignore[return-value]
        finally:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:
                pass

    content_block = extraction.sampled_text or f"(Chưa truy cập được file PDF; hãy dựa trên tri thức chuẩn xác tuyệt đối về đúng tác phẩm '{title_hint}' của '{author_hint}'.)"
    full_prompt = base_prompt + f"\n\nNỘI DUNG TRÍCH XUẤT TỪ FILE PDF GỐC ({extraction.page_count} trang):\n{content_block}"
    return _call_gemini_structured(key_mgr, model_name, full_prompt, BookBlueprint)  # type: ignore[return-value]


def run_pass2_expert_edition(
    key_mgr: ApiKeyManager,
    model_name: str,
    blueprint: BookBlueprint,
) -> ExpertBookEdition:
    tone_note = get_tone_guidance(blueprint.category)
    bp_json = blueprint.model_dump_json(indent=2)
    prompt = f"""Bạn là Chuyên gia Điểm sách & Biên tập Audio chuyên sâu của "Tủ Sách Tinh Hoa - Phạm Hoàng".
Dựa trên **Hồ sơ Tinh hoa Độc bản (Book Blueprint)** ở Tầng 1 dưới đây, hãy biên tập trọn bộ Thẻ tri thức và **Kịch bản Âm thanh Chuyên gia (900–1.200 từ)** bằng tiếng Việt:

HỒ SƠ TINH HOA TẦNG 1 (JSON):
{bp_json}

{tone_note}

QUY TẮC TUYỆT ĐỐI CHO TẦNG 2:
1. `key_points`: Viết 5–7 luận điểm xương sống sắc bén, MỖI luận điểm phải gắn liền với tên chương, mô hình hoặc khái niệm cụ thể từ Hồ sơ Tầng 1.
2. `action_steps`: Viết đúng 3 hành động gắn tình huống áp dụng cụ thể (trong công việc, quản lý, giao tiếp hoặc đời sống).
3. `audio_script` (900–1.200 từ, ~6–8 phút nghe):
   - CẤM TUYỆT ĐỐI mọi câu mở đầu/kết thúc sáo rỗng, chung chung (tuyệt đối không dùng: "Chào mừng bạn đến với...", "Cuốn sách này rất hay và ý nghĩa...", "Hy vọng qua cuốn sách này bạn sẽ...").
   - Mở đầu ngay bằng nghịch lý, câu hỏi gai góc hoặc câu chuyện mở màn đắt giá nhất trong `core_paradox_or_problem` / `case_studies_experiments` để kéo người nghe vào ngay vấn đề.
   - Triển khai thân bài theo mạch logic riêng của cuốn sách, lồng ghép tự nhiên các khái niệm đặc trưng, nhân vật/thí nghiệm thực tế và trích dẫn đắt giá, giải thích cách áp dụng cụ thể.
   - Tối ưu dấu câu (chấm, phẩy, ba chấm ..., xuống dòng tách đoạn tự nhiên) để bộ đọc Neural TTS có nhịp thở truyền cảm; KHÔNG dùng bất kỳ ký hiệu markdown nào (*, #, -, `).
"""
    return _call_gemini_structured(key_mgr, model_name, prompt, ExpertBookEdition)  # type: ignore[return-value]


def apply_deep_result_to_book(
    book: Dict[str, Any],
    bp: BookBlueprint,
    ed: ExpertBookEdition,
    extraction: PdfExtractionResult,
    source_kind: str,
    categories: List[str],
) -> Dict[str, Any]:
    chosen_cat = normalize_nfc(bp.category)
    if chosen_cat not in categories:
        chosen_cat = categories[0]

    blueprint_dict = {
        "core_paradox_or_problem": normalize_nfc(bp.core_paradox_or_problem),
        "chapter_structure": [normalize_nfc(c) for c in bp.chapter_structure if normalize_nfc(c)],
        "unique_concepts_models": [
            {"name": normalize_nfc(m.name), "explanation": normalize_nfc(m.explanation)}
            for m in bp.unique_concepts_models
        ],
        "case_studies_experiments": [
            {"title": normalize_nfc(cs.title), "detail_and_lesson": normalize_nfc(cs.detail_and_lesson)}
            for cs in bp.case_studies_experiments
        ],
        "memorable_quotes": [normalize_nfc(q) for q in bp.memorable_quotes if normalize_nfc(q)],
    }

    summary_lines = [normalize_nfc(s) for s in ed.three_line_summary[:3] if normalize_nfc(s)]
    key_points = [normalize_nfc(k) for k in ed.key_points[:7] if normalize_nfc(k)]
    action_steps = [normalize_nfc(a) for a in ed.action_steps[:3] if normalize_nfc(a)]
    core_msg = normalize_nfc(ed.core_message)
    script = clean_tts_punctuation(ed.audio_script)

    book["title"] = normalize_nfc(bp.title_vi) or book.get("title", "")
    book["author"] = normalize_nfc(bp.author_verified) or book.get("author", "Đang cập nhật")
    book["category"] = chosen_cat
    book["tags"] = [normalize_nfc(t) for t in bp.tags[:5] if normalize_nfc(t)]
    book["book_blueprint"] = blueprint_dict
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
        "book_blueprint": blueprint_dict,
    }
    book["extraction_meta"] = {
        "pdf_source": source_kind,
        "page_count": extraction.page_count,
        "clean_chars": extraction.clean_char_count,
        "is_scanned_pdf": extraction.is_scanned_pdf,
        "toc_count": len(extraction.toc_entries),
        "script_word_count": len(script.split()),
    }
    book["ai_generated"] = True
    book["deep_analyzed"] = True
    book["summarized_at"] = datetime.now(timezone.utc).isoformat()
    return book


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


def load_library_books(cfg: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    books_map: Dict[str, Dict[str, Any]] = {}
    if LIBRARY_JSON_PATH.exists():
        data = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
        for idx, b in enumerate(data.get("books", []) if isinstance(data, dict) else data, start=1):
            bid = (b.get("book_id") or b.get("drive_file_id") or b.get("slug") or "").strip()
            if bid:
                b.setdefault("order", idx)
                books_map[bid] = b
    elif RAW_JSON_PATH.exists():
        raw = json.loads(RAW_JSON_PATH.read_text(encoding="utf-8-sig"))
        for idx, b in enumerate(raw.get("books", []) if isinstance(raw, dict) else raw, start=1):
            bid = (b.get("book_id") or b.get("drive_file_id") or b.get("slug") or "").strip()
            if bid:
                b["order"] = idx
                books_map[bid] = b
    return books_map


def orchestrate_deep_analysis(
    force: bool = False,
    limit: Optional[int] = None,
    slug_filter: Optional[str] = None,
) -> int:
    cfg = load_config()
    categories: List[str] = cfg.get("categories", DEFAULT_CATEGORIES)
    model_name = os.getenv("GEMINI_MODEL") or cfg.get("gemini_model", "gemini-2.5-flash")
    if model_name == "gemini-3.8-flash":
        model_name = "gemini-2.5-flash"

    books_map = load_library_books(cfg)
    if not books_map:
        raise FileNotFoundError("Không tìm thấy dữ liệu sách trong data/books_library.json hoặc books_raw.json.")

    pending_all: List[Dict[str, Any]] = []
    for book in sorted(books_map.values(), key=lambda x: x.get("order", 99999)):
        if slug_filter and book.get("slug") != slug_filter:
            continue
        if not force and is_book_deeply_analyzed(book):
            continue
        pending_all.append(book)

    pending = pending_all[:limit] if limit is not None else pending_all
    already_done = sum(1 for b in books_map.values() if is_book_deeply_analyzed(b))

    print(
        f"[DEEP_AI] Tổng kho: {len(books_map)} | Đã phân tích 2 tầng: {already_done} | "
        f"Chờ xử lý: {len(pending_all)} (lượt này: {len(pending)})",
        flush=True,
    )
    if not pending:
        return 0

    key_mgr = ApiKeyManager()
    if not key_mgr.has_keys() or not key_mgr.verify_active_key():
        print(
            "[ERROR] GEMINI_API_KEY hiện tại không thể gọi Gemini API (khóa thiếu hoặc dự án GCP chưa bật "
            "generativelanguage.googleapis.com / chưa bật thanh toán). Dừng an toàn và GIỮ NGUYÊN dữ liệu hiện có.",
            file=sys.stderr,
            flush=True,
        )
        return 2

    processed = 0
    failed = 0
    for idx, book in enumerate(pending, start=1):
        slug = book.get("slug", "")
        title = book.get("title", slug)
        print(f"[{idx}/{len(pending)}] Đang phân tích sâu 2 tầng: {title}...", flush=True)
        try:
            with acquire_pdf_for_book(book, cfg) as (pdf_path, source_kind):
                if pdf_path is not None and pdf_path.exists():
                    extraction = extract_structured_pdf(pdf_path)
                    print(
                        f"  -> PDF ({source_kind}): {extraction.page_count} trang | "
                        f"Chữ sạch: {extraction.clean_char_count} | Scan: {extraction.is_scanned_pdf}",
                        flush=True,
                    )
                else:
                    extraction = PdfExtractionResult(source_kind=source_kind)
                    print(f"  -> Không tải được PDF ({source_kind}), chuyển kiểm tra siêu dữ liệu...", flush=True)

                bp = run_pass1_blueprint(key_mgr, model_name, book, extraction, pdf_path, categories)
                ed = run_pass2_expert_edition(key_mgr, model_name, bp)
                apply_deep_result_to_book(book, bp, ed, extraction, source_kind, categories)
                books_map[book["book_id"]] = book
                save_library_checkpoint(books_map, cfg)
                processed += 1
                wcnt = len((book.get("audio_script") or "").split())
                print(
                    f"  [OK] Đã lưu checkpoint ({slug}): {len(bp.unique_concepts_models)} mô hình | "
                    f"{len(bp.case_studies_experiments)} câu chuyện | Kịch bản {wcnt} từ.",
                    flush=True,
                )
        except Exception as exc:
            failed += 1
            print(f"  [ERROR] Bỏ qua '{title}' do lỗi: {exc}", flush=True)
            if "GEMINI_SERVICE_DISABLED" in str(exc):
                print("[STOP] API bị chặn trên project hiện tại. Dừng để bảo toàn dữ liệu.", file=sys.stderr, flush=True)
                return 2
        time.sleep(0.6)

    print(f"[DONE] Phân tích sâu 2 tầng hoàn tất: Thành công {processed} | Lỗi {failed}", flush=True)
    return 0 if failed == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Phân tích chuyên sâu 2 tầng từ file PDF gốc + Gemini API")
    parser.add_argument("--batch-size", "-b", type=int, default=1, help="Tham số tương thích pipeline cũ")
    parser.add_argument("--force", "--deep-rebuild", dest="force", action="store_true", help="Phân tích lại toàn bộ 2 tầng")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số cuốn xử lý")
    parser.add_argument("--slug", default=None, help="Chỉ xử lý 1 cuốn theo slug")
    args = parser.parse_args()
    raise SystemExit(orchestrate_deep_analysis(force=args.force, limit=args.limit, slug_filter=args.slug))


if __name__ == "__main__":
    main()