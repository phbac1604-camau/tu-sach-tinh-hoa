#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 1: Đồng bộ danh sách sách PDF từ Google Drive hoặc file xuất books_raw.json.
- Tự động kết nối Google Drive API v3 nếu có credentials.json.
- Hoặc đọc file books_raw.json (từ thư mục gốc dự án, Downloads, hoặc data/books_raw.json).
- Chuẩn hóa bảng mã Unicode NFC tiếng Việt, tách tên sách & tác giả, tạo slug URL/MP3 chuẩn.
- Xuất kết quả chuẩn UTF-8 vào data/books_raw.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Đảm bảo stdout trên Windows hiển thị tiếng Việt UTF-8 không lỗi
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
CREDENTIALS_PATH = BASE_DIR / "credentials.json"
TOKEN_PATH = BASE_DIR / "token.json"
ROOT_RAW_JSON = BASE_DIR / "books_raw.json"
DATA_DIR = BASE_DIR / "data"
OUTPUT_RAW_JSON = DATA_DIR / "books_raw.json"
LIBRARY_JSON = DATA_DIR / "books_library.json"

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]

KNOWN_AUTHOR_HINTS: Dict[str, str] = {
    "tu-duy-nhanh-va-cham": "Daniel Kahneman",
    "danh-thuc-con-nguoi-phi-thuong-trong-ban": "Tony Robbins",
    "ke-hoach-bi-ngo": "Mike Michalowicz",
    "thoi-mien-bang-ngon-tu": "Joe Vitale",
    "di-tim-le-song": "Viktor E. Frankl",
    "dac-nhan-tam": "Dale Carnegie",
    "nha-gia-kim": "Paulo Coelho",
    "7-thoi-quen-hieu-qua": "Stephen R. Covey",
    "thoi-quen-nguyen-tu": "James Clear",
}


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "project_name": "Tủ Sách Tinh Hoa - Phạm Hoàng",
        "drive_folder_name": "Sách quý PTBT_THAY TUAN TU TE TU TAM",
    }


def normalize_nfc(text: str) -> str:
    """Chuẩn hóa Unicode dựng sẵn (NFC) để tránh lỗi dấu tiếng Việt rời (NFD) từ Google Drive/macOS."""
    return unicodedata.normalize("NFC", text or "").strip()


def slugify_vi(text: str) -> str:
    """Chuyển chuỗi tiếng Việt sang slug không dấu thân thiện URL và tên file MP3."""
    text = normalize_nfc(text).lower()
    text = text.replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFD", text)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "-", without_marks).strip("-")
    return slug or "sach-tinh-hoa"


def format_size(size_bytes: int) -> str:
    if size_bytes <= 0:
        return "PDF"
    mb = size_bytes / (1024 * 1024)
    if mb >= 1:
        return f"{mb:.2f} MB"
    kb = max(1, round(size_bytes / 1024))
    return f"{kb} KB"


def parse_title_and_author(file_name: str, existing_title: str = "", existing_author: str = "") -> Tuple[str, str]:
    """Chuẩn hóa tên sách và tác giả từ tên file PDF thô."""
    if existing_title and existing_author and existing_author != "Chưa rõ tác giả":
        return normalize_nfc(existing_title), normalize_nfc(existing_author)

    stem = normalize_nfc(file_name)
    stem = re.sub(r"\.pdf$", "", stem, flags=re.IGNORECASE).strip()

    # Loại bỏ các nhãn rác thường gặp trong tên file tải về
    noise_patterns = [
        r"\[(?:pdf|ebook|scan|full|vn|vietnamese|sach\s*quy)[^\]]*\]",
        r"\((?:pdf|ebook|scan|full|ban\s*dep)[^\)]*\)",
        r"^(?:\d{1,3}[\.\-\_\)\s]+)",
        r"(?:[\_\-]+(?:scan|pdf|ebook|full))$",
    ]
    for pat in noise_patterns:
        stem = re.sub(pat, " ", stem, flags=re.IGNORECASE).strip()

    # Thay dấu gạch dưới liên tiếp bằng khoảng trắng nếu tên file viết kiểu snake_case
    if "_" in stem and " " not in stem:
        stem = stem.replace("_", " ")
    else:
        stem = re.sub(r"_+", " ", stem)

    stem = re.sub(r"\s{2,}", " ", stem).strip(" -–—")

    title = existing_title or stem
    author = existing_author or ""

    # Tách "Tên sách - Tác giả" nếu có dấu gạch ngang phân tách
    separators = [" - ", " – ", " — ", " _ "]
    for sep in separators:
        if sep in stem:
            parts = [p.strip() for p in stem.split(sep) if p.strip()]
            if len(parts) >= 2:
                candidate_title = parts[0]
                candidate_author = parts[-1]
                # Kiểm tra phần cuối có giống tên tác giả không (ngắn vừa phải, không chứa số chương)
                if 2 <= len(candidate_author.split()) <= 6 and not re.search(r"\d", candidate_author):
                    title = existing_title or candidate_title
                    author = author or candidate_author
                    break

    title = normalize_nfc(title)
    slug = slugify_vi(title)
    if not author or author == "Chưa rõ tác giả":
        author = KNOWN_AUTHOR_HINTS.get(slug, "Tủ Sách Tinh Hoa")

    return title, normalize_nfc(author)


def fetch_from_drive_api(folder_name: str) -> Optional[List[Dict[str, Any]]]:
    """Kết nối trực tiếp Google Drive API v3 nếu có credentials.json."""
    if not CREDENTIALS_PATH.exists():
        return None

    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        print(f"[WARN] Thiếu thư viện Google Drive API ({exc}). Chuyển sang đọc books_raw.json.")
        return None

    print(f"[INFO] Phát hiện credentials.json -> Đang kết nối Google Drive API...")
    creds = None
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
            creds = flow.run_local_server(port=0)
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

    service = build("drive", "v3", credentials=creds)

    escaped_name = folder_name.replace("'", "\\'")
    folder_query = (
        f"mimeType = 'application/vnd.google-apps.folder' "
        f"and name = '{escaped_name}' and trashed = false"
    )
    resp = (
        service.files()
        .list(
            q=folder_query,
            spaces="drive",
            fields="files(id, name)",
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
        )
        .execute()
    )
    folders = resp.get("files", [])
    if not folders:
        print(f"[WARN] Không tìm thấy thư mục '{folder_name}' trên Drive API.")
        return None

    root_folder = folders[0]
    books: List[Dict[str, Any]] = []

    def scan_folder(folder_id: str, folder_path: str) -> None:
        page_token = None
        while True:
            q = f"'{folder_id}' in parents and trashed = false"
            res = (
                service.files()
                .list(
                    q=q,
                    spaces="drive",
                    fields="nextPageToken, files(id, name, mimeType, size, modifiedTime, webViewLink)",
                    pageToken=page_token,
                    pageSize=200,
                    includeItemsFromAllDrives=True,
                    supportsAllDrives=True,
                )
                .execute()
            )
            for item in res.get("files", []):
                mime = item.get("mimeType", "")
                name = normalize_nfc(item.get("name", ""))
                if mime == "application/vnd.google-apps.folder":
                    scan_folder(item["id"], f"{folder_path}/{name}")
                elif mime == "application/pdf" or name.lower().endswith(".pdf"):
                    size_bytes = int(item.get("size", 0) or 0)
                    file_id = item["id"]
                    books.append(
                        {
                            "drive_id": file_id,
                            "file_name": name,
                            "size_bytes": size_bytes,
                            "size_mb": round(size_bytes / (1024 * 1024), 2),
                            "size_display": format_size(size_bytes),
                            "updated_at": item.get("modifiedTime") or datetime.now(timezone.utc).isoformat(),
                            "drive_url": item.get("webViewLink") or f"https://drive.google.com/file/d/{file_id}/view",
                            "folder_path": folder_path,
                        }
                    )
            page_token = res.get("nextPageToken")
            if not page_token:
                break

    scan_folder(root_folder["id"], root_folder["name"])
    print(f"[INFO] Đã quét trực tiếp {len(books)} file PDF từ Google Drive API.")
    return books


def locate_input_raw_json(custom_input: Optional[str] = None) -> Optional[Path]:
    """Tìm file books_raw.json từ tham số truyền vào, thư mục gốc dự án, Downloads hoặc data/."""
    candidates: List[Path] = []
    if custom_input:
        candidates.append(Path(custom_input))
    candidates.append(ROOT_RAW_JSON)

    downloads_dir = Path.home() / "Downloads" / "books_raw.json"
    if downloads_dir.exists():
        # Chỉ ưu tiên file trong Downloads nếu mới hơn hoặc dự án chưa có data/books_raw.json
        if not OUTPUT_RAW_JSON.exists() or downloads_dir.stat().st_mtime > OUTPUT_RAW_JSON.stat().st_mtime:
            candidates.append(downloads_dir)

    candidates.append(OUTPUT_RAW_JSON)

    for path in candidates:
        if path.exists() and path.stat().st_size > 2:
            return path
    return None


def load_raw_items_from_file(path: Path) -> List[Dict[str, Any]]:
    raw_text = path.read_text(encoding="utf-8-sig")
    parsed = json.loads(raw_text)
    if isinstance(parsed, dict):
        return list(parsed.get("books", []))
    if isinstance(parsed, list):
        return parsed
    return []


def normalize_book_records(raw_items: List[Dict[str, Any]], folder_name: str) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    seen_keys = set()

    for idx, item in enumerate(raw_items, start=1):
        file_name = normalize_nfc(item.get("file_name") or item.get("name") or item.get("title") or f"Sach_{idx}.pdf")
        if not file_name.lower().endswith(".pdf"):
            file_name_pdf = f"{file_name}.pdf"
        else:
            file_name_pdf = file_name

        title, author = parse_title_and_author(
            file_name=file_name_pdf,
            existing_title=item.get("title", ""),
            existing_author=item.get("author", ""),
        )
        slug = item.get("slug") or slugify_vi(title)
        drive_id = (item.get("drive_id") or item.get("id") or "").strip()

        dedup_key = drive_id if (drive_id and not drive_id.startswith("sample-")) else slug
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        size_bytes = int(item.get("size_bytes") or item.get("size") or 0)
        size_mb = round(size_bytes / (1024 * 1024), 2) if size_bytes > 0 else float(item.get("size_mb") or 0.0)
        size_display = item.get("size_display") or format_size(size_bytes)
        updated_at = item.get("updated_at") or item.get("modifiedTime") or datetime.now(timezone.utc).isoformat()

        drive_url = (item.get("drive_url") or item.get("webViewLink") or "").strip()
        if not drive_url:
            if drive_id and not drive_id.startswith("sample-"):
                drive_url = f"https://drive.google.com/file/d/{drive_id}/view"
            else:
                # Link tìm kiếm thẳng tên file PDF trên Google Drive của người dùng nếu là dữ liệu mẫu chưa gắn ID thật
                from urllib.parse import quote
                query_title = quote(f'"{title}" type:pdf')
                drive_url = f"https://drive.google.com/drive/search?q={query_title}"

        book_id = item.get("book_id") or (
            drive_id if drive_id else f"bk-{hashlib.md5(slug.encode('utf-8')).hexdigest()[:10]}"
        )

        record: Dict[str, Any] = {
            "book_id": book_id,
            "drive_id": drive_id,
            "slug": slug,
            "title": title,
            "author": author,
            "file_name": file_name_pdf,
            "size_bytes": size_bytes,
            "size_mb": size_mb,
            "size_display": size_display,
            "updated_at": updated_at,
            "drive_url": drive_url,
            "folder_path": normalize_nfc(item.get("folder_path") or folder_name),
            "audio_file": f"audio/{slug}.mp3",
        }
        # Giữ lại chủ đề hoặc link sách lật 3D Heyzine nếu file nguồn đã có sẵn
        if item.get("category"):
            record["category"] = normalize_nfc(item["category"])
        if item.get("flipbook_url"):
            record["flipbook_url"] = item["flipbook_url"].strip()
        normalized.append(record)

    normalized.sort(key=lambda x: x["title"].lower())
    return normalized


def sync_drive(custom_input: Optional[str] = None) -> List[Dict[str, Any]]:
    cfg = load_config()
    folder_name = cfg.get("drive_folder_name", "Sách quý PTBT_THAY TUAN TU TE TU TAM")
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    raw_items = fetch_from_drive_api(folder_name)
    source_mode = "google_drive_api"

    if raw_items is None:
        source_file = locate_input_raw_json(custom_input)
        if source_file:
            print(f"[INFO] Đang đọc danh sách sách từ: {source_file}")
            raw_items = load_raw_items_from_file(source_file)
            source_mode = str(source_file)
        elif LIBRARY_JSON.exists():
            print(f"[INFO] Chưa có books_raw.json mới, trích xuất danh mục hiện có từ {LIBRARY_JSON}")
            raw_items = load_raw_items_from_file(LIBRARY_JSON)
            source_mode = str(LIBRARY_JSON)
        else:
            print("[WARN] Chưa tìm thấy books_raw.json hoặc credentials.json. Khởi tạo danh sách rỗng.")
            raw_items = []
            source_mode = "empty"

    normalized_books = normalize_book_records(raw_items, folder_name)

    output_payload = {
        "project_name": cfg.get("project_name", "Tủ Sách Tinh Hoa - Phạm Hoàng"),
        "source_folder_name": folder_name,
        "sync_source": source_mode,
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "total_books": len(normalized_books),
        "books": normalized_books,
    }

    OUTPUT_RAW_JSON.write_text(
        json.dumps(output_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Đã chuẩn hóa và lưu {len(normalized_books)} đầu sách vào {OUTPUT_RAW_JSON}")
    return normalized_books


def main() -> None:
    parser = argparse.ArgumentParser(description="Đồng bộ danh sách sách PDF từ Google Drive / books_raw.json")
    parser.add_argument("--input", "-i", help="Đường dẫn tùy chọn tới file books_raw.json", default=None)
    args = parser.parse_args()
    sync_drive(custom_input=args.input)


if __name__ == "__main__":
    main()
