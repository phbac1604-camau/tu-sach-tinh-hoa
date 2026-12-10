#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Module Điều Phối Sách Nói Edge Neural Truyền Cảm Toàn Bộ Kho Sách:
D:\Projects\TuSach_TinhHoa\scripts\chapter_tts_engine.py

- Khóa cố định 1 hồ sơ giọng Edge Neural cho mỗi cuốn sách theo bảng expressive_voice_profiles
  trong config.json (đồng bộ narrator_name, voice_id, voice_rate, voice_pitch cho tất cả các tập).
- Không giới hạn số cuốn hay số tập: xử lý tuần tự Tập 1 -> Tập N (End).
- Tích hợp expressive_tts_processor.py (shape_expressive_vietnamese + Semaphore(4) + retry 3 lần)
  và bgm_mixer.py (BGM thiền 12% Intro/Outro) + mutagen đo thời lượng chính xác.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
from expressive_tts_processor import (  # noqa: E402
    get_locked_expressive_profile,
    load_config,
    shape_expressive_vietnamese,
    synthesize_episode_expressive,
)

BASE_DIR = SCRIPT_DIR.parent
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
CHAPTERS_DATA_DIR = BASE_DIR / "data" / "chapters"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"
MIN_VALID_MP3_BYTES = 15 * 1024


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


def build_episodes_plan_for_book(book: Dict[str, Any], cfg: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    cfg = cfg if cfg is not None else load_config()
    profile = get_locked_expressive_profile(book, cfg)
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
                f"{book_title} - Trọn Bộ (End)"
                if len(eps) == 1
                else f"{book_title} - Tập {e_idx}{' (End)' if e_idx == len(eps) else ''}"
            )
            fname = ep.get("file_name") or f"tap_{e_idx:02d}.mp3"
            raw_body = (ep.get("text_content") or "").strip()
            narration = shape_expressive_vietnamese(raw_body, episode_title=e_title)
            wc = int(ep.get("word_count") or len(raw_body.split()))
            prev = existing_by_fname.get(fname, {})
            est_sec = float(ep.get("estimated_duration_sec") or round((wc / 145.0) * 60.0 + 7.0, 1))
            mp3_disk = AUDIO_CHAPTERS_DIR / book_id / fname
            file_valid = mp3_disk.exists() and mp3_disk.stat().st_size > MIN_VALID_MP3_BYTES
            is_ready = file_valid and (prev.get("status") == "mp3_ready" or prev.get("has_audio"))
            plan.append({
                "chapter_index": e_idx,
                "chapter_number": e_idx,
                "episode_index": e_idx,
                "title": e_title,
                "episode_title": e_title,
                "file_name": fname,
                "audio_file": f"audio_chapters/{book_id}/{fname}",
                "audio_cloud_url": prev.get("audio_cloud_url", ""),
                "word_count": wc,
                "char_count": len(narration),
                "is_end": bool(ep.get("is_end", e_idx == len(eps))),
                "narration_text": narration,
                "text_preview": raw_body[:2400],
                "duration_sec": float(prev.get("duration_sec") or est_sec),
                "duration": prev.get("duration") or format_mm_ss(est_sec),
                "has_audio": file_valid,
                "status": prev.get("status") if (file_valid and prev.get("status") == "mp3_ready") else ("mp3_ready" if is_ready and prev.get("tts_engine") == "edge_neural_expressive" else ("legacy_mp3" if file_valid else "pending")),
                "bgm_mixed": bool(prev.get("bgm_mixed", False)),
                "bgm_file": prev.get("bgm_file") or "",
                "bgm_volume": float(prev.get("bgm_volume") or 0.12),
                "voice": profile["voice_id"],
                "voice_id": profile["voice_id"],
                "voice_code": profile["voice_id"],
                "voice_rate": profile["rate"],
                "voice_pitch": profile["pitch"],
                "narrator_name": profile["narrator_name"],
                "tts_engine": prev.get("tts_engine") or "",
                "size_kb": float(prev.get("size_kb") or 0.0),
            })
        if plan:
            return plan

    card = book.get("knowledge_card") or {}
    raw_script = (book.get("audio_script") or card.get("audio_script") or book.get("core_message") or book_title).strip()
    ep_title = f"{book_title} - Trọn Bộ (End)"
    narration = shape_expressive_vietnamese(raw_script, episode_title=ep_title)
    wc = len(raw_script.split())
    est_sec = max(35.0, round((wc / 145.0) * 60.0 + 7.0, 1))
    prev = existing_by_fname.get("tap_01.mp3", {})
    mp3_disk = AUDIO_CHAPTERS_DIR / book_id / "tap_01.mp3"
    file_valid = mp3_disk.exists() and mp3_disk.stat().st_size > MIN_VALID_MP3_BYTES
    return [{
        "chapter_index": 1,
        "chapter_number": 1,
        "episode_index": 1,
        "title": ep_title,
        "episode_title": ep_title,
        "file_name": "tap_01.mp3",
        "audio_file": f"audio_chapters/{book_id}/tap_01.mp3",
        "audio_cloud_url": prev.get("audio_cloud_url", ""),
        "word_count": wc,
        "char_count": len(narration),
        "is_end": True,
        "narration_text": narration,
        "text_preview": raw_script[:2400],
        "duration_sec": float(prev.get("duration_sec") or est_sec),
        "duration": prev.get("duration") or format_mm_ss(est_sec),
        "has_audio": file_valid,
        "status": "mp3_ready" if (file_valid and prev.get("status") == "mp3_ready") else ("legacy_mp3" if file_valid else "pending"),
        "bgm_mixed": bool(prev.get("bgm_mixed", False)),
        "bgm_file": prev.get("bgm_file") or "",
        "bgm_volume": float(prev.get("bgm_volume") or 0.12),
        "voice": profile["voice_id"],
        "voice_id": profile["voice_id"],
        "voice_code": profile["voice_id"],
        "voice_rate": profile["rate"],
        "voice_pitch": profile["pitch"],
        "narrator_name": profile["narrator_name"],
        "tts_engine": prev.get("tts_engine") or "",
        "size_kb": float(prev.get("size_kb") or 0.0),
    }]


def refresh_book_audiobook_durations(books: List[Dict[str, Any]], cfg: Optional[Dict[str, Any]] = None) -> int:
    cfg = cfg if cfg is not None else load_config()
    updated_books = 0
    for book in books:
        profile = get_locked_expressive_profile(book, cfg)
        book_id = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
        if not book_id:
            continue

        split_json = CHAPTERS_DATA_DIR / f"{book_id}.json"
        book_dir = AUDIO_CHAPTERS_DIR / book_id
        has_split = split_json.exists()
        has_dir = book_dir.exists() and any(book_dir.glob("tap_*.mp3"))
        if not has_split and not has_dir and not book.get("chapters"):
            updated_books += 1
            continue

        plan = build_episodes_plan_for_book(book, cfg=cfg)
        total_sec = 0.0
        mp3_ready = 0
        final_episodes: List[Dict[str, Any]] = []

        for ep in plan:
            fname = ep["file_name"]
            mp3_path = book_dir / fname
            if mp3_path.exists() and mp3_path.stat().st_size > MIN_VALID_MP3_BYTES:
                dur_sec = get_audio_duration_seconds(mp3_path)
                ep["duration_sec"] = round(dur_sec, 2)
                ep["duration"] = format_mm_ss(dur_sec)
                ep["has_audio"] = True
                ep["size_kb"] = round(mp3_path.stat().st_size / 1024, 1)
                ep["voice"] = profile["voice_id"]
                ep["voice_id"] = profile["voice_id"]
                ep["voice_code"] = profile["voice_id"]
                ep["voice_rate"] = profile["rate"]
                ep["voice_pitch"] = profile["pitch"]
                ep["narrator_name"] = profile["narrator_name"]
                if not ep.get("tts_engine"):
                    ep["tts_engine"] = "edge_neural_expressive"
                if ep.get("status") != "mp3_ready":
                    ep["status"] = "mp3_ready" if ep.get("tts_engine") in ("edge_neural_expressive", "gtts_shaped_fallback") else "legacy_mp3"
                mp3_ready += 1
                total_sec += dur_sec
            else:
                ep["has_audio"] = False
                ep["status"] = "pending"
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
            book["narrator_voice"] = profile["voice_id"]
            book["voice_id"] = profile["voice_id"]
            book["voice_code"] = profile["voice_id"]
            book["voice_rate"] = profile["rate"]
            book["voice_pitch"] = profile["pitch"]
            book["chapters"] = final_episodes
            book["episodes"] = final_episodes
            book["has_chapters"] = True
            book["chapter_count"] = len(final_episodes)
            book["mp3_chapters_count"] = sum(1 for e in final_episodes if e.get("has_audio"))
            book["mp3_ready_count"] = sum(1 for e in final_episodes if e.get("status") == "mp3_ready")
            book["total_audio_duration_sec"] = round(total_sec, 2)
            book["total_duration"] = format_hh_mm_ss(total_sec)
            book["total_audio_duration"] = book["total_duration"]
            book["bgm_mixed"] = mp3_ready > 0 and all(
                bool(e.get("bgm_mixed")) for e in final_episodes if e.get("has_audio")
            )
            updated_books += 1

    return updated_books


def generate_episodes_for_books(
    book_ids: Optional[List[str]] = None,
    slugs: Optional[List[str]] = None,
    max_books: Optional[int] = None,
    max_episodes: Optional[int] = None,
    skip_bgm: bool = False,
    overwrite: bool = False,
) -> Dict[str, Any]:
    ensure_default_bgm_tracks(BGM_DIR)
    cfg = load_config()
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
        targets.append(b)
        if max_books is not None and len(targets) >= max_books:
            break

    created = 0
    skipped = 0
    failed = 0
    for b_idx, book in enumerate(targets, start=1):
        bid = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
        profile = get_locked_expressive_profile(book, cfg)
        plan = build_episodes_plan_for_book(book, cfg=cfg)
        if max_episodes is not None:
            plan = plan[:max_episodes]

        book_dir = AUDIO_CHAPTERS_DIR / bid
        book_dir.mkdir(parents=True, exist_ok=True)
        for old_ch in book_dir.glob("chuong_*.mp3"):
            old_ch.unlink(missing_ok=True)

        print(f"[{b_idx}/{len(targets)}] {book.get('title')} ({bid}) | {profile['narrator_name']} | {len(plan)} tập", flush=True)
        for ep in plan:
            fname = ep["file_name"]
            out_mp3 = book_dir / fname
            if out_mp3.exists() and out_mp3.stat().st_size > MIN_VALID_MP3_BYTES and ep.get("status") == "mp3_ready" and not overwrite:
                skipped += 1
                continue
            try:
                res = synthesize_episode_expressive(
                    episode_title=ep["title"],
                    raw_text=ep["narration_text"],
                    output_mp3_path=out_mp3,
                    profile=profile,
                    chapter_index=ep["episode_index"],
                    skip_bgm=skip_bgm,
                    concurrency=4,
                    allow_gtts_chunk_fallback=True,
                )
                ep["duration_sec"] = res["duration_sec"]
                ep["duration"] = res["duration_display"]
                ep["size_kb"] = res["size_kb"]
                ep["bgm_mixed"] = res["bgm_mixed"]
                ep["bgm_file"] = res["bgm_file"]
                ep["has_audio"] = True
                ep["status"] = "mp3_ready"
                ep["tts_engine"] = res["tts_engine"]
                ep["narrator_name"] = profile["narrator_name"]
                created += 1
                print(f"  [OK] {bid}/{fname}: {ep['duration']} | {ep['size_kb']} KB | {profile['narrator_name']}", flush=True)
            except Exception as exc:
                failed += 1
                print(f"  [ERROR] {bid}/{fname}: {exc}", flush=True)

            book["chapters"] = [{k: v for k, v in x.items() if k != "narration_text"} for x in plan]
            refresh_book_audiobook_durations([book], cfg=cfg)
            save_library(payload, books)

    return {"created": created, "skipped": skipped, "failed": failed}


build_chapters_plan_for_book = build_episodes_plan_for_book
generate_chapters_for_books = generate_episodes_for_books


def remix_existing_chapters(book_id_filter: Optional[str] = None, force_remix: bool = False) -> Dict[str, Any]:
    ensure_default_bgm_tracks(BGM_DIR)
    cfg = load_config()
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
        refresh_book_audiobook_durations([book], cfg=cfg)
        for idx, ep in enumerate(book.get("chapters") or [], start=1):
            fname = ep.get("file_name") or f"tap_{idx:02d}.mp3"
            mp3_path = book_dir / fname
            if not mp3_path.exists() or mp3_path.stat().st_size <= MIN_VALID_MP3_BYTES:
                continue
            if ep.get("bgm_mixed") and not force_remix:
                skipped += 1
                continue
            res = mix_chapter_bgm(
                mp3_path,
                mp3_path,
                BgmMixConfig(bgm_dir=BGM_DIR, chapter_index=idx - 1, channels=1, bitrate="64k"),
            )
            ep["bgm_mixed"] = True
            ep["bgm_file"] = res["bgm_file"]
            ep["bgm_volume"] = res["bgm_volume"]
            ep["duration_sec"] = res["mixed_duration_sec"]
            ep["duration"] = res["duration_display"]
            ep["size_kb"] = res["size_kb"]
            remixed += 1
    updated = refresh_book_audiobook_durations(books, cfg=cfg)
    save_library(payload, books)
    return {"remixed": remixed, "skipped": skipped, "updated": updated}


def main() -> None:
    parser = argparse.ArgumentParser(description="Sinh giọng đọc Sách Nói Edge Neural Truyền Cảm + BGM 12%%")
    parser.add_argument("--book-id", nargs="*", default=None, help="Danh sách book_id cần xử lý")
    parser.add_argument("--slug", "--slugs", nargs="*", default=None, help="Danh sách slug cần xử lý")
    parser.add_argument("--max-books", type=int, default=None, help="Giới hạn số cuốn")
    parser.add_argument("--max-episodes", "--max-chapters", dest="max_episodes", type=int, default=None, help="Giới hạn số tập mỗi cuốn")
    parser.add_argument("--overwrite", action="store_true", help="Ghi đè kể cả tập đã mp3_ready")
    parser.add_argument("--skip-bgm", action="store_true", help="Bỏ qua trộn nhạc nền thiền")
    parser.add_argument("--remix-existing", action="store_true", help="Trộn BGM 12%% cho tập chưa trộn")
    parser.add_argument("--refresh-durations", action="store_true", help="Đo lại toàn bộ thời lượng bằng mutagen")
    parser.add_argument("--lock-voices", action="store_true", help="Khóa hồ sơ giọng Edge Neural cho toàn bộ 241 cuốn")
    args = parser.parse_args()

    payload, books = load_library()
    if args.lock_voices or args.refresh_durations:
        cnt = refresh_book_audiobook_durations(books)
        save_library(payload, books)
        print(f"[OK] Đã khóa hồ sơ giọng Edge Neural & đồng bộ mutagen cho {cnt} cuốn.", flush=True)
        return
    if args.remix_existing:
        bid_f = args.book_id[0] if args.book_id and len(args.book_id) == 1 else None
        print(remix_existing_chapters(book_id_filter=bid_f), flush=True)
        return

    res = generate_episodes_for_books(
        book_ids=args.book_id,
        slugs=args.slug,
        max_books=args.max_books,
        max_episodes=args.max_episodes,
        skip_bgm=args.skip_bgm,
        overwrite=args.overwrite,
    )
    print(f"[DONE] Tạo mới: {res['created']} | Bỏ qua: {res['skipped']} | Lỗi: {res['failed']}", flush=True)


if __name__ == "__main__":
    main()
