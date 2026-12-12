#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quét trực tiếp thư mục audio_chapters/<book_id>/*.mp3, đối chiếu khớp 100% với data/books_library.json,
chuẩn hóa đồng thời 3 trường (audio_url, audio_file, mp3_path) = './audio_chapters/<book_id>/<file>.mp3',
đo lại chính xác thời lượng mm:ss từng tập và hh:mm:ss cả cuốn bằng mutagen.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

from mutagen.mp3 import MP3

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
CHAPTERS_DATA_DIR = BASE_DIR / "data" / "chapters"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"
AUDIO_DIR = BASE_DIR / "audio"
AUDIO_CLOUD_MAP_PATH = BASE_DIR / "data" / "audio_cloud_map.json"


def fmt_mm_ss(sec: float) -> str:
    total = max(0, int(round(sec)))
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"


def fmt_hh_mm_ss(sec: float) -> str:
    total = max(0, int(round(sec)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def measure_mp3(path: Path) -> Dict[str, Any]:
    info = MP3(str(path)).info
    dur_sec = round(float(getattr(info, "length", 0.0) or 0.0), 2)
    return {
        "duration_sec": dur_sec,
        "duration": fmt_mm_ss(dur_sec),
        "sample_rate": int(getattr(info, "sample_rate", 0) or 0),
        "channels": int(getattr(info, "channels", 0) or 0),
        "bitrate": int(getattr(info, "bitrate", 0) or 0),
        "size_kb": round(path.stat().st_size / 1024, 1),
    }


def _load_cloud_map() -> Dict[str, str]:
    if AUDIO_CLOUD_MAP_PATH.exists():
        try:
            raw = json.loads(AUDIO_CLOUD_MAP_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                return {str(k).lstrip("./").replace("\\", "/"): str(v) for k, v in raw.items()}
        except Exception:
            pass
    return {}


def _extract_ep_index(fname: str) -> int:
    m = re.search(r"(\d+)", fname)
    return int(m.group(1)) if m else 0


def sync_and_fix_audio_links() -> Dict[str, Any]:
    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {LIBRARY_JSON_PATH}")

    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books: List[Dict[str, Any]] = payload.get("books", []) if isinstance(payload, dict) else payload
    cloud_map = _load_cloud_map()

    # Quét sẵn mọi thư mục MP3 thực tế trong audio_chapters/
    disk_mp3_index: Dict[str, Dict[str, Path]] = {}
    if AUDIO_CHAPTERS_DIR.exists():
        for folder in AUDIO_CHAPTERS_DIR.iterdir():
            if not folder.is_dir():
                continue
            files_map: Dict[str, Path] = {}
            for mp3_f in sorted(folder.glob("*.mp3")):
                if mp3_f.is_file() and mp3_f.stat().st_size > 1024:
                    files_map[mp3_f.name] = mp3_f
            if files_map:
                disk_mp3_index[folder.name] = files_map

    total_mp3_matched = 0
    total_books_with_chapters = 0
    total_books_full_mp3 = 0

    for book in books:
        book_id = str(book.get("book_id") or book.get("drive_file_id") or "").strip()
        slug = str(book.get("slug") or "").strip()
        title = str(book.get("title") or slug).strip()

        folder_files = disk_mp3_index.get(book_id) or disk_mp3_index.get(slug) or {}
        actual_folder_key = book_id if book_id in disk_mp3_index else (slug if slug in disk_mp3_index else book_id)

        # Nạp thêm khung tập từ data/chapters/<book_id>.json nếu books_library chưa đầy đủ
        chapters: List[Dict[str, Any]] = list(book.get("chapters") or [])
        split_json = CHAPTERS_DATA_DIR / f"{book_id}.json"
        if not chapters and split_json.exists():
            try:
                sp = json.loads(split_json.read_text(encoding="utf-8-sig"))
                for idx, sc in enumerate(sp.get("episodes") or sp.get("chapters") or [], start=1):
                    ep_idx = int(sc.get("episode_index") or sc.get("chapter_index") or idx)
                    chapters.append({
                        "chapter_index": ep_idx,
                        "chapter_number": ep_idx,
                        "episode_index": ep_idx,
                        "title": sc.get("episode_title") or sc.get("title") or f"{title} - Tập {ep_idx}",
                        "episode_title": sc.get("episode_title") or sc.get("title") or f"{title} - Tập {ep_idx}",
                        "file_name": f"tap_{ep_idx:02d}.mp3",
                        "word_count": int(sc.get("word_count") or 0),
                        "char_count": int(sc.get("char_count") or len(sc.get("text_content") or "")),
                        "is_end": bool(sc.get("is_end", False)),
                        "text_preview": (sc.get("text_content") or "")[:500],
                    })
            except Exception:
                pass

        # Nếu vẫn chưa có danh sách chapters nhưng trên ổ cứng đã có sẵn file tap_XX.mp3
        if not chapters and folder_files:
            sorted_names = sorted(folder_files.keys(), key=_extract_ep_index)
            for idx, fname in enumerate(sorted_names, start=1):
                ep_num = _extract_ep_index(fname) or idx
                is_last = idx == len(sorted_names)
                ep_title = f"{title} - Tập {ep_num}" + (" (End)" if is_last else "")
                chapters.append({
                    "chapter_index": ep_num,
                    "chapter_number": ep_num,
                    "episode_index": ep_num,
                    "title": ep_title,
                    "episode_title": ep_title,
                    "file_name": fname,
                    "is_end": is_last,
                })

        # Đảm bảo bổ sung bất kỳ tap_XX.mp3 nào có trên đĩa nhưng chưa có trong chapters
        existing_indices = {
            int(c.get("chapter_index") or c.get("episode_index") or c.get("chapter_number") or 0)
            for c in chapters
        }
        for fname in sorted(folder_files.keys(), key=_extract_ep_index):
            ep_num = _extract_ep_index(fname)
            if ep_num and ep_num not in existing_indices:
                ep_title = f"{title} - Tập {ep_num}"
                chapters.append({
                    "chapter_index": ep_num,
                    "chapter_number": ep_num,
                    "episode_index": ep_num,
                    "title": ep_title,
                    "episode_title": ep_title,
                    "file_name": fname,
                })
                existing_indices.add(ep_num)

        chapters.sort(key=lambda c: int(c.get("chapter_index") or c.get("episode_index") or c.get("chapter_number") or 0))

        total_dur_sec = 0.0
        ready_cnt = 0
        for idx, ch in enumerate(chapters, start=1):
            c_idx = int(ch.get("chapter_index") or ch.get("episode_index") or ch.get("chapter_number") or idx)
            fname = str(ch.get("file_name") or f"tap_{c_idx:02d}.mp3").strip()
            mp3_path = folder_files.get(fname)
            if mp3_path is None:
                alt_name = f"tap_{c_idx:02d}.mp3"
                mp3_path = folder_files.get(alt_name)
                if mp3_path is not None:
                    fname = alt_name

            if mp3_path is not None and mp3_path.exists() and mp3_path.stat().st_size > 1024:
                rel_clean = f"audio_chapters/{actual_folder_key}/{fname}".replace("\\", "/")
                web_rel = f"./{rel_clean}"
                meta = measure_mp3(mp3_path)
                cloud_url = cloud_map.get(rel_clean) or cloud_map.get(web_rel) or str(ch.get("audio_cloud_url") or "")

                ch["file_name"] = fname
                ch["audio_url"] = web_rel
                ch["audio_file"] = web_rel
                ch["mp3_path"] = web_rel
                ch["audio_cloud_url"] = cloud_url
                ch["has_mp3"] = True
                ch["has_audio"] = True
                ch["status"] = "mp3_ready"
                ch["duration_sec"] = meta["duration_sec"]
                ch["duration"] = meta["duration"]
                ch["size_kb"] = meta["size_kb"]
                ch["sample_rate"] = meta["sample_rate"]
                if "bgm_mixed" not in ch:
                    ch["bgm_mixed"] = True
                total_dur_sec += meta["duration_sec"]
                ready_cnt += 1
                total_mp3_matched += 1
            else:
                rel_clean = f"audio_chapters/{actual_folder_key or book_id}/{fname}".replace("\\", "/")
                cloud_url = cloud_map.get(rel_clean) or str(ch.get("audio_cloud_url") or "")
                ch["audio_url"] = ""
                ch["audio_file"] = ""
                ch["mp3_path"] = ""
                ch["audio_cloud_url"] = cloud_url
                ch["has_mp3"] = bool(cloud_url)
                ch["has_audio"] = bool(cloud_url)
                if not cloud_url and ch.get("status") == "mp3_ready":
                    ch["status"] = "pending"

        # Xử lý sách có tập hoặc chỉ có MP3 tóm tắt legacy
        if chapters:
            total_books_with_chapters += 1
            if ready_cnt == len(chapters):
                total_books_full_mp3 += 1
            book["chapters"] = chapters
            book["episodes"] = chapters
            book["has_chapters"] = True
            book["chapter_count"] = len(chapters)
            book["mp3_chapters_count"] = ready_cnt
            book["mp3_ready_count"] = ready_cnt
            book["total_audio_duration_sec"] = round(total_dur_sec, 2)
            book["total_duration"] = fmt_hh_mm_ss(total_dur_sec)
            book["total_audio_duration"] = book["total_duration"]
            if ready_cnt > 0:
                book["has_audio"] = True
        else:
            legacy_mp3 = AUDIO_DIR / f"{slug}.mp3"
            if legacy_mp3.exists() and legacy_mp3.stat().st_size > 1024:
                meta = measure_mp3(legacy_mp3)
                web_rel = f"./audio/{slug}.mp3"
                book["audio_url"] = web_rel
                book["audio_file"] = web_rel
                book["mp3_path"] = web_rel
                book["has_audio"] = True
                book["has_mp3"] = True
                book["total_audio_duration_sec"] = meta["duration_sec"]
                book["total_duration"] = fmt_hh_mm_ss(meta["duration_sec"])
                book["total_audio_duration"] = book["total_duration"]

    if isinstance(payload, dict):
        payload["books"] = books
        out_data = payload
    else:
        out_data = {"books": books}

    LIBRARY_JSON_PATH.write_text(json.dumps(out_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        "total_books": len(books),
        "books_with_chapters": total_books_with_chapters,
        "books_full_mp3": total_books_full_mp3,
        "total_chapter_mp3_matched": total_mp3_matched,
    }
    print("[fix_audio_links] Hoàn tất:", json.dumps(summary, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    sync_and_fix_audio_links()
