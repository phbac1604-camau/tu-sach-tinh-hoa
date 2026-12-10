#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module Điều Phối Sách Nói Vbee Toàn Bộ Kho Sách (Chapter/Episode TTS Engine):
- Không giới hạn số cuốn hay 1 tập/cuốn: duyệt lần lượt 100% danh sách sách và
  100% các tập (Tập 1 -> Tập N (End)) từ data\\chapters\\<book_id>.json.
- Khóa cố định 1 giọng đọc Vbee duy nhất cho từng cuốn sách dựa theo vbee_voice_mapping
  trong config.json (đồng bộ narrator_name & voice_code ở mọi nơi).
- Chuyển đổi toàn bộ các tập sang MP3 Vbee (bao gồm cả tập đang "Đọc Web" hoặc dùng
  Edge-TTS/gTTS cũ chưa phải tts_engine="vbee"), trộn nhạc nền thiền 12% Intro/Outro
  (bgm_mixer.py), đo chính xác thời lượng bằng mutagen và lưu checkpoint ngay sau mỗi tập.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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
from vbee_tts_engine import (  # noqa: E402
    VbeeAuthError,
    VbeeCaptchaRequiredError,
    VbeeQuotaExceededError,
    get_locked_vbee_voice_for_book,
    load_config,
    open_best_vbee_client,
    preprocess_text_for_vbee,
    synthesize_episode_vbee,
)

BASE_DIR = SCRIPT_DIR.parent
ENV_PATH = BASE_DIR / ".env"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
CHAPTERS_DATA_DIR = BASE_DIR / "data" / "chapters"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"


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
    """
    Xây dựng danh sách tập chuẩn RadioSach:
    Ưu tiên episodes[] trong data/chapters/<book_id>.json; dự phòng '<Tên Sách> - Trọn Bộ (End)' nếu chưa tách PDF.
    """
    cfg = cfg if cfg is not None else load_config()
    profile = get_locked_vbee_voice_for_book(book, cfg)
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
            narration = preprocess_text_for_vbee(raw_body, episode_title=e_title)
            wc = int(ep.get("word_count") or len(raw_body.split()))
            prev = existing_by_fname.get(fname, {})
            est_sec = float(ep.get("estimated_duration_sec") or round((wc / 145.0) * 60.0 + 7.0, 1))
            prev_engine = str(prev.get("tts_engine") or "")
            is_vbee_ready = bool(prev.get("has_audio")) and prev_engine == "vbee"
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
                "has_audio": bool(prev.get("has_audio", False)),
                "status": "mp3_ready" if is_vbee_ready else ("legacy_mp3" if prev.get("has_audio") else "pending"),
                "bgm_mixed": bool(prev.get("bgm_mixed", False)),
                "bgm_file": prev.get("bgm_file") or "",
                "bgm_volume": float(prev.get("bgm_volume") or 0.12),
                "voice": profile["voice_code"],
                "voice_code": profile["voice_code"],
                "narrator_name": profile["narrator_name"],
                "tts_engine": prev_engine,
                "size_kb": float(prev.get("size_kb") or 0.0),
            })
        if plan:
            return plan

    card = book.get("knowledge_card") or {}
    raw_script = (book.get("audio_script") or card.get("audio_script") or book.get("core_message") or book_title).strip()
    ep_title = f"{book_title} - Trọn Bộ (End)"
    narration = preprocess_text_for_vbee(raw_script, episode_title=ep_title)
    wc = len(raw_script.split())
    est_sec = max(35.0, round((wc / 145.0) * 60.0 + 7.0, 1))
    prev = existing_by_fname.get("tap_01.mp3", {})
    prev_engine = str(prev.get("tts_engine") or "")
    is_vbee_ready = bool(prev.get("has_audio")) and prev_engine == "vbee"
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
        "has_audio": bool(prev.get("has_audio", False)),
        "status": "mp3_ready" if is_vbee_ready else ("legacy_mp3" if prev.get("has_audio") else "pending"),
        "bgm_mixed": bool(prev.get("bgm_mixed", False)),
        "bgm_file": prev.get("bgm_file") or "",
        "bgm_volume": float(prev.get("bgm_volume") or 0.12),
        "voice": profile["voice_code"],
        "voice_code": profile["voice_code"],
        "narrator_name": profile["narrator_name"],
        "tts_engine": prev_engine,
        "size_kb": float(prev.get("size_kb") or 0.0),
    }]


def refresh_book_audiobook_durations(books: List[Dict[str, Any]], cfg: Optional[Dict[str, Any]] = None) -> int:
    """
    Khóa đồng nhất giọng Vbee cho toàn bộ sách và đo chính xác thời lượng tập MP3 (mm:ss)
    cùng tổng thời lượng cả cuốn (hh:mm:ss) bằng mutagen.
    """
    cfg = cfg if cfg is not None else load_config()
    updated_books = 0
    for book in books:
        profile = get_locked_vbee_voice_for_book(book, cfg)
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
        vbee_ready = 0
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
                ep["voice"] = profile["voice_code"]
                ep["voice_code"] = profile["voice_code"]
                ep["narrator_name"] = profile["narrator_name"]
                if not ep.get("tts_engine"):
                    ep["tts_engine"] = "legacy_tts"
                is_vbee = ep.get("tts_engine") == "vbee"
                ep["status"] = "mp3_ready" if is_vbee else "legacy_mp3"
                mp3_ready += 1
                if is_vbee:
                    vbee_ready += 1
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
            book["narrator_voice"] = profile["voice_code"]
            book["voice_code"] = profile["voice_code"]
            book["chapters"] = final_episodes
            book["episodes"] = final_episodes
            book["has_chapters"] = True
            book["chapter_count"] = len(final_episodes)
            book["mp3_chapters_count"] = mp3_ready
            book["vbee_chapters_count"] = vbee_ready
            book["total_audio_duration_sec"] = round(total_sec, 2)
            book["total_duration"] = format_hh_mm_ss(total_sec)
            book["total_audio_duration"] = book["total_duration"]
            book["bgm_mixed"] = mp3_ready > 0 and all(
                bool(e.get("bgm_mixed")) for e in final_episodes if e.get("has_audio")
            )
            updated_books += 1

    return updated_books


def lock_all_books_vbee_voices() -> int:
    """Khóa đồng nhất giọng Vbee cho toàn bộ kho sách trong data/books_library.json."""
    cfg = load_config()
    payload, books = load_library()
    cnt = refresh_book_audiobook_durations(books, cfg=cfg)
    save_library(payload, books)
    return cnt


def generate_episodes_for_books(
    book_ids: Optional[List[str]] = None,
    slugs: Optional[List[str]] = None,
    max_books: Optional[int] = None,
    max_episodes: Optional[int] = None,
    skip_bgm: bool = False,
    overwrite: bool = False,
    auto_split_missing: bool = False,
) -> Dict[str, Any]:
    """
    Chuyển đổi 100% sách & 100% tập sang giọng đọc Vbee đồng nhất + nhạc nền thiền 12%.
    Tự động bỏ qua tập đã hoàn tất với tts_engine="vbee" và status="mp3_ready" (trừ khi --overwrite).
    Nếu tài khoản Vbee hết điểm / gặp CAPTCHA / thiếu đăng nhập -> dừng an toàn & lưu checkpoint ngay.
    """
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

    print(f"[VBEE_TTS] Chuẩn bị xử lý {len(targets)} cuốn sách (không giới hạn tập)...", flush=True)
    created = 0
    skipped = 0
    failed = 0
    stop_reason = ""
    halted_early = False

    mode, raw_client = open_best_vbee_client(cfg)
    print(f"[VBEE_TTS] Phương thức kích hoạt: {'Vbee Cloud API' if mode == 'api' else 'Chrome CDP 9222 (Vbee Studio)'}", flush=True)

    def _run_with_client(api_cli: Any = None, cdp_cli: Any = None) -> None:
        nonlocal created, skipped, failed, stop_reason, halted_early
        for b_idx, book in enumerate(targets, start=1):
            if halted_early:
                break
            bid = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
            profile = get_locked_vbee_voice_for_book(book, cfg)

            split_json = CHAPTERS_DATA_DIR / f"{bid}.json"
            if auto_split_missing and not split_json.exists():
                try:
                    from chapter_splitter import process_books_chapters
                    process_books_chapters(book_id=bid)
                except Exception as sp_exc:
                    print(f"  [WARN] Tách tập PDF cho {bid} không thành công: {sp_exc}", flush=True)

            plan = build_episodes_plan_for_book(book, cfg=cfg)
            if max_episodes is not None:
                plan = plan[:max_episodes]

            book_dir = AUDIO_CHAPTERS_DIR / bid
            book_dir.mkdir(parents=True, exist_ok=True)
            for old_ch in book_dir.glob("chuong_*.mp3"):
                old_ch.unlink(missing_ok=True)

            print(
                f"[{b_idx}/{len(targets)}] {book.get('title')} ({bid}) | Vbee: {profile['narrator_name']} ({profile['voice_code']}) | {len(plan)} tập",
                flush=True,
            )

            for ep in plan:
                fname = ep["file_name"]
                out_mp3 = book_dir / fname
                already_vbee = (
                    out_mp3.exists()
                    and out_mp3.stat().st_size > 1024
                    and ep.get("tts_engine") == "vbee"
                    and ep.get("status") == "mp3_ready"
                )
                if already_vbee and not overwrite:
                    skipped += 1
                    continue

                tmp_out = out_mp3.with_suffix(".vbee_final.tmp.mp3")
                try:
                    res = synthesize_episode_vbee(
                        episode_title=ep["title"],
                        raw_text=ep["narration_text"],
                        output_mp3_path=tmp_out,
                        voice_profile=profile,
                        chapter_index=ep["episode_index"],
                        skip_bgm=skip_bgm,
                        studio_client=cdp_cli,
                        api_client=api_cli,
                    )
                    tmp_out.replace(out_mp3)
                    ep["duration_sec"] = res["duration_sec"]
                    ep["duration"] = res["duration_display"]
                    ep["size_kb"] = res["size_kb"]
                    ep["bgm_mixed"] = res["bgm_mixed"]
                    ep["bgm_file"] = res["bgm_file"]
                    ep["has_audio"] = True
                    ep["status"] = "mp3_ready"
                    ep["tts_engine"] = "vbee"
                    ep["voice"] = profile["voice_code"]
                    ep["voice_code"] = profile["voice_code"]
                    ep["narrator_name"] = profile["narrator_name"]
                    created += 1
                    print(
                        f"  [OK VBEE] {bid}/{fname} ({ep['title']}): {ep['duration']} | {ep['size_kb']} KB | {profile['narrator_name']} | BGM 12% {ep['bgm_file']}",
                        flush=True,
                    )
                except (VbeeQuotaExceededError, VbeeCaptchaRequiredError, VbeeAuthError) as halt_exc:
                    tmp_out.unlink(missing_ok=True)
                    failed += 1
                    halted_early = True
                    stop_reason = str(halt_exc)
                    print(f"  [VBEE DỪNG AN TOÀN] {bid}/{fname}: {stop_reason}", flush=True)
                    break
                except Exception as exc:
                    tmp_out.unlink(missing_ok=True)
                    failed += 1
                    print(f"  [ERROR] {bid}/{fname}: {exc}", flush=True)

                refresh_book_audiobook_durations([book], cfg=cfg)
                save_library(payload, books)

            refresh_book_audiobook_durations([book], cfg=cfg)
            save_library(payload, books)

    if mode == "api":
        _run_with_client(api_cli=raw_client, cdp_cli=None)
    else:
        try:
            with raw_client as cdp:
                _run_with_client(api_cli=None, cdp_cli=cdp)
        except (VbeeQuotaExceededError, VbeeCaptchaRequiredError, VbeeAuthError) as init_exc:
            halted_early = True
            stop_reason = str(init_exc)
            print(f"[VBEE DỪNG AN TOÀN] {stop_reason}", flush=True)
            refresh_book_audiobook_durations(books, cfg=cfg)
            save_library(payload, books)

    return {
        "created": created,
        "skipped": skipped,
        "failed": failed,
        "halted_early": halted_early,
        "stop_reason": stop_reason,
    }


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
            if not mp3_path.exists() or mp3_path.stat().st_size <= 1024:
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
    load_dotenv(ENV_PATH)
    parser = argparse.ArgumentParser(description="Chuyển đổi 100% kho sách sang giọng Vbee AIVoice đồng nhất + BGM 12%%")
    parser.add_argument("--book-id", nargs="*", default=None, help="Danh sách book_id cần xử lý")
    parser.add_argument("--slug", "--slugs", nargs="*", default=None, help="Danh sách slug cần xử lý")
    parser.add_argument("--max-books", type=int, default=None, help="Giới hạn số cuốn xử lý (mặc định: toàn bộ)")
    parser.add_argument("--max-episodes", "--max-chapters", dest="max_episodes", type=int, default=None, help="Giới hạn số tập mỗi cuốn (mặc định: toàn bộ)")
    parser.add_argument("--overwrite", action="store_true", help="Ghi đè kể cả tập đã chuyển bằng Vbee")
    parser.add_argument("--skip-bgm", action="store_true", help="Bỏ qua trộn nhạc nền thiền")
    parser.add_argument("--auto-split-missing", action="store_true", help="Tự động tải & tách PDF nếu cuốn chưa có file tách tập")
    parser.add_argument("--remix-existing", action="store_true", help="Trộn BGM 12%% cho các tập chưa trộn")
    parser.add_argument("--refresh-durations", action="store_true", help="Đo lại toàn bộ thời lượng bằng mutagen")
    parser.add_argument("--lock-voices", action="store_true", help="Khóa & đồng bộ giọng đọc Vbee theo chủ đề cho toàn bộ 241 cuốn")
    args = parser.parse_args()

    payload, books = load_library()
    if args.lock_voices or args.refresh_durations:
        cnt = refresh_book_audiobook_durations(books)
        save_library(payload, books)
        print(f"[OK] Đã khóa giọng Vbee & đồng bộ thời lượng mutagen cho {cnt} cuốn.", flush=True)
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
        auto_split_missing=args.auto_split_missing,
    )
    print(f"[DONE] Tạo mới MP3 Vbee: {res['created']} tập | Bỏ qua: {res['skipped']} | Lỗi/Dừng: {res['failed']}", flush=True)
    if res.get("halted_early"):
        print(f"[REASON] {res['stop_reason']}", flush=True)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
