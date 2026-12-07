#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 1 (Bản Đầy Đủ 100%): Quét đệ quy toàn bộ hàng trăm quyển sách PDF từ thư mục Google Drive
"Sách quý PTBT_THAY TUAN TU TE TU TAM".
Hỗ trợ 3 nguồn đồng bộ liền mạch:
1. Google Drive API v3 (xử lý trọn vẹn phân trang nextPageToken + quét đệ quy toàn bộ thư mục con, không giới hạn 50/100 file).
2. Ổ đĩa Google Drive for Desktop trên Windows (G:\\... nếu người dùng gắn ổ Drive cục bộ).
3. File trích xuất JSON từ Google Apps Script (books_raw.json) hoặc snapshot Google Drive (data/drive_snapshot_246.json).

Xuất dữ liệu chuẩn UTF-8 vào data/books_raw.json và bảo toàn toàn bộ tóm tắt AI đã có trong data/books_library.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
CREDENTIALS_PATH = BASE_DIR / "credentials.json"
TOKEN_PATH = BASE_DIR / "token.json"
DATA_DIR = BASE_DIR / "data"
ROOT_RAW_JSON = BASE_DIR / "books_raw.json"
OUTPUT_RAW_JSON = DATA_DIR / "books_raw.json"
SNAPSHOT_JSON = DATA_DIR / "drive_snapshot_246.json"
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
    "atomic-habit-thay-doi-ti-hon-hieu-qua-bat-ngo": "James Clear",
}


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "project_name": "Tủ Sách Tinh Hoa - Phạm Hoàng",
        "drive_folder_name": "Sách quý PTBT_THAY TUAN TU TE TU TAM",
    }


def normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def slugify_vi(text: str) -> str:
    text = normalize_nfc(text).lower().replace("đ", "d").replace("Đ", "d")
    decomposed = unicodedata.normalize("NFD", text)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "-", without_marks).strip("-")
    return slug or "sach-tinh-hoa"


def clean_raw_filename_to_title_author(file_name: str) -> Tuple[str, str]:
    """Chuẩn hóa tên sách & tác giả từ tên file PDF thô (loại bỏ tiền tố sachmoi.net, nhasachmienphi, dấu gạch dưới...)."""
    stem = normalize_nfc(file_name)
    stem = re.sub(r"\.pdf$", "", stem, flags=re.IGNORECASE).strip()

    # Loại bỏ tiền tố trang ebook phổ biến
    stem = re.sub(r"^(?:nhasachmienphi|sachmoi\.net|sachmoi)[_\-\.\s]+", "", stem, flags=re.IGNORECASE).strip()
    stem = re.sub(r"\[(?:tóm tắt|tom tat|pdf|ebook|scan|full|vn)[^\]]*\]", "", stem, flags=re.IGNORECASE).strip()
    stem = re.sub(r"\s*\(\d+\)\s*$", "", stem).strip()

    # Xử lý các tên file dùng dấu gạch dưới thay khoảng trắng
    if "_" in stem and (" " not in stem or stem.count("_") >= 3):
        stem = stem.replace("_", " ")
    else:
        stem = re.sub(r"_+", " ", stem)

    # Nếu tên file toàn gạch ngang không dấu (vd: "bi-mat-tu-duy-trieu-phu") -> đổi thành khoảng trắng để AI khôi phục dấu
    if "-" in stem and " " not in stem:
        stem = stem.replace("-", " ")

    stem = re.sub(r"\s{2,}", " ", stem).strip(" -–—")

    title = stem
    author = ""
    for sep in [" - ", " – ", " — "]:
        if sep in stem:
            parts = [p.strip() for p in stem.split(sep) if p.strip()]
            if len(parts) >= 2:
                cand_author = parts[-1]
                # Tránh nhầm phụ đề dài hoặc tên sách có số tập là tác giả
                if 1 <= len(cand_author.split()) <= 10 and not re.search(r"^(tập|tap)\s*\d+", cand_author, re.IGNORECASE):
                    title = " - ".join(parts[:-1]).strip()
                    author = cand_author
                    break

    title = normalize_nfc(title)
    if not author:
        author = KNOWN_AUTHOR_HINTS.get(slugify_vi(title), "Đang cập nhật")

    return title, normalize_nfc(author)


def fetch_all_from_drive_api(folder_name: str, folder_id_hint: str = "") -> Optional[List[Dict[str, Any]]]:
    """Quét 100% file PDF đệ quy bằng Google Drive API v3 (xử lý trọn vẹn phân trang nextPageToken)."""
    if not CREDENTIALS_PATH.exists():
        return None

    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        print(f"[WARN] Thiếu thư viện Google Drive API ({exc}).")
        return None

    print("[SYNC] Đang kết nối Google Drive API v3 (quét phân trang 100%)...", flush=True)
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

    root_id = folder_id_hint
    root_name = folder_name
    if not root_id:
        escaped = folder_name.replace("'", "\\'")
        resp = (
            service.files()
            .list(
                q=f"mimeType = 'application/vnd.google-apps.folder' and name = '{escaped}' and trashed = false",
                spaces="drive",
                fields="files(id, name)",
                includeItemsFromAllDrives=True,
                supportsAllDrives=True,
            )
            .execute()
        )
        folders = resp.get("files", [])
        if not folders:
            print(f"[WARN] Không tìm thấy thư mục '{folder_name}' qua Drive API.")
            return None
        root_id = folders[0]["id"]
        root_name = folders[0]["name"]

    books: List[Dict[str, Any]] = []

    def scan_folder(fid: str, path_label: str) -> None:
        page_token: Optional[str] = None
        while True:
            res = (
                service.files()
                .list(
                    q=f"'{fid}' in parents and trashed = false",
                    spaces="drive",
                    fields="nextPageToken, files(id, name, mimeType, size, modifiedTime, webViewLink)",
                    pageToken=page_token,
                    pageSize=1000,
                    includeItemsFromAllDrives=True,
                    supportsAllDrives=True,
                )
                .execute()
            )
            for item in res.get("files", []):
                mime = item.get("mimeType", "")
                name = normalize_nfc(item.get("name", ""))
                if mime == "application/vnd.google-apps.folder":
                    scan_folder(item["id"], f"{path_label}/{name}")
                elif mime == "application/pdf" or name.lower().endswith(".pdf"):
                    size_bytes = int(item.get("size", 0) or 0)
                    books.append(
                        {
                            "drive_file_id": item["id"],
                            "file_name": name,
                            "size_bytes": size_bytes,
                            "file_size_mb": round(size_bytes / (1024 * 1024), 2) if size_bytes else 0.0,
                            "modified_date": item.get("modifiedTime") or datetime.now(timezone.utc).isoformat(),
                            "folder_path": path_label,
                        }
                    )
            page_token = res.get("nextPageToken")
            if not page_token:
                break

    scan_folder(root_id, root_name)
    print(f"[SYNC] Đã quét 100% qua Drive API: {len(books)} file PDF.", flush=True)
    return books


def fetch_from_drive_desktop(folder_name: str) -> Optional[List[Dict[str, Any]]]:
    """Quét đệ quy từ ổ G: (Google Drive for Desktop) nếu tồn tại trên máy."""
    g_root = Path("G:\\")
    if not g_root.exists():
        return None
    target_dir: Optional[Path] = None
    for sub in g_root.glob("**/*"):
        try:
            if sub.is_dir() and normalize_nfc(sub.name).lower() == normalize_nfc(folder_name).lower():
                target_dir = sub
                break
        except OSError:
            continue
    if not target_dir:
        return None

    books: List[Dict[str, Any]] = []
    for pdf in target_dir.rglob("*.pdf"):
        stat = pdf.stat()
        books.append(
            {
                "drive_file_id": "",
                "file_name": normalize_nfc(pdf.name),
                "size_bytes": stat.st_size,
                "file_size_mb": round(stat.st_size / (1024 * 1024), 2),
                "modified_date": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                "folder_path": str(pdf.parent),
            }
        )
    print(f"[SYNC] Đã quét đệ quy từ ổ G: {len(books)} file PDF.", flush=True)
    return books


def load_from_json_sources(custom_input: Optional[str] = None) -> Tuple[List[Dict[str, Any]], str]:
    candidates: List[Path] = []
    if custom_input:
        candidates.append(Path(custom_input))
    candidates.append(ROOT_RAW_JSON)

    dl = Path.home() / "Downloads" / "books_raw.json"
    if dl.exists():
        candidates.append(dl)

    if SNAPSHOT_JSON.exists():
        candidates.append(SNAPSHOT_JSON)
    if OUTPUT_RAW_JSON.exists():
        candidates.append(OUTPUT_RAW_JSON)

    for path in candidates:
        if not path.exists() or path.stat().st_size <= 10:
            continue
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        items = raw.get("books") or raw.get("files") or (raw if isinstance(raw, list) else [])
        if items:
            return list(items), str(path)
    return [], "empty"


def normalize_drive_books(raw_items: List[Dict[str, Any]], folder_name: str) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    seen_ids = set()
    seen_slugs: Dict[str, int] = {}
    non_pdf_skipped = 0

    for item in raw_items:
        file_name = normalize_nfc(item.get("file_name") or item.get("name") or item.get("title") or "")
        if not file_name:
            continue

        # Chỉ nhận file PDF đúng chuẩn thư viện PDF
        if not file_name.lower().endswith(".pdf"):
            non_pdf_skipped += 1
            continue

        drive_id = (item.get("drive_file_id") or item.get("drive_id") or item.get("id") or "").strip()
        if drive_id and drive_id in seen_ids:
            continue
        if drive_id:
            seen_ids.add(drive_id)

        title, author = clean_raw_filename_to_title_author(file_name)
        base_slug = slugify_vi(title)
        if base_slug in seen_slugs:
            seen_slugs[base_slug] += 1
            slug = f"{base_slug}-{seen_slugs[base_slug]}"
        else:
            seen_slugs[base_slug] = 1
            slug = base_slug

        size_bytes = int(item.get("size_bytes") or item.get("size") or 0)
        file_size_mb = float(item.get("file_size_mb") or item.get("size_mb") or (round(size_bytes / (1024 * 1024), 2) if size_bytes else 0.0))
        if file_size_mb > 0:
            size_display = f"{file_size_mb:.2f} MB"
        elif size_bytes > 0:
            size_display = f"{max(1, round(size_bytes / 1024))} KB"
        else:
            size_display = "PDF Drive"

        modified_date = item.get("modified_date") or item.get("updated_at") or datetime.now(timezone.utc).isoformat()
        view_url = item.get("drive_view_url") or item.get("drive_url") or (
            f"https://drive.google.com/file/d/{drive_id}/view" if drive_id else ""
        )
        preview_url = item.get("drive_preview_url") or (
            f"https://drive.google.com/file/d/{drive_id}/preview" if drive_id else ""
        )
        download_url = item.get("drive_download_url") or (
            f"https://drive.google.com/uc?export=download&id={drive_id}" if drive_id else ""
        )

        book_id = drive_id if drive_id else f"bk-{hashlib.md5(slug.encode('utf-8')).hexdigest()[:10]}"

        normalized.append(
            {
                "book_id": book_id,
                "drive_file_id": drive_id,
                "drive_id": drive_id,
                "slug": slug,
                "title": title,
                "author": author,
                "file_name": file_name,
                "size_bytes": size_bytes,
                "file_size_mb": file_size_mb,
                "size_mb": file_size_mb,
                "size_display": size_display,
                "modified_date": modified_date,
                "updated_at": modified_date,
                "drive_view_url": view_url,
                "drive_preview_url": preview_url,
                "drive_download_url": download_url,
                "drive_url": view_url,
                "folder_path": normalize_nfc(item.get("folder_path") or folder_name),
                "audio_file": f"audio/{slug}.mp3",
            }
        )

    normalized.sort(key=lambda b: b["title"].lower())
    if non_pdf_skipped:
        print(f"[SYNC] Đã lọc bỏ {non_pdf_skipped} tệp không phải PDF (.epub/.mobi/.pptx), giữ lại {len(normalized)} cuốn PDF.", flush=True)
    return normalized


def sync_all_books(custom_input: Optional[str] = None) -> List[Dict[str, Any]]:
    cfg = load_config()
    folder_name = cfg.get("drive_folder_name", "Sách quý PTBT_THAY TUAN TU TE TU TAM")
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    source_mode = "google_drive_api"
    raw_items = fetch_all_from_drive_api(folder_name, "1Z7esKlHsyxbWQ_rixgcaeiP2uRp9rG7h")

    if raw_items is None:
        raw_items = fetch_from_drive_desktop(folder_name)
        source_mode = "google_drive_desktop_G"

    if raw_items is None:
        raw_items, source_mode = load_from_json_sources(custom_input)

    books = normalize_drive_books(raw_items, folder_name)

    payload = {
        "project_name": cfg.get("project_name", "Tủ Sách Tinh Hoa - Phạm Hoàng"),
        "source_folder_name": folder_name,
        "sync_source": source_mode,
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "total_books": len(books),
        "books": books,
    }

    OUTPUT_RAW_JSON.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[OK] Đã đồng bộ & chuẩn hóa {len(books)} cuốn sách PDF vào {OUTPUT_RAW_JSON} (nguồn: {source_mode}).", flush=True)
    return books


def main() -> None:
    parser = argparse.ArgumentParser(description="Quét đệ quy 100% sách PDF từ Google Drive")
    parser.add_argument("--input", "-i", default=None, help="Đường dẫn tới file JSON xuất từ Drive/Apps Script")
    args = parser.parse_args()
    sync_all_books(custom_input=args.input)


if __name__ == "__main__":
    main()
