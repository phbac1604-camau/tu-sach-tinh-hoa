#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Studio Batch Worker — Bộ xử lý nền tuần tự tạo Sách Nói Karaoke Sync 2 giọng (Hoài My & Nam Minh)
cho toàn bộ kho sách Tủ Sách Tinh Hoa.

Tính năng:
- Tuần tự từng cuốn sách, tạo đầy đủ cả 2 giọng (`hoai_my` và `nam_minh`), lưu checkpoint sau từng `(phần, giọng)`.
- Có cơ chế khóa tiến trình (PID lockfile) chống chạy trùng 2 worker cùng lúc.
- Tự động thử lại tối đa 3 lần khi mạng chập chờn mà không làm dừng toàn bộ lô sách.
- Sau mỗi cuốn hoàn thành: tự động chạy `build_web.py` cập nhật `index.html` + `books_data.js`,
  và đồng bộ lên GitHub Pages qua `deploy_github.py` (tự động chuyển sang GitHub Releases CDN qua `gh` CLI
  khi tổng dung lượng `audio_parts/` vượt 500 MB).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from build_web import build_web  # noqa: E402
from deploy_github import deploy_to_github, get_audio_parts_size_mb  # noqa: E402
from studio_audiobook_engine import (  # noqa: E402
    CHAPTERS_DIR,
    LIBRARY_JSON_PATH,
    SYNC_PARTS_JSON_DIR,
    load_studio_config,
    process_book_studio,
)

DATA_DIR = ROOT_DIR / "data"
LOG_PATH = DATA_DIR / "studio_worker.log"
STATUS_PATH = DATA_DIR / "studio_worker_status.json"
LOCK_PATH = DATA_DIR / "studio_worker.lock"


def log_msg(msg: str) -> None:
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass


def write_worker_status(status_payload: Dict[str, Any]) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        status_payload["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        status_payload["audio_parts_mb"] = get_audio_parts_size_mb()
        tmp = STATUS_PATH.with_suffix(".tmp.json")
        tmp.write_text(json.dumps(status_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(STATUS_PATH)
    except Exception:
        pass


def _is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong()
                if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return exit_code.value == STILL_ACTIVE
                return True
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:
            return False
    else:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


def acquire_worker_lock() -> bool:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    my_pid = os.getpid()
    if LOCK_PATH.exists():
        try:
            info = json.loads(LOCK_PATH.read_text(encoding="utf-8-sig"))
            old_pid = int(info.get("pid") or 0)
            if old_pid and old_pid != my_pid and _is_pid_running(old_pid):
                log_msg(f"[SKIP] Đã có Studio Batch Worker đang chạy ngầm (PID={old_pid}). Không khởi chạy trùng.")
                return False
        except Exception:
            pass
    LOCK_PATH.write_text(
        json.dumps(
            {"pid": my_pid, "started_at": dt.datetime.now(dt.timezone.utc).isoformat()},
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return True


def release_worker_lock() -> None:
    try:
        if LOCK_PATH.exists():
            info = json.loads(LOCK_PATH.read_text(encoding="utf-8-sig"))
            if int(info.get("pid") or 0) == os.getpid():
                LOCK_PATH.unlink(missing_ok=True)
    except Exception:
        pass


def is_book_dual_voice_complete(book_id: str, expected_voices: List[str]) -> bool:
    sync_file = SYNC_PARTS_JSON_DIR / f"{book_id}.json"
    if not sync_file.exists():
        return False
    try:
        doc = json.loads(sync_file.read_text(encoding="utf-8-sig"))
        parts = doc.get("parts") or []
        total_parts = int(doc.get("total_parts") or len(parts))
        if total_parts <= 0 or len(parts) < total_parts:
            return False
        for p in parts:
            v_map = p.get("voices") or {}
            for vk in expected_voices:
                v_entry = v_map.get(vk)
                if not isinstance(v_entry, dict) or not v_entry.get("segments"):
                    return False
                mp3_p = ROOT_DIR / "audio_parts" / book_id / vk / f"{p.get('part_id')}.mp3"
                if not mp3_p.exists() or mp3_p.stat().st_size < 1024:
                    return False
        return True
    except Exception:
        return False


def has_partial_progress(book_id: str) -> bool:
    sync_file = SYNC_PARTS_JSON_DIR / f"{book_id}.json"
    if not sync_file.exists():
        return False
    try:
        doc = json.loads(sync_file.read_text(encoding="utf-8-sig"))
        for p in doc.get("parts") or []:
            if p.get("voices"):
                return True
    except Exception:
        pass
    return False


def run_batch_worker(
    *,
    max_books: Optional[int] = None,
    concurrency: int = 3,
    deploy_every: int = 1,
    no_deploy: bool = False,
    priority_books: Optional[List[str]] = None,
    checkpoint_parts: int = 12,
) -> int:
    if not acquire_worker_lock():
        return 0

    try:
        studio_cfg = load_studio_config()
        expected_voices = [str(v.get("id")) for v in (studio_cfg.get("voices") or []) if v.get("id")]
        if not expected_voices:
            expected_voices = ["hoai_my", "nam_minh"]

        if not LIBRARY_JSON_PATH.exists():
            log_msg(f"[ERROR] Không tìm thấy {LIBRARY_JSON_PATH}")
            return 1

        payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
        books: List[Dict[str, Any]] = payload.get("books", []) if isinstance(payload, dict) else payload
        total_books = len(books)

        # Sắp xếp ưu tiên: (0) sách đang làm dở -> (1) ước lượng khối lượng từ nhỏ đến lớn
        # để nhanh chóng phủ sóng hàng trăm đầu sách lên Web trong khi các bộ đại trường thiên tiếp nối liền mạch.
        def _estimate_book_words(book_obj: Dict[str, Any], bid_val: str) -> int:
            cf = CHAPTERS_DIR / f"{bid_val}.json"
            if cf.exists():
                try:
                    cd = json.loads(cf.read_text(encoding="utf-8-sig"))
                    w = sum(len(str(c.get("text_content") or c.get("text") or "").split()) for c in (cd.get("chapters") or []))
                    if w > 0:
                        return w
                except Exception:
                    pass
            fallback_txt = f"{book_obj.get('audio_script') or ''} {book_obj.get('summary_short') or ''} {book_obj.get('core_message') or ''}"
            return max(100, len(fallback_txt.split()))

        priority_map = {str(pb).strip(): i for i, pb in enumerate(priority_books or []) if str(pb).strip()}
        queue: List[Dict[str, Any]] = []
        completed_count = 0
        for idx, b in enumerate(books):
            bid = str(b.get("book_id") or b.get("drive_file_id") or b.get("slug") or "").strip()
            slug_val = str(b.get("slug") or bid).strip()
            if not bid:
                continue
            if is_book_dual_voice_complete(bid, expected_voices):
                completed_count += 1
                continue
            partial = has_partial_progress(bid)
            est_w = _estimate_book_words(b, bid)
            if bid in priority_map or slug_val in priority_map:
                priority = -1
                p_sub = priority_map.get(bid, priority_map.get(slug_val, 0))
            elif partial:
                priority = 0
                p_sub = est_w
            else:
                priority = 1
                p_sub = est_w
            queue.append(
                {
                    "priority": priority,
                    "p_sub": p_sub,
                    "est_words": est_w,
                    "order_idx": idx,
                    "book_id": bid,
                    "slug": slug_val,
                    "title": str(b.get("title") or bid),
                }
            )

        queue.sort(key=lambda x: (x["priority"], x["p_sub"], x["order_idx"]))
        if max_books is not None and max_books > 0:
            queue = queue[:max_books]

        log_msg(
            f"=== KHỞI ĐỘNG STUDIO BATCH WORKER (PID={os.getpid()}) | "
            f"Tổng kho: {total_books} cuốn | Đã hoàn tất 2 giọng: {completed_count} | Cần xử lý: {len(queue)} ==="
        )
        write_worker_status(
            {
                "state": "running",
                "pid": os.getpid(),
                "total_books": total_books,
                "completed_books": completed_count,
                "remaining_queue": len(queue),
                "current_book_id": None,
                "current_book_title": None,
            }
        )

        processed_this_run = 0
        undeployed_books = 0
        last_deploy_ts = time.monotonic()
        failed_books: List[str] = []

        for q_pos, item in enumerate(queue, start=1):
            bid = item["book_id"]
            btitle = item["title"]
            log_msg(f"--- [{q_pos}/{len(queue)}] Bắt đầu xử lý 2 giọng Studio Karaoke: '{btitle}' ({bid} | ~{item['est_words']:,} từ) ---")
            write_worker_status(
                {
                    "state": "processing_book",
                    "pid": os.getpid(),
                    "total_books": total_books,
                    "completed_books": completed_count,
                    "remaining_queue": len(queue) - q_pos + 1,
                    "current_book_id": bid,
                    "current_book_title": btitle,
                }
            )

            last_cp_synth = [0]

            def _part_checkpoint_cb(p_pos: int, total_p: int, synth_cnt: int) -> None:
                nonlocal last_deploy_ts
                if checkpoint_parts <= 0:
                    return
                # synth_cnt đếm số lượt giọng (2 lượt/phần 2 giọng)
                parts_since_cp = (synth_cnt - last_cp_synth[0]) // max(1, len(expected_voices))
                if parts_since_cp < checkpoint_parts or p_pos >= total_p:
                    return
                last_cp_synth[0] = synth_cnt
                log_msg(f"[CHECKPOINT {p_pos}/{total_p}] Đang đồng bộ tiến độ dở của '{btitle}' lên Web & GitHub...")
                try:
                    build_web()
                    if not no_deploy:
                        deploy_to_github(
                            commit_message=f"Studio Karaoke 2 giọng: {btitle} (checkpoint phần {p_pos}/{total_p})",
                            wait_live=False,
                        )
                        last_deploy_ts = time.monotonic()
                        log_msg(f"[CHECKPOINT SYNC OK] '{btitle}' phần {p_pos}/{total_p} đã lên GitHub Pages.")
                except Exception as cp_exc:
                    log_msg(f"[WARN] Checkpoint sync tạm lỗi ({p_pos}/{total_p}): {cp_exc}")

            book_ok = False
            for attempt in range(1, 4):
                try:
                    res = process_book_studio(
                        book_id=bid,
                        concurrency=concurrency,
                        force=False,
                        on_part_checkpoint=_part_checkpoint_cb if checkpoint_parts > 0 else None,
                    )
                    log_msg(
                        f"[BOOK DONE] '{btitle}' ({bid}) | Tổng phần: {res['total_parts']} | "
                        f"Tạo mới: {res['synthesized']} | Đã có sẵn: {res['skipped']}"
                    )
                    book_ok = True
                    break
                except Exception as exc:
                    log_msg(f"[RETRY {attempt}/3] Lỗi khi tạo '{btitle}' ({bid}): {exc}")
                    if attempt < 3:
                        time.sleep(5 * attempt)
                    else:
                        log_msg(traceback.format_exc())

            if not book_ok:
                failed_books.append(f"{btitle} ({bid})")
                continue

            completed_count += 1
            processed_this_run += 1
            undeployed_books += 1

            # Cập nhật lại giao diện index.html & books_data.js ngay sau mỗi cuốn hoàn thành
            try:
                build_web()
                log_msg(f"[WEB SYNC] Đã xuất lại index.html & books_data.js sau khi hoàn tất '{btitle}'.")
            except Exception as exc:
                log_msg(f"[WARN] Lỗi chạy build_web sau '{btitle}': {exc}")

            # Tự động đẩy GitHub Pages theo nhịp lô hoặc mỗi >= 300s (hoặc ngay sau cuốn cuối / cuốn lớn)
            is_final_item = q_pos == len(queue)
            elapsed_deploy = time.monotonic() - last_deploy_ts
            should_deploy = (
                not no_deploy
                and undeployed_books > 0
                and (
                    is_final_item
                    or (deploy_every > 0 and undeployed_books >= deploy_every)
                    or elapsed_deploy >= 300.0
                )
            )
            if should_deploy:
                for dep_try in range(1, 4):
                    try:
                        deploy_to_github(
                            commit_message=f"Studio Karaoke 2 giọng: hoàn tất +{undeployed_books} cuốn đến '{btitle}' ({completed_count}/{total_books} cuốn)",
                            wait_live=is_final_item,
                        )
                        log_msg(f"[GITHUB SYNC] Đã đồng bộ '{btitle}' ({completed_count}/{total_books}) lên GitHub Pages thành công.")
                        undeployed_books = 0
                        last_deploy_ts = time.monotonic()
                        break
                    except Exception as exc:
                        log_msg(f"[WARN] Lỗi đẩy GitHub lần {dep_try}/3: {exc}")
                        time.sleep(4 * dep_try)

        # Vòng quét lại các cuốn gặp lỗi mạng tạm thời ở lượt đầu (nếu có) trước khi kết thúc
        if failed_books:
            retry_ids = [item for item in queue if f"{item['title']} ({item['book_id']})" in failed_books]
            log_msg(f"=== VÒNG PHỤC HỒI: Thử lại {len(retry_ids)} cuốn từng lỗi mạng tạm thời ===")
            still_failed: List[str] = []
            for r_pos, item in enumerate(retry_ids, start=1):
                bid = item["book_id"]
                btitle = item["title"]
                log_msg(f"--- [RETRY PASS {r_pos}/{len(retry_ids)}] '{btitle}' ({bid}) ---")
                try:
                    res = process_book_studio(book_id=bid, concurrency=concurrency, force=False)
                    log_msg(f"[BOOK RECOVERED] '{btitle}' ({bid}) | Tổng phần: {res['total_parts']}")
                    completed_count += 1
                    processed_this_run += 1
                    undeployed_books += 1
                    try:
                        build_web()
                    except Exception as exc:
                        log_msg(f"[WARN] Lỗi build_web sau '{btitle}': {exc}")
                except Exception as exc:
                    log_msg(f"[RETRY PASS FAIL] '{btitle}' ({bid}): {exc}")
                    still_failed.append(f"{btitle} ({bid})")
            failed_books = still_failed

        if not no_deploy and undeployed_books > 0:
            try:
                deploy_to_github(
                    commit_message=f"Studio Karaoke 2 giọng: hoàn tất lô ({completed_count}/{total_books} cuốn)",
                    wait_live=True,
                )
            except Exception as exc:
                log_msg(f"[WARN] Lỗi đồng bộ cuối lô lên GitHub: {exc}")

        write_worker_status(
            {
                "state": "completed",
                "pid": os.getpid(),
                "total_books": total_books,
                "completed_books": completed_count,
                "processed_this_run": processed_this_run,
                "failed_books": failed_books,
            }
        )
        log_msg(
            f"=== HOÀN TẤT LÔ STUDIO BATCH WORKER | Đã xong: {completed_count}/{total_books} cuốn | "
            f"Lỗi tạm bỏ qua: {len(failed_books)} ==="
        )
        return 0
    finally:
        release_worker_lock()


def main() -> int:
    parser = argparse.ArgumentParser(description="Worker chạy nền hoàn tất Sách Nói Karaoke Sync 2 giọng cho toàn bộ kho sách")
    parser.add_argument("--max-books", type=int, default=None, help="Giới hạn số sách xử lý trong phiên này")
    parser.add_argument("--concurrency", type=int, default=3, help="Số luồng tổng hợp đoạn mỗi phần (mặc định: 3)")
    parser.add_argument("--deploy-every", type=int, default=1, help="Đẩy GitHub Pages sau mỗi N cuốn hoàn thành (mặc định: 1)")
    parser.add_argument("--no-deploy", action="store_true", help="Chỉ cập nhật cục bộ, không tự động git push")
    parser.add_argument("--priority-books", nargs="*", default=None, help="Danh sách book_id hoặc slug ưu tiên chạy trước tiên")
    parser.add_argument("--checkpoint-parts", type=int, default=12, help="Đồng bộ Web & GitHub định kỳ sau mỗi N phần với sách dài (0 = tắt)")
    args = parser.parse_args()
    return run_batch_worker(
        max_books=args.max_books,
        concurrency=args.concurrency,
        deploy_every=args.deploy_every,
        no_deploy=args.no_deploy,
        priority_books=args.priority_books,
        checkpoint_parts=args.checkpoint_parts,
    )


if __name__ == "__main__":
    raise SystemExit(main())
