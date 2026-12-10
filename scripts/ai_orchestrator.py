#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 2 (Phân Tích Sâu PDF + Anti-Template Quality Gate):
- Bắt buộc trích xuất nội dung thực tế từ file PDF gốc qua pdf_deep_reader.py
  (ổ G: Google Drive for Desktop, pdfs/ hoặc tải tạm từ Google Drive về temp_pdfs/ rồi tự xóa).
  Nếu PDF dạng scan (< 500 ký tự thực), tự động upload qua Gemini File API (client.files.upload).
- TUYỆT ĐỐI KHÔNG sử dụng văn mẫu/fallback tĩnh. Nếu API lỗi -> retry tối đa 3 lần và báo rõ lỗi.
- Xuất cấu trúc chuyên sâu độc bản theo đúng yêu cầu:
  + opening_hook_story (Biến cố, nhân vật, bối cảnh mở đầu thực tế trong sách)
  + core_message (1-2 câu sắc bén)
  + detailed_breakdown (4-6 trụ cột theo mạch chương: Tên khái niệm gốc + Cơ chế + Ví dụ từ sách)
  + practical_applications (3-4 kịch bản thực chiến Công việc & Cuộc sống: Tình huống -> Công cụ -> Thực hành 5 phút)
  + memorable_quotes (2 câu trích dẫn nguyên văn từ sách)
  + audio_script (900-1.300 từ, ~6-8 phút nghe)
- Bộ Lọc Chống Khuôn Mẫu (Anti-Template Quality Gate) kiểm duyệt bắt buộc trước khi lưu checkpoint.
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
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from api_key_manager import ApiKeyManager  # noqa: E402
from chapter_tts_engine import (  # noqa: E402
    build_chapters_plan_for_book,
    generate_chapters_for_books,
    refresh_book_audiobook_durations,
)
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

DEFAULT_CATEGORIES = [
    "Tư duy & Tâm lý hành vi",
    "Kinh doanh & Chiến lược",
    "Bán hàng & Nghệ thuật thuyết phục",
    "Phát triển bản thân & Năng suất",
    "Tâm hồn & Lẽ sống",
    "Kỹ năng & Giao tiếp",
]

# Cụm từ sáo rỗng bị chặn bởi Anti-Template Quality Gate
FORBIDDEN_CLICHE_PATTERNS = [
    r"chào\s+mừng\s+bạn\s+đến\s+với",
    r"trong\s+nhịp\s+sống\s+hối\s+hả\s+hiện\s+nay",
    r"cuốn\s+sách\s+gợi\s+mở\s+cho\s+chúng\s+ta\s+cách\s+nhìn\s+thấu\s+đáo\s+hơn",
    r"ngay\s+sau\s+khi\s+nghe\s+bản\s+dẫn\s+đọc\s+này",
    r"cuốn\s+sách\s+này\s+rất\s+hay\s+và\s+ý\s+nghĩa",
    r"hy\s+vọng\s+qua\s+cuốn\s+sách\s+này\s+bạn\s+sẽ",
    r"cảm\s+ơn\s+bạn\s+đã\s+lắng\s+nghe\s+tại\s+tủ\s+sách",
]


class BreakdownPillar(BaseModel):
    concept_name: str = Field(description="Tên khái niệm, nguyên lý hoặc mô hình gốc của tác giả (kèm tên chương nếu có).")
    mechanism: str = Field(description="Giải thích cơ chế hoạt động rõ ràng, cụ thể.")
    book_example: str = Field(description="Ví dụ, thí nghiệm khoa học hoặc dẫn chứng thực tế trích từ chính cuốn sách.")


class PracticalApplication(BaseModel):
    domain: str = Field(description="'Công việc' hoặc 'Cuộc sống'.")
    situation: str = Field(description="Tình huống thực tế cụ thể mà người đọc thường gặp phải.")
    book_tool: str = Field(description="Tên công cụ, kỹ thuật hoặc nguyên lý lấy trực tiếp từ cuốn sách.")
    five_minute_action: str = Field(description="Bước thực hành chi tiết có thể làm ngay trong 5 phút.")


class DeepBookAnalysis(BaseModel):
    title_vi: str = Field(description="Tên sách chuẩn tiếng Việt có dấu đầy đủ.")
    author_verified: str = Field(description="Tên tác giả chính xác của cuốn sách.")
    category: str = Field(description="Chọn ĐÚNG 1 trong 6 nhóm chủ đề quy định.")
    tags: List[str] = Field(description="3 đến 5 từ khóa chuyên đề đặc trưng của sách.")
    chapter_structure: List[str] = Field(description="Danh sách các phần/chương cốt lõi thực tế của sách.")
    signature_terms: List[str] = Field(
        description="4 đến 8 thuật ngữ, tên khái niệm, tên nhân vật hoặc mô hình riêng biệt trích xuất trực tiếp từ nội dung PDF."
    )
    opening_hook_story: str = Field(
        description=(
            "Câu chuyện thực tế, biến cố hoặc thí nghiệm mở đầu cụ thể trong sách "
            "(nêu rõ tên nhân vật, sự kiện, năm/bối cảnh thực tế trong sách)."
        )
    )
    core_message: str = Field(description="Thông điệp cốt lõi đúc kết sắc bén trong 1-2 câu, phản ánh đúng luận điểm trung tâm.")
    detailed_breakdown: List[BreakdownPillar] = Field(
        description="Phân tích chi tiết 4 đến 6 luận điểm/trụ cột kiến thức xương sống theo đúng mạch chương của cuốn sách."
    )
    practical_applications: List[PracticalApplication] = Field(
        description="3 đến 4 kịch bản áp dụng cực kỳ cụ thể vào Công việc và Cuộc sống (Tình huống -> Công cụ -> Bước thực hành 5 phút)."
    )
    memorable_quotes: List[str] = Field(description="Đúng 2 câu trích dẫn đắt giá nguyên văn từ cuốn sách.")
    audio_script: str = Field(
        description=(
            "Kịch bản dẫn đọc thu âm chuyên sâu dài 900 đến 1.300 từ (~6-8 phút nghe): mở đầu trực diện bằng opening_hook_story "
            "hoặc nghịch lý đắt giá nhất, trình bày mạch lạc từng nguyên lý/công cụ và hướng dẫn áp dụng cụ thể, "
            "bắt buộc nhắc tên tác giả và các thuật ngữ/nhân vật riêng trong sách, kết thúc bằng bài tập/gợi mở gắn với cuốn sách, "
            "tuyệt đối KHÔNG sáo rỗng, KHÔNG chứa ký tự markdown (*, #, -)."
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


def _extract_author_tokens(author_name: str) -> List[str]:
    norm = normalize_nfc(author_name).lower()
    if not norm or "đang cập nhật" in norm or "tủ sách" in norm:
        return []
    tokens = [t.strip(".,;:-") for t in re.split(r"[\s,&]+", norm) if len(t.strip(".,;:-")) >= 3]
    stop = {"tuyển", "dịch", "nhiều", "tác", "giả", "nhóm", "biên", "soạn", "van", "the", "and"}
    return [t for t in tokens if t not in stop]


def validate_unique_analysis(
    book_meta: Dict[str, Any],
    analysis: DeepBookAnalysis,
    pdf_candidate_terms: Optional[List[str]] = None,
) -> Tuple[bool, List[str]]:
    """
    Bộ Lọc Kiểm Duyệt Độ Độc Bản (Anti-Template Quality Gate).
    Trả về (passed, list_of_rejection_reasons).
    """
    reasons: List[str] = []
    script_norm = normalize_nfc(analysis.audio_script)
    script_lower = script_norm.lower()
    words = [w for w in script_norm.split() if w.strip()]

    # 1. Độ dài tối thiểu 700 từ
    if len(words) < 700:
        reasons.append(f"audio_script quá ngắn ({len(words)} từ, bắt buộc tối thiểu 700 từ trong khoảng 900-1.300 từ).")

    # 2. Cấm từ sáo rỗng khuôn mẫu
    for pat in FORBIDDEN_CLICHE_PATTERNS:
        if re.search(pat, script_lower):
            reasons.append(f"Chứa cụm từ sáo rỗng bị cấm khớp mẫu: '{pat}'.")

    # 3. Kiểm tra cấu trúc chi tiết & trích dẫn
    if not analysis.opening_hook_story or len(analysis.opening_hook_story.split()) < 20:
        reasons.append("opening_hook_story quá sơ sài, cần nêu rõ sự kiện/nhân vật/bối cảnh cụ thể mở đầu sách.")
    if len(analysis.detailed_breakdown) < 4:
        reasons.append(f"detailed_breakdown mới có {len(analysis.detailed_breakdown)} mục (yêu cầu 4-6 trụ cột theo mạch chương).")
    if len(analysis.practical_applications) < 3:
        reasons.append(f"practical_applications mới có {len(analysis.practical_applications)} kịch bản (yêu cầu 3-4 kịch bản thực chiến).")
    if len(analysis.memorable_quotes) < 2:
        reasons.append("memorable_quotes phải đủ 2 câu trích dẫn nguyên văn từ sách.")

    # 4. Bắt buộc nhắc tên tác giả
    author_name = analysis.author_verified or book_meta.get("author", "")
    author_tokens = _extract_author_tokens(author_name)
    if author_tokens and not any(tok in script_lower for tok in author_tokens):
        reasons.append(f"audio_script chưa nhắc tới tên tác giả ('{author_name}').")

    # 5. Bắt buộc nhắc ít nhất 3 thuật ngữ/khái niệm/nhân vật riêng trích từ sách
    term_pool: List[str] = []
    seen_terms: set[str] = set()
    raw_terms = list(analysis.signature_terms or []) + [p.concept_name for p in analysis.detailed_breakdown] + list(pdf_candidate_terms or [])
    for raw_t in raw_terms:
        base = re.split(r"[:(\-–—]", normalize_nfc(raw_t))[0].strip().lower()
        for candidate in {normalize_nfc(raw_t).lower(), base}:
            if 4 <= len(candidate) <= 60 and candidate not in seen_terms:
                seen_terms.add(candidate)
                term_pool.append(candidate)

    matched_terms = [t for t in term_pool if t in script_lower]
    if len(matched_terms) < 3:
        reasons.append(
            f"Tính đặc thù chưa đạt: audio_script mới nhắc {len(matched_terms)} khái niệm/thuật ngữ riêng "
            f"(yêu cầu tối thiểu 3 trong danh sách trích xuất từ sách)."
        )

    return len(reasons) == 0, reasons


def is_book_deeply_analyzed(book: Dict[str, Any]) -> bool:
    if book.get("deep_analyzed") is not True:
        return False
    has_hook = bool((book.get("opening_hook_story") or "").strip())
    has_breakdown = len(book.get("detailed_breakdown") or []) >= 4
    has_apps = len(book.get("practical_applications") or []) >= 3
    has_quotes = len(book.get("memorable_quotes") or []) >= 2
    script = (book.get("audio_script") or "").strip()
    if not (has_hook and has_breakdown and has_apps and has_quotes and len(script.split()) >= 700):
        return False
    lower = script.lower()
    return not any(re.search(pat, lower) for pat in FORBIDDEN_CLICHE_PATTERNS)


def _get_tone_guidance(category: str) -> str:
    if category in {"Tâm hồn & Lẽ sống", "Tư duy & Tâm lý hành vi"}:
        return "Giọng điệu: Trầm ấm, chiêm nghiệm, giàu chiều sâu tâm lý và gợi mở suy tư."
    return "Giọng điệu: Sắc bén, giàu năng lượng, thực chiến, nhấn mạnh cơ chế và bước làm cụ thể."


def _build_expert_prompt(
    book: Dict[str, Any],
    extraction: PdfExtractionResult,
    categories: List[str],
    feedback_reasons: Optional[List[str]] = None,
) -> str:
    cats_str = "\n".join(f"- {c}" for c in categories)
    title_hint = book.get("title", "")
    author_hint = book.get("author", "")
    tone = _get_tone_guidance(book.get("category", ""))

    feedback_block = ""
    if feedback_reasons:
        feedback_list = "\n".join(f"  * {r}" for r in feedback_reasons)
        feedback_block = (
            "\n\n[CẢNH BÁO TỪ BỘ LỌC KIỂM DUYỆT — BẢN NHÁP TRƯỚC ĐÓ BỊ TỪ CHỐI, HÃY KHẮC PHỤC TRIỆT ĐỂ]:\n"
            f"{feedback_list}\n"
        )

    toc_block = "\n".join(extraction.toc_entries[:40]) if extraction.toc_entries else "(PDF không có mục lục tách riêng; tự tổng hợp mạch chương theo nội dung đính kèm)"
    body_block = (
        extraction.sampled_text
        if extraction.sampled_text
        else "(File PDF là bản scan ảnh không có lớp chữ — hãy đọc trực tiếp từng trang từ tài liệu PDF đính kèm.)"
    )

    return f"""Bạn là Chuyên gia Phân tích & Biên tập Sách chuyên sâu của "Tủ Sách Tinh Hoa - Phạm Hoàng".
Đọc thật kỹ NỘI DUNG SÁCH THỰC TẾ bên dưới (bóc tách trực tiếp từ file PDF gốc {extraction.page_count} trang) và xuất JSON phân tích độc bản, tuyệt đối không dùng lời khen chung chung hay khuôn mẫu.

THÔNG TIN ĐẦU VÀO:
- Tên sách gợi ý: {title_hint}
- Tác giả gợi ý: {author_hint}
- Nhóm chủ đề hợp lệ (chọn chính xác 1 nhóm):
{cats_str}
- {tone}

YÊU CẦU BẮT BUỘC CHO TỪNG TRƯỜNG JSON:
1. `opening_hook_story`: Kể chính xác biến cố, câu chuyện thực tế hoặc thí nghiệm mở đầu trong sách (nêu đúng tên nhân vật, năm, địa điểm, sự kiện cụ thể).
2. `core_message`: 1-2 câu sắc bén đúc kết luận điểm trung tâm của tác giả.
3. `detailed_breakdown`: Từ 4 đến 6 trụ cột kiến thức theo đúng mạch chương thực tế của sách. Mỗi trụ cột phải có: Tên khái niệm/nguyên lý gốc của tác giả + Cơ chế hoạt động + Ví dụ/dẫn chứng thực tế trích từ chính cuốn sách.
4. `practical_applications`: Từ 3 đến 4 kịch bản thực chiến cho Công việc (quản lý, giao tiếp, ra quyết định, hiệu suất) và Cuộc sống (cảm xúc, gia đình, thói quen), ghi rõ Tình huống -> Công cụ trong sách -> Bước thực hành cụ thể trong 5 phút.
5. `memorable_quotes`: Đúng 2 câu trích dẫn nguyên văn đắt giá từ sách.
6. `signature_terms`: Liệt kê 4-8 thuật ngữ, tên mô hình, nhân vật thực sự xuất hiện trong PDF của cuốn sách này.
7. `audio_script` (Độ dài BẮT BUỘC 900 đến 1.300 từ, tối thiểu > 750 từ):
   - Mở đầu trực diện ngay bằng `opening_hook_story` hoặc nghịch lý gai góc của sách.
   - BẮT BUỘC nhắc rõ tên tác giả và lồng ghép ít nhất 4 thuật ngữ/khái niệm/nhân vật riêng trong sách.
   - Trình bày mạch lạc từng nguyên lý, phân tích sâu cơ chế vì sao hiệu quả và hướng dẫn từng bước áp dụng ngay vào công việc & đời sống.
   - Kết thúc bằng một gợi mở suy ngẫm hoặc bài tập thực hành cụ thể gắn liền chính cuốn sách đó.
   - KHÔNG dùng markdown (*, #, -), tối ưu dấu chấm/phẩy/xuống dòng để đọc TTS tự nhiên.
{feedback_block}
=== MỤC LỤC PHÁT HIỆN ===
{toc_block}

=== NỘI DUNG TRÍCH XUẤT TỪ FILE PDF GỐC ===
{body_block}
"""


def _generate_analysis_with_retries(
    key_mgr: ApiKeyManager,
    model_name: str,
    book: Dict[str, Any],
    extraction: PdfExtractionResult,
    pdf_path: Path,
    categories: List[str],
    max_api_retries: int = 3,
    max_quality_retries: int = 3,
) -> DeepBookAnalysis:
    from google import genai
    from google.genai import types

    uploaded_remote = None
    last_feedback: Optional[List[str]] = None

    try:
        for q_attempt in range(1, max_quality_retries + 1):
            prompt = _build_expert_prompt(book, extraction, categories, feedback_reasons=last_feedback)
            last_err: Optional[Exception] = None
            parsed: Optional[DeepBookAnalysis] = None

            for api_attempt in range(1, max_api_retries + 1):
                api_key = key_mgr.get_active_key()
                if not api_key:
                    raise RuntimeError("Không có GEMINI_API_KEY khả dụng.")
                client = genai.Client(api_key=api_key)

                try:
                    contents: Any = prompt
                    if extraction.needs_gemini_file_upload:
                        if uploaded_remote is None:
                            print(f"  -> PDF scan ít chữ -> Upload file PDF trực tiếp lên Gemini File API...", flush=True)
                            uploaded_remote = client.files.upload(file=str(pdf_path))
                            deadline = time.time() + 180
                            while getattr(uploaded_remote.state, "name", "") == "PROCESSING" and time.time() < deadline:
                                time.sleep(3)
                                uploaded_remote = client.files.get(name=uploaded_remote.name)
                        contents = [uploaded_remote, prompt]

                    resp = client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=DeepBookAnalysis,
                            temperature=0.35,
                        ),
                    )
                    raw_json = (resp.text or "").strip()
                    if not raw_json:
                        raise RuntimeError("Gemini trả về JSON rỗng.")
                    parsed = DeepBookAnalysis.model_validate_json(raw_json)
                    break
                except Exception as exc:
                    last_err = exc
                    err_str = str(exc)
                    if "SERVICE_DISABLED" in err_str or "API_KEY_SERVICE_BLOCKED" in err_str or "API has not been used in project" in err_str:
                        if len(key_mgr.keys) <= 1:
                            raise RuntimeError(f"GEMINI_SERVICE_DISABLED: {err_str[:240]}")
                        key_mgr.rotate_key("SERVICE_DISABLED")
                    elif "429" in err_str or "quota" in err_str.lower() or "resource" in err_str.lower():
                        key_mgr.rotate_key("Quota / Rate limit")
                    print(f"  [API RETRY {api_attempt}/{max_api_retries}] Lỗi Gemini: {err_str[:180]}", flush=True)
                    time.sleep(2 * api_attempt)

            if parsed is None:
                raise RuntimeError(f"Gọi Gemini thất bại sau {max_api_retries} lần thử: {last_err}")

            passed, reasons = validate_unique_analysis(book, parsed, extraction.candidate_terms)
            if passed:
                return parsed

            print(
                f"  [QUALITY GATE {q_attempt}/{max_quality_retries}] Chưa đạt chuẩn độc bản -> Yêu cầu viết lại sâu hơn ({reasons[0]})",
                flush=True,
            )
            last_feedback = reasons

        raise RuntimeError(f"Không vượt qua Anti-Template Quality Gate sau {max_quality_retries} lần viết lại: {last_feedback}")
    finally:
        if uploaded_remote is not None:
            try:
                api_key = key_mgr.get_active_key()
                if api_key:
                    genai.Client(api_key=api_key).files.delete(name=uploaded_remote.name)
            except Exception:
                pass


def apply_deep_analysis_to_book(
    book: Dict[str, Any],
    analysis: DeepBookAnalysis,
    extraction: PdfExtractionResult,
    source_kind: str,
    categories: List[str],
) -> Dict[str, Any]:
    chosen_cat = normalize_nfc(analysis.category)
    if chosen_cat not in categories:
        chosen_cat = categories[0]

    breakdown_list = [
        {
            "concept_name": normalize_nfc(b.concept_name),
            "mechanism": normalize_nfc(b.mechanism),
            "book_example": normalize_nfc(b.book_example),
        }
        for b in analysis.detailed_breakdown
    ]
    apps_list = [
        {
            "domain": normalize_nfc(a.domain),
            "situation": normalize_nfc(a.situation),
            "book_tool": normalize_nfc(a.book_tool),
            "five_minute_action": normalize_nfc(a.five_minute_action),
        }
        for a in analysis.practical_applications
    ]
    quotes_list = [normalize_nfc(q) for q in analysis.memorable_quotes[:3] if normalize_nfc(q)]
    hook_story = normalize_nfc(analysis.opening_hook_story)
    core_msg = normalize_nfc(analysis.core_message)
    script = clean_tts_punctuation(analysis.audio_script)

    key_points = [f"{b['concept_name']}: {b['mechanism']}" for b in breakdown_list]
    action_steps = [f"[{a['domain']}] {a['situation']} -> Dùng '{a['book_tool']}': {a['five_minute_action']}" for a in apps_list]
    summary_lines = [
        hook_story,
        core_msg,
        breakdown_list[0]["book_example"] if breakdown_list else "",
    ]
    summary_lines = [s for s in summary_lines if s]

    book["title"] = normalize_nfc(analysis.title_vi) or book.get("title", "")
    book["author"] = normalize_nfc(analysis.author_verified) or book.get("author", "Đang cập nhật")
    book["category"] = chosen_cat
    book["tags"] = [normalize_nfc(t) for t in analysis.tags[:5] if normalize_nfc(t)]
    book["opening_hook_story"] = hook_story
    book["core_message"] = core_msg
    book["summary_short"] = " ".join(summary_lines[:2])
    book["detailed_breakdown"] = breakdown_list
    book["practical_applications"] = apps_list
    book["memorable_quotes"] = quotes_list
    book["key_points"] = key_points
    book["action_steps"] = action_steps
    book["audio_script"] = script
    book["book_blueprint"] = {
        "core_paradox_or_problem": hook_story,
        "chapter_structure": [normalize_nfc(c) for c in analysis.chapter_structure if normalize_nfc(c)],
        "unique_concepts_models": [
            {"name": b["concept_name"], "explanation": f"{b['mechanism']} (Ví dụ: {b['book_example']})"}
            for b in breakdown_list
        ],
        "case_studies_experiments": [
            {"title": b["concept_name"], "detail_and_lesson": b["book_example"]}
            for b in breakdown_list[:3]
        ],
        "memorable_quotes": quotes_list,
    }
    book["knowledge_card"] = {
        "opening_hook_story": hook_story,
        "core_message": core_msg,
        "three_line_summary": summary_lines,
        "detailed_breakdown": breakdown_list,
        "practical_applications": apps_list,
        "memorable_quotes": quotes_list,
        "key_pillars": key_points,
        "immediate_actions": action_steps,
        "audio_script": script,
    }
    book["extraction_meta"] = {
        "pdf_source": source_kind,
        "page_count": extraction.page_count,
        "clean_chars": extraction.clean_char_count,
        "is_scanned_pdf": extraction.is_scanned_pdf,
        "toc_count": len(extraction.toc_entries),
        "script_word_count": len(script.split()),
        "quality_gate_passed": True,
    }
    book["ai_generated"] = True
    book["deep_analyzed"] = True
    book["summarized_at"] = datetime.now(timezone.utc).isoformat()
    if not book.get("chapters"):
        book["chapters"] = build_chapters_plan_for_book(book)
    refresh_book_audiobook_durations([book])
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
    with_chapters: bool = False,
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
        f"[DEEP_AI] Tổng kho: {len(books_map)} | Đã qua Quality Gate: {already_done} | "
        f"Chờ phân tích PDF: {len(pending_all)} (lượt này: {len(pending)})",
        flush=True,
    )
    if not pending:
        return 0

    key_mgr = ApiKeyManager()
    if not key_mgr.has_keys() or not key_mgr.verify_active_key():
        print(
            "[ERROR] GEMINI_API_KEY hiện tại không thể gọi Gemini API (khóa thiếu hoặc bị chặn/tắt trên dự án GCP). "
            "Tuyệt đối không sinh văn mẫu thay thế; dừng an toàn và GIỮ NGUYÊN dữ liệu hiện có.",
            file=sys.stderr,
            flush=True,
        )
        return 2

    processed = 0
    failed = 0
    for idx, book in enumerate(pending, start=1):
        slug = book.get("slug", "")
        title = book.get("title", slug)
        print(f"[{idx}/{len(pending)}] Bắt buộc đọc PDF gốc & phân tích sâu: {title}...", flush=True)
        try:
            with acquire_pdf_for_book(book, cfg) as (pdf_path, source_kind):
                if pdf_path is None or not pdf_path.exists():
                    raise RuntimeError(
                        f"Không lấy được file PDF thực tế ({source_kind}). "
                        "Hãy gắn ổ G: Google Drive for Desktop hoặc cấu hình credentials.json/Drive API."
                    )

                extraction = extract_structured_pdf(pdf_path, max_chars=50000, min_chars_for_text=500)
                print(
                    f"  -> PDF ({source_kind}): {extraction.page_count} trang | "
                    f"Chữ sạch: {extraction.clean_char_count} | Scan: {extraction.is_scanned_pdf} | Mẫu: {len(extraction.sampled_text)} ký tự",
                    flush=True,
                )

                analysis = _generate_analysis_with_retries(
                    key_mgr=key_mgr,
                    model_name=model_name,
                    book=book,
                    extraction=extraction,
                    pdf_path=pdf_path,
                    categories=categories,
                )
                apply_deep_analysis_to_book(book, analysis, extraction, source_kind, categories)
                books_map[book["book_id"]] = book
                save_library_checkpoint(books_map, cfg)
                processed += 1
                wcnt = len((book.get("audio_script") or "").split())
                print(
                    f"  [PASS GATE] {slug}: {len(analysis.detailed_breakdown)} trụ cột | "
                    f"{len(analysis.practical_applications)} kịch bản 5 phút | Kịch bản {wcnt} từ.",
                    flush=True,
                )
                if with_chapters and slug:
                    import asyncio as _asyncio
                    try:
                        from chapter_splitter import CHAPTERS_DATA_DIR, split_pdf_to_chapters
                        if not extraction.is_scanned_pdf:
                            CHAPTERS_DATA_DIR.mkdir(parents=True, exist_ok=True)
                            sp_data = split_pdf_to_chapters(pdf_path, book)
                            (CHAPTERS_DATA_DIR / f"{book['book_id']}.json").write_text(
                                json.dumps(sp_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                            )
                    except Exception as sp_exc:
                        print(f"  [WARN] Tách chương PDF cho {slug} bỏ qua: {sp_exc}", flush=True)
                    _asyncio.run(generate_chapters_for_books(slugs=[slug], overwrite=bool(force)))
        except Exception as exc:
            failed += 1
            print(f"  [ERROR] '{title}': {exc}", flush=True)
            if "GEMINI_SERVICE_DISABLED" in str(exc):
                return 2
        time.sleep(0.5)

    print(f"[DONE] Hoàn tất: Đạt chuẩn {processed} | Lỗi {failed}", flush=True)
    return 0 if failed == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Phân tích chuyên sâu từ PDF gốc + Anti-Template Quality Gate")
    parser.add_argument("--batch-size", "-b", type=int, default=1, help="Tham số tương thích pipeline")
    parser.add_argument("--force", "--deep-rebuild", dest="force", action="store_true", help="Chạy lại toàn bộ qua Quality Gate")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số cuốn xử lý")
    parser.add_argument("--slug", default=None, help="Chỉ xử lý 1 cuốn theo slug")
    parser.add_argument("--with-chapters", action="store_true", help="Tự động sinh MP3 chương sách nói + trộn nhạc nền thiền 12%% sau khi phân tích")
    args = parser.parse_args()
    raise SystemExit(
        orchestrate_deep_analysis(
            force=args.force,
            limit=args.limit,
            slug_filter=args.slug,
            with_chapters=args.with_chapters,
        )
    )


if __name__ == "__main__":
    main()