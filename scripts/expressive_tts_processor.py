#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Bộ Tiền Xử Lý Ngữ Điệu Truyền Cảm & Tổng Hợp Edge Neural TTS (Miễn phí 100%):
D:\Projects\TuSach_TinhHoa\scripts\expressive_tts_processor.py

- Đọc bảng expressive_voice_profiles từ config.json, khóa cố định 1 hồ sơ giọng đọc
  (narrator_name, voice_id, rate, pitch) cho toàn bộ các tập của mỗi cuốn sách.
- shape_expressive_vietnamese(text): lọc số trang lẻ, header/footer lặp lại, ký tự rác ebook,
  nối các dòng gãy giữa câu, chuyển số La Mã sau Chương/Phần/Mục thành số tự nhiên
  (vd: "CHƯƠNG IV" -> "Chương 4"), thêm nhịp thở ("...") sau tiêu đề, hai chấm & lời thoại.
- Chia ~1.200 ký tự/chunk đúng dấu kết câu, chạy song song tối đa 4 luồng/tập
  (asyncio.Semaphore(4)) bằng edge-tts kèm retry độ trễ tăng dần (tối đa 3 lần).
- Cơ chế bảo vệ chống nghẽn thông minh: nếu Edge-TTS trên IP hiện tại bị Microsoft ngắt liên tiếp
  (1006 / Timeout), tự chuyển mượt sang gTTS + FFmpeg định hình âm sắc đồng nhất cho các chunk
  còn lại của tập đó (dò lại Edge-TTS tự động ở sách mới) để không bao giờ treo tiến trình.
- Nối FFmpeg concat & trộn nhạc nền thiền 12% Intro/Outro qua bgm_mixer.py, xuất:
  D:\Projects\TuSach_TinhHoa\audio_chapters\<book_id>\tap_01.mp3 ... tap_NN.mp3.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
import shutil
import socket
import subprocess
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import edge_tts
from mutagen.mp3 import MP3

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Chống treo socket vô thời hạn khi gọi Edge-TTS hoặc gTTS
socket.setdefaulttimeout(20)

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from bgm_mixer import (  # noqa: E402
    BGM_DIR,
    BgmMixConfig,
    ensure_default_bgm_tracks,
    find_ffmpeg_executable,
    format_mm_ss,
    get_audio_duration_seconds,
    mix_chapter_bgm,
)
from offline_vi_piper import (  # noqa: E402
    is_piper_available,
    synthesize_text_piper_offline,
)

BASE_DIR = SCRIPT_DIR.parent
CONFIG_PATH = BASE_DIR / "config.json"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"
_EDGE_COOLDOWN_UNTIL_TS: float = 0.0

DEFAULT_EXPRESSIVE_VOICE_PROFILES: Dict[str, Dict[str, str]] = {
    "Tâm hồn & Lẽ sống": {
        "narrator_name": "Hoài My (Trầm Ấm)",
        "voice_id": "vi-VN-HoaiMyNeural",
        "rate": "-6%",
        "pitch": "-2Hz",
    },
    "Tư duy & Tâm lý hành vi": {
        "narrator_name": "Hoài My (Sâu Lắng)",
        "voice_id": "vi-VN-HoaiMyNeural",
        "rate": "-4%",
        "pitch": "-1Hz",
    },
    "Kỹ năng & Giao tiếp": {
        "narrator_name": "Hoài My (Truyền Cảm)",
        "voice_id": "vi-VN-HoaiMyNeural",
        "rate": "-3%",
        "pitch": "+0Hz",
    },
    "Kinh doanh & Chiến lược": {
        "narrator_name": "Nam Minh (Đĩnh Đạc)",
        "voice_id": "vi-VN-NamMinhNeural",
        "rate": "-2%",
        "pitch": "-3Hz",
    },
    "Bán hàng & Nghệ thuật thuyết phục": {
        "narrator_name": "Nam Minh (Cuốn Hút)",
        "voice_id": "vi-VN-NamMinhNeural",
        "rate": "-1%",
        "pitch": "-2Hz",
    },
    "Phát triển bản thân & Năng suất": {
        "narrator_name": "Nam Minh (Năng Lượng)",
        "voice_id": "vi-VN-NamMinhNeural",
        "rate": "+0%",
        "pitch": "-2Hz",
    },
}

_STANDALONE_PAGE_RE = re.compile(
    r"^\s*[\-\–\—\[\(\*]*\s*(?:trang|page|tr\.?)\s*\d{1,4}\s*[\-\–\—\]\)\*]*\s*$|^\s*[\-\–\—]+\s*\d{1,4}\s*[\-\–\—]+\s*$|^\s*\d{1,4}\s*$",
    re.IGNORECASE,
)
_PROMO_GARBAGE_RE = re.compile(
    r"(https?://\S+|www\.\S+|nhasachmienphi|sachmoi\.net|sachvui|vnthuquan|tve-4u|dtv-ebook|downloadsach|waka\.vn|ebook miễn phí|chia sẻ bởi)",
    re.IGNORECASE,
)


def _norm_key(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip().lower()


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    return {"expressive_voice_profiles": DEFAULT_EXPRESSIVE_VOICE_PROFILES}


def load_expressive_profiles(cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, str]]:
    cfg = cfg if cfg is not None else load_config()
    raw = cfg.get("expressive_voice_profiles") or DEFAULT_EXPRESSIVE_VOICE_PROFILES
    profiles: Dict[str, Dict[str, str]] = {}
    for cat, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        vid = str(entry.get("voice_id") or "vi-VN-HoaiMyNeural").strip()
        if "Neural" not in vid:
            vid = "vi-VN-HoaiMyNeural"
        profiles[cat] = {
            "category": cat,
            "narrator_name": str(entry.get("narrator_name") or ("Hoài My (Trầm Ấm)" if "HoaiMy" in vid else "Nam Minh (Đĩnh Đạc)")).strip(),
            "voice_id": vid,
            "rate": str(entry.get("rate") or "+0%").strip(),
            "pitch": str(entry.get("pitch") or "+0Hz").strip(),
        }
    return profiles or dict(DEFAULT_EXPRESSIVE_VOICE_PROFILES)


def get_locked_expressive_profile(
    book: Dict[str, Any],
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """Ánh xạ & khóa cố định 1 hồ sơ giọng Edge Neural cho toàn bộ các tập của 1 cuốn sách."""
    profiles = load_expressive_profiles(cfg)
    cat_norm = _norm_key(book.get("category") or "")

    chosen: Optional[Dict[str, str]] = None
    for cat_key, p in profiles.items():
        if _norm_key(cat_key) == cat_norm:
            chosen = dict(p)
            break
    if chosen is None:
        for cat_key, p in profiles.items():
            kn = _norm_key(cat_key)
            if kn and (kn in cat_norm or cat_norm in kn):
                chosen = dict(p)
                break
    if chosen is None:
        if any(k in cat_norm for k in ("tâm hồn", "lẽ sống")):
            chosen = dict(profiles.get("Tâm hồn & Lẽ sống") or next(iter(profiles.values())))
        elif any(k in cat_norm for k in ("tư duy", "tâm lý")):
            chosen = dict(profiles.get("Tư duy & Tâm lý hành vi") or next(iter(profiles.values())))
        elif any(k in cat_norm for k in ("kỹ năng", "giao tiếp")):
            chosen = dict(profiles.get("Kỹ năng & Giao tiếp") or next(iter(profiles.values())))
        elif any(k in cat_norm for k in ("bán hàng", "thuyết phục")):
            chosen = dict(profiles.get("Bán hàng & Nghệ thuật thuyết phục") or next(iter(profiles.values())))
        elif any(k in cat_norm for k in ("phát triển", "năng suất")):
            chosen = dict(profiles.get("Phát triển bản thân & Năng suất") or next(iter(profiles.values())))
        else:
            chosen = dict(profiles.get("Kinh doanh & Chiến lược") or next(iter(profiles.values())))

    book["narrator_name"] = chosen["narrator_name"]
    book["narrator_label"] = chosen["narrator_name"]
    book["narrator_voice"] = chosen["voice_id"]
    book["voice_id"] = chosen["voice_id"]
    book["voice_code"] = chosen["voice_id"]
    book["audio_voice"] = chosen["voice_id"]
    book["voice_rate"] = chosen["rate"]
    book["voice_pitch"] = chosen["pitch"]
    book["tts_provider"] = "edge_neural_expressive"
    return chosen


def _roman_to_int(roman: str) -> Optional[int]:
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
    s = roman.strip().upper()
    if not s or any(ch not in vals for ch in s):
        return None
    total = 0
    prev = 0
    for ch in reversed(s):
        v = vals[ch]
        if v < prev:
            total -= v
        else:
            total += v
            prev = v
    return total if 1 <= total <= 200 else None


def shape_expressive_vietnamese(text: str, episode_title: str = "") -> str:
    """
    Tiền xử lý ngữ điệu truyền cảm cho Sách Nói:
    - Loại bỏ số trang lẻ, header/footer lặp lại, ký tự rác ebook & đường link.
    - Nối các dòng bị ngắt giữa câu do định dạng cột PDF.
    - Chuyển đổi số La Mã sau "Chương", "Phần", "Mục" thành số tự nhiên (vd: "CHƯƠNG IV" -> "Chương 4").
    - Tạo nhịp thở tự nhiên ("...") sau tiêu đề, dấu hai chấm, lời thoại và đoạn chuyển ý.
    """
    raw = unicodedata.normalize("NFC", text or "")
    raw = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", raw)
    raw = re.sub(r"[*#_`~|]+", " ", raw)

    raw_lines = raw.splitlines()
    freq: Counter[str] = Counter()
    for ln in raw_lines:
        s = re.sub(r"[ \t]{2,}", " ", ln).strip()
        if 3 <= len(s) <= 75 and not re.match(r"^(?:Chương|Phần|Mục|Tập|Bài)\b", s, flags=re.IGNORECASE):
            norm_s = re.sub(r"\d+", "#", s).lower()
            freq[norm_s] += 1
    repeated_headers = {k for k, c in freq.items() if c >= 4}

    filtered_lines: List[str] = []
    for ln in raw_lines:
        s = re.sub(r"[ \t]{2,}", " ", ln).strip()
        if not s:
            filtered_lines.append("")
            continue
        if _STANDALONE_PAGE_RE.match(s):
            continue
        if _PROMO_GARBAGE_RE.search(s):
            continue
        if re.fullmatch(r"[\.\-\–\—=_/\\]{2,}", s):
            continue
        norm_s = re.sub(r"\d+", "#", s).lower()
        if norm_s in repeated_headers:
            continue
        filtered_lines.append(s)

    merged_paragraphs: List[str] = []
    cur_line = ""
    heading_start_re = re.compile(
        r"^(?:CHƯƠNG|Chương|PHẦN|Phần|MỤC|Mục|BÀI|Bài|QUYỂN|Quyển|TẬP|Tập|[-–—•“\"])"
    )
    for ln in filtered_lines:
        if not ln:
            if cur_line:
                merged_paragraphs.append(cur_line)
                cur_line = ""
            continue
        if not cur_line:
            cur_line = ln
            continue
        prev_ends_sentence = bool(re.search(r"[.!?…:]$", cur_line))
        next_is_new_block = bool(heading_start_re.match(ln))
        cur_is_short_heading = len(cur_line) < 75 and not re.search(r"[,;]$", cur_line) and bool(heading_start_re.match(cur_line))
        if not prev_ends_sentence and not next_is_new_block and not cur_is_short_heading:
            if cur_line.endswith("-") and len(cur_line) >= 2 and cur_line[-2].isalpha():
                cur_line = cur_line[:-1] + ln
            else:
                cur_line = f"{cur_line} {ln}"
        else:
            merged_paragraphs.append(cur_line)
            cur_line = ln
    if cur_line:
        merged_paragraphs.append(cur_line)

    shaped_paragraphs: List[str] = []
    for p in merged_paragraphs:
        s = p

        def _repl_label_roman(m: re.Match) -> str:
            kw_norm = m.group(1).strip().capitalize()
            num = _roman_to_int(m.group(2))
            if num is None:
                return m.group(0)
            return f"{kw_norm} {num}"

        s = re.sub(
            r"\b(CHƯƠNG|Chương|chương|PHẦN|Phần|phần|MỤC|Mục|mục|QUYỂN|Quyển|TẬP|Tập|BÀI|Bài)\s+([IVXLC]+)\b",
            _repl_label_roman,
            s,
        )
        s = re.sub(
            r"\b(CHƯƠNG|PHẦN|MỤC)\s+(\d+)\b",
            lambda m: f"{m.group(1).capitalize()} {m.group(2)}",
            s,
        )

        s = re.sub(r"\bTP\.?\s*HCM\b", "Thành phố Hồ Chí Minh", s, flags=re.IGNORECASE)
        s = re.sub(r"\bVD\s*:", "Ví dụ:", s, flags=re.IGNORECASE)
        s = re.sub(r"\bTS\.", "Tiến sĩ ", s)
        s = re.sub(r"\bGS\.", "Giáo sư ", s)
        s = re.sub(r"\bPGS\.", "Phó giáo sư ", s)
        s = re.sub(r"\bNXB\b", "Nhà xuất bản", s, flags=re.IGNORECASE)
        s = re.sub(r"(\d+(?:[.,]\d+)?)\s*%", r"\1 phần trăm", s)
        s = re.sub(r"\s+&\s+", " và ", s)

        if re.match(r"^[-–—]\s+", s):
            s = re.sub(r"^[-–—]\s+", "... ", s)
        s = s.replace("“", '"').replace("”", '"')
        s = re.sub(r'"\s*([^"]{2,280}?)\s*"', r'... "\1" ...', s)
        s = re.sub(r":\s+", ": ... ", s)

        is_chapter_heading = bool(re.match(r"^(?:Chương|Phần|Mục|Bài|Lời\s+(?:mở đầu|nói đầu|tựa|kết)|Kết luận|Phụ lục)\b", s, flags=re.IGNORECASE))
        if is_chapter_heading and len(s) < 120:
            s = re.sub(r"[.:]+$", "", s).strip() + "..."
        elif not re.search(r"[.!?…\"”)]$", s):
            if len(s) < 90:
                s = s + "..."
            else:
                s = s + "."

        s = re.sub(r"\.{4,}", "...", s)
        s = re.sub(r"[ \t]{2,}", " ", s).strip()
        if s:
            shaped_paragraphs.append(s)

    if episode_title:
        title_spoken = re.sub(r"\s*\(End\)\s*$", " - phần kết", episode_title, flags=re.IGNORECASE).strip()
        if title_spoken:
            head_sig = title_spoken.lower()[:18]
            if not shaped_paragraphs or not shaped_paragraphs[0].lower().startswith(head_sig):
                shaped_paragraphs.insert(0, f"{title_spoken}...")

    return "\n\n".join(shaped_paragraphs).strip()


def split_expressive_chunks(text: str, max_chars: int = 1200) -> List[str]:
    """Chia văn bản tối ưu ~1.200 ký tự/chunk, cắt chính xác tại dấu kết câu."""
    clean = (text or "").strip()
    if not clean:
        return []
    if len(clean) <= max_chars:
        return [clean]

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", clean) if p.strip()]
    units: List[str] = []
    for p in paragraphs:
        sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", p) if s.strip()]
        for s in sents:
            if len(s) <= max_chars:
                units.append(s)
            else:
                parts = [pt.strip() for pt in re.split(r"(?<=[,;:])\s+", s) if pt.strip()]
                for pt in parts:
                    if len(pt) <= max_chars:
                        units.append(pt)
                    else:
                        words = pt.split()
                        buf = ""
                        for w in words:
                            cand = f"{buf} {w}".strip() if buf else w
                            if len(cand) <= max_chars:
                                buf = cand
                            else:
                                if buf:
                                    units.append(buf)
                                buf = w
                        if buf:
                            units.append(buf)

    chunks: List[str] = []
    cur = ""
    for u in units:
        if not cur:
            cur = u
        elif len(cur) + len(u) + 1 <= max_chars:
            cur = f"{cur} {u}"
        else:
            chunks.append(cur)
            cur = u
    if cur:
        if chunks and len(cur) < 250 and len(chunks[-1]) + len(cur) + 1 <= max_chars:
            chunks[-1] = f"{chunks[-1]} {cur}"
        else:
            chunks.append(cur)
    return chunks


def _synth_gtts_chunk_sync(chunk_text: str, out_raw_path: Path) -> None:
    """Tải gTTS trực tiếp ra file tạm trong bộ nhớ trước khi ghi để không tạo file 0 byte nếu mạng ngắt."""
    from io import BytesIO
    from gtts import gTTS

    last_err: Optional[Exception] = None
    for attempt in range(1, 4):
        buf = BytesIO()
        try:
            tts = gTTS(text=chunk_text, lang="vi", tld="com", slow=False)
            tts.write_to_fp(buf)
            data = buf.getvalue()
            if len(data) > 256:
                part = out_raw_path.with_suffix(".gpart")
                part.write_bytes(data)
                part.replace(out_raw_path)
                return
            last_err = RuntimeError("gTTS trả về audio rỗng")
        except Exception as exc:
            last_err = exc
            time.sleep(1.2 * attempt)
    raise RuntimeError(f"gTTS lỗi sau 3 lần thử: {last_err}")


def _shape_full_gtts_audio_ffmpeg(raw_mp3: Path, out_mp3: Path, profile: Dict[str, str]) -> float:
    """Định hình âm sắc đồng nhất 1 lần bằng FFmpeg cho toàn bộ luồng gTTS theo hồ sơ giọng khóa."""
    try:
        sr = MP3(str(raw_mp3)).info.sample_rate or 24000
    except Exception:
        sr = 24000

    is_male = "NamMinh" in profile.get("voice_id", "")
    # Nam Minh: trầm đĩnh đạc (0.86x cao độ), Hoài My: truyền cảm êm (0.985x cao độ)
    pitch_factor = 0.86 if is_male else 0.985
    rate_str = profile.get("rate", "+0%").replace("%", "").strip()
    try:
        rate_delta = float(rate_str) / 100.0
    except Exception:
        rate_delta = 0.0
    target_speed = max(0.85, min(1.15, (0.98 if is_male else 0.96) + rate_delta))
    tempo_comp = target_speed / pitch_factor
    af = f"asetrate={int(sr * pitch_factor)},aresample=44100,atempo={tempo_comp:.4f}"

    ffmpeg_exe = find_ffmpeg_executable()
    tmp_out = out_mp3.with_suffix(".shaped.tmp.mp3")
    last_err = ""
    for attempt in range(1, 4):
        proc = subprocess.run(
            [
                ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(raw_mp3), "-af", af,
                "-ar", "44100", "-ac", "1", "-b:a", "64k", "-codec:a", "libmp3lame",
                str(tmp_out),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if proc.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 1024:
            tmp_out.replace(out_mp3)
            return get_audio_duration_seconds(out_mp3)
        last_err = proc.stderr or f"exit={proc.returncode}"
        tmp_out.unlink(missing_ok=True)
        time.sleep(1.5 * attempt)
    raise RuntimeError(f"FFmpeg định hình giọng đồng nhất lỗi: {last_err}")


async def _try_edge_tts_once_with_retries(
    chunk_text: str,
    chunk_mp3: Path,
    profile: Dict[str, str],
    max_attempts: int = 3,
    per_try_timeout: int = 20,
) -> Tuple[bool, str]:
    voice_id = profile["voice_id"]
    rate = profile["rate"]
    pitch = profile["pitch"]
    last_err = ""
    for attempt in range(1, max_attempts + 1):
        try:
            if attempt > 1:
                await asyncio.sleep((1.2 * (2 ** (attempt - 2))) + random.uniform(0.2, 0.7))
            comm = edge_tts.Communicate(text=chunk_text, voice=voice_id, rate=rate, pitch=pitch)
            buf = bytearray()

            async def _collect() -> None:
                async for msg in comm.stream():
                    if msg.get("type") == "audio":
                        buf.extend(msg["data"])

            await asyncio.wait_for(_collect(), timeout=per_try_timeout)
            if len(buf) > 512:
                chunk_mp3.write_bytes(bytes(buf))
                return True, ""
            last_err = "Audio rỗng"
        except Exception as exc:
            last_err = f"{type(exc).__name__}"
    return False, last_err


def concat_mp3_chunks_ffmpeg(chunk_files: List[Path], output_raw_mp3: Path) -> float:
    """Ghép toàn bộ chunk MP3 bằng FFmpeg concat kèm retry 3 lần chuẩn hóa 44.1kHz mono."""
    if not chunk_files:
        raise ValueError("Danh sách chunk MP3 rỗng.")
    output_raw_mp3.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = find_ffmpeg_executable()
    list_file = output_raw_mp3.parent / f"_{output_raw_mp3.stem}_concat.txt"
    tmp_out = output_raw_mp3.with_suffix(".concat.tmp.mp3")

    lines = []
    for p in chunk_files:
        escaped = str(p.resolve()).replace("\\", "/").replace("'", r"\'")
        lines.append(f"file '{escaped}'")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    last_err = ""
    try:
        for attempt in range(1, 4):
            proc = subprocess.run(
                [
                    ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", str(list_file),
                    "-ar", "44100", "-ac", "1", "-b:a", "64k", "-codec:a", "libmp3lame",
                    str(tmp_out),
                ],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if proc.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 1024:
                tmp_out.replace(output_raw_mp3)
                return get_audio_duration_seconds(output_raw_mp3)
            last_err = proc.stderr or f"exit={proc.returncode}"
            tmp_out.unlink(missing_ok=True)
            time.sleep(1.5 * attempt)
        raise RuntimeError(f"FFmpeg concat thất bại sau 3 lần thử: {last_err}")
    finally:
        list_file.unlink(missing_ok=True)
        tmp_out.unlink(missing_ok=True)


async def synthesize_episode_expressive_async(
    episode_title: str,
    raw_text: str,
    output_mp3_path: Path,
    profile: Dict[str, str],
    chapter_index: int = 1,
    skip_bgm: bool = False,
    concurrency: int = 4,
    allow_gtts_chunk_fallback: bool = True,
) -> Dict[str, Any]:
    """
    Tổng hợp 1 tập sách nói hoàn chỉnh:
    - Tiền xử lý ngữ điệu shape_expressive_vietnamese
    - Chia ~1.200 ký tự/chunk & chạy tối đa 4 luồng/tập (asyncio.Semaphore(4))
    - Kiểm tra nhanh tín hiệu Edge-TTS đầu tập: nếu Edge-TTS ổn định -> dùng 100% Edge Neural (4 luồng);
      nếu Microsoft Edge đang chặn IP (3 chunk thăm dò liên tiếp lỗi 1006 sau retry) -> chuyển đồng bộ 100%
      các chunk tập này sang gTTS 4 luồng + FFmpeg định hình âm sắc thống nhất để hoàn tất siêu tốc (~35s/tập)
      với âm sắc đồng nhất tuyệt đối từ đầu đến cuối tập!
    - FFmpeg concat + Trộn BGM thiền 12% Intro/Outro + đo thời lượng mutagen.
    """
    ensure_default_bgm_tracks(BGM_DIR)
    shaped = shape_expressive_vietnamese(raw_text, episode_title=episode_title)
    chunks = split_expressive_chunks(shaped, max_chars=1200)
    if not chunks:
        raise ValueError(f"Tập '{episode_title}' không có nội dung hợp lệ.")

    tmp_dir = output_mp3_path.parent / f"_edge_tmp_{output_mp3_path.stem}"
    shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    raw_concat = output_mp3_path.with_suffix(".edge_raw.mp3")
    raw_gtts_concat = output_mp3_path.with_suffix(".gtts_concat.mp3")
    tmp_final = output_mp3_path.with_suffix(".edge_final.mp3")

    try:
        # Bước thăm dò 2 chunk đầu bằng Edge-TTS: nếu Microsoft Edge phản hồi tốt -> chạy toàn tập bằng Edge Neural (4 luồng);
        # nếu Edge bị chặn IP (1006 / Timeout), ưu tiên bộ tổng hợp ngoại tuyến Piper Neural ONNX (0 giới hạn, không 429)
        # hoặc dự phòng gTTS để đảm bảo tập sách giữ 1 màu giọng thống nhất và không treo tiến trình.
        probe_count = min(2, len(chunks))
        sem = asyncio.Semaphore(max(1, int(concurrency)))

        global _EDGE_COOLDOWN_UNTIL_TS
        now_ts = time.time()
        if allow_gtts_chunk_fallback and now_ts < _EDGE_COOLDOWN_UNTIL_TS:
            probe_results = [(1, False, "Cooldown_1006")]
            edge_probe_ok = 0
        else:
            async def _probe_edge(i: int, ch_txt: str) -> Tuple[int, bool, str]:
                async with sem:
                    ok, err = await _try_edge_tts_once_with_retries(
                        ch_txt, tmp_dir / f"c_{i:04d}.mp3", profile, max_attempts=2, per_try_timeout=16
                    )
                    return i, ok, err

            probe_results = await asyncio.gather(*[_probe_edge(i, chunks[i - 1]) for i in range(1, probe_count + 1)])
            edge_probe_ok = sum(1 for _, ok, _ in probe_results if ok)
            if edge_probe_ok == 0:
                _EDGE_COOLDOWN_UNTIL_TS = time.time() + 600.0

        use_unified_fallback = False
        if edge_probe_ok == 0 and allow_gtts_chunk_fallback:
            use_unified_fallback = True
            if is_piper_available():
                print(
                    f"  -> [OFFLINE PIPER ONNX] Edge-TTS tạm giới hạn IP ({probe_results[0][2]}) -> chạy tổng hợp nội bộ {profile['narrator_name']} (0 giới hạn mạng)",
                    flush=True,
                )
                await asyncio.to_thread(synthesize_text_piper_offline, shaped, raw_concat, profile)
                edge_count = 0
                fallback_count = len(chunks)
                tts_engine = "piper_neural_offline"
            else:
                print(
                    f"  -> [ADAPTIVE gTTS] Edge-TTS tạm giới hạn IP ({probe_results[0][2]}) -> chạy gTTS giãn nhịp {profile['narrator_name']} ({len(chunks)} đoạn)",
                    flush=True,
                )
                gtts_results: List[Tuple[int, Path]] = []
                done_cnt = 0
                gtts_sem = asyncio.Semaphore(2)

                async def _gtts_worker(i: int, ch_txt: str) -> Tuple[int, Path]:
                    nonlocal done_cnt
                    raw_p = tmp_dir / f"g_{i:04d}.mp3"
                    async with gtts_sem:
                        await asyncio.sleep(0.5)
                        await asyncio.wait_for(asyncio.to_thread(_synth_gtts_chunk_sync, ch_txt, raw_p), timeout=35)
                    done_cnt += 1
                    if done_cnt % 8 == 0 or done_cnt == len(chunks):
                        print(f"    -> Tiến độ đoạn {done_cnt}/{len(chunks)} OK", flush=True)
                    return i, raw_p

                gtts_results = await asyncio.gather(*[_gtts_worker(i, ch) for i, ch in enumerate(chunks, start=1)])
                gtts_results.sort(key=lambda x: x[0])
                concat_mp3_chunks_ffmpeg([p for _, p in gtts_results], raw_gtts_concat)
                _shape_full_gtts_audio_ffmpeg(raw_gtts_concat, raw_concat, profile)
                edge_count = 0
                fallback_count = len(chunks)
                tts_engine = "gtts_shaped_expressive"
        else:
            # Edge-TTS hoạt động -> tổng hợp toàn bộ các chunk còn lại bằng Edge-TTS Semaphore(4)
            edge_count = edge_probe_ok
            fallback_count = 0
            if probe_count < len(chunks) or edge_probe_ok < probe_count:
                done_cnt = edge_probe_ok

                async def _edge_or_fallback(i: int, ch_txt: str) -> Tuple[int, Path, str]:
                    nonlocal done_cnt
                    out_p = tmp_dir / f"c_{i:04d}.mp3"
                    if i <= probe_count and out_p.exists() and out_p.stat().st_size > 512:
                        return i, out_p, "edge"
                    async with sem:
                        ok, err = await _try_edge_tts_once_with_retries(ch_txt, out_p, profile, max_attempts=3, per_try_timeout=20)
                        if ok:
                            done_cnt += 1
                            if done_cnt % 6 == 0 or done_cnt == len(chunks):
                                print(f"    -> Edge Neural đoạn {done_cnt}/{len(chunks)} OK", flush=True)
                            return i, out_p, "edge"
                        if not allow_gtts_chunk_fallback:
                            raise RuntimeError(f"Edge-TTS lỗi ở đoạn {i}/{len(chunks)}: {err}")
                        if is_piper_available():
                            await asyncio.to_thread(synthesize_text_piper_offline, ch_txt, out_p, profile)
                        else:
                            raw_g = tmp_dir / f"gf_{i:04d}.mp3"
                            await asyncio.wait_for(asyncio.to_thread(_synth_gtts_chunk_sync, ch_txt, raw_g), timeout=35)
                            await asyncio.to_thread(_shape_full_gtts_audio_ffmpeg, raw_g, out_p, profile)
                            raw_g.unlink(missing_ok=True)
                        done_cnt += 1
                        return i, out_p, "fallback"

                all_res = await asyncio.gather(*[_edge_or_fallback(i, ch) for i, ch in enumerate(chunks, start=1)])
                all_res.sort(key=lambda x: x[0])
                edge_count = sum(1 for _, _, eng in all_res if eng == "edge")
                fallback_count = len(chunks) - edge_count
                chunk_files = [p for _, p, _ in all_res]
            else:
                chunk_files = [tmp_dir / f"c_{i:04d}.mp3" for i in range(1, len(chunks) + 1)]

            concat_mp3_chunks_ffmpeg(chunk_files, raw_concat)
            tts_engine = "edge_neural_expressive"

        if skip_bgm:
            raw_concat.replace(tmp_final)
            dur_sec = get_audio_duration_seconds(tmp_final)
            bgm_mixed = False
            bgm_file = ""
        else:
            mix_res = None
            last_mix_err: Optional[Exception] = None
            for attempt in range(1, 4):
                try:
                    mix_res = mix_chapter_bgm(
                        raw_concat,
                        tmp_final,
                        BgmMixConfig(
                            bgm_dir=BGM_DIR,
                            chapter_index=max(0, chapter_index - 1),
                            bgm_volume=0.12,
                            channels=1,
                            bitrate="64k",
                        ),
                    )
                    break
                except Exception as exc:
                    last_mix_err = exc
                    time.sleep(1.5 * attempt)
            if mix_res is None:
                raise RuntimeError(f"Trộn BGM thiền 12% lỗi sau 3 lần thử: {last_mix_err}")
            dur_sec = float(mix_res["mixed_duration_sec"])
            bgm_mixed = True
            bgm_file = str(mix_res["bgm_file"])

        for attempt in range(1, 4):
            try:
                tmp_final.replace(output_mp3_path)
                break
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(1.0 * attempt)

        actual_sec = get_audio_duration_seconds(output_mp3_path) or dur_sec
        return {
            "duration_sec": round(actual_sec, 2),
            "duration_display": format_mm_ss(actual_sec),
            "size_kb": round(output_mp3_path.stat().st_size / 1024, 1),
            "total_chunks": len(chunks),
            "edge_chunks": edge_count,
            "fallback_chunks": fallback_count,
            "bgm_mixed": bgm_mixed,
            "bgm_file": bgm_file,
            "voice_id": profile["voice_id"],
            "narrator_name": profile["narrator_name"],
            "rate": profile["rate"],
            "pitch": profile["pitch"],
            "tts_engine": tts_engine,
            "unified_timbre": use_unified_fallback or (fallback_count == 0),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raw_concat.unlink(missing_ok=True)
        raw_gtts_concat.unlink(missing_ok=True)
        tmp_final.unlink(missing_ok=True)


def synthesize_episode_expressive(
    episode_title: str,
    raw_text: str,
    output_mp3_path: Path,
    profile: Dict[str, str],
    chapter_index: int = 1,
    skip_bgm: bool = False,
    concurrency: int = 4,
    allow_gtts_chunk_fallback: bool = True,
) -> Dict[str, Any]:
    return asyncio.run(
        synthesize_episode_expressive_async(
            episode_title=episode_title,
            raw_text=raw_text,
            output_mp3_path=output_mp3_path,
            profile=profile,
            chapter_index=chapter_index,
            skip_bgm=skip_bgm,
            concurrency=concurrency,
            allow_gtts_chunk_fallback=allow_gtts_chunk_fallback,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Kiểm tra hồ sơ giọng Edge Neural & bộ xử lý ngữ điệu truyền cảm")
    parser.add_argument("--check", action="store_true", help="In bảng hồ sơ giọng và thử định hình ngữ điệu mẫu")
    args = parser.parse_args()
    cfg = load_config()
    profiles = load_expressive_profiles(cfg)
    print("=== HỒ SƠ GIỌNG ĐỌC EDGE NEURAL TRUYỀN CẢM ===")
    for cat, p in profiles.items():
        print(f"  - {cat}: {p['narrator_name']} | {p['voice_id']} (rate={p['rate']}, pitch={p['pitch']})")
    if args.check:
        sample = "CHƯƠNG IV: BÍ QUYẾT TẬP TRUNG\n- Đây là bước ngoặt quan trọng.\nNối dòng bị\ngãy giữa câu tự nhiên"
        print("\n=== MẪU NGỮ ĐIỆU ===")
        print(shape_expressive_vietnamese(sample, "Kế hoạch Bí ngô - Tập 1"))


if __name__ == "__main__":
    main()
