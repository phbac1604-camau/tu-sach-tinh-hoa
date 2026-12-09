#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module Sinh Sách Nói Theo Chương & Trộn Nhạc Nền Thiền Tự Động (Chapter TTS Engine):
- Sinh từng file chương audio_chapters/<slug>/chuong_01.mp3, chuong_02.mp3... bằng giọng chuẩn thống nhất (Edge-TTS).
- Tích hợp bgm_mixer.py vào cuối bước sinh mỗi chương:
  giọng đọc thô (file tạm) -> trộn nhạc nền thiền Intro & Outro 12% -> lưu chuong_XX.mp3 -> xóa file tạm.
- Hỗ trợ --remix-existing để trộn nhạc nền thiền 12% vào các chương chuong_XX.mp3 đã có trước đó
  mà không gọi lại TTS (chống trộn chồng 2 lần nhờ cờ bgm_mixed=True trong data/books_library.json).
- Dùng mutagen đo lại chính xác thời lượng từng chương (mm:ss) và tổng thời lượng cả sách (hh:mm:ss).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from bgm_mixer import (  # noqa: E402
    BGM_DIR,
    BgmMixConfig,
    ensure_default_bgm_tracks,
    format_hh_mm_ss,
    format_mm_ss,
    get_audio_duration_seconds,
    mix_chapter_bgm,
)

BASE_DIR = SCRIPT_DIR.parent
CONFIG_PATH = BASE_DIR / "config.json"
ENV_PATH = BASE_DIR / ".env"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {"default_tts_voice": "vi-VN-HoaiMyNeural"}


def clean_narration(text: str) -> str:
    cleaned = re.sub(r"[*#_`~>]+", " ", text or "")
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def load_library() -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {LIBRARY_JSON_PATH}")
    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    if isinstance(payload, dict):
        books = payload.get("books", [])
    else:
        books = list(payload)
        payload = {"books": books}
    return payload, books


def save_library(payload: Dict[str, Any], books: List[Dict[str, Any]]) -> None:
    payload["books"] = books
    payload["total_books"] = len(books)
    LIBRARY_JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def build_chapters_plan_for_book(book: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Xây dựng kịch bản các chương cho 1 cuốn sách từ dữ liệu phân tích hiện có trong books_library.json.
    Nếu book['chapters'] đã có sẵn, giữ nguyên trạng thái bgm_mixed / thời lượng đã trộn và bổ sung chương còn thiếu nếu cần.
    """
    slug = (book.get("slug") or "").strip()
    existing_by_fname: Dict[str, Dict[str, Any]] = {}
    existing = book.get("chapters")
    if isinstance(existing, list):
        for idx, ch in enumerate(existing, start=1):
            fname = ch.get("file_name") or f"chuong_{idx:02d}.mp3"
            existing_by_fname[fname] = ch

    card = book.get("knowledge_card") or {}
    title = (book.get("title") or slug).strip()
    author = (book.get("author") or "Tác giả").strip()

    hook = clean_narration(book.get("opening_hook_story") or card.get("opening_hook_story") or "")
    core = clean_narration(book.get("core_message") or card.get("core_message") or "")
    summary_lines = book.get("three_line_summary") or card.get("three_line_summary") or []
    summary_txt = clean_narration(" ".join(summary_lines) if isinstance(summary_lines, list) else (book.get("summary_short") or ""))

    breakdown = book.get("detailed_breakdown") or card.get("detailed_breakdown") or []
    pillars = book.get("key_points") or card.get("key_pillars") or []
    apps = book.get("practical_applications") or card.get("practical_applications") or []
    actions = book.get("action_steps") or card.get("immediate_actions") or []
    quotes = book.get("memorable_quotes") or card.get("memorable_quotes") or []
    full_script = clean_narration(book.get("audio_script") or card.get("audio_script") or "")

    # Chương 1: Mở đầu & Thông điệp cốt lõi
    ch1_parts = [f"Chương 1: Mở đầu và Thông điệp cốt lõi của cuốn sách {title}, tác giả {author}."]
    if hook:
        ch1_parts.append(hook)
    if core:
        ch1_parts.append(f"Thông điệp trọng tâm: {core}")
    if summary_txt:
        ch1_parts.append(summary_txt)
    if len(ch1_parts) == 1 and full_script:
        ch1_parts.append(full_script[:900])

    # Chương 2: Phân tích trụ cột nội dung
    ch2_parts = [f"Chương 2: Phân tích các trụ cột tư tưởng trong {title}."]
    if isinstance(breakdown, list) and breakdown:
        for idx, item in enumerate(breakdown, start=1):
            if isinstance(item, dict):
                cname = clean_narration(item.get("concept_name", ""))
                mech = clean_narration(item.get("mechanism", ""))
                ex = clean_narration(item.get("book_example", ""))
                ch2_parts.append(f"Trụ cột thứ {idx}, {cname}. {mech} {ex}")
    elif isinstance(pillars, list) and pillars:
        for idx, p in enumerate(pillars, start=1):
            ch2_parts.append(f"Luận điểm thứ {idx}: {clean_narration(str(p))}")
    elif full_script:
        ch2_parts.append(full_script)

    # Chương 3: Ứng dụng thực chiến & Tổng kết
    ch3_parts = [f"Chương 3: Thực hành ứng dụng {title} vào công việc và đời sống."]
    if isinstance(apps, list) and apps:
        for item in apps:
            if isinstance(item, dict):
                dom = clean_narration(item.get("domain", "Thực hành"))
                sit = clean_narration(item.get("situation", ""))
                tool = clean_narration(item.get("book_tool", ""))
                act = clean_narration(item.get("five_minute_action", ""))
                ch3_parts.append(f"Trong {dom}: khi gặp {sit}, hãy áp dụng {tool}. Hành động 5 phút: {act}")
    elif isinstance(actions, list) and actions:
        for idx, a in enumerate(actions, start=1):
            ch3_parts.append(f"Bước thực hành thứ {idx}: {clean_narration(str(a))}")
    if isinstance(quotes, list) and quotes:
        ch3_parts.append("Trích dẫn đáng nhớ: " + ". ".join(clean_narration(str(q)) for q in quotes[:2]))
    if full_script and len(ch3_parts) <= 2:
        ch3_parts.append(full_script[-900:])

    chapters_spec = [
        ("Chương 1: Mở đầu & Thông điệp cốt lõi", "chuong_01.mp3", " ".join(ch1_parts)),
        ("Chương 2: Các trụ cột kiến thức cốt lõi", "chuong_02.mp3", " ".join(ch2_parts)),
        ("Chương 3: Ứng dụng thực chiến & Tổng kết", "chuong_03.mp3", " ".join(ch3_parts)),
    ]

    result: List[Dict[str, Any]] = []
    for idx, (c_title, fname, script) in enumerate(chapters_spec, start=1):
        prev = existing_by_fname.get(fname)
        if prev:
            result.append({
                "chapter_number": int(prev.get("chapter_number") or idx),
                "title": prev.get("title") or c_title,
                "file_name": fname,
                "audio_file": prev.get("audio_file") or f"audio_chapters/{slug}/{fname}",
                "script": prev.get("script") or clean_narration(script),
                "duration_sec": float(prev.get("duration_sec") or 0.0),
                "duration": prev.get("duration") or "00:00",
                "bgm_mixed": bool(prev.get("bgm_mixed", False)),
                "bgm_file": prev.get("bgm_file") or "",
                "bgm_volume": float(prev.get("bgm_volume") or 0.12),
                "voice_duration_sec": prev.get("voice_duration_sec"),
                "voice": prev.get("voice") or "",
            })
        else:
            result.append({
                "chapter_number": idx,
                "title": c_title,
                "file_name": fname,
                "audio_file": f"audio_chapters/{slug}/{fname}",
                "script": clean_narration(script),
                "duration_sec": 0.0,
                "duration": "00:00",
                "bgm_mixed": False,
                "bgm_file": "",
                "bgm_volume": 0.12,
                "voice": "",
            })
    return result


def _split_tts_chunks(text: str, max_chars: int = 1400) -> List[str]:
    clean = clean_narration(text)
    if len(clean) <= max_chars:
        return [clean] if clean else []
    sentences = re.split(r"(?<=[.!?…])\s+", clean)
    chunks: List[str] = []
    cur = ""
    for s in sentences:
        if not s:
            continue
        if len(cur) + len(s) + 1 <= max_chars:
            cur = f"{cur} {s}".strip() if cur else s
        else:
            if cur:
                chunks.append(cur)
            cur = s
    if cur:
        chunks.append(cur)
    return chunks


async def synthesize_raw_voice_edge(text: str, raw_mp3_path: Path, voice: str = "vi-VN-HoaiMyNeural", max_retries: int = 4) -> float:
    import edge_tts

    chunks = _split_tts_chunks(text)
    if not chunks:
        raise ValueError("Nội dung chương rỗng, không thể tạo TTS.")

    raw_mp3_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = raw_mp3_path.with_suffix(".raw.part")
    last_err = ""
    for attempt in range(1, max_retries + 1):
        try:
            part_path.unlink(missing_ok=True)
            with part_path.open("wb") as fh:
                for ch in chunks:
                    comm = edge_tts.Communicate(text=ch, voice=voice, rate="+0%")

                    async def _stream() -> None:
                        async for msg in comm.stream():
                            if msg.get("type") == "audio":
                                fh.write(msg["data"])

                    await asyncio.wait_for(_stream(), timeout=90)

            if part_path.exists() and part_path.stat().st_size > 1024:
                part_path.replace(raw_mp3_path)
                return get_audio_duration_seconds(raw_mp3_path)
            raise RuntimeError("File TTS thô quá nhỏ hoặc rỗng.")
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            part_path.unlink(missing_ok=True)
            wait_sec = 12.0 * attempt if "ConnectionClosed" in type(exc).__name__ else 3.0 * attempt
            await asyncio.sleep(wait_sec)

    raise RuntimeError(f"Edge-TTS lỗi sau {max_retries} lần thử: {last_err}")


def refresh_book_audiobook_durations(books: List[Dict[str, Any]]) -> int:
    """
    Dùng mutagen đo lại chính xác thời lượng từng chương (mm:ss) trong audio_chapters\\
    và cập nhật tổng thời lượng (hh:mm:ss) cho mỗi cuốn sách trong books_library.json.
    """
    updated_books = 0
    for book in books:
        slug = (book.get("slug") or "").strip()
        if not slug:
            continue
        book_dir = AUDIO_CHAPTERS_DIR / slug
        chapters: List[Dict[str, Any]] = book.get("chapters") or []

        # Tự phát hiện file chuong_*.mp3 trên đĩa nếu chưa khai báo trong JSON
        if not chapters and book_dir.exists():
            found_files = sorted(book_dir.glob("chuong_*.mp3"))
            chapters = []
            for idx, fp in enumerate(found_files, start=1):
                chapters.append({
                    "chapter_number": idx,
                    "title": f"Chương {idx}",
                    "file_name": fp.name,
                    "audio_file": f"audio_chapters/{slug}/{fp.name}",
                    "bgm_mixed": False,
                    "bgm_volume": 0.12,
                })

        if not chapters:
            continue

        valid_chapters: List[Dict[str, Any]] = []
        total_sec = 0.0
        for idx, ch in enumerate(chapters, start=1):
            fname = ch.get("file_name") or f"chuong_{idx:02d}.mp3"
            mp3_path = book_dir / fname
            if not mp3_path.exists() or mp3_path.stat().st_size <= 1024:
                continue
            dur_sec = get_audio_duration_seconds(mp3_path)
            ch["chapter_number"] = int(ch.get("chapter_number") or idx)
            ch["file_name"] = fname
            ch["audio_file"] = f"audio_chapters/{slug}/{fname}"
            ch["duration_sec"] = round(dur_sec, 2)
            ch["duration"] = format_mm_ss(dur_sec)
            ch["size_kb"] = round(mp3_path.stat().st_size / 1024, 1)
            ch.setdefault("bgm_mixed", False)
            ch.setdefault("bgm_volume", 0.12)
            total_sec += dur_sec
            valid_chapters.append(ch)

        if valid_chapters:
            book["chapters"] = valid_chapters
            book["has_chapters"] = True
            book["chapter_count"] = len(valid_chapters)
            book["total_audio_duration_sec"] = round(total_sec, 2)
            book["total_audio_duration"] = format_hh_mm_ss(total_sec)
            book["bgm_mixed"] = all(bool(c.get("bgm_mixed")) for c in valid_chapters)
            updated_books += 1
        else:
            book["has_chapters"] = False
            book["chapter_count"] = 0
            book["total_audio_duration_sec"] = 0.0
            book["total_audio_duration"] = "00:00:00"

    return updated_books


async def generate_chapters_for_books(
    slugs: List[str],
    voice: str = "vi-VN-HoaiMyNeural",
    max_chapters: Optional[int] = None,
    skip_bgm: bool = False,
    overwrite: bool = False,
) -> Dict[str, int]:
    """
    Tạo sách nói theo từng chương:
    giọng đọc thô (file tạm) -> mix_chapter_bgm (Intro/Outro 12%) -> lưu chuong_XX.mp3 -> xóa file tạm.
    """
    ensure_default_bgm_tracks(BGM_DIR)
    payload, books = load_library()
    by_slug = {b.get("slug"): b for b in books if b.get("slug")}

    created = 0
    skipped = 0
    for slug in slugs:
        book = by_slug.get(slug)
        if not book:
            print(f"[WARN] Không tìm thấy slug: {slug}", flush=True)
            continue

        chapters = build_chapters_plan_for_book(book)
        if max_chapters is not None:
            chapters = chapters[:max_chapters]
        book["chapters"] = chapters
        book_dir = AUDIO_CHAPTERS_DIR / slug
        book_dir.mkdir(parents=True, exist_ok=True)

        for idx, ch in enumerate(chapters, start=1):
            out_mp3 = book_dir / ch["file_name"]
            if out_mp3.exists() and out_mp3.stat().st_size > 1024 and not overwrite:
                skipped += 1
                continue

            raw_tmp = out_mp3.with_suffix(".raw_voice.mp3")
            try:
                raw_sec = await synthesize_raw_voice_edge(ch["script"], raw_tmp, voice=voice)
                if skip_bgm:
                    raw_tmp.replace(out_mp3)
                    d_final = get_audio_duration_seconds(out_mp3)
                    ch["bgm_mixed"] = False
                    ch["bgm_file"] = ""
                    ch["duration_sec"] = round(d_final, 2)
                    ch["duration"] = format_mm_ss(d_final)
                    ch["voice_duration_sec"] = round(raw_sec, 2)
                else:
                    mix_res = mix_chapter_bgm(
                        raw_tmp,
                        out_mp3,
                        BgmMixConfig(bgm_dir=BGM_DIR, chapter_index=idx - 1),
                    )
                    ch["bgm_mixed"] = True
                    ch["bgm_file"] = mix_res["bgm_file"]
                    ch["bgm_volume"] = mix_res["bgm_volume"]
                    ch["voice_duration_sec"] = mix_res["voice_duration_sec"]
                    ch["duration_sec"] = mix_res["mixed_duration_sec"]
                    ch["duration"] = mix_res["duration_display"]
                ch["voice"] = voice
                ch["size_kb"] = round(out_mp3.stat().st_size / 1024, 1)
                created += 1
                print(
                    f"  [CH OK] {slug}/{ch['file_name']} | voice={raw_sec:.2f}s -> final={ch['duration_sec']}s "
                    f"({ch['duration']}) | BGM={'12% ' + ch['bgm_file'] if ch['bgm_mixed'] else 'RAW'}",
                    flush=True,
                )
            finally:
                raw_tmp.unlink(missing_ok=True)

        refresh_book_audiobook_durations([book])
        save_library(payload, books)

    return {"created": created, "skipped": skipped}


def remix_existing_chapters(
    slug_filter: Optional[str] = None,
    force_remix: bool = False,
) -> Dict[str, Any]:
    """
    Trộn lại nhạc nền thiền 12% vào các file chuong_XX.mp3 đã có trong audio_chapters\\
    mà không gọi lại TTS (bỏ qua file đã có bgm_mixed=True để tránh trộn chồng 2 lần).
    """
    ensure_default_bgm_tracks(BGM_DIR)
    payload, books = load_library()
    by_slug = {b.get("slug"): b for b in books if b.get("slug")}

    # Đảm bảo phát hiện cả thư mục trên đĩa nếu book chưa có entry chapters
    if AUDIO_CHAPTERS_DIR.exists():
        for book_dir in sorted(AUDIO_CHAPTERS_DIR.iterdir()):
            if not book_dir.is_dir():
                continue
            slug = book_dir.name
            if slug_filter and slug != slug_filter:
                continue
            book = by_slug.get(slug)
            if book is None:
                continue
            if not book.get("chapters"):
                refresh_book_audiobook_durations([book])

    remixed = 0
    skipped = 0
    details: List[Dict[str, Any]] = []

    for book in books:
        slug = (book.get("slug") or "").strip()
        if not slug or (slug_filter and slug != slug_filter):
            continue
        chapters: List[Dict[str, Any]] = book.get("chapters") or []
        if not chapters:
            continue

        book_dir = AUDIO_CHAPTERS_DIR / slug
        for idx, ch in enumerate(chapters, start=1):
            fname = ch.get("file_name") or f"chuong_{idx:02d}.mp3"
            mp3_path = book_dir / fname
            if not mp3_path.exists() or mp3_path.stat().st_size <= 1024:
                continue

            if ch.get("bgm_mixed") and not force_remix:
                skipped += 1
                continue

            res = mix_chapter_bgm(
                mp3_path,
                mp3_path,
                BgmMixConfig(bgm_dir=BGM_DIR, chapter_index=idx - 1),
            )
            ch["bgm_mixed"] = True
            ch["bgm_file"] = res["bgm_file"]
            ch["bgm_volume"] = res["bgm_volume"]
            ch["voice_duration_sec"] = res["voice_duration_sec"]
            ch["duration_sec"] = res["mixed_duration_sec"]
            ch["duration"] = res["duration_display"]
            ch["size_kb"] = res["size_kb"]
            remixed += 1
            details.append({"slug": slug, "file": fname, **res})
            print(
                f"  [REMIX OK] {slug}/{fname}: {res['voice_duration_sec']:.2f}s -> {res['mixed_duration_sec']:.2f}s "
                f"(+{res['delta_sec']:.2f}s) | {res['bgm_file']} @ 12%",
                flush=True,
            )

    updated_books = refresh_book_audiobook_durations(books)
    save_library(payload, books)
    print(
        f"[REMIX DONE] Đã trộn mới: {remixed} chương | Bỏ qua (đã trộn sẵn): {skipped} chương | Cập nhật {updated_books} sách.",
        flush=True,
    )
    return {"remixed": remixed, "skipped": skipped, "updated_books": updated_books, "details": details}


def main() -> None:
    load_dotenv(ENV_PATH)
    cfg = load_config()
    default_voice = os.getenv("TTS_VOICE") or cfg.get("default_tts_voice") or "vi-VN-HoaiMyNeural"

    parser = argparse.ArgumentParser(description="Sinh sách nói theo chương + Trộn nhạc nền thiền 12%%")
    parser.add_argument("--remix-existing", action="store_true", help="Trộn BGM 12%% vào các chương đã có (không trộn chồng bgm_mixed=True)")
    parser.add_argument("--force-remix", action="store_true", help="Cưỡng bức trộn lại ngay cả khi đã đánh dấu bgm_mixed")
    parser.add_argument("--refresh-durations", action="store_true", help="Đo lại toàn bộ thời lượng bằng mutagen và cập nhật books_library.json")
    parser.add_argument("--slugs", nargs="*", default=None, help="Danh sách slug cần sinh chương mới")
    parser.add_argument("--max-chapters", type=int, default=None, help="Giới hạn số chương mỗi cuốn")
    parser.add_argument("--voice", default=default_voice, help="Giọng đọc thống nhất")
    parser.add_argument("--overwrite", action="store_true", help="Ghi đè file chương nếu đã tồn tại")
    args = parser.parse_args()

    if args.remix_existing:
        slug_filter = args.slugs[0] if args.slugs and len(args.slugs) == 1 else None
        remix_existing_chapters(slug_filter=slug_filter, force_remix=args.force_remix)
        return

    if args.refresh_durations:
        payload, books = load_library()
        cnt = refresh_book_audiobook_durations(books)
        save_library(payload, books)
        print(f"[DURATION] Đã cập nhật thời lượng mutagen cho {cnt} sách nói.", flush=True)
        return

    if args.slugs:
        res = asyncio.run(
            generate_chapters_for_books(
                slugs=args.slugs,
                voice=args.voice,
                max_chapters=args.max_chapters,
                overwrite=args.overwrite,
            )
        )
        print(f"[GEN DONE] Đã tạo {res['created']} chương | Bỏ qua {res['skipped']} chương.", flush=True)
        return

    # Mặc định chạy refresh + báo cáo trạng thái
    payload, books = load_library()
    cnt = refresh_book_audiobook_durations(books)
    save_library(payload, books)
    print(f"[STATUS] Đã kiểm tra thời lượng {cnt} cuốn có chương trong audio_chapters\\.", flush=True)


if __name__ == "__main__":
    main()
