#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 3.5: Tự động liên kết PDF cục bộ & chuyển đổi sang Sách Lật 3D (Flipbook).
- Quét thư mục D:\\Projects\\TuSach_TinhHoa\\pdfs\\ (và tự động nhận diện PDF khớp tên trong Downloads/temp_pdfs)
  để gắn trực tiếp vào trường local_pdf / has_local_pdf cho trình đọc Sách Lật 3D (PDF.js + StPageFlip) trên index.html.
- Nếu người dùng cấu hình HEYZINE_API_KEY hoặc HEYZINE_CLIENT_ID trong .env, tự động chuyển đổi PDF công khai
  qua Heyzine API và lưu flipbook_url vào data/books_library.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests
from dotenv import load_dotenv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
PDFS_DIR = BASE_DIR / "pdfs"
TEMP_PDFS_DIR = BASE_DIR / "temp_pdfs"


def slugify_vi(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", text)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", without_marks).strip("-")


def find_matching_pdf_in_folders(slug: str, search_dirs: List[Path]) -> Optional[Path]:
    for folder in search_dirs:
        if not folder.exists():
            continue
        direct = folder / f"{slug}.pdf"
        if direct.exists() and direct.stat().st_size > 1024:
            return direct
        for pdf_file in folder.glob("*.pdf"):
            if pdf_file.stat().st_size <= 1024:
                continue
            cand_slug = slugify_vi(pdf_file.stem)
            if slug in cand_slug or cand_slug in slug:
                return pdf_file
    return None


def convert_via_heyzine_rest(pdf_url: str, api_key: str, title: str) -> Optional[str]:
    """Chuyển đổi PDF trực tuyến sang Heyzine 3D Flipbook bằng REST API."""
    try:
        resp = requests.post(
            "https://heyzine.com/api1/rest",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "pdf": pdf_url,
                "title": title,
                "fullscreen": True,
                "download": False,
            },
            timeout=45,
        )
        if resp.status_code == 200:
            data = resp.json()
            url = data.get("url") or data.get("flipbook_url")
            if url:
                return str(url).strip()
        print(f"  [WARN] Heyzine REST API trả về HTTP {resp.status_code}: {resp.text[:160]}")
    except Exception as exc:
        print(f"  [WARN] Không thể gọi Heyzine REST API: {exc}")
    return None


def build_heyzine_link_api(pdf_url: str, client_id: str, title: str) -> str:
    return (
        f"https://heyzine.com/api1?pdf={quote(pdf_url, safe='')}"
        f"&k={quote(client_id, safe='')}"
        f"&t={quote(title, safe='')}&fs=1&d=0"
    )


def convert_books_to_flipbooks(scan_downloads: bool = True) -> Dict[str, int]:
    load_dotenv(ENV_PATH)
    PDFS_DIR.mkdir(parents=True, exist_ok=True)

    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {LIBRARY_JSON_PATH}")

    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books: List[Dict[str, Any]] = payload.get("books", []) if isinstance(payload, dict) else payload

    heyzine_api_key = (os.getenv("HEYZINE_API_KEY") or "").strip()
    heyzine_client_id = (os.getenv("HEYZINE_CLIENT_ID") or "").strip()

    extra_dirs = [TEMP_PDFS_DIR]
    if scan_downloads:
        extra_dirs.append(Path.home() / "Downloads")

    local_ready = 0
    heyzine_ready = 0

    for book in books:
        slug = (book.get("slug") or "").strip()
        if not slug:
            continue

        target_pdf = PDFS_DIR / f"{slug}.pdf"
        if not target_pdf.exists() or target_pdf.stat().st_size <= 1024:
            matched = find_matching_pdf_in_folders(slug, extra_dirs)
            if matched and matched.resolve() != target_pdf.resolve():
                shutil.copy2(matched, target_pdf)
                print(f"[PDF->3D] Đã liên kết file PDF gốc cho '{book.get('title', slug)}': {target_pdf.name}")

        if target_pdf.exists() and target_pdf.stat().st_size > 1024:
            book["local_pdf"] = f"pdfs/{slug}.pdf"
            book["has_local_pdf"] = True
            book["local_pdf_size_mb"] = round(target_pdf.stat().st_size / (1024 * 1024), 2)
            local_ready += 1
        else:
            book["local_pdf"] = ""
            book["has_local_pdf"] = False

        # Tùy chọn nâng cao: tự động chuyển đổi Heyzine nếu có API Key / Client ID và có drive_id công khai
        existing_fb = (book.get("flipbook_url") or "").strip()
        drive_id = (book.get("drive_id") or "").strip()
        if not existing_fb and drive_id and not drive_id.startswith("sample-"):
            direct_drive_pdf = f"https://drive.google.com/uc?export=download&id={drive_id}"
            if heyzine_api_key and heyzine_api_key != "your_heyzine_api_key":
                fb_url = convert_via_heyzine_rest(direct_drive_pdf, heyzine_api_key, book.get("title", slug))
                if fb_url:
                    book["flipbook_url"] = fb_url
                    existing_fb = fb_url
            elif heyzine_client_id and heyzine_client_id != "your_heyzine_client_id":
                fb_url = build_heyzine_link_api(direct_drive_pdf, heyzine_client_id, book.get("title", slug))
                book["flipbook_url"] = fb_url
                existing_fb = fb_url

        if existing_fb:
            heyzine_ready += 1

        book["flipbook_3d_ready"] = True

    if isinstance(payload, dict):
        payload["books"] = books
        payload["updated_at"] = datetime.now(timezone.utc).isoformat()
    else:
        payload = {"books": books}

    LIBRARY_JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"[OK] Chuẩn bị Sách Lật 3D hoàn tất: {len(books)} cuốn sẵn sàng chế độ 3D "
        f"({local_ready} cuốn có PDF gốc toàn văn | {heyzine_ready} cuốn có link Heyzine)."
    )
    return {"total": len(books), "local_pdf": local_ready, "heyzine": heyzine_ready}


def main() -> None:
    parser = argparse.ArgumentParser(description="Liên kết PDF & chuyển đổi Sách Lật 3D cho Tủ Sách Tinh Hoa")
    parser.add_argument("--no-downloads", action="store_true", help="Không quét thư mục Downloads")
    args = parser.parse_args()
    convert_books_to_flipbooks(scan_downloads=not args.no_downloads)


if __name__ == "__main__":
    main()
