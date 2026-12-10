#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module Sinh Giọng Đọc Sách Nói Theo Tập Chuẩn RadioSach (Chapter/Episode TTS Engine):
- Đọc mảng episodes[] từ D:\\Projects\\TuSach_TinhHoa\\data\\chapters\\<book_id>.json
  với tiêu đề chuẩn "<Tên Sách> - Tập 1", ..., "<Tên Sách> - Tập N (End)" (hoặc "Trọn Bộ (End)").
- Khóa cố định 1 hồ sơ giọng đọc duy nhất cho toàn bộ các tập của một cuốn sách:
  + Nhóm Tâm hồn & Lẽ sống / Tâm lý: "Hoài My" (vi-VN-HoaiMyNeural, rate="-4%", pitch="-2Hz")
  + Nhóm Kinh doanh / Tư duy / Kỹ năng: "Nam Minh" (vi-VN-NamMinhNeural, rate="+0%", pitch="-3Hz")
- Tổng hợp giọng đọc (ưu tiên Edge-TTS; tự động dự phòng gTTS đa luồng + FFmpeg định hình giọng nếu IP bị Microsoft giới hạn),
  sau đó trộn nhạc nền thiền 12% Intro & Outro (bgm_mixer.py) -> xuất MP3 chuẩn 64k mono lưu tại:
  D:\\Projects\\TuSach_TinhHoa\\audio_chapters\\<book_id>\\tap_01.mp3, tap_02.mp3...
- Dùng mutagen đo chính xác thời lượng thực tế từng tập (mm:ss) & tổng thời lượng cuốn sách (hh:mm:ss),
  lưu narrator_name, total_duration, chapters[] / episodes[] vào data\\books_library.json sau mỗi tập.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from mutagen.mp3 import MP3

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
    find_ffmpeg_executable,
    format_hh_mm_ss,
    format_mm_ss,
    get_audio_duration_seconds,
    mix_chapter_bgm,
)

BASE_DIR = SCRIPT_DIR.parent
CONFIG_PATH = BASE_DIR / "config.json"
ENV_PATH = BASE_DIR / ".env"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
CHAPTERS_DATA_DIR = BASE_DIR / "data" / "chapters"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"

VOICE_PROFILE_FEMALE = {
    "narrator_name": "Hoài My",
    "narrator_label": "Hoài My (Giọng Nữ truyền cảm)",
    "voice": "vi-VN-HoaiMyNeural",
    "rate": "-4%",
    "pitch": "-2Hz",
}

VOICE_PROFILE_MALE = {
    "narrator_name": "Nam Minh",
    "narrator_label": "Nam Minh (Giọng Nam trầm ấm)",
    "voice": "vi-VN-NamMinhNeural",
    "rate": "+0%",
    "pitch": "-3Hz",
}

_EDGE_THROTTLED_IN_RUN = False


def select_voice_profile_for_book(book: Dict[str, Any]) -> Dict[str, str]:
    cat = (book.get("category") or "").lower()
    if any(k in cat for k in ("tâm hồn", "lẽ sống", "tâm lý")):
        return dict(VOICE_PROFILE_FEMALE)
    return dict(VOICE_PROFILE_MALE)


def clean_narration(text: str) -> str:
    cleaned = re.sub(r"[*#_`~>]+", " ", text or "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return cleaned


def load_library() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {LIBRARY_JSON_PATH}")
    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books = payload.get("books", []) if isinstance(payload, dict) else list(payload)
    if not isinstance(payload, dict):
        payload = {"books": books}
    return payload, books


def save_library(payload: Dict[str, Any], books: List[Dict[str, Any]]) -> None:
    payload["books"] = books
    payload["total_books"] = len(books)
    LIBRARY_JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def build_episodes_plan_for_book(book: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Xây dựng danh sách tập chuẩn RadioSach:
    Ưu tiên episodes[] trong data/chapters/<book_id>.json; dự phòng '<Tên Sách> - Trọn Bộ (End)' nếu chưa tách PDF.
    """
    book_id = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
    book_title = (book.get("title") or book_id).strip()
    existing_by_fname: Dict[str, Dict[str, Any]] = {}
    for ch in book.get("chapters") or []:
        if isinstance(ch, dict) and ch.get("file_name"):
            existing_by_fname[ch["file_name"]] = ch

    split_json = CHAPTERS_DATA_DIR / f"{book_id}.json"
    if split_json.exists():
        data = json.loads(split_json.read_text(encoding="utf-8-sig"))
        eps = data.get("episodes") or []
        plan: List[Dict[str, Any]] = []
        for idx, ep in enumerate(eps, start=1):
            e_idx = int(ep.get("episode_index") or idx)
            e_title = ep.get("episode_title") or (
                f"{book_title} - Trọn Bộ (End)" if len(eps) == 1 else f"{book_title} - Tập {e_idx}{' (End)' if e_idx == len(eps) else ''}"
            )
            fname = ep.get("file_name") or f"tap_{e_idx:02d}.mp3"
            body = clean_narration(ep.get("text_content") or "")
            narration = f"{e_title}...\n\n{body}".strip() if body else e_title
            wc = int(ep.get("word_count") or len(body.split()))
            prev = existing_by_fname.get(fname, {})
            est_sec = float(ep.get("estimated_duration_sec") or round((wc / 145.0) * 60.0 + 7.0, 1))
            plan.append({
                "chapter_index": e_idx,
                "chapter_number": e_idx,
                "episode_index": e_idx,
                "title": e_title,
                "episode_title": e_title,
                "file_name": fname,
                "audio_file": f"audio_chapters/{book_id}/{fname}",
                "word_count": wc,
                "is_end": bool(ep.get("is_end", e_idx == len(eps))),
                "narration_text": narration,
                "text_preview": body[:2400],
                "duration_sec": float(prev.get("duration_sec") or est_sec),
                "duration": prev.get("duration") or format_mm_ss(est_sec),
                "has_audio": bool(prev.get("has_audio", False)),
                "bgm_mixed": bool(prev.get("bgm_mixed", False)),
                "bgm_file": prev.get("bgm_file") or "",
                "bgm_volume": float(prev.get("bgm_volume") or 0.12),
                "voice": prev.get("voice") or "",
                "size_kb": float(prev.get("size_kb") or 0.0),
            })
        if plan:
            return plan

    # Dự phòng 1 tập Trọn Bộ cho sách chưa tách PDF
    card = book.get("knowledge_card") or {}
    script = clean_narration(book.get("audio_script") or card.get("audio_script") or book.get("core_message") or book_title)
    ep_title = f"{book_title} - Trọn Bộ (End)"
    wc = len(script.split())
    est_sec = max(35.0, round((wc / 145.0) * 60.0 + 7.0, 1))
    return [{
        "chapter_index": 1,
        "chapter_number": 1,
        "episode_index": 1,
        "title": ep_title,
        "episode_title": ep_title,
        "file_name": "tap_01.mp3",
        "audio_file": f"audio_chapters/{book_id}/tap_01.mp3",
        "word_count": wc,
        "is_end": True,
        "narration_text": f"{ep_title}...\n\n{script}",
        "text_preview": script[:2400],
        "duration_sec": est_sec,
        "duration": format_mm_ss(est_sec),
        "has_audio": False,
        "bgm_mixed": False,
        "bgm_file": "",
        "bgm_volume": 0.12,
        "voice": "",
        "size_kb": 0.0,
    }]


def _split_tts_chunks(text: str, max_chars: int = 1000) -> List[str]:
    clean = clean_narration(text)
    if len(clean) <= max_chars:
        return [clean] if clean else []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", clean) if p.strip()]
    sentences: List[str] = []
    for p in paragraphs:
        sentences.extend(re.split(r"(?<=[.!?…])\s+", p))
    chunks: List[str] = []
    cur = ""
    for s in sentences:
        if not s:
            continue
        if len(s) > max_chars:
            for pt in re.split(r"(?<=[,;:])\s+", s):
                if len(cur) + len(pt) + 1 <= max_chars:
                    cur = f"{cur} {pt}".strip() if cur else pt
                else:
                    if cur:
                        chunks.append(cur)
                    cur = pt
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


async def synthesize_raw_voice_edge(
    text: str,
    raw_mp3_path: Path,
    voice: str,
    rate: str,
    pitch: str,
    max_retries: int = 2,
) -> float:
    global _EDGE_THROTTLED_IN_RUN
    if _EDGE_THROTTLED_IN_RUN:
        raise RuntimeError("Edge-TTS đã đánh dấu tạm giới hạn IP trong phiên chạy này")

    import edge_tts

    chunks = _split_tts_chunks(text, max_chars=1100)
    if not chunks:
        raise ValueError("Nội dung tập rỗng.")

    raw_mp3_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = raw_mp3_path.with_suffix(".raw.part")
    part_path.unlink(missing_ok=True)

    combined = bytearray()
    for c_idx, ch in enumerate(chunks, start=1):
        safe_ch = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", ch).strip()
        if not safe_ch:
            continue
        last_err = ""
        ok = False
        for attempt in range(1, max_retries + 1):
            buf = bytearray()
            try:
                comm = edge_tts.Communicate(text=safe_ch, voice=voice, rate=rate, pitch=pitch)

                async def _stream() -> None:
                    async for msg in comm.stream():
                        if msg.get("type") == "audio":
                            buf.extend(msg["data"])

                await asyncio.wait_for(_stream(), timeout=14)
                if len(buf) > 256:
                    combined.extend(buf)
                    ok = True
                    break
                last_err = "Dữ liệu Edge-TTS rỗng"
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
            await asyncio.sleep(1.0 * attempt)
        if not ok:
            if "ConnectionClosed" in last_err or "TimeoutError" in last_err:
                _EDGE_THROTTLED_IN_RUN = True
            raise RuntimeError(f"Edge-TTS lỗi đoạn {c_idx}/{len(chunks)}: {last_err}")
        if c_idx < len(chunks):
            await asyncio.sleep(0.45)

    part_path.write_bytes(bytes(combined))
    part_path.replace(raw_mp3_path)
    return get_audio_duration_seconds(raw_mp3_path)


def _synth_gtts_chunk(idx: int, chunk_text: str, tmp_dir: Path) -> Tuple[int, bytes]:
    from gtts import gTTS

    tmp_file = tmp_dir / f"_chunk_{idx:04d}.mp3"
    last_err: Optional[Exception] = None
    for attempt in range(1, 5):
        try:
            tts = gTTS(text=chunk_text, lang="vi", tld="com", slow=False)
            tts.save(str(tmp_file))
            data = tmp_file.read_bytes()
            tmp_file.unlink(missing_ok=True)
            if len(data) > 256:
                return idx, data
        except Exception as exc:
            last_err = exc
            tmp_file.unlink(missing_ok=True)
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"gTTS lỗi ở chunk {idx}: {last_err}")


def synthesize_raw_voice_gtts_shaped(
    text: str,
    raw_mp3_path: Path,
    profile: Dict[str, str],
) -> float:
    """Tổng hợp gTTS ổn định theo đúng thứ tự tập + FFmpeg định hình âm sắc Hoài My / Nam Minh."""
    chunks = _split_tts_chunks(text, max_chars=2200)
    if not chunks:
        raise ValueError("Nội dung tập rỗng.")

    raw_mp3_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = raw_mp3_path.parent / "_tmp_chunks"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    concat_part = raw_mp3_path.with_suffix(".gtts_raw.mp3")
    shaped_part = raw_mp3_path.with_suffix(".shaped.part.mp3")

    results: Dict[int, bytes] = {}
    valid_chunks = [
        (idx, re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", ch).strip())
        for idx, ch in enumerate(chunks, start=1)
    ]
    valid_chunks = [(i, c) for i, c in valid_chunks if c]

    def _run_one(item: Tuple[int, str]) -> Tuple[int, bytes]:
        res = _synth_gtts_chunk(item[0], item[1], tmp_dir)
        time.sleep(0.25)
        return res

    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = {pool.submit(_run_one, it): it[0] for it in valid_chunks}
        done_cnt = 0
        for fut in as_completed(futs):
            c_idx, data = fut.result()
            results[c_idx] = data
            done_cnt += 1
            if done_cnt % 5 == 0 or done_cnt == len(valid_chunks):
                print(f"    -> gTTS khối {done_cnt}/{len(valid_chunks)} OK", flush=True)

    shutil.rmtree(tmp_dir, ignore_errors=True)
    combined = bytearray()
    for idx in sorted(results.keys()):
        combined.extend(results[idx])

    if len(combined) <= 1024:
        raise RuntimeError("Dữ liệu gTTS tạo được quá nhỏ.")

    concat_part.write_bytes(bytes(combined))
    try:
        sr = MP3(str(concat_part)).info.sample_rate or 24000
    except Exception:
        sr = 24000

    if "NamMinh" in profile.get("voice", ""):
        pitch_factor = 0.86
        tempo_comp = 1.0 / pitch_factor
    else:
        pitch_factor = 0.985
        tempo_comp = 0.96 / pitch_factor

    ffmpeg_exe = find_ffmpeg_executable()
    af = f"asetrate={int(sr * pitch_factor)},aresample=44100,atempo={tempo_comp:.4f}"
    proc = subprocess.run(
        [
            ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(concat_part), "-af", af,
            "-ar", "44100", "-ac", "1", "-b:a", "64k", "-codec:a", "libmp3lame",
            str(shaped_part),
        ],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    concat_part.unlink(missing_ok=True)
    if proc.returncode != 0 or not shaped_part.exists() or shaped_part.stat().st_size < 1024:
        shaped_part.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg định hình giọng lỗi: {proc.stderr}")

    shaped_part.replace(raw_mp3_path)
    return get_audio_duration_seconds(raw_mp3_path)


def refresh_book_audiobook_durations(books: List[Dict[str, Any]]) -> int:
    """Dùng mutagen đo chính xác thời lượng tập MP3 (mm:ss) & tổng thời lượng cuốn sách (hh:mm:ss)."""
    updated_books = 0
    for book in books:
        book_id = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
        if not book_id:
            continue

        profile = select_voice_profile_for_book(book)
        split_json = CHAPTERS_DATA_DIR / f"{book_id}.json"
        book_dir = AUDIO_CHAPTERS_DIR / book_id
        has_split = split_json.exists()
        has_dir = book_dir.exists() and any(book_dir.glob("tap_*.mp3"))
        if not has_split and not has_dir and not book.get("chapters"):
            continue

        plan = build_episodes_plan_for_book(book)
        total_sec = 0.0
        mp3_ready = 0
        final_episodes: List[Dict[str, Any]] = []

        for ep in plan:
            fname = ep["file_name"]
            mp3_path = book_dir / fname
            if mp3_path.exists() and mp3_path.stat().st_size > 1024:
                dur_sec = get_audio_duration_seconds(mp3_path)
                ep["duration_sec"] = round(dur_sec, 2)
                ep["duration"] = format_mm_ss(dur_sec)
                ep["has_audio"] = True
                ep["size_kb"] = round(mp3_path.stat().st_size / 1024, 1)
                ep.setdefault("voice", profile["voice"])
                mp3_ready += 1
                total_sec += dur_sec
            else:
                ep["has_audio"] = False
                total_sec += float(ep.get("duration_sec") or 0.0)

            clean_entry = {k: v for k, v in ep.items() if k != "narration_text"}
            final_episodes.append(clean_entry)

        if has_split:
            try:
                sp_meta = json.loads(split_json.read_text(encoding="utf-8-sig"))
                if sp_meta.get("cover_image"):
                    book["cover_image"] = sp_meta["cover_image"]
            except Exception:
                pass

        if final_episodes:
            book["narrator_name"] = profile["narrator_name"]
            book["narrator_voice"] = profile["voice"]
            book["chapters"] = final_episodes
            book["episodes"] = final_episodes
            book["has_chapters"] = True
            book["chapter_count"] = len(final_episodes)
            book["mp3_chapters_count"] = mp3_ready
            book["total_audio_duration_sec"] = round(total_sec, 2)
            book["total_duration"] = format_hh_mm_ss(total_sec)
            book["total_audio_duration"] = book["total_duration"]
            book["bgm_mixed"] = mp3_ready > 0 and all(
                bool(e.get("bgm_mixed")) for e in final_episodes if e.get("has_audio")
            )
            updated_books += 1

    return updated_books


async def generate_episodes_for_books(
    book_ids: Optional[List[str]] = None,
    slugs: Optional[List[str]] = None,
    max_books: Optional[int] = None,
    max_episodes: Optional[int] = None,
    skip_bgm: bool = False,
    overwrite: bool = False,
) -> Dict[str, int]:
    ensure_default_bgm_tracks(BGM_DIR)
    payload, books = load_library()

    targets: List[Dict[str, Any]] = []
    for b in sorted(books, key=lambda x: x.get("order", 99999)):
        bid = (b.get("book_id") or b.get("drive_file_id") or b.get("slug") or "").strip()
        if not bid:
            continue
        if book_ids and bid not in book_ids:
            continue
        if slugs and b.get("slug") not in slugs:
            continue
        if not book_ids and not slugs and not (CHAPTERS_DATA_DIR / f"{bid}.json").exists():
            continue
        targets.append(b)
        if max_books is not None and len(targets) >= max_books:
            break

    print(f"[EPISODE_TTS] Xử lý {len(targets)} cuốn sách nói...", flush=True)
    created = 0
    skipped = 0
    failed = 0

    for b_idx, book in enumerate(targets, start=1):
        bid = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
        profile = select_voice_profile_for_book(book)
        plan = build_episodes_plan_for_book(book)
        if max_episodes is not None:
            plan = plan[:max_episodes]

        book_dir = AUDIO_CHAPTERS_DIR / bid
        book_dir.mkdir(parents=True, exist_ok=True)
        # Gỡ file chuong_*.mp3 cũ nếu chuyển sang hệ thống tap_*.mp3
        for old_ch in book_dir.glob("chuong_*.mp3"):
            old_ch.unlink(missing_ok=True)

        print(
            f"[{b_idx}/{len(targets)}] {book.get('title')} ({bid}) | Giọng: {profile['narrator_label']} | Xử lý {len(plan)} tập",
            flush=True,
        )
        book["narrator_name"] = profile["narrator_name"]
        book["narrator_voice"] = profile["voice"]
        existing_map = {c.get("file_name"): c for c in (book.get("chapters") or []) if isinstance(c, dict)}

        for ep in plan:
            fname = ep["file_name"]
            out_mp3 = book_dir / fname
            if out_mp3.exists() and out_mp3.stat().st_size > 1024 and not overwrite:
                prev = existing_map.get(fname, {})
                ep["bgm_mixed"] = bool(prev.get("bgm_mixed", ep.get("bgm_mixed", False)))
                ep["bgm_file"] = prev.get("bgm_file", ep.get("bgm_file", ""))
                ep["has_audio"] = True
                skipped += 1
                continue

            raw_tmp = out_mp3.with_suffix(".raw_voice.mp3")
            engine_used = "edge-tts"
            try:
                try:
                    await synthesize_raw_voice_edge(
                        ep["narration_text"],
                        raw_tmp,
                        voice=profile["voice"],
                        rate=profile["rate"],
                        pitch=profile["pitch"],
                    )
                except Exception as edge_exc:
                    if not _EDGE_THROTTLED_IN_RUN:
                        print(f"    [FALLBACK] Edge-TTS ({str(edge_exc)[:65]}) -> gTTS đa luồng + FFmpeg định hình giọng {profile['narrator_name']}", flush=True)
                    engine_used = "gtts+ffmpeg-shaped"
                    synthesize_raw_voice_gtts_shaped(ep["narration_text"], raw_tmp, profile)

                if skip_bgm:
                    raw_tmp.replace(out_mp3)
                    d_final = get_audio_duration_seconds(out_mp3)
                    ep["bgm_mixed"] = False
                    ep["bgm_file"] = ""
                    ep["duration_sec"] = round(d_final, 2)
                    ep["duration"] = format_mm_ss(d_final)
                else:
                    mix_res = mix_chapter_bgm(
                        raw_tmp,
                        out_mp3,
                        BgmMixConfig(
                            bgm_dir=BGM_DIR,
                            chapter_index=ep["episode_index"] - 1,
                            channels=1,
                            bitrate="64k",
                        ),
                    )
                    ep["bgm_mixed"] = True
                    ep["bgm_file"] = mix_res["bgm_file"]
                    ep["bgm_volume"] = mix_res["bgm_volume"]
                    ep["duration_sec"] = mix_res["mixed_duration_sec"]
                    ep["duration"] = mix_res["duration_display"]

                ep["has_audio"] = True
                ep["voice"] = profile["voice"]
                ep["tts_engine"] = engine_used
                ep["size_kb"] = round(out_mp3.stat().st_size / 1024, 1)
                created += 1
                print(
                    f"  [OK] {bid}/{fname} ({ep['title']}): {ep['duration']} | {ep['size_kb']} KB | {profile['narrator_name']} [{engine_used}] | BGM 12% {ep['bgm_file']}",
                    flush=True,
                )
            except Exception as exc:
                failed += 1
                print(f"  [ERROR] {bid}/{fname}: {exc}", flush=True)
            finally:
                raw_tmp.unlink(missing_ok=True)

            refresh_book_audiobook_durations([book])
            save_library(payload, books)

        refresh_book_audiobook_durations([book])
        save_library(payload, books)

    return {"created": created, "skipped": skipped, "failed": failed}


build_chapters_plan_for_book = build_episodes_plan_for_book
generate_chapters_for_books = generate_episodes_for_books


def remix_existing_chapters(book_id_filter: Optional[str] = None, force_remix: bool = False) -> Dict[str, Any]:
    ensure_default_bgm_tracks(BGM_DIR)
    payload, books = load_library()
    remixed = 0
    skipped = 0
    for book in books:
        bid = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
        if not bid or (book_id_filter and bid != book_id_filter):
            continue
        book_dir = AUDIO_CHAPTERS_DIR / bid
        if not book_dir.exists():
            continue
        refresh_book_audiobook_durations([book])
        for idx, ep in enumerate(book.get("chapters") or [], start=1):
            fname = ep.get("file_name") or f"tap_{idx:02d}.mp3"
            mp3_path = book_dir / fname
            if not mp3_path.exists() or mp3_path.stat().st_size <= 1024:
                continue
            if ep.get("bgm_mixed") and not force_remix:
                skipped += 1
                continue
            res = mix_chapter_bgm(mp3_path, mp3_path, BgmMixConfig(bgm_dir=BGM_DIR, chapter_index=idx - 1, channels=1, bitrate="64k"))
            ep["bgm_mixed"] = True
            ep["bgm_file"] = res["bgm_file"]
            ep["bgm_volume"] = res["bgm_volume"]
            ep["duration_sec"] = res["mixed_duration_sec"]
            ep["duration"] = res["duration_display"]
            ep["size_kb"] = res["size_kb"]
            remixed += 1
    updated = refresh_book_audiobook_durations(books)
    save_library(payload, books)
    return {"remixed": remixed, "skipped": skipped, "updated": updated}


def main() -> None:
    load_dotenv(ENV_PATH)
    parser = argparse.ArgumentParser(description="Sinh giọng đọc Sách Nói từng tập chuẩn RadioSach + BGM 12%%")
    parser.add_argument("--book-id", nargs="*", default=None, help="Danh sách book_id cần xử lý")
    parser.add_argument("--slug", "--slugs", nargs="*", default=None, help="Danh sách slug cần xử lý")
    parser.add_argument("--max-books", type=int, default=None, help="Giới hạn số cuốn xử lý")
    parser.add_argument("--max-episodes", "--max-chapters", dest="max_episodes", type=int, default=None, help="Giới hạn số tập mỗi cuốn")
    parser.add_argument("--overwrite", action="store_true", help="Ghi đè nếu tập đã có MP3")
    parser.add_argument("--skip-bgm", action="store_true", help="Bỏ qua trộn nhạc nền thiền")
    parser.add_argument("--remix-existing", action="store_true", help="Trộn BGM 12%% cho các tập chưa trộn")
    parser.add_argument("--refresh-durations", action="store_true", help="Đo lại toàn bộ thời lượng bằng mutagen")
    args = parser.parse_args()

    payload, books = load_library()
    if args.remix_existing:
        bid_f = args.book_id[0] if args.book_id and len(args.book_id) == 1 else None
        print(remix_existing_chapters(book_id_filter=bid_f), flush=True)
        return
    if args.refresh_durations:
        cnt = refresh_book_audiobook_durations(books)
        save_library(payload, books)
        print(f"[DURATION] Đã đồng bộ mutagen cho {cnt} cuốn.", flush=True)
        return

    res = asyncio.run(
        generate_episodes_for_books(
            book_ids=args.book_id,
            slugs=args.slug,
            max_books=args.max_books,
            max_episodes=args.max_episodes,
            skip_bgm=args.skip_bgm,
            overwrite=args.overwrite,
        )
    )
    print(f"[DONE] Tạo mới: {res['created']} tập | Bỏ qua: {res['skipped']} | Lỗi: {res['failed']}", flush=True)


if __name__ == "__main__":
    main()
