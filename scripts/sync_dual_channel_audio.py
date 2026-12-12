#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Bộ Chuẩn Hóa & Đồng Bộ Âm Thanh Dual-Channel cho "Tủ Sách Tinh Hoa - Phạm Hoàng":
- Quét 100% file âm thanh trong `audio\*.mp3`, `audio_chapters\**\.mp3` và `bgm\*`.
- Đảm bảo thư mục `bgm\` có sẵn file nhạc nền thiền chuẩn Web (`bgm_thien_528hz.mp3`, `bgm_thien_432hz.mp3`).
- Kiểm tra từng file bằng `ffprobe` + header `Xing`/`Info` + `ID3v2.3`:
  chuyển đổi mọi file chưa chuẩn hóa sang `-c:a libmp3lame -ar 44100 -b:a 128k -ac 1 -write_xing 1 -id3v2_version 3`
  kèm chuẩn âm lượng `-16 LUFS` qua file tạm an toàn.
- Đối chiếu 100% danh sách MP3 thực tế với `data\books_library.json`, chuẩn hóa đường dẫn dấu `/`
  (`./audio_chapters/<book_id>/tap_XX.mp3`, `./audio/<slug>.mp3`) và thời lượng (`mm:ss`, `hh:mm:ss`).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from mutagen.mp3 import MP3

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from bgm_mixer import ensure_default_bgm_tracks  # noqa: E402
from fix_audio_links import fmt_hh_mm_ss, fmt_mm_ss, sync_and_fix_audio_links  # noqa: E402

AUDIO_DIR = BASE_DIR / "audio"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"
BGM_DIR = BASE_DIR / "bgm"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
REPORT_PATH = BASE_DIR / "data" / "dual_channel_audio_report.json"


def _find_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    if name == "ffmpeg":
        try:
            import imageio_ffmpeg  # type: ignore

            exe = imageio_ffmpeg.get_ffmpeg_exe()
            if exe and Path(exe).exists():
                return exe
        except Exception:
            pass
    winget_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget_root.exists():
        exe_name = f"{name}.exe" if os.name == "nt" else name
        matches = list(winget_root.rglob(exe_name))
        if matches:
            return str(matches[0])
    raise FileNotFoundError(f"Không tìm thấy công cụ `{name}`.")


FFMPEG_BIN = _find_tool("ffmpeg")
FFPROBE_BIN = _find_tool("ffprobe")


def inspect_mp3_file(mp3_path: Path, *, min_bitrate_bps: int = 112000) -> Dict[str, Any]:
    """Kiểm định tệp MP3 bằng FFprobe + kiểm tra header Xing/Info & ID3v2.3."""
    if not mp3_path.exists() or mp3_path.stat().st_size < 512:
        return {"valid": False, "compliant": False, "reason": "missing_or_too_small"}

    head = mp3_path.open("rb").read(4096)
    has_xing = b"Xing" in head or b"Info" in head
    is_id3v23 = head.startswith(b"ID3\x03")

    res = subprocess.run(
        [FFPROBE_BIN, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(mp3_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if res.returncode != 0:
        return {"valid": False, "compliant": False, "reason": f"ffprobe_error: {res.stderr.strip()}"}

    payload = json.loads(res.stdout or "{}")
    streams = [s for s in payload.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        return {"valid": False, "compliant": False, "reason": "no_audio_stream"}

    st = streams[0]
    fmt = payload.get("format") or {}
    codec = str(st.get("codec_name") or "").lower()
    sr = int(st.get("sample_rate") or 0)
    ch = int(st.get("channels") or 0)
    br = int(float(fmt.get("bit_rate") or st.get("bit_rate") or 0))
    dur_sec = round(float(fmt.get("duration") or st.get("duration") or 0.0), 2)

    compliant = (
        codec == "mp3"
        and sr == 44100
        and ch == 1
        and has_xing
        and is_id3v23
        and min_bitrate_bps <= br <= 160000
        and dur_sec > 0.2
    )
    return {
        "valid": True,
        "compliant": compliant,
        "codec": codec,
        "sample_rate": sr,
        "channels": ch,
        "bit_rate": br,
        "duration_sec": dur_sec,
        "has_xing": has_xing,
        "is_id3v23": is_id3v23,
        "size_bytes": mp3_path.stat().st_size,
    }


def _measure_ebur128_lufs(src_path: Path) -> Optional[float]:
    res = subprocess.run(
        [FFMPEG_BIN, "-hide_banner", "-i", str(src_path), "-af", "ebur128=framelog=quiet", "-f", "null", "NUL" if os.name == "nt" else "/dev/null"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", res.stderr or "")
    if not matches:
        return None
    try:
        return float(matches[-1])
    except ValueError:
        return None


def transcode_to_dual_channel_mp3(src_path: Path, dst_path: Path, *, loudness_target: float = -16.0) -> Dict[str, Any]:
    """Chuyển đổi an toàn qua file tạm sang 44100Hz / 128kbps / mono / Xing / ID3v2.3 / -16 LUFS."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dst_path.with_name(f"._dc_norm_{dst_path.stem}.mp3")
    try:
        src_size = src_path.stat().st_size if src_path.exists() else 0
        if src_size > 5 * 1024 * 1024:
            cur_lufs = _measure_ebur128_lufs(src_path)
            if cur_lufs is not None:
                gain_db = max(-12.0, min(12.0, round(loudness_target - cur_lufs, 2)))
                af_filter = f"volume={gain_db:+.2f}dB,alimiter=limit=0.841:level=false:attack=5:release=50"
            else:
                af_filter = f"loudnorm=I={loudness_target}:TP=-1.5:LRA=11"
        else:
            af_filter = f"loudnorm=I={loudness_target}:TP=-1.5:LRA=11"

        cmd = [
            FFMPEG_BIN,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src_path),
            "-vn",
            "-af",
            af_filter,
            "-c:a",
            "libmp3lame",
            "-ar",
            "44100",
            "-b:a",
            "128k",
            "-ac",
            "1",
            "-write_xing",
            "1",
            "-id3v2_version",
            "3",
            str(tmp_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=480)
        if res.returncode != 0 or not tmp_path.exists():
            raise RuntimeError(f"FFmpeg chuyển đổi thất bại ({src_path.name}): {res.stderr.strip()}")

        after = inspect_mp3_file(tmp_path, min_bitrate_bps=112000)
        if not after.get("compliant"):
            raise RuntimeError(f"FFprobe sau chuyển đổi không đạt chuẩn ({src_path.name}): {after}")

        shutil.move(str(tmp_path), str(dst_path))
        return after
    finally:
        tmp_path.unlink(missing_ok=True)


def ensure_web_bgm_mp3s() -> List[Dict[str, Any]]:
    """Đảm bảo thư mục `bgm/` luôn có `bgm_thien_528hz.mp3` và `bgm_thien_432hz.mp3` chuẩn Web."""
    BGM_DIR.mkdir(parents=True, exist_ok=True)
    wav_paths = ensure_default_bgm_tracks(BGM_DIR)
    target_names = ["bgm_thien_528hz.wav", "bgm_thien_432hz.wav"]

    source_map: Dict[str, Path] = {}
    for wp in wav_paths:
        source_map[wp.name] = wp
    for p in BGM_DIR.glob("*.wav"):
        source_map.setdefault(p.name, p)

    results: List[Dict[str, Any]] = []
    for wav_name in target_names:
        mp3_name = wav_name.replace(".wav", ".mp3")
        mp3_path = BGM_DIR / mp3_name
        wav_path = source_map.get(wav_name) or (BGM_DIR / wav_name)
        info = inspect_mp3_file(mp3_path, min_bitrate_bps=112000)
        if info.get("compliant"):
            results.append({"file": mp3_name, "action": "already_compliant", **info})
            continue
        if not wav_path.exists():
            raise FileNotFoundError(f"Thiếu file nguồn BGM {wav_path}")
        after = transcode_to_dual_channel_mp3(wav_path, mp3_path)
        results.append({"file": mp3_name, "action": "normalized_128k_lufs16", **after})

    # Chuẩn hóa bất kỳ file MP3 tùy chỉnh nào khác người dùng đặt trong bgm/
    for extra_mp3 in sorted(BGM_DIR.glob("*.mp3")):
        if extra_mp3.name.startswith("._") or extra_mp3.name in {"bgm_thien_528hz.mp3", "bgm_thien_432hz.mp3"}:
            continue
        info = inspect_mp3_file(extra_mp3, min_bitrate_bps=112000)
        if info.get("compliant"):
            results.append({"file": extra_mp3.name, "action": "already_compliant", **info})
        else:
            after = transcode_to_dual_channel_mp3(extra_mp3, extra_mp3)
            results.append({"file": extra_mp3.name, "action": "normalized_128k_lufs16", **after})
    return results


def _process_mp3_group(
    files: List[Path],
    *,
    min_bitrate_bps: int,
    force_reencode: bool,
    workers: int,
    label: str,
) -> Dict[str, Any]:
    stats = {"label": label, "total": len(files), "already_compliant": 0, "normalized": 0, "errors": []}
    if not files:
        return stats

    def _worker(p: Path) -> str:
        info = inspect_mp3_file(p, min_bitrate_bps=min_bitrate_bps)
        if not force_reencode and info.get("compliant"):
            return "already_compliant"
        transcode_to_dual_channel_mp3(p, p)
        return "normalized"

    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        fut_map = {ex.submit(_worker, f): f for f in files}
        for fut in concurrent.futures.as_completed(fut_map):
            src = fut_map[fut]
            done += 1
            try:
                res = fut.result()
                stats[res] = stats.get(res, 0) + 1
            except Exception as exc:
                stats["errors"].append({"file": str(src), "error": str(exc)})
            if done % 15 == 0 or done == len(files):
                print(
                    f"[{label}] {done}/{len(files)} | đạt chuẩn sẵn: {stats['already_compliant']} | mới chuẩn hóa: {stats['normalized']} | lỗi: {len(stats['errors'])}",
                    flush=True,
                )
    return stats


def _sync_summary_audio_metadata() -> int:
    """Đồng bộ thêm thời lượng & đường dẫn chuẩn Web cho các file tóm tắt trong `audio/*.mp3` vào `books_library.json`."""
    if not LIBRARY_JSON_PATH.exists():
        return 0
    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books = payload.get("books", []) if isinstance(payload, dict) else payload
    updated = 0
    for book in books:
        slug = str(book.get("slug") or "").strip()
        sum_mp3 = AUDIO_DIR / f"{slug}.mp3"
        if sum_mp3.exists() and sum_mp3.stat().st_size > 1024:
            info = MP3(str(sum_mp3)).info
            dur_sec = round(float(getattr(info, "length", 0.0) or 0.0), 2)
            web_rel = f"./audio/{slug}.mp3"
            book["audio_url"] = web_rel
            book["audio_file"] = web_rel
            book["mp3_path"] = web_rel
            book["summary_duration_sec"] = dur_sec
            book["summary_duration"] = fmt_mm_ss(dur_sec)
            book["summary_sample_rate"] = int(getattr(info, "sample_rate", 44100) or 44100)
            if not book.get("chapters"):
                book["total_audio_duration_sec"] = dur_sec
                book["total_duration"] = fmt_hh_mm_ss(dur_sec)
                book["total_audio_duration"] = book["total_duration"]
            updated += 1
    out = payload if isinstance(payload, dict) else {"books": books}
    if isinstance(out, dict):
        out["books"] = books
    LIBRARY_JSON_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return updated


def run_sync_dual_channel_audio(
    *,
    strict_128k_chapters: bool = True,
    force: bool = False,
    workers: int = 6,
) -> Dict[str, Any]:
    bgm_results = ensure_web_bgm_mp3s()

    audio_summary_files = sorted(p for p in AUDIO_DIR.glob("*.mp3") if p.is_file() and not p.name.startswith("._"))
    preview_files = (
        [AUDIO_CHAPTERS_DIR / "preview_hoaimy.mp3"]
        if (AUDIO_CHAPTERS_DIR / "preview_hoaimy.mp3").exists()
        else []
    )
    chapter_files = sorted(
        p
        for p in AUDIO_CHAPTERS_DIR.rglob("*.mp3")
        if p.is_file() and not p.name.startswith("._") and p.parent != AUDIO_CHAPTERS_DIR
    )

    audio_stats = _process_mp3_group(
        audio_summary_files,
        min_bitrate_bps=112000,
        force_reencode=force,
        workers=workers,
        label="AUDIO_SUMMARY",
    )
    preview_stats = _process_mp3_group(
        preview_files,
        min_bitrate_bps=112000,
        force_reencode=force,
        workers=1,
        label="AUDIO_PREVIEW",
    )
    chapter_min_br = 112000 if strict_128k_chapters else 60000
    chapter_stats = _process_mp3_group(
        chapter_files,
        min_bitrate_bps=chapter_min_br,
        force_reencode=force,
        workers=workers,
        label="AUDIO_CHAPTERS",
    )

    links_summary = sync_and_fix_audio_links()
    summary_audio_updated = _sync_summary_audio_metadata()

    report = {
        "bgm_tracks": bgm_results,
        "audio_summary": audio_stats,
        "audio_preview": preview_stats,
        "audio_chapters": chapter_stats,
        "links_sync": links_summary,
        "summary_audio_updated": summary_audio_updated,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[DUAL_CHANNEL_AUDIO_SYNC OK]", json.dumps(report, ensure_ascii=False))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Chuẩn hóa & đồng bộ âm thanh Dual-Channel cho Tủ Sách Tinh Hoa")
    parser.add_argument("--skip-128k-chapters", action="store_true", help="Bỏ qua nâng cấp 64k->128k nếu file chương đã đạt 44100Hz + Xing + ID3v2.3")
    parser.add_argument("--force", action="store_true", help="Ép mã hóa lại toàn bộ kể cả file đã đạt chuẩn")
    parser.add_argument("--workers", type=int, default=6, help="Số luồng FFmpeg song song (mặc định: 6)")
    args = parser.parse_args()

    report = run_sync_dual_channel_audio(
        strict_128k_chapters=not args.skip_128k_chapters,
        force=args.force,
        workers=args.workers,
    )
    total_err = (
        len(report["audio_summary"]["errors"])
        + len(report["audio_preview"]["errors"])
        + len(report["audio_chapters"]["errors"])
    )
    return 1 if total_err else 0


if __name__ == "__main__":
    raise SystemExit(main())
