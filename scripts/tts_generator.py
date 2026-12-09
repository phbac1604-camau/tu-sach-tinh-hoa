#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 3 (Đồng bộ DUY NHẤT 1 GIỌNG ĐỌC cho toàn bộ kho sách):
- Tạo file .mp3 cho toàn bộ 100% sách trong data/books_library.json.
- Đảm bảo tính nhất quán tuyệt đối: mọi cuốn sách đều phải dùng CÙNG MỘT giọng đọc
  (nếu phát hiện file MP3 cũ được tạo bởi giọng khác, tự động tạo lại cho đồng nhất).
- Hỗ trợ 2 bộ giọng chuẩn đồng bộ toàn kho:
  + `google` (`vi-VN-Google-Standard` qua gTTS): tốc độ cao, ổn định tuyệt đối cho hàng trăm cuốn sách.
  + `vi-VN-HoaiMyNeural` / `vi-VN-NamMinhNeural` (qua edge-tts): giọng Neural Microsoft (dễ bị giới hạn IP nếu chạy >40 file liên tục).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
    "google": "vi-VN-Google-Standard",
    "gtts": "vi-VN-Google-Standard",
    "vi-vn-google-standard": "vi-VN-Google-Standard",
    "female": "vi-VN-HoaiMyNeural",
    "hoaimy": "vi-VN-HoaiMyNeural",
    "vi-vn-hoaimyneural": "vi-VN-HoaiMyNeural",
    "male": "vi-VN-NamMinhNeural",
    "namminh": "vi-VN-NamMinhNeural",
    "vi-vn-namminhneural": "vi-VN-NamMinhNeural",
}


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {"default_tts_voice": "vi-VN-Google-Standard"}


def resolve_voice(voice_arg: Optional[str], cfg: Dict[str, Any]) -> str:
    candidate = (
        voice_arg
        or os.getenv("TTS_VOICE")
        or cfg.get("default_tts_voice")
        or "vi-VN-Google-Standard"
    ).strip()
    return VOICE_ALIASES.get(candidate.lower(), candidate)


def clean_text_for_tts(text: str) -> str:
    cleaned = re.sub(r"[*#_`~>]+", " ", text or "")
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def compose_narration_text(book: Dict[str, Any]) -> str:
    card = book.get("knowledge_card") or {}
    script = clean_text_for_tts(book.get("audio_script") or card.get("audio_script") or "")
    if script:
        return script

    title = book.get("title", "Sách tinh hoa")
    author = book.get("author", "")
    core = book.get("core_message") or card.get("core_message", "")
    pillars = ". ".join(book.get("key_points") or card.get("key_pillars", []))
    actions = ". ".join(book.get("action_steps") or card.get("immediate_actions", []))
    fallback = (
        f"Tóm tắt cuốn sách {title} của tác giả {author}. "
        f"Thông điệp cốt lõi: {core}. Các luận điểm chính: {pillars}. "
        f"Ba hành động áp dụng ngay: {actions}."
    )
    return clean_text_for_tts(fallback)


def save_library_checkpoint(payload: Any, books: List[Dict[str, Any]]) -> None:
    if isinstance(payload, dict):
        payload["books"] = books
        out = payload
    else:
        out = {"books": books}
    LIBRARY_JSON_PATH.write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def synthesize_gtts_single(text: str, output_mp3: Path, max_retries: int = 5) -> int:
    from gtts import gTTS

    temp_path = output_mp3.with_suffix(".mp3.part")
    last_err: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            temp_path.unlink(missing_ok=True)
            tts = gTTS(text=text, lang="vi", tld="com", slow=False)
            tts.save(str(temp_path))
            size = temp_path.stat().st_size if temp_path.exists() else 0
            if size > 1024:
                output_mp3.unlink(missing_ok=True)
                temp_path.replace(output_mp3)
                return size
            raise RuntimeError(f"MP3 quá nhỏ ({size} bytes)")
        except Exception as exc:
            last_err = exc
            temp_path.unlink(missing_ok=True)
            wait_sec = 12 * attempt if "429" in str(exc) else 2.5 * attempt
            time.sleep(wait_sec)
    raise RuntimeError(f"gTTS lỗi sau {max_retries} lần thử: {last_err}")


def _split_tts_chunks(text: str, max_chars: int = 1400) -> List[str]:
    clean = (text or "").strip()
    if len(clean) <= max_chars:
        return [clean] if clean else []
    sentences = re.split(r"(?<=[.!?…])\s+", clean)
    chunks: List[str] = []
    cur = ""
    for sent in sentences:
        if not sent:
            continue
        if len(cur) + len(sent) + 1 <= max_chars:
            cur = f"{cur} {sent}".strip() if cur else sent
        else:
            if cur:
                chunks.append(cur)
            cur = sent
    if cur:
        chunks.append(cur)
    return chunks


async def synthesize_edge_single(text: str, output_mp3: Path, voice: str, rate: str = "+0%", max_retries: int = 5) -> int:
    import edge_tts

    temp_path = output_mp3.with_suffix(".mp3.part")
    chunks = _split_tts_chunks(text, max_chars=1400)
    last_err: str = ""
    for attempt in range(1, max_retries + 1):
        try:
            temp_path.unlink(missing_ok=True)
            with temp_path.open("wb") as fh:
                for chunk_text in chunks:
                    comm = edge_tts.Communicate(text=chunk_text, voice=voice, rate=rate)

                    async def _stream_chunk() -> None:
                        async for msg in comm.stream():
                            if msg.get("type") == "audio":
                                fh.write(msg["data"])

                    await asyncio.wait_for(_stream_chunk(), timeout=90)
            size = temp_path.stat().st_size if temp_path.exists() else 0
            if size > 1024:
                output_mp3.unlink(missing_ok=True)
                temp_path.replace(output_mp3)
                return size
            raise RuntimeError(f"MP3 quá nhỏ ({size} bytes)")
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
            temp_path.unlink(missing_ok=True)
            await asyncio.sleep(2.0 * attempt)
    raise RuntimeError(f"Edge-TTS lỗi sau {max_retries} lần thử: {last_err}")


def run_gtts_batch(
    payload: Any,
    books: List[Dict[str, Any]],
    pending: List[Tuple[Dict[str, Any], Path, str, str]],
    voice: str,
    concurrency: int = 6,
) -> Tuple[int, int]:
    created = 0
    failed = 0

    def _task(item: Tuple[Dict[str, Any], Path, str, str]) -> Tuple[Dict[str, Any], Path, str, int]:
        book, mp3_path, rel_path, narration = item
        size = synthesize_gtts_single(narration, mp3_path)
        time.sleep(1.2)
        return book, mp3_path, rel_path, size

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {pool.submit(_task, it): it for it in pending}
        for idx, fut in enumerate(as_completed(futures), start=1):
            book, mp3_path, rel_path, _ = futures[fut]
            try:
                _, _, _, size_bytes = fut.result()
                size_kb = round(size_bytes / 1024, 1)
                book["audio_file"] = rel_path
                book["has_audio"] = True
                book["audio_voice"] = voice
                book["audio_size_kb"] = size_kb
                created += 1
                if idx % 10 == 0 or idx == len(pending):
                    print(f"  [{idx}/{len(pending)}] OK: {mp3_path.name} ({size_kb} KB | {voice})", flush=True)
                    save_library_checkpoint(payload, books)
            except Exception as exc:
                book["has_audio"] = False
                failed += 1
                print(f"  [ERROR] {book.get('slug')}: {exc}", flush=True)

    save_library_checkpoint(payload, books)
    return created, failed


async def run_edge_batch(
    payload: Any,
    books: List[Dict[str, Any]],
    pending: List[Tuple[Dict[str, Any], Path, str, str]],
    voice: str,
    rate: str,
    concurrency: int = 2,
) -> Tuple[int, int]:
    created = 0
    failed = 0
    consecutive_errors = 0
    sem = asyncio.Semaphore(max(1, concurrency))
    lock = asyncio.Lock()

    async def _worker(item: Tuple[Dict[str, Any], Path, str, str]) -> None:
        nonlocal created, failed, consecutive_errors
        book, mp3_path, rel_path, narration = item
        async with sem:
            if consecutive_errors >= 4:
                print("  [COOLDOWN] Tạm nghỉ 25s để tránh giới hạn kết nối Microsoft Edge-TTS...", flush=True)
                await asyncio.sleep(25)
                consecutive_errors = 0
            try:
                size_bytes = await synthesize_edge_single(narration, mp3_path, voice=voice, rate=rate)
                size_kb = round(size_bytes / 1024, 1)
                async with lock:
                    book["audio_file"] = rel_path
                    book["has_audio"] = True
                    book["audio_voice"] = voice
                    book["audio_size_kb"] = size_kb
                    created += 1
                    consecutive_errors = 0
                    print(f"  [{created + failed}/{len(pending)}] OK: {mp3_path.name} ({size_kb} KB | {voice})", flush=True)
                    if created % 5 == 0:
                        save_library_checkpoint(payload, books)
            except Exception as exc:
                async with lock:
                    book["has_audio"] = False
                    failed += 1
                    consecutive_errors += 1
                    print(f"  [ERROR] {book.get('slug')}: {exc}", flush=True)
            await asyncio.sleep(0.5)

    await asyncio.gather(*(_worker(it) for it in pending))
    save_library_checkpoint(payload, books)
    return created, failed


def generate_all_audio(
    voice_arg: Optional[str] = None,
    rate: str = "+0%",
    force: bool = False,
    slug_filter: Optional[str] = None,
    limit: Optional[int] = None,
    concurrency: int = 6,
) -> Dict[str, int]:
    load_dotenv(ENV_PATH)
    cfg = load_config()
    voice = resolve_voice(voice_arg, cfg)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    for stale in AUDIO_DIR.glob("*.part"):
        stale.unlink(missing_ok=True)

    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {LIBRARY_JSON_PATH}.")

    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books: List[Dict[str, Any]] = payload.get("books", []) if isinstance(payload, dict) else payload

    pending: List[Tuple[Dict[str, Any], Path, str, str]] = []
    skipped = 0

    for book in books:
        slug = (book.get("slug") or "").strip()
        if not slug or (slug_filter and slug != slug_filter):
            continue

        mp3_path = AUDIO_DIR / f"{slug}.mp3"
        rel_path = f"audio/{slug}.mp3"
        existing_voice = (book.get("audio_voice") or "").strip()
        has_valid = mp3_path.exists() and mp3_path.stat().st_size > 1024

        # Bắt buộc khớp đúng 1 giọng đọc thống nhất trên toàn bộ kho sách
        if not force and has_valid and existing_voice == voice:
            book["audio_file"] = rel_path
            book["has_audio"] = True
            book["audio_voice"] = voice
            book["audio_size_kb"] = round(mp3_path.stat().st_size / 1024, 1)
            skipped += 1
            continue

        if limit is not None and len(pending) >= limit:
            book["has_audio"] = has_valid
            continue

        narration = compose_narration_text(book)
        if not narration:
            book["has_audio"] = False
            continue
        pending.append((book, mp3_path, rel_path, narration))

    print(
        f"[TTS] Giọng đọc duy nhất áp dụng cho toàn bộ kho: {voice} | "
        f"Tổng: {len(books)} | Đã đúng giọng: {skipped} | Cần tạo/đồng bộ: {len(pending)}",
        flush=True,
    )

    created = 0
    failed = 0
    if pending:
        if voice == "vi-VN-Google-Standard":
            created, failed = run_gtts_batch(payload, books, pending, voice=voice, concurrency=concurrency)
        else:
            for pass_num in range(1, 4):
                c_pass, f_pass = asyncio.run(
                    run_edge_batch(payload, books, pending, voice=voice, rate=rate, concurrency=concurrency)
                )
                created += c_pass
                failed = f_pass
                if failed == 0 or limit is not None:
                    break
                # Lọc lại những cuốn chưa thành công cho lượt chạy bù
                pending = [
                    (b, AUDIO_DIR / f"{b['slug']}.mp3", f"audio/{b['slug']}.mp3", compose_narration_text(b))
                    for b in books
                    if b.get("slug") and (slug_filter is None or b.get("slug") == slug_filter)
                    and b.get("audio_voice") != voice
                    and compose_narration_text(b)
                ]
                if not pending:
                    failed = 0
                    break
                print(f"[TTS] Lượt chạy bù #{pass_num} cho {len(pending)} cuốn sau 20s...", flush=True)
                time.sleep(20)

    print(
        f"[DONE] Hoàn tất đồng bộ 1 giọng đọc ({voice}): Tạo/đồng bộ {created} | Giữ nguyên: {skipped} | Lỗi: {failed}",
        flush=True,
    )
    return {"created": created, "skipped": skipped, "failed": failed}


def main() -> None:
    parser = argparse.ArgumentParser(description="Đồng bộ MP3 duy nhất 1 giọng đọc cho toàn bộ kho sách")
    parser.add_argument("--voice", "-v", default=None, help="Giọng đọc thống nhất: 'google' (mặc định ổn định) hoặc 'vi-VN-HoaiMyNeural'")
    parser.add_argument("--rate", default="+0%", help="Tốc độ đọc (cho Edge-TTS)")
    parser.add_argument("--slug", default=None, help="Chỉ tạo cho 1 cuốn theo slug")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số file tạo mới")
    parser.add_argument("--concurrency", "-c", type=int, default=6, help="Số luồng song song")
    parser.add_argument("--force", "--force-rebuild", dest="force", action="store_true", help="Tạo lại toàn bộ (ghi đè file MP3 cũ)")
    args = parser.parse_args()

    generate_all_audio(
        voice_arg=args.voice,
        rate=args.rate,
        force=args.force,
        slug_filter=args.slug,
        limit=args.limit,
        concurrency=args.concurrency,
    )


if __name__ == "__main__":
    main()
