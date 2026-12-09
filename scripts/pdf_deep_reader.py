#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 1.5: Bộ trích xuất toàn văn & cấu trúc PDF chuyên sâu (PyMuPDF).
Thứ tự ưu tiên lấy file PDF thực tế cho từng cuốn sách:
  1. File cục bộ đã có trong D:\\Projects\\TuSach_TinhHoa\\pdfs\\
  2. Thư mục Google Drive for Desktop cục bộ trên Windows:
     - G:\\My Drive\\Sách quý PTBT_THAY TUAN TU TE TU TAM
     - G:\\Drive của tôi\\Sách quý PTBT_THAY TUAN TU TE TU TAM
  3. Tải tạm từ Google Drive API (credentials.json/token.json), Apps Script Reader URL
     hoặc liên kết tải trực tiếp về temp_pdfs\\ -> đọc xong tự động xóa file tạm.

Trích xuất:
  - Mục lục (TOC từ metadata PDF hoặc nhận diện tiêu đề Chương/Phần)
  - Văn bản tinh lọc trải đều từ Lời nói đầu -> Các chương trọng tâm -> Kết luận (40.000-60.000 ký tự)
  - Tự động lọc header/footer lặp lại & watermark ebook rác (Sachvui.Com, SachMoi.Net...)
  - Nhận diện PDF scan ít chữ (< 500 ký tự thực) để upload trực tiếp qua Gemini File API.
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

try:
    import pymupdf  # PyMuPDF >= 1.24
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore

import requests

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
CREDENTIALS_PATH = BASE_DIR / "credentials.json"
TOKEN_PATH = BASE_DIR / "token.json"
LOCAL_PDFS_DIR = BASE_DIR / "pdfs"
TEMP_PDFS_DIR = BASE_DIR / "temp_pdfs"

EBOOK_PROMO_RE = re.compile(
    r"(www\.)?(sachvui\.com|sachmoi\.net|nhasachmienphi\.com|vnthuquan\.net|tve-4u\.org|dtv-ebook\.com)",
    re.IGNORECASE,
)

CHAPTER_HEADING_RE = re.compile(
    r"^(?:chương|chuong|phần|phan|mục lục|muc luc|lời nói đầu|loi noi dau|lời tựa|kết luận|ket luan|chapter|part)\b.{0,85}$",
    re.IGNORECASE,
)

_GDRIVE_FILE_INDEX: Optional[Dict[str, Path]] = None


def normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def slugify_vi(text: str) -> str:
    text = normalize_nfc(text).lower().replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFD", text)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", without_marks).strip("-")


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


def get_google_drive_desktop_dirs(cfg: Optional[Dict[str, Any]] = None) -> List[Path]:
    folder_name = (cfg or load_config()).get("drive_folder_name", "Sách quý PTBT_THAY TUAN TU TE TU TAM")
    return [
        Path(rf"G:\My Drive\{folder_name}"),
        Path(rf"G:\Drive của tôi\{folder_name}"),
    ]


def build_local_drive_index(cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Path]:
    global _GDRIVE_FILE_INDEX
    if _GDRIVE_FILE_INDEX is not None:
        return _GDRIVE_FILE_INDEX

    index: Dict[str, Path] = {}
    search_roots = [LOCAL_PDFS_DIR] + get_google_drive_desktop_dirs(cfg)
    for root in search_roots:
        if not root.exists():
            continue
        for pdf_file in root.rglob("*.pdf"):
            try:
                if pdf_file.stat().st_size <= 1024:
                    continue
            except OSError:
                continue
            index.setdefault(pdf_file.name.lower(), pdf_file)
            stem_slug = slugify_vi(pdf_file.stem)
            if stem_slug:
                index.setdefault(f"slug:{stem_slug}", pdf_file)
    _GDRIVE_FILE_INDEX = index
    return index


def find_local_pdf(book: Dict[str, Any], cfg: Optional[Dict[str, Any]] = None) -> Optional[Path]:
    slug = (book.get("slug") or "").strip()
    file_name = (book.get("file_name") or "").strip()

    if slug:
        direct = LOCAL_PDFS_DIR / f"{slug}.pdf"
        if direct.exists() and direct.stat().st_size > 1024:
            return direct

    idx = build_local_drive_index(cfg)
    if file_name and file_name.lower() in idx:
        return idx[file_name.lower()]
    if slug and f"slug:{slug}" in idx:
        return idx[f"slug:{slug}"]

    if slug:
        for key, path in idx.items():
            if key.startswith("slug:"):
                cand = key[5:]
                if slug == cand or (len(slug) >= 12 and (slug in cand or cand in slug)):
                    return path
    return None


def _is_valid_pdf_bytes(head: bytes) -> bool:
    return b"%PDF-" in head[:1024]


def download_pdf_from_drive_api(drive_id: str, dest_path: Path) -> bool:
    if not CREDENTIALS_PATH.exists():
        return False
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseDownload

        scopes = ["https://www.googleapis.com/auth/drive.readonly"]
        creds = None
        if TOKEN_PATH.exists():
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), scopes)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), scopes)
                creds = flow.run_local_server(port=0)
            TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

        service = build("drive", "v3", credentials=creds)
        req = service.files().get_media(fileId=drive_id, supportsAllDrives=True)
        with dest_path.open("wb") as fh:
            downloader = MediaIoBaseDownload(fh, req, chunksize=4 * 1024 * 1024)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        if dest_path.exists() and dest_path.stat().st_size > 1024:
            with dest_path.open("rb") as fh:
                if _is_valid_pdf_bytes(fh.read(1024)):
                    return True
    except Exception as exc:
        print(f"  [PDF_READER] Drive API download thất bại ({drive_id}): {exc}", flush=True)
    dest_path.unlink(missing_ok=True)
    return False


def download_pdf_via_apps_script(drive_id: str, dest_path: Path, cfg: Dict[str, Any]) -> bool:
    reader_url = (os.getenv("APPS_SCRIPT_READER_URL") or cfg.get("apps_script_reader_url") or "").strip()
    if not reader_url:
        return False
    try:
        resp = requests.get(reader_url, params={"id": drive_id}, timeout=90)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("ok") and data.get("base64"):
                raw = base64.b64decode(data["base64"])
                if _is_valid_pdf_bytes(raw[:1024]):
                    dest_path.write_bytes(raw)
                    return True
    except Exception as exc:
        print(f"  [PDF_READER] Apps Script download thất bại ({drive_id}): {exc}", flush=True)
    dest_path.unlink(missing_ok=True)
    return False


def download_pdf_direct_link(drive_id: str, dest_path: Path) -> bool:
    if not drive_id or drive_id.startswith("sample-"):
        return False
    url = f"https://drive.google.com/uc?export=download&id={drive_id}"
    session = requests.Session()
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        resp = session.get(url, headers=headers, stream=True, timeout=60, allow_redirects=True)
        if "accounts.google.com" in resp.url:
            return False
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "text/html" in ctype:
            html_body = resp.text
            m = re.search(r'confirm=([0-9A-Za-z_\-]+)', html_body)
            uuid_m = re.search(r'name="uuid" value="([^"]+)"', html_body)
            if m or uuid_m:
                dl_url = "https://drive.usercontent.google.com/download"
                params = {"id": drive_id, "export": "download", "confirm": m.group(1) if m else "t"}
                if uuid_m:
                    params["uuid"] = uuid_m.group(1)
                resp = session.get(dl_url, params=params, headers=headers, stream=True, timeout=90)
            else:
                return False

        with dest_path.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    fh.write(chunk)

        if dest_path.exists() and dest_path.stat().st_size > 1024:
            with dest_path.open("rb") as fh:
                if _is_valid_pdf_bytes(fh.read(1024)):
                    return True
    except Exception as exc:
        print(f"  [PDF_READER] Direct Drive download lỗi ({drive_id}): {exc}", flush=True)
    dest_path.unlink(missing_ok=True)
    return False


@contextmanager
def acquire_pdf_for_book(book: Dict[str, Any], cfg: Optional[Dict[str, Any]] = None) -> Iterator[Tuple[Optional[Path], str]]:
    """
    Context manager tìm hoặc tải tạm PDF cho cuốn sách.
    Trả về (pdf_path, source_label) và tự động xóa file trong temp_pdfs/ sau khi đọc xong.
    """
    cfg = cfg or load_config()
    local_path = find_local_pdf(book, cfg)
    if local_path is not None:
        source_label = "local_pdfs" if LOCAL_PDFS_DIR in local_path.parents else "google_drive_desktop"
        yield local_path, source_label
        return

    drive_id = (book.get("drive_file_id") or book.get("drive_id") or "").strip()
    slug = (book.get("slug") or drive_id or "temp_book").strip()
    if not drive_id:
        yield None, "no_source"
        return

    TEMP_PDFS_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = TEMP_PDFS_DIR / f"{slug}.pdf"
    downloaded = False
    source_label = "unavailable"
    try:
        if download_pdf_from_drive_api(drive_id, temp_path):
            downloaded = True
            source_label = "drive_api_temp"
        elif download_pdf_via_apps_script(drive_id, temp_path, cfg):
            downloaded = True
            source_label = "apps_script_temp"
        elif download_pdf_direct_link(drive_id, temp_path):
            downloaded = True
            source_label = "drive_direct_temp"

        yield (temp_path if downloaded else None), source_label
    finally:
        if temp_path.exists():
            temp_path.unlink(missing_ok=True)


@dataclass
class PdfExtractionResult:
    page_count: int = 0
    clean_char_count: int = 0
    source_kind: str = "unavailable"
    is_scanned_pdf: bool = False
    needs_gemini_file_upload: bool = False
    toc_entries: List[str] = field(default_factory=list)
    candidate_terms: List[str] = field(default_factory=list)
    sampled_text: str = ""


def _extract_candidate_terms(toc_entries: List[str], sampled_text: str) -> List[str]:
    candidates: List[str] = []
    seen: set[str] = set()
    # Ưu tiên lấy cụm danh từ riêng / thuật ngữ từ Mục lục và văn bản thực tế
    for item in toc_entries[:30]:
        cleaned = re.sub(r"\(Tr\.\d+\)", "", item).strip(" .:-–—")
        cleaned = re.sub(r"^(?:Tr\.\d+:\s*)", "", cleaned).strip()
        if len(cleaned) >= 4 and cleaned.lower() not in seen:
            seen.add(cleaned.lower())
            candidates.append(cleaned)
    for m in re.finditer(r"\b([A-ZÀ-Ỹ][a-zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ0-9]+){1,3})\b", sampled_text[:25000]):
        term = m.group(1).strip()
        if 5 <= len(term) <= 45 and term.lower() not in seen and "chương" not in term.lower():
            seen.add(term.lower())
            candidates.append(term)
        if len(candidates) >= 25:
            break
    return candidates


def _clean_page_lines(raw_text: str, repeated_noise: set[str]) -> List[str]:
    kept: List[str] = []
    for raw_line in (raw_text or "").splitlines():
        line = re.sub(r"\s+", " ", normalize_nfc(raw_line)).strip()
        if not line:
            continue
        if EBOOK_PROMO_RE.search(line):
            continue
        if re.fullmatch(r"[-–—\s]*\d{1,4}[-–—\s]*", line):
            continue
        if line.lower() in repeated_noise:
            continue
        kept.append(line)
    return kept


def extract_structured_pdf(pdf_path: Path, max_chars: int = 50000, min_chars_for_text: int = 500) -> PdfExtractionResult:
    """Bóc tách mục lục + văn bản tinh lọc trải đều toàn bộ sách (25.000-50.000 ký tự) bằng PyMuPDF."""
    doc = pymupdf.open(str(pdf_path))
    try:
        num_pages = len(doc)
        if num_pages == 0:
            return PdfExtractionResult(page_count=0, is_scanned_pdf=True, needs_gemini_file_upload=True)

        # Đếm dòng ngắn lặp lại trên nhiều trang để lọc header/footer
        freq: Counter[str] = Counter()
        raw_pages: List[str] = []
        for page in doc:
            txt = page.get_text("text") or ""
            raw_pages.append(txt)
            seen_on_page: set[str] = set()
            for rl in txt.splitlines():
                norm = re.sub(r"\s+", " ", normalize_nfc(rl)).strip().lower()
                if 2 <= len(norm) <= 85:
                    seen_on_page.add(norm)
            for item in seen_on_page:
                freq[item] += 1

        noise_threshold = max(3, int(num_pages * 0.12))
        repeated_noise = {k for k, cnt in freq.items() if cnt >= noise_threshold}

        cleaned_pages: List[str] = []
        detected_headings: List[str] = []
        total_clean_chars = 0

        for idx, raw_txt in enumerate(raw_pages, start=1):
            lines = _clean_page_lines(raw_txt, repeated_noise)
            page_str = "\n".join(lines)
            cleaned_pages.append(page_str)
            total_clean_chars += len(page_str)
            for ln in lines[:8]:
                if CHAPTER_HEADING_RE.match(ln) and ln not in detected_headings:
                    detected_headings.append(f"Tr.{idx}: {ln}")

        raw_toc = doc.get_toc(simple=True)
        toc_entries: List[str] = []
        for level, title, page_no in raw_toc[:80]:
            indent = "  " * max(0, level - 1)
            toc_entries.append(f"{indent}{normalize_nfc(title)} (Tr.{page_no})")
        if not toc_entries:
            toc_entries = detected_headings[:60]

        if total_clean_chars < min_chars_for_text:
            return PdfExtractionResult(
                page_count=num_pages,
                clean_char_count=total_clean_chars,
                is_scanned_pdf=True,
                needs_gemini_file_upload=True,
                toc_entries=toc_entries,
                sampled_text="",
            )

        # Lấy mẫu trải đều từ Lời nói đầu -> các phần giữa -> Kết luận (hướng tới 25.000-50.000 ký tự)
        front_end = min(num_pages, 18)
        back_start = max(front_end, num_pages - 14)

        selected_indices: List[int] = list(range(0, front_end))
        middle_pages = list(range(front_end, back_start))
        if middle_pages:
            step = max(1, len(middle_pages) // 90)
            selected_indices.extend(middle_pages[::step])
        selected_indices.extend(range(back_start, num_pages))

        seen_idx: set[int] = set()
        ordered_indices: List[int] = []
        for i in selected_indices:
            if i not in seen_idx and cleaned_pages[i].strip():
                seen_idx.add(i)
                ordered_indices.append(i)

        # Nếu lượng chữ thu được chưa chạm ngưỡng 25.000 ký tự mà sách còn trang giữa -> bổ sung đều thêm trang
        est_len = sum(len(cleaned_pages[i]) for i in ordered_indices)
        if est_len < 28000 and middle_pages:
            for extra_i in middle_pages:
                if extra_i not in seen_idx and cleaned_pages[extra_i].strip():
                    seen_idx.add(extra_i)
                    ordered_indices.append(extra_i)
                    est_len += len(cleaned_pages[extra_i])
                    if est_len >= 46000:
                        break
            ordered_indices.sort()

        sections: List[str] = []
        if toc_entries:
            sections.append("=== MỤC LỤC / CẤU TRÚC PHÁT HIỆN ===\n" + "\n".join(toc_entries[:50]))

        used_chars = sum(len(s) for s in sections)
        for idx in ordered_indices:
            block = f"\n--- [Trang {idx + 1}/{num_pages}] ---\n{cleaned_pages[idx]}"
            if used_chars + len(block) > max_chars:
                remaining = max_chars - used_chars
                if remaining > 400:
                    sections.append(block[:remaining])
                break
            sections.append(block)
            used_chars += len(block)

        sampled = "\n".join(sections)
        cand_terms = _extract_candidate_terms(toc_entries, sampled)
        return PdfExtractionResult(
            page_count=num_pages,
            clean_char_count=total_clean_chars,
            is_scanned_pdf=False,
            needs_gemini_file_upload=False,
            toc_entries=toc_entries,
            candidate_terms=cand_terms,
            sampled_text=sampled,
        )
    finally:
        doc.close()


if __name__ == "__main__":
    test_pdf = Path(sys.argv[1]) if len(sys.argv) > 1 else (LOCAL_PDFS_DIR / "thoi-mien-bang-ngon-tu.pdf")
    if test_pdf.exists():
        res = extract_structured_pdf(test_pdf)
        print(
            f"[TEST] {test_pdf.name}: {res.page_count} trang | Chữ sạch: {res.clean_char_count} | "
            f"PDF scan: {res.is_scanned_pdf} | TOC: {len(res.toc_entries)} mục | Mẫu: {len(res.sampled_text)} ký tự"
        )
    else:
        print(f"Không tìm thấy file kiểm thử: {test_pdf}")
