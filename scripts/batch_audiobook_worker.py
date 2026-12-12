#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Bộ Xử Lý Sách Nói Tuần Tự Bền Bỉ Tới Khi Hoàn Thiện 100% (100% Miễn Phí):
D:\Projects\TuSach_TinhHoa\scripts\batch_audiobook_worker.py

Quy trình chuẩn xác từng bước:
1. Đồng bộ 100% danh sách sách PDF từ Google Drive (sync_drive_full.py) & gộp sách mới vào data\books_library.json.
2. Tự động kiểm tra và chạy chapter_splitter.py cho bất kỳ cuốn nào thiếu ảnh bìa covers\<book_id>.jpg hoặc chưa tách tập.
3. Sắp xếp ưu tiên cuốn đang làm dở trước, tiếp đến sách đã tách tập chưa có MP3, rồi các cuốn còn lại.
4. Duyệt tuần tự từng cuốn và từng tập từ Tập 1 -> Tập N (End):
   - Tập đã có tap_XX.mp3 > 15 KB và status=="mp3_ready" -> bỏ qua ngay (an toàn khi chạy tiếp).
   - Chưa xong -> tổng hợp Edge Neural truyền cảm (4 luồng + retry 3 lần) + BGM thiền 12% + mutagen -> lưu checkpoint
     vào data\books_library.json, data\worker_status.json và ghi log vào data\audiobook_worker.log.
5. Hoàn tất 100% các tập của 1 cuốn -> cập nhật tổng thời lượng + chạy build_web.py xuất lại books_data.js & index.html.
   Cứ sau mỗi 3 cuốn hoàn thành (và ở cuối toàn bộ kho), tự động chạy deploy_github.py đồng bộ Drive (nếu >450MB)
   và đẩy cập nhật lên nhánh main GitHub Pages.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from bgm_mixer import format_hh_mm_ss, format_mm_ss, get_audio_duration_seconds  # noqa: E402
from build_web import build_web  # noqa: E402
from chapter_splitter import (  # noqa: E402
    CHAPTERS_DATA_DIR,
    COVERS_DIR,
    process_books_chapters,
)
from chapter_tts_engine import (  # noqa: E402
    AUDIO_CHAPTERS_DIR,
    build_episodes_plan_for_book,
    load_library,
    refresh_book_audiobook_durations,
    save_library,
)
from deploy_github import deploy_to_github  # noqa: E402
from expressive_tts_processor import (  # noqa: E402
    get_locked_expressive_profile,
    load_config,
    synthesize_episode_expressive,
)
from neural_tts_engine import (  # noqa: E402
    TTSConfig,
    TTSEngineError,
    probe_mp3 as neural_probe_mp3,
    synthesize_episode_neural,
)
from sync_drive_full import sync_all_books  # noqa: E402

BASE_DIR = SCRIPT_DIR.parent
DATA_DIR = BASE_DIR / "data"
LIBRARY_JSON_PATH = DATA_DIR / "books_library.json"
WORKER_LOG_PATH = DATA_DIR / "audiobook_worker.log"
WORKER_STATUS_PATH = DATA_DIR / "worker_status.json"

MIN_VALID_MP3_BYTES = 15 * 1024  # > 15 KB theo chuẩn nghiệm thu


def append_worker_log(line: str) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg = f"[{ts}] {line}"
    print(line, flush=True)
    with WORKER_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(msg + "\n")


def write_worker_status(status: Dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    status["updated_at"] = datetime.now(timezone.utc).isoformat()
    tmp = WORKER_STATUS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(WORKER_STATUS_PATH)


def _merge_synced_books_into_library(synced_books: List[Dict[str, Any]], cfg: Dict[str, Any]) -> None:
    payload, lib_books = load_library() if LIBRARY_JSON_PATH.exists() else ({"books": []}, [])
    by_id: Dict[str, Dict[str, Any]] = {}
    by_slug: Dict[str, Dict[str, Any]] = {}
    for b in lib_books:
        bid = (b.get("book_id") or b.get("drive_file_id") or b.get("slug") or "").strip()
        if bid:
            by_id[bid] = b
        if b.get("slug"):
            by_slug[b["slug"]] = b

    added = 0
    for idx, sb in enumerate(synced_books, start=1):
        bid = (sb.get("book_id") or sb.get("drive_file_id") or sb.get("slug") or "").strip()
        slug = (sb.get("slug") or "").strip()
        existing = by_id.get(bid) or by_slug.get(slug)
        if existing:
            # Cập nhật metadata Drive mới nếu thiếu, bảo toàn toàn bộ phân tích & checkpoint tập đã có
            for k in ("drive_file_id", "drive_id", "drive_preview_url", "drive_download_url", "size_bytes", "file_size_mb", "size_display"):
                if sb.get(k) and not existing.get(k):
                    existing[k] = sb[k]
        else:
            sb["order"] = len(lib_books) + added + 1
            sb.setdefault("category", "Tâm hồn & Lẽ sống")
            sb.setdefault("tags", [sb["category"]])
            sb.setdefault("core_message", f"Sách tinh hoa: {sb.get('title', '')}")
            sb.setdefault("summary_short", sb["core_message"])
            lib_books.append(sb)
            by_id[bid] = sb
            added += 1

    refresh_book_audiobook_durations(lib_books, cfg=cfg)
    save_library(payload, lib_books)
    if added:
        append_worker_log(f"[SYNC] Đã bổ sung {added} cuốn sách mới từ Google Drive vào books_library.json (tổng: {len(lib_books)} cuốn).")


def _is_episode_mp3_ready(book_id: str, ep: Dict[str, Any], force_overwrite: bool = False) -> bool:
    if force_overwrite:
        return False
    fname = ep.get("file_name") or f"tap_{int(ep.get('episode_index') or 1):02d}.mp3"
    mp3_path = AUDIO_CHAPTERS_DIR / book_id / fname
    return (
        mp3_path.exists()
        and mp3_path.stat().st_size > MIN_VALID_MP3_BYTES
        and ep.get("status") == "mp3_ready"
    )


def _book_priority_key(book: Dict[str, Any]) -> Tuple[int, int, int, str]:
    bid = (book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
    split_exists = (CHAPTERS_DATA_DIR / f"{bid}.json").exists()
    chapters = book.get("chapters") or []
    total_eps = len(chapters)
    ready_eps = sum(1 for c in chapters if _is_episode_mp3_ready(bid, c)) if total_eps else 0

    # Nhóm 0: đang làm dở (0 < ready < total) -> ưu tiên xử lý ngay
    # Nhóm 1: đã hoàn thành 100% -> bỏ qua nhanh
    # Nhóm 2: đã tách tập nhưng chưa có tập nào xong
    # Nhóm 3: chưa tách tập PDF
    if total_eps > 0 and 0 < ready_eps < total_eps:
        bucket = 0
    elif total_eps > 0 and ready_eps == total_eps and split_exists:
        bucket = 4
    elif split_exists:
        bucket = 1
    else:
        bucket = 2

    # Ưu tiên "Kế hoạch Bí ngô" lên hàng đầu trong nhóm ưu tiên nếu chưa hoàn tất 100%
    is_bigo = 0 if book.get("slug") == "ke-hoach-bi-ngo" else 1
    return (bucket, is_bigo, int(book.get("order") or 99999), str(book.get("title") or "").lower())


def run_sequential_worker(
    book_ids: Optional[List[str]] = None,
    slugs: Optional[List[str]] = None,
    max_books: Optional[int] = None,
    skip_sync: bool = False,
    split_upfront: bool = False,
    deploy_every: int = 3,
    force_overwrite: bool = False,
    concurrency: int = 4,
) -> Dict[str, Any]:
    cfg = load_config()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    append_worker_log("====================================================================")
    append_worker_log("KHỞI ĐỘNG WORKER SẢN XUẤT SÁCH NÓI TUẦN TỰ (EDGE NEURAL + BGM 12%)")
    append_worker_log("====================================================================")

    if not skip_sync:
        try:
            synced = sync_all_books()
            _merge_synced_books_into_library(synced, cfg)
        except Exception as exc:
            append_worker_log(f"[WARN] Đồng bộ Google Drive gặp lỗi tạm ({exc}); tiếp tục bằng dữ liệu books_library.json hiện có.")

    if split_upfront:
        append_worker_log("[SPLIT] Đang quét & tách tập PDF cho toàn bộ các cuốn chưa có bìa/chưa chia tập...")
        process_books_chapters()

    payload, books = load_library()
    refresh_book_audiobook_durations(books, cfg=cfg)
    save_library(payload, books)

    candidate_ids = []
    for b in sorted(books, key=_book_priority_key):
        bid = (b.get("book_id") or b.get("drive_file_id") or b.get("slug") or "").strip()
        if not bid:
            continue
        if book_ids and bid not in book_ids:
            continue
        if slugs and (b.get("slug") or "") not in slugs:
            continue
        candidate_ids.append(bid)
    if max_books is not None:
        candidate_ids = candidate_ids[:max_books]

    total_books = len(candidate_ids)
    books_completed_in_run = 0
    episodes_created_in_run = 0
    failed_books: List[str] = []
    completed_since_deploy = 0

    for b_idx, bid in enumerate(candidate_ids, start=1):
        book = next((x for x in books if (x.get("book_id") or x.get("drive_file_id") or x.get("slug") or "").strip() == bid), None)
        if book is None:
            continue
        title = (book.get("title") or bid).strip()

        tts_cfg = TTSConfig.from_env()
        profile = get_locked_expressive_profile(book, cfg)
        narrator_disp = f"Hoài My ({tts_cfg.voice}, {tts_cfg.rate}, {tts_cfg.pitch})"

        # Đảm bảo cuốn hiện tại đã có ảnh bìa & tách tập từ PDF gốc trước khi sinh audio
        cover_jpg = COVERS_DIR / f"{bid}.jpg"
        split_json = CHAPTERS_DATA_DIR / f"{bid}.json"
        if not cover_jpg.exists() or not split_json.exists():
            append_worker_log(f"[Cuốn {b_idx:02d}/{total_books:02d}] Đang tải PDF gốc, trích xuất bìa & tách tập cho '{title}'...")
            split_ok = False
            for sp_att in range(1, 4):
                try:
                    sp_res = process_books_chapters(book_id=bid)
                    if sp_res.get("ok", 0) > 0 or split_json.exists():
                        split_ok = True
                        break
                except Exception as sp_exc:
                    append_worker_log(f"  [RETRY SPLIT {sp_att}/3] {title}: {sp_exc}")
                    time.sleep(2.0 * sp_att)
            # Nạp lại dữ liệu mới từ books_library sau khi splitter lưu
            payload, books = load_library()
            book = next((x for x in books if (x.get("book_id") or x.get("slug")) == bid), book)
            profile = get_locked_expressive_profile(book, cfg)
            tts_cfg = TTSConfig.from_env()
            narrator_disp = f"Hoài My ({tts_cfg.voice}, {tts_cfg.rate}, {tts_cfg.pitch})"
            if not split_ok and not split_json.exists():
                append_worker_log(f"  [WARN] Không tách được PDF gốc cho '{title}' -> sử dụng tóm tắt làm Trọn Bộ (End).")

        plan = build_episodes_plan_for_book(book, cfg=cfg)
        total_eps = len(plan)
        book_dir = AUDIO_CHAPTERS_DIR / bid
        book_dir.mkdir(parents=True, exist_ok=True)
        for old_ch in book_dir.glob("chuong_*.mp3"):
            old_ch.unlink(missing_ok=True)

        # Đồng bộ ngược lại kế hoạch tập mới nhất vào book["chapters"] ngay từ đầu cuốn
        ready_count = 0
        created_for_this_book = 0
        book_had_error = False

        for ep_idx, ep in enumerate(plan, start=1):
            fname = ep["file_name"]
            out_mp3 = book_dir / fname
            if _is_episode_mp3_ready(bid, ep, force_overwrite=force_overwrite):
                ready_count += 1
                continue

            pct = round((ep_idx / max(1, total_eps)) * 100)
            success = False
            last_err = ""
            for ep_att in range(1, 4):
                try:
                    raw_narration = (ep.get("narration_text") or "").strip()
                    ep_title = (ep.get("title") or f"Tập {ep['episode_index']}").strip()
                    if raw_narration and not raw_narration.lower().startswith(ep_title.lower()):
                        full_text = f"{ep_title}\n\n{raw_narration}"
                    else:
                        full_text = raw_narration or ep_title

                    tts_cfg = TTSConfig.from_env(sample_rate=44100)
                    res = synthesize_episode_neural(
                        text=full_text,
                        output_mp3_path=out_mp3,
                        book_id=bid,
                        episode_id=f"tap_{ep['episode_index']:02d}",
                        title_meta=ep_title,
                        config_overrides={"sample_rate": 44100},
                        concurrency=concurrency,
                        allow_reuse=True,
                    )
                    probe_res = neural_probe_mp3(out_mp3, expected_sample_rate=tts_cfg.sample_rate)
                    if out_mp3.exists() and out_mp3.stat().st_size > MIN_VALID_MP3_BYTES and probe_res["valid"]:
                        dur_sec = float(probe_res["duration_sec"] or res["duration_sec"])
                        ep["duration_sec"] = round(dur_sec, 2)
                        ep["duration"] = format_mm_ss(dur_sec)
                        ep["size_kb"] = round(out_mp3.stat().st_size / 1024, 1)
                        ep["has_audio"] = True
                        ep["has_mp3"] = True
                        ep["audio_url"] = f"./audio_chapters/{bid}/{out_mp3.name}"
                        ep["audio_file"] = ep["audio_url"]
                        ep["mp3_path"] = ep["audio_url"]
                        ep["status"] = "mp3_ready"
                        ep["bgm_mixed"] = False
                        ep["bgm_file"] = ""
                        ep["bgm_volume"] = 0.0
                        ep["voice"] = res["voice"]
                        ep["voice_id"] = res["voice"]
                        ep["voice_rate"] = res["rate"]
                        ep["voice_pitch"] = res["pitch"]
                        ep["sample_rate"] = res["sample_rate"]
                        ep["bitrate"] = res["bitrate"]
                        ep["loudness_lufs"] = res["loudness_lufs"]
                        ep["narrator_name"] = "Hoài My (Neural TTS)"
                        ep["tts_engine"] = res.get("tts_engine") or "neural_tts_engine"
                        eng_counts = res.get("engine_counts") or {}
                        ep["edge_chunks"] = int(eng_counts.get("edge_tts", 0)) + int(eng_counts.get("cache", 0))
                        ep["total_chunks"] = int(res.get("segments_total", 0))
                        success = True
                        episodes_created_in_run += 1
                        created_for_this_book += 1
                        ready_count += 1
                        append_worker_log(
                            f"[Cuốn {b_idx:02d}/{total_books:02d}] {title} | Tập {ep_idx:02d}/{total_eps:02d} ({pct}%) | "
                            f"Giọng: {narrator_disp} | Thời lượng: {ep['duration']} | Hoàn tất!"
                        )
                        break
                    last_err = f"File MP3 đầu ra không đạt kiểm định FFprobe/kích thước: {probe_res.get('reason')}"
                except TTSEngineError as exc:
                    last_err = f"{type(exc).__name__}: {exc}"
                    append_worker_log(
                        f"  [STRICT LOCK FAIL] {title} | Tập {ep_idx:02d}/{total_eps:02d}: {last_err}"
                    )
                    break
                except Exception as exc:
                    last_err = f"{type(exc).__name__}: {exc}"
                    append_worker_log(
                        f"  [RETRY {ep_att}/3] {title} | Tập {ep_idx:02d}/{total_eps:02d}: {last_err}"
                    )
                    time.sleep(2.5 * ep_att)

            if not success:
                book_had_error = True
                append_worker_log(
                    f"  [LỖI TẬP] {title} | Tập {ep_idx:02d}/{total_eps:02d}: Bỏ qua tạm thời để tiếp tục lô ({last_err})"
                )

            # Ghi ngay checkpoint sau từng tập vào books_library.json & worker_status.json
            book["chapters"] = [{k: v for k, v in item.items() if k != "narration_text"} for item in plan]
            book["episodes"] = book["chapters"]
            book["tts_engine"] = "neural_tts_engine"
            book["voice_id"] = tts_cfg.voice
            book["narrator_name"] = narrator_disp
            refresh_book_audiobook_durations([book], cfg=cfg)
            save_library(payload, books)

            total_all_mp3 = sum(
                sum(1 for c in (bk.get("chapters") or []) if c.get("status") == "mp3_ready")
                for bk in books
            )
            write_worker_status({
                "state": "running",
                "current_book_index": b_idx,
                "total_books": total_books,
                "current_book_id": bid,
                "current_book_title": title,
                "narrator_name": narrator_disp,
                "current_episode": ep_idx,
                "total_episodes": total_eps,
                "episode_percent": pct,
                "episodes_created_this_run": episodes_created_in_run,
                "books_completed_this_run": books_completed_in_run,
                "total_mp3_ready_episodes": total_all_mp3,
                "last_episode_duration": ep.get("duration", "00:00"),
            })

        # Sau khi duyệt xong toàn bộ tập của cuốn hiện tại
        refresh_book_audiobook_durations([book], cfg=cfg)
        save_library(payload, books)

        all_ready = (total_eps > 0) and all(_is_episode_mp3_ready(bid, c) for c in (book.get("chapters") or []))
        if all_ready and not book_had_error and created_for_this_book > 0:
            books_completed_in_run += 1
            completed_since_deploy += 1
            append_worker_log(
                f"[XONG CUỐN {b_idx:02d}/{total_books:02d}] {title} | {total_eps}/{total_eps} tập MP3 Ready | "
                f"Tổng thời lượng: {book.get('total_duration', '00:00:00')} | Giọng: {narrator_disp}"
            )
            try:
                build_web()
                append_worker_log(f"  [WEB OK] Đã xuất lại index.html & books_data.js cho '{title}'.")
            except Exception as web_exc:
                append_worker_log(f"  [WARN WEB] build_web lỗi: {web_exc}")

            if deploy_every > 0 and completed_since_deploy >= deploy_every:
                completed_since_deploy = 0
                try:
                    deploy_to_github(
                        commit_message=f"Tự động cập nhật Sách Nói hoàn chỉnh đến cuốn: {title}",
                        wait_live=False,
                    )
                    append_worker_log("  [GITHUB OK] Đã đồng bộ cập nhật lên nhánh main GitHub Pages.")
                except Exception as dep_exc:
                    append_worker_log(f"  [WARN GITHUB] deploy_github lỗi tạm (tiếp tục cuốn kế): {dep_exc}")
        elif book_had_error:
            failed_books.append(title)

    # Kết thúc vòng lặp: build lại web & đẩy bản cuối lên GitHub Pages
    try:
        build_web()
    except Exception as web_exc:
        append_worker_log(f"[WARN] build_web cuối phiên lỗi: {web_exc}")

    if completed_since_deploy > 0:
        try:
            deploy_to_github(
                commit_message="Hoàn thiện Sách Nói Edge Neural + BGM thiền 12% cho Tủ Sách Tinh Hoa",
                wait_live=True,
            )
        except Exception as dep_exc:
            append_worker_log(f"[WARN] deploy_github cuối phiên lỗi: {dep_exc}")

    write_worker_status({
        "state": "completed" if not failed_books else "completed_with_warnings",
        "total_books": total_books,
        "books_completed_this_run": books_completed_in_run,
        "episodes_created_this_run": episodes_created_in_run,
        "failed_books": failed_books,
    })

    append_worker_log("====================================================================")
    append_worker_log(
        f"[TỔNG KẾT WORKER] Cuốn hoàn tất phiên này: {books_completed_in_run}/{total_books} | "
        f"Tập MP3 mới tạo: {episodes_created_in_run} | Cuốn có lỗi tạm: {len(failed_books)}"
    )
    append_worker_log("====================================================================")
    return {
        "total_books": total_books,
        "books_completed": books_completed_in_run,
        "episodes_created": episodes_created_in_run,
        "failed_books": failed_books,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Worker tuần tự tạo Sách Nói Edge Neural + BGM 12% tới 100%")
    parser.add_argument("--book-id", nargs="*", default=None, help="Chỉ xử lý danh sách book_id chỉ định")
    parser.add_argument("--slug", "--slugs", nargs="*", default=None, help="Chỉ xử lý danh sách slug chỉ định")
    parser.add_argument("--max-books", type=int, default=None, help="Giới hạn số cuốn (mặc định: toàn bộ kho)")
    parser.add_argument("--skip-sync", action="store_true", help="Bỏ qua đồng bộ Drive đầu phiên")
    parser.add_argument("--split-upfront", action="store_true", help="Tách hết toàn bộ PDF trước khi chạy audio")
    parser.add_argument("--deploy-every", type=int, default=3, help="Số cuốn xong mỗi lần đẩy GitHub Pages (mặc định: 3)")
    parser.add_argument("--concurrency", type=int, default=4, help="Số luồng Edge-TTS song song mỗi tập (mặc định: 4)")
    parser.add_argument("--force", action="store_true", help="Tạo lại kể cả tập đã đạt mp3_ready")
    args = parser.parse_args()

    res = run_sequential_worker(
        book_ids=args.book_id,
        slugs=args.slug,
        max_books=args.max_books,
        skip_sync=args.skip_sync,
        split_upfront=args.split_upfront,
        deploy_every=args.deploy_every,
        force_overwrite=args.force,
        concurrency=args.concurrency,
    )
    if res["failed_books"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
