#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module Tách Chương Sách PDF Thông Minh (2 Tầng) cho Hệ thống Sách Nói:
- Đọc file PDF của từng cuốn sách (từ thư mục pdfs/, ổ G: Google Drive for Desktop, hoặc tải tạm từ Drive vào temp_pdfs\\).
- Tầng 1: Nhận diện ranh giới chương từ cây mục lục gốc (doc.get_toc()).
- Tầng 2: Nếu PDF không có TOC, quét tiêu đề chương/phần tiếng Việt & tiếng Anh bằng Regex;
  nếu không chia chương rõ ràng (tập truyện ngắn/sách liền mạch), tự động chia đều ~2.500 - 3.500 từ/phần.
- Tiền xử lý văn bản mượt mà cho TTS: lọc số trang lẻ, header/footer lặp lại, link quảng cáo ebook rác,
  nối dòng bị ngắt giữa câu và thêm ngắt nghỉ tự nhiên sau tiêu đề chương & đoạn văn.
- Lưu kết quả chuẩn UTF-8 vào D:\\Projects\\TuSach_TinhHoa\\data\\chapters\\<book_id>.json.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from pdf_deep_reader import EBOOK_PROMO_RE, acquire_pdf_for_book, load_config  # noqa: E402

BASE_DIR = SCRIPT_DIR.parent
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
CHAPTERS_DATA_DIR = BASE_DIR / "data" / "chapters"
COVERS_DIR = BASE_DIR / "covers"

STANDALONE_PAGE_NUM_RE = re.compile(r"^[\-\–\—\s\[\(]*(?:trang|page|tr\.?)?\s*\d{1,4}[\-\–\—\s\]\)]*$", re.IGNORECASE)
TOC_DOTTED_LINE_RE = re.compile(r"\.{4,}\s*\d*\s*$")

PROMO_LINE_RE = re.compile(
    r"(chia sẻ bởi|ebook miễn phí|tủ sách|sachvui|sachmoi|nhasachmienphi|vnthuquan|tve-4u|dtv-ebook|downloadsach|wattpad\.com|waka\.vn)",
    re.IGNORECASE,
)

SKIP_TOC_TITLES_RE = re.compile(
    r"^(?:bìa|cover|mục lục|muc luc|table of contents|tác quyền|copyright|bản quyền|thông tin xuất bản|về tác giả|about the author)$",
    re.IGNORECASE,
)

TIER2_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:CHƯƠNG|Chương|PHẦN|Phần|BÀI|Bài|HỒI|Hồi|QUYỂN|Quyển|TẬP|Tập|CHAPTER|Chapter|PART|Part)\s+(?:[IVXLCDM]+|\d{1,3}|MỘT|HAI|BA|BỐN|NĂM|SÁU|BẢY|TÁM|CHÍN|MƯỜI)(?:\s*[:.\-–—]\s*.*)?$"
    r"|(?:TƯ DUY TRIỆU PHÚ SỐ|Tư duy triệu phú số|NGUYÊN TẮC SỐ|Nguyên tắc số|QUY TẮC SỐ|Quy tắc số)\s+\d+.*"
    r"|(?:LỜI MỞ ĐẦU|Lời mở đầu|LỜI NÓI ĐẦU|Lời nói đầu|LỜI TỰA|Lời tựa|DẪN NHẬP|Dẫn nhập|GIỚI THIỆU|Giới thiệu|KẾT LUẬN|Kết luận|LỜI KẾT|Lời kết|TỔNG KẾT|Tổng kết|PHỤ LỤC|Phụ lục|INTRODUCTION|PREFACE|PROLOGUE|EPILOGUE|CONCLUSION)(?:\s*[:.\-–—]\s*.*)?$"
    r")$"
)


def _is_valid_tier2_heading(line: str) -> bool:
    ln = normalize_nfc(line)
    if not ln or len(ln) > 80:
        return False
    if TOC_DOTTED_LINE_RE.search(ln):
        return False
    if ln.endswith(",") or ln.endswith(";"):
        return False
    if not TIER2_HEADING_RE.match(ln):
        return False
    # Tránh khớp nhầm câu văn bình thường bắt đầu bằng "Phần II cuốn sách này..."
    if re.match(r"^(?:Phần|Chương|Chapter|Part)\s+(?:[IVXLCDM]+|\d+)\s+[a-zàáảãạăắằẳẵặâấầẩẫậđèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵ]", ln):
        return False
    return True


def normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def _detect_repeated_headers_footers(pages_lines: List[List[str]]) -> set[str]:
    """Nhận diện dòng header/footer ngắn lặp lại trên >= 25% số trang."""
    total_pages = len(pages_lines)
    if total_pages < 6:
        return set()
    freq: Counter[str] = Counter()
    for lines in pages_lines:
        non_empty = [ln.strip() for ln in lines if ln.strip()]
        if not non_empty:
            continue
        candidates = non_empty[:2] + non_empty[-2:]
        seen_in_page: set[str] = set()
        for c in candidates:
            if len(c) <= 85 and not TIER2_HEADING_RE.match(c):
                norm_c = re.sub(r"\d+", "#", c).lower()
                if norm_c not in seen_in_page:
                    freq[norm_c] += 1
                    seen_in_page.add(norm_c)
    threshold = max(4, int(total_pages * 0.25))
    return {pat for pat, cnt in freq.items() if cnt >= threshold}


def _clean_page_lines(raw_text: str, repeated_patterns: set[str]) -> List[str]:
    out: List[str] = []
    for raw_line in (raw_text or "").splitlines():
        ln = normalize_nfc(raw_line)
        if not ln:
            out.append("")
            continue
        if STANDALONE_PAGE_NUM_RE.match(ln):
            continue
        if EBOOK_PROMO_RE.search(ln) or PROMO_LINE_RE.search(ln):
            continue
        norm_ln = re.sub(r"\d+", "#", ln).lower()
        if len(ln) <= 85 and norm_ln in repeated_patterns:
            continue
        out.append(ln)
    return out


def preprocess_chapter_text_for_tts(raw_lines: List[str], chapter_title: str) -> str:
    """
    Tiền xử lý văn bản chương để Edge-TTS đọc mượt, truyền cảm:
    - Nối các dòng bị ngắt giữa câu do định dạng cột/trang PDF
    - Loại bỏ ký tự rác/URL/markdown
    - Bổ sung ngắt nghỉ tự nhiên sau tiêu đề chương và giữa các đoạn
    """
    # Gộp dòng thành đoạn tự nhiên
    paragraphs: List[str] = []
    buf = ""
    for line in raw_lines:
        if not line:
            if buf:
                paragraphs.append(buf.strip())
                buf = ""
            continue
        # Loại URL còn sót
        clean_ln = re.sub(r"https?://\S+|www\.\S+", "", line).strip()
        if not clean_ln:
            continue
        if not buf:
            buf = clean_ln
            continue

        # Xử lý từ nối bị ngắt dấu gạch nối cuối dòng (ví dụ chữ tiếng Anh hoặc từ ghép)
        if buf.endswith("-") and len(buf) >= 2 and buf[-2].isalpha() and clean_ln[0].islower():
            buf = buf[:-1] + clean_ln
            continue

        ends_sentence = buf[-1] in ".!?…:;\"”»"
        is_bullet_or_heading = bool(re.match(r"^(?:[-•*+]|\d+[.)]|CHƯƠNG|Chương|PHẦN|Phần)\s+", clean_ln))
        if ends_sentence or is_bullet_or_heading or len(buf) > 520:
            paragraphs.append(buf.strip())
            buf = clean_ln
        else:
            buf = f"{buf} {clean_ln}"

    if buf:
        paragraphs.append(buf.strip())

    # Làm sạch markdown & chuẩn hóa khoảng trắng từng đoạn
    cleaned_paras: List[str] = []
    title_norm = normalize_nfc(chapter_title).lower()
    for p in paragraphs:
        p = re.sub(r"[*_`~#<>\[\]]+", " ", p)
        p = re.sub(r"\s{2,}", " ", p).strip()
        if not p or len(p) < 2:
            continue
        # Tránh lặp y nguyên tiêu đề chương ở đoạn ngay đầu vì lời dẫn mở chương sẽ đọc riêng
        if not cleaned_paras and p.lower().strip(".:- ") == title_norm.strip(".:- "):
            continue
        if cleaned_paras and p == cleaned_paras[-1]:
            continue
        cleaned_paras.append(p)

    body = "\n\n".join(cleaned_paras).strip()
    if not body:
        return ""
    clean_title = re.sub(r"\s+", " ", normalize_nfc(chapter_title))
    return f"{clean_title}...\n\n{body}"


def _extract_clean_pages(doc: pymupdf.Document) -> List[List[str]]:
    raw_pages_lines: List[List[str]] = []
    for page in doc:
        txt = page.get_text("text") or ""
        raw_pages_lines.append(txt.splitlines())
    repeated = _detect_repeated_headers_footers(raw_pages_lines)
    return [_clean_page_lines("\n".join(lines), repeated) for lines in raw_pages_lines]


def _split_large_lines_by_words(
    lines: List[str],
    base_title: str,
    target_words: int = 2900,
    max_words: int = 3500,
) -> List[Tuple[str, List[str]]]:
    """Chia văn bản dài thành các phần ~2.500 - 3.500 từ tại ranh giới đoạn tự nhiên."""
    chunks: List[Tuple[str, List[str]]] = []
    cur_lines: List[str] = []
    cur_words = 0

    def _flush(part_idx: int) -> None:
        if cur_lines:
            title = base_title if part_idx == 1 else f"{base_title} (Phần {part_idx})"
            chunks.append((title, list(cur_lines)))

    part_no = 1
    for ln in lines:
        w = len(ln.split())
        cur_lines.append(ln)
        cur_words += w
        is_break = ln == "" or (ln and ln[-1] in ".!?…")
        if cur_words >= target_words and is_break:
            _flush(part_no)
            part_no += 1
            cur_lines = []
            cur_words = 0
        elif cur_words >= max_words:
            _flush(part_no)
            part_no += 1
            cur_lines = []
            cur_words = 0

    if cur_lines:
        if chunks and cur_words < 450:
            # Gộp phần đuôi quá ngắn vào phần trước
            prev_title, prev_lines = chunks[-1]
            chunks[-1] = (prev_title, prev_lines + [""] + cur_lines)
        else:
            title = base_title if len(chunks) == 0 else f"{base_title} (Phần {len(chunks) + 1})"
            chunks.append((title, cur_lines))
    return chunks


def _tier1_split_by_toc(doc: pymupdf.Document, clean_pages: List[List[str]]) -> Optional[List[Tuple[str, List[str]]]]:
    toc = doc.get_toc() or []
    if len(toc) < 2:
        return None

    # Chọn mức TOC hợp lý nhất (ưu tiên level 1; nếu level 1 quá ít thì lấy level <= 2)
    l1 = [item for item in toc if int(item[0]) == 1 and not SKIP_TOC_TITLES_RE.match(normalize_nfc(str(item[1])))]
    chosen_entries = l1
    if len(l1) < 3:
        l12 = [item for item in toc if int(item[0]) <= 2 and not SKIP_TOC_TITLES_RE.match(normalize_nfc(str(item[1])))]
        if len(l12) > len(l1):
            chosen_entries = l12

    if len(chosen_entries) < 2:
        return None

    num_pages = len(clean_pages)
    ranges: List[Tuple[str, int, int]] = []
    for idx, entry in enumerate(chosen_entries):
        title = normalize_nfc(str(entry[1]))
        start_p = max(0, min(num_pages - 1, int(entry[2]) - 1))
        if idx + 1 < len(chosen_entries):
            next_p = max(start_p, min(num_pages, int(chosen_entries[idx + 1][2]) - 1))
        else:
            next_p = num_pages
        if next_p <= start_p:
            next_p = min(num_pages, start_p + 1)
        if ranges and start_p == ranges[-1][1]:
            # Tránh tạo mục rỗng trùng đúng 1 trang cùng cấp con nhỏ
            prev_t, prev_s, prev_e = ranges[-1]
            if prev_e - prev_s <= 1:
                ranges[-1] = (title if len(title) > len(prev_t) else prev_t, prev_s, next_p)
                continue
        ranges.append((title, start_p, next_p))

    raw_sections: List[Tuple[str, List[str]]] = []
    for title, sp, ep in ranges:
        sec_lines: List[str] = []
        for pno in range(sp, min(num_pages, ep)):
            sec_lines.extend(clean_pages[pno])
            sec_lines.append("")
        wc = sum(len(x.split()) for x in sec_lines)
        if wc < 120:
            continue
        if wc > 4800:
            raw_sections.extend(_split_large_lines_by_words(sec_lines, title, target_words=2900, max_words=3500))
        else:
            raw_sections.append((title, sec_lines))

    if len(raw_sections) < 2:
        return None
    return raw_sections


def _tier2_split_by_headings_or_words(clean_pages: List[List[str]]) -> Tuple[str, List[Tuple[str, List[str]]]]:
    all_lines: List[str] = []
    for pg in clean_pages:
        all_lines.extend(pg)
        all_lines.append("")

    heading_indices: List[Tuple[int, str]] = []
    for i, ln in enumerate(all_lines):
        if _is_valid_tier2_heading(ln):
            heading_indices.append((i, ln))

    if len(heading_indices) >= 2:
        sections: List[Tuple[str, List[str]]] = []
        # Phần mở đầu trước tiêu đề đầu tiên nếu đủ dài
        first_idx = heading_indices[0][0]
        pre_lines = all_lines[:first_idx]
        if sum(len(x.split()) for x in pre_lines) >= 350:
            sections.append(("Mở đầu", pre_lines))

        for k, (start_i, h_title) in enumerate(heading_indices):
            end_i = heading_indices[k + 1][0] if k + 1 < len(heading_indices) else len(all_lines)
            sec_lines = all_lines[start_i + 1 : end_i]
            sec_words = sum(len(x.split()) for x in sec_lines)
            if sec_words < 120:
                continue
            if sec_words > 4800:
                sections.extend(_split_large_lines_by_words(sec_lines, h_title, target_words=2900, max_words=3500))
            else:
                sections.append((h_title, sec_lines))

        if len(sections) >= 2:
            return "tier2_regex", sections

    # Nếu không có ranh giới chương rõ ràng: tự động chia theo ~2.500 - 3.500 từ/phần
    chunked = _split_large_lines_by_words(all_lines, "Phần nội dung", target_words=2900, max_words=3500)
    return "tier2_word_chunks", chunked


def extract_pdf_cover_jpg(doc: pymupdf.Document, book_id: str, width_px: int = 320, height_px: int = 460) -> str:
    """Kết xuất trang đầu tiên của PDF thành ảnh bìa JPG tối ưu (~320x460px, chất lượng 82%)."""
    if len(doc) == 0 or not book_id:
        return ""
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    out_jpg = COVERS_DIR / f"{book_id}.jpg"
    try:
        page = doc[0]
        rect = page.rect
        sx = width_px / max(1.0, rect.width)
        sy = height_px / max(1.0, rect.height)
        scale = min(max(sx, sy), max(0.3, width_px / max(1.0, rect.width) * 1.15))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        if pix.colorspace and pix.colorspace.n != 3:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        pix.save(str(out_jpg), jpg_quality=82)
        if out_jpg.exists() and out_jpg.stat().st_size > 512:
            return f"covers/{book_id}.jpg"
    except Exception as exc:
        print(f"  [WARN] Lỗi xuất bìa PDF {book_id}: {exc}", flush=True)
    return ""


def _fmt_mm_ss(sec: float) -> str:
    t = max(0, int(round(sec)))
    return f"{t // 60:02d}:{t % 60:02d}"


def group_chapters_into_episodes(
    book_title: str,
    chapters: List[Dict[str, Any]],
    min_words: int = 6500,
    max_words: int = 8500,
) -> List[Dict[str, Any]]:
    """
    Gom các chương đã tách thành các tập nghe cân đối (~6.500 - 8.500 từ/tập ~ 40-55 phút).
    Đặt tên chuẩn RadioSach:
      - '<Tên Sách> - Tập 1', ..., '<Tên Sách> - Tập N (End)'
      - Hoặc '<Tên Sách> - Trọn Bộ (End)' nếu tổng thời lượng chỉ gọn trong 1 tập.
    """
    if not chapters:
        return []

    buckets: List[List[Dict[str, Any]]] = []
    cur_list: List[Dict[str, Any]] = []
    cur_words = 0

    for ch in chapters:
        wc = int(ch.get("word_count") or 0)
        if cur_list and (cur_words + wc > max_words and cur_words >= 5200):
            buckets.append(cur_list)
            cur_list = [ch]
            cur_words = wc
        else:
            cur_list.append(ch)
            cur_words += wc
            if cur_words >= min_words and len(chapters) > 1:
                # Đạt ngưỡng cân đối ~40-55 phút; chuẩn bị tách ở chương sau nếu không phải phần cuối quá ngắn
                pass

    if cur_list:
        # Nếu tập cuối quá ngắn (< 2.500 từ) và có thể gộp gọn vào tập trước mà không quá phình
        if buckets and cur_words < 2500 and sum(int(x.get("word_count") or 0) for x in buckets[-1]) + cur_words <= 9800:
            buckets[-1].extend(cur_list)
        else:
            buckets.append(cur_list)

    total_eps = len(buckets)
    clean_book_title = normalize_nfc(book_title)
    episodes: List[Dict[str, Any]] = []
    for idx, group in enumerate(buckets, start=1):
        is_end = idx == total_eps
        if total_eps == 1:
            ep_title = f"{clean_book_title} - Trọn Bộ (End)"
        elif is_end:
            ep_title = f"{clean_book_title} - Tập {idx} (End)"
        else:
            ep_title = f"{clean_book_title} - Tập {idx}"

        combined_text = "\n\n".join(g["text_content"] for g in group if g.get("text_content")).strip()
        wc = sum(int(g.get("word_count") or 0) for g in group)
        est_sec = round((wc / 145.0) * 60.0 + 7.0, 1)
        episodes.append({
            "episode_index": idx,
            "episode_title": ep_title,
            "file_name": f"tap_{idx:02d}.mp3",
            "chapter_titles": [g.get("chapter_title", "") for g in group],
            "text_content": combined_text,
            "word_count": wc,
            "is_end": is_end,
            "estimated_duration_sec": est_sec,
            "estimated_duration": _fmt_mm_ss(est_sec),
        })
    return episodes


def split_pdf_to_chapters(pdf_path: Path, book: Dict[str, Any]) -> Dict[str, Any]:
    """Tách PDF thực tế thành chương & tập nghe chuẩn RadioSach, đồng thời trích xuất ảnh bìa."""
    book_id = str(book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
    doc = pymupdf.open(str(pdf_path))
    cover_rel = ""
    try:
        total_pages = len(doc)
        cover_rel = extract_pdf_cover_jpg(doc, book_id)
        clean_pages = _extract_clean_pages(doc)
        total_clean_chars = sum(len(" ".join(pg).strip()) for pg in clean_pages)
        if total_clean_chars < 500:
            raise RuntimeError(
                f"PDF '{pdf_path.name}' chỉ có {total_clean_chars} ký tự văn bản sạch (PDF dạng scan ảnh chưa OCR)."
            )

        tier1_sections = _tier1_split_by_toc(doc, clean_pages)
    finally:
        doc.close()

    if tier1_sections is not None:
        splitting_tier = "tier1_toc"
        raw_sections = tier1_sections
    else:
        splitting_tier, raw_sections = _tier2_split_by_headings_or_words(clean_pages)

    chapters: List[Dict[str, Any]] = []
    for title, sec_lines in raw_sections:
        clean_text = preprocess_chapter_text_for_tts(sec_lines, title)
        wc = len(clean_text.split())
        if wc < 80:
            continue
        chapters.append({
            "chapter_index": len(chapters) + 1,
            "chapter_title": normalize_nfc(title),
            "text_content": clean_text,
            "word_count": wc,
        })

    if not chapters:
        raise RuntimeError(f"Không tách được chương hợp lệ nào từ PDF '{pdf_path.name}'.")

    episodes = group_chapters_into_episodes(book.get("title", book_id), chapters, min_words=6500, max_words=8500)

    return {
        "book_id": book_id,
        "slug": book.get("slug", ""),
        "title": book.get("title", ""),
        "author": book.get("author", ""),
        "category": book.get("category", ""),
        "cover_image": cover_rel,
        "pdf_pages": total_pages,
        "splitting_tier": splitting_tier,
        "total_chapters": len(chapters),
        "total_episodes": len(episodes),
        "total_words": sum(c["word_count"] for c in chapters),
        "chapters": chapters,
        "episodes": episodes,
    }


def load_library() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {LIBRARY_JSON_PATH}")
    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books = payload.get("books", []) if isinstance(payload, dict) else list(payload)
    if not isinstance(payload, dict):
        payload = {"books": books}
    return payload, books


def process_books_chapters(
    book_id: Optional[str] = None,
    slugs: Optional[List[str]] = None,
    max_books: Optional[int] = None,
    force: bool = False,
) -> Dict[str, int]:
    cfg = load_config()
    CHAPTERS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    payload, books = load_library()

    targets: List[Dict[str, Any]] = []
    for b in sorted(books, key=lambda x: x.get("order", 99999)):
        bid = (b.get("book_id") or b.get("drive_file_id") or b.get("slug") or "").strip()
        if not bid:
            continue
        if book_id and bid != book_id:
            continue
        if slugs and b.get("slug") not in slugs:
            continue
        out_json = CHAPTERS_DATA_DIR / f"{bid}.json"
        if not force and out_json.exists() and out_json.stat().st_size > 256:
            continue
        targets.append(b)
        if max_books is not None and len(targets) >= max_books:
            break

    print(f"[SPLIT] Cần trích xuất bìa & tách tập PDF cho {len(targets)} cuốn sách...", flush=True)
    ok_cnt = 0
    err_cnt = 0

    for idx, book in enumerate(targets, start=1):
        bid = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
        out_json = CHAPTERS_DATA_DIR / f"{bid}.json"
        title = book.get("title", bid)
        try:
            with acquire_pdf_for_book(book, cfg) as (pdf_path, source_kind):
                if pdf_path is None or not pdf_path.exists():
                    raise RuntimeError(f"Không tải/tìm được PDF gốc ({source_kind}).")
                data = split_pdf_to_chapters(pdf_path, book)
                data["pdf_source"] = source_kind
                out_json.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                if data.get("cover_image"):
                    book["cover_image"] = data["cover_image"]
                ok_cnt += 1
                print(
                    f"  [{idx}/{len(targets)}] OK: {title} ({bid}) | {data['splitting_tier']} | "
                    f"{data['total_chapters']} chương -> {data['total_episodes']} tập | {data['total_words']:,} từ | Bìa: {data.get('cover_image')}",
                    flush=True,
                )
        except Exception as exc:
            err_cnt += 1
            print(f"  [ERROR] {title} ({bid}): {exc}", flush=True)

    if ok_cnt > 0:
        LIBRARY_JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {"ok": ok_cnt, "failed": err_cnt}


def main() -> None:
    parser = argparse.ArgumentParser(description="Trích xuất ảnh bìa PDF, tách chương & chia tập chuẩn RadioSach")
    parser.add_argument("--book-id", default=None, help="Chỉ tách cho 1 book_id cụ thể")
    parser.add_argument("--slug", "--slugs", nargs="*", default=None, help="Chỉ tách cho danh sách slug cụ thể")
    parser.add_argument("--max-books", "--limit", type=int, default=None, help="Giới hạn số cuốn xử lý")
    parser.add_argument("--force", action="store_true", help="Tách lại ngay cả khi đã có data/chapters/<book_id>.json")
    args = parser.parse_args()

    res = process_books_chapters(
        book_id=args.book_id,
        slugs=args.slug,
        max_books=args.max_books,
        force=args.force,
    )
    print(f"[SPLIT DONE] Thành công: {res['ok']} | Lỗi: {res['failed']}", flush=True)


if __name__ == "__main__":
    main()
