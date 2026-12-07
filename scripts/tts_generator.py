#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 3: Tạo giọng đọc tiếng Việt tự nhiên (.mp3) bằng Microsoft Edge Neural TTS (edge-tts).
- Giọng mặc định: vi-VN-HoaiMyNeural (Nữ truyền cảm).
- Hỗ trợ chuyển sang giọng Nam: vi-VN-NamMinhNeural (--voice male hoặc --voice vi-VN-NamMinhNeural).
- Cơ chế tự phục hồi 2 tầng: ưu tiên Edge-TTS Neural; nếu máy chủ Microsoft tạm giới hạn kết nối (mã 1006),
  tự động chuyển sang bộ tổng hợp dự phòng tiếng Việt (gTTS) để đảm bảo luôn xuất ra file MP3 hợp lệ.
- Lưu file tại D:\\Projects\\TuSach_TinhHoa\\audio\\<slug>.mp3 (tên file không dấu thân thiện URL).
- Tự động bỏ qua các cuốn sách đã có file MP3 hợp lệ (> 1 KB) trừ khi truyền --force.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import edge_tts
from dotenv import load_dotenv

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
ENV_PATH = BASE_DIR / ".env"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
AUDIO_DIR = BASE_DIR / "audio"

VOICE_ALIASES = {
    "female": "vi-VN-HoaiMyNeural",
    "nu": "vi-VN-HoaiMyNeural",
    "hoaimy": "vi-VN-HoaiMyNeural",
    "vi-vn-hoaimyneural": "vi-VN-HoaiMyNeural",
    "male": "vi-VN-NamMinhNeural",
    "nam": "vi-VN-NamMinhNeural",
    "namminh": "vi-VN-NamMinhNeural",
    "vi-vn-namminhneural": "vi-VN-NamMinhNeural",
}


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "default_tts_voice": "vi-VN-HoaiMyNeural",
        "tts_voice_female": "vi-VN-HoaiMyNeural",
        "tts_voice_male": "vi-VN-NamMinhNeural",
    }


def resolve_voice(voice_arg: Optional[str], cfg: Dict[str, Any]) -> str:
    candidate = (
        voice_arg
        or os.getenv("TTS_VOICE")
        or cfg.get("default_tts_voice")
        or cfg.get("tts_voice_female")
        or "vi-VN-HoaiMyNeural"
    ).strip()
    return VOICE_ALIASES.get(candidate.lower(), candidate)


def clean_text_for_tts(text: str) -> str:
    cleaned = re.sub(r"[*#_`~>]+", " ", text or "")
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def compose_narration_text(book: Dict[str, Any]) -> str:
    card = book.get("knowledge_card") or {}
    script = clean_text_for_tts(card.get("audio_script", ""))
    if script:
        return script

    title = book.get("title", "Sách tinh hoa")
    author = book.get("author", "")
    core = card.get("core_message", "")
    pillars = ". ".join(card.get("key_pillars", []))
    actions = ". ".join(card.get("immediate_actions", []))
    fallback = (
        f"Tóm tắt cuốn sách {title} của tác giả {author}. "
        f"Thông điệp cốt lõi: {core}. Các luận điểm chính: {pillars}. "
        f"Ba hành động áp dụng ngay: {actions}."
    )
    return clean_text_for_tts(fallback)


def synthesize_fallback_gtts(text: str, temp_path: Path) -> int:
    from gtts import gTTS

    tts = gTTS(text=text, lang="vi", slow=False)
    tts.save(str(temp_path))
    return temp_path.stat().st_size if temp_path.exists() else 0


async def synthesize_single_book(
    text: str,
    output_mp3: Path,
    voice: str,
    rate: str = "+0%",
    edge_retries: int = 2,
) -> Tuple[int, str]:
    temp_path = output_mp3.with_suffix(".mp3.part")
    temp_path.unlink(missing_ok=True)

    # Tầng 1: Ưu tiên giọng đọc Neural cao cấp của Microsoft Edge-TTS
    for attempt in range(1, edge_retries + 1):
        try:
            temp_path.unlink(missing_ok=True)
            comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
            await asyncio.wait_for(comm.save(str(temp_path)), timeout=40)
            size = temp_path.stat().st_size if temp_path.exists() else 0
            if size > 1024:
                output_mp3.unlink(missing_ok=True)
                temp_path.replace(output_mp3)
                return size, voice
            raise RuntimeError(f"Dung lượng MP3 quá nhỏ ({size} bytes)")
        except Exception as exc:
            temp_path.unlink(missing_ok=True)
            msg = str(exc) or exc.__class__.__name__
            print(f"  [Edge-TTS thử {attempt}/{edge_retries}] {msg}", flush=True)
            if attempt < edge_retries:
                await asyncio.sleep(2 * attempt)

    # Tầng 2: Tự động chuyển sang bộ giọng tiếng Việt dự phòng (gTTS) khi Edge-TTS tạm giới hạn IP (1006)
    print("  [FALLBACK] Máy chủ Edge-TTS đang bận, tự động chuyển sang bộ giọng tiếng Việt dự phòng...", flush=True)
    size = await asyncio.to_thread(synthesize_fallback_gtts, text, temp_path)
    if size <= 1024:
        temp_path.unlink(missing_ok=True)
        raise RuntimeError("Bộ tổng hợp dự phòng không xuất được file MP3 hợp lệ.")
    output_mp3.unlink(missing_ok=True)
    temp_path.replace(output_mp3)
    return size, "vi-VN-Standard (gTTS)"


async def generate_all_audio(
    voice_arg: Optional[str] = None,
    rate: str = "+0%",
    force: bool = False,
    slug_filter: Optional[str] = None,
    limit: Optional[int] = None,
) -> Dict[str, int]:
    load_dotenv(ENV_PATH)
    cfg = load_config()
    voice = resolve_voice(voice_arg, cfg)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    # Dọn các file tạm .part bị gián đoạn trước đó
    for stale in AUDIO_DIR.glob("*.part"):
        stale.unlink(missing_ok=True)

    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {LIBRARY_JSON_PATH}. Hãy chạy sync_drive.py và ai_summarizer.py trước.")

    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books: List[Dict[str, Any]] = payload.get("books", []) if isinstance(payload, dict) else payload

    created_count = 0
    skipped_count = 0
    failed_count = 0

    print(f"[INFO] Bắt đầu kiểm tra & tạo giọng đọc tiếng Việt (Giọng ưu tiên: {voice})...", flush=True)

    for book in books:
        slug = (book.get("slug") or "").strip()
        if not slug:
            continue
        if slug_filter and slug != slug_filter:
            continue

        mp3_path = AUDIO_DIR / f"{slug}.mp3"
        rel_audio_path = f"audio/{slug}.mp3"

        # Tự động bỏ qua cuốn đã có file MP3 hợp lệ (> 1 KB)
        if not force and mp3_path.exists() and mp3_path.stat().st_size > 1024:
            size_kb = round(mp3_path.stat().st_size / 1024, 1)
            book["audio_file"] = rel_audio_path
            book["has_audio"] = True
            book["audio_voice"] = book.get("audio_voice") or voice
            book["audio_size_kb"] = size_kb
            skipped_count += 1
            continue

        if limit is not None and created_count >= limit:
            book["has_audio"] = mp3_path.exists() and mp3_path.stat().st_size > 1024
            continue

        narration = compose_narration_text(book)
        if not narration:
            print(f"[WARN] Sách '{book.get('title', slug)}' chưa có kịch bản đọc, bỏ qua.", flush=True)
            book["has_audio"] = False
            continue

        print(f"[TTS] Đang tạo MP3 cho: {book.get('title', slug)} -> {mp3_path.name} ...", flush=True)
        try:
            size_bytes, used_voice = await synthesize_single_book(
                text=narration,
                output_mp3=mp3_path,
                voice=voice,
                rate=rate,
            )
            size_kb = round(size_bytes / 1024, 1)
            book["audio_file"] = rel_audio_path
            book["has_audio"] = True
            book["audio_voice"] = used_voice
            book["audio_size_kb"] = size_kb
            created_count += 1
            print(f"  [OK] Đã tạo {mp3_path.name} ({size_kb} KB | {used_voice})", flush=True)
        except Exception as exc:
            print(f"  [ERROR] Không tạo được MP3 cho '{slug}': {exc}", flush=True)
            book["has_audio"] = False
            failed_count += 1

    if isinstance(payload, dict):
        payload["books"] = books
    else:
        payload = {"books": books}

    LIBRARY_JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        f"[OK] Hoàn tất TTS: Tạo mới {created_count} file | Bỏ qua (đã có): {skipped_count} file | Lỗi: {failed_count}",
        flush=True,
    )
    return {"created": created_count, "skipped": skipped_count, "failed": failed_count}


def main() -> None:
    parser = argparse.ArgumentParser(description="Tạo giọng đọc MP3 tiếng Việt bằng edge-tts")
    parser.add_argument(
        "--voice",
        "-v",
        default=None,
        help="Giọng đọc: 'female' (vi-VN-HoaiMyNeural) hoặc 'male' (vi-VN-NamMinhNeural)",
    )
    parser.add_argument("--rate", default="+0%", help="Tốc độ đọc mặc định (ví dụ: +0%%, +5%%, -5%%)")
    parser.add_argument("--slug", default=None, help="Chỉ tạo MP3 cho 1 cuốn sách theo slug")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số file MP3 tạo mới trong lần chạy này")
    parser.add_argument("--force", action="store_true", help="Tạo lại file MP3 kể cả khi đã tồn tại")
    args = parser.parse_args()

    asyncio.run(
        generate_all_audio(
            voice_arg=args.voice,
            rate=args.rate,
            force=args.force,
            slug_filter=args.slug,
            limit=args.limit,
        )
    )


if __name__ == "__main__":
    main()
