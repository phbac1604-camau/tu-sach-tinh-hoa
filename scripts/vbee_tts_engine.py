#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Module Chuyển Đổi Giọng Đọc Vbee Đa Chế Độ & Đồng Nhất (D:\Projects\TuSach_TinhHoa\scripts\vbee_tts_engine.py):
- Đọc bảng ánh xạ vbee_voice_mapping trong config.json, khóa cố định 1 cặp
  (voice_code, narrator_name, speed) cho toàn bộ các tập của mỗi cuốn sách.
- Tiền xử lý văn bản tiếng Việt tự nhiên (ngắt nghỉ, số La Mã, viết tắt) & chia đoạn
  chuẩn xác trên ranh giới câu (1.500 - 1.800 ký tự/chunk).
- Hỗ trợ 2 phương thức gọi Vbee tự động:
  + Phương thức 1 (Vbee Cloud API): khi VBEE_APP_ID và VBEE_TOKEN có giá trị trong .env
    (gọi https://vbee.vn/api/v1/tts).
  + Phương thức 2 (Vbee Studio qua Chrome CDP http://127.0.0.1:9222): kết nối Playwright tới
    trình duyệt tự động hóa (profile D:\Chrome_Profiles\Vbee_Auto), chọn đúng nghệ sĩ Vbee,
    tốc độ đọc, chuyển từng chunk, tải MP3 về thư mục tạm.
- Ghép toàn bộ chunk MP3 bằng FFmpeg, trộn nhạc nền thiền 12% Intro/Outro qua bgm_mixer.py,
  đo chính xác thời lượng bằng mutagen và lưu checkpoint sau từng tập vào data/books_library.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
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

DEFAULT_CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
DEFAULT_VBEE_PROFILE = Path(r"D:\Chrome_Profiles\Vbee_Auto")
DEFAULT_VBEE_CDP_URL = "http://127.0.0.1:9222"
DEFAULT_VBEE_STUDIO_URL = "https://studio.vbee.vn/studio/text-to-speech?aff=4790a28b-4f57-4f3d-b7c8-8118608e3781"
DEFAULT_VBEE_API_URL = "https://vbee.vn/api/v1/tts"

DEFAULT_VBEE_VOICE_MAPPING: Dict[str, Dict[str, Any]] = {
    "Tâm hồn & Lẽ sống": {
        "voice_code": "hn_female_ngochuyen_full_48k-fhg",
        "narrator_name": "Ngọc Huyền",
        "studio_name": "HN - Ngọc Huyền",
        "display_name": "Ngọc Huyền (Vbee - Truyền cảm)",
        "speed": 0.95,
    },
    "Tư duy & Tâm lý hành vi": {
        "voice_code": "sg_female_thaotrinh_full_48k-fhg",
        "narrator_name": "Thảo Trinh",
        "studio_name": "SG - Thảo Trinh",
        "display_name": "Thảo Trinh (Vbee - Sâu lắng)",
        "speed": 0.96,
    },
    "Kinh doanh & Chiến lược": {
        "voice_code": "hn_male_manhdung_news_48k-fhg",
        "narrator_name": "Mạnh Dũng",
        "studio_name": "HN - Mạnh Dũng",
        "display_name": "Mạnh Dũng (Vbee - Đĩnh đạc)",
        "speed": 1.0,
    },
    "Bán hàng & Nghệ thuật thuyết phục": {
        "voice_code": "sg_male_minhhoang_full_48k-fhg",
        "narrator_name": "Minh Hoàng",
        "studio_name": "SG - Minh Hoàng",
        "display_name": "Minh Hoàng (Vbee - Cuốn hút)",
        "speed": 1.02,
    },
    "Phát triển bản thân & Năng suất": {
        "voice_code": "hn_female_maiphuong_vdts_48k-fhg",
        "narrator_name": "Mai Phương",
        "studio_name": "HN - Mai Phương",
        "display_name": "Mai Phương (Vbee - Năng lượng)",
        "speed": 1.0,
    },
    "Kỹ năng & Giao tiếp": {
        "voice_code": "hue_female_huonggiang_full_48k-fhg",
        "narrator_name": "Hương Giang",
        "studio_name": "Huế - Hương Giang",
        "display_name": "Hương Giang (Vbee - Ấm áp)",
        "speed": 0.98,
    },
}

_VI_NUM_UNITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


class VbeeError(RuntimeError):
    """Lỗi nền tảng của bộ chuyển đổi Vbee."""


class VbeeQuotaExceededError(VbeeError):
    """Tài khoản Vbee hết điểm / ký tự hoặc không đủ điểm cho đoạn văn bản."""

    def __init__(self, message: str, available: int = 0, needed: int = 0) -> None:
        super().__init__(message)
        self.available = available
        self.needed = needed


class VbeeAuthError(VbeeError):
    """Chưa đăng nhập Vbee Studio hoặc thiếu VBEE_APP_ID / VBEE_TOKEN."""


class VbeeCaptchaRequiredError(VbeeError):
    """Vbee Studio yêu cầu xác minh CAPTCHA tương tác (dừng an toàn, không vượt kiểm tra)."""


def _norm_key(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip().lower()


def load_config() -> Dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    return {"vbee_voice_mapping": DEFAULT_VBEE_VOICE_MAPPING}


def _int_to_vi_words(n: int) -> str:
    if n <= 0 or n >= 100:
        return str(n)
    if n < 10:
        return _VI_NUM_UNITS[n]
    tens, ones = divmod(n, 10)
    if tens == 1:
        if ones == 0:
            return "mười"
        if ones == 5:
            return "mười lăm"
        return f"mười {_VI_NUM_UNITS[ones]}"
    base = f"{_VI_NUM_UNITS[tens]} mươi"
    if ones == 0:
        return base
    if ones == 1:
        return f"{base} mốt"
    if ones == 4:
        return f"{base} tư"
    if ones == 5:
        return f"{base} lăm"
    return f"{base} {_VI_NUM_UNITS[ones]}"


def _roman_to_int(s: str) -> Optional[int]:
    val_map = {"I": 1, "V": 5, "X": 10, "L": 50}
    s_up = s.strip().upper()
    if not s_up or any(ch not in val_map for ch in s_up):
        return None
    total = 0
    prev = 0
    for ch in reversed(s_up):
        v = val_map[ch]
        if v < prev:
            total -= v
        else:
            total += v
            prev = v
    return total if 1 <= total <= 60 else None


def load_vbee_voice_mapping(cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, Any]]:
    cfg = cfg if cfg is not None else load_config()
    raw_map = cfg.get("vbee_voice_mapping") or DEFAULT_VBEE_VOICE_MAPPING
    mapping: Dict[str, Dict[str, Any]] = {}
    for cat_name, entry in raw_map.items():
        if not isinstance(entry, dict):
            continue
        disp = str(entry.get("display_name") or "").strip()
        narrator = str(entry.get("narrator_name") or "").strip()
        if not narrator and disp:
            narrator = disp.split("(", 1)[0].strip()
        voice_code = str(entry.get("voice_code") or "hn_female_ngochuyen_full_48k-fhg").strip()
        # Sửa tự động mã giọng Hương Giang nếu file cấu hình cũ ghi nhầm sg_female_
        if "huonggiang" in voice_code and voice_code.startswith("sg_"):
            voice_code = "hue_female_huonggiang_full_48k-fhg"
        studio_name = str(entry.get("studio_name") or "").strip()
        if not studio_name:
            if voice_code.startswith("hn_"):
                studio_name = f"HN - {narrator}"
            elif voice_code.startswith("sg_"):
                studio_name = f"SG - {narrator}"
            elif voice_code.startswith("hue_"):
                studio_name = f"Huế - {narrator}"
            else:
                studio_name = narrator
        mapping[cat_name] = {
            "category": cat_name,
            "voice_code": voice_code,
            "narrator_name": narrator or "Ngọc Huyền",
            "narrator_label": disp or f"{narrator} (Vbee)",
            "studio_name": studio_name,
            "speed": float(entry.get("speed") or 1.0),
        }
    return mapping or dict(DEFAULT_VBEE_VOICE_MAPPING)


def get_locked_vbee_voice_for_book(
    book: Dict[str, Any],
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Ánh xạ cố định 1 giọng đọc Vbee duy nhất cho cả cuốn sách từ Tập 1 đến Tập N (End).
    Ưu tiên giữ khóa nếu cuốn sách đã gắn voice_code Vbee hợp lệ trong vbee_voice_mapping;
    ngược lại ánh xạ chính xác theo nhóm chủ đề category.
    """
    mapping = load_vbee_voice_mapping(cfg)
    cat_norm = _norm_key(book.get("category") or "")

    # 1) Ánh xạ trực tiếp theo category
    chosen: Optional[Dict[str, Any]] = None
    for cat_key, profile in mapping.items():
        if _norm_key(cat_key) == cat_norm:
            chosen = dict(profile)
            break

    if chosen is None:
        for cat_key, profile in mapping.items():
            kn = _norm_key(cat_key)
            if kn and (kn in cat_norm or cat_norm in kn):
                chosen = dict(profile)
                break

    if chosen is None:
        # Dự phòng theo từ khóa chủ đề
        if any(k in cat_norm for k in ("tư duy", "tâm lý")):
            chosen = dict(mapping.get("Tư duy & Tâm lý hành vi") or next(iter(mapping.values())))
        elif any(k in cat_norm for k in ("kinh doanh", "chiến lược")):
            chosen = dict(mapping.get("Kinh doanh & Chiến lược") or next(iter(mapping.values())))
        elif any(k in cat_norm for k in ("bán hàng", "thuyết phục", "marketing")):
            chosen = dict(mapping.get("Bán hàng & Nghệ thuật thuyết phục") or next(iter(mapping.values())))
        elif any(k in cat_norm for k in ("phát triển", "năng suất", "thói quen")):
            chosen = dict(mapping.get("Phát triển bản thân & Năng suất") or next(iter(mapping.values())))
        elif any(k in cat_norm for k in ("kỹ năng", "giao tiếp")):
            chosen = dict(mapping.get("Kỹ năng & Giao tiếp") or next(iter(mapping.values())))
        else:
            chosen = dict(mapping.get("Tâm hồn & Lẽ sống") or next(iter(mapping.values())))

    # Nếu cuốn sách đã có voice_code Vbee hợp lệ được khóa từ trước (và không phải Edge-TTS cũ), tôn trọng khóa
    existing_vc = str(book.get("voice_code") or "").strip()
    if existing_vc and "Neural" not in existing_vc:
        for profile in mapping.values():
            if profile["voice_code"] == existing_vc:
                chosen = dict(profile)
                break

    # Khóa chặt thông tin giọng Vbee vào object sách để đồng bộ xuyên suốt Tập 1 -> Tập N (End)
    book["voice_code"] = chosen["voice_code"]
    book["narrator_name"] = chosen["narrator_name"]
    book["narrator_voice"] = chosen["voice_code"]
    book["audio_voice"] = chosen["voice_code"]
    book["narrator_label"] = chosen["narrator_label"]
    book["voice_speed"] = chosen["speed"]
    book["tts_provider"] = "vbee"
    return chosen


def preprocess_text_for_vbee(text: str, episode_title: str = "") -> str:
    """
    Tiền xử lý văn bản tiếng Việt giúp Vbee AIVoice đọc truyền cảm, tự nhiên:
    - Làm sạch markdown & link rác
    - Chuyển số La Mã trong tiêu đề chương/phần/đề mục sang chữ tiếng Việt
    - Mở rộng các từ viết tắt phổ biến (TP.HCM, VD, GS, TS, PGS, ThS, BS, NXB, %, &)
    - Thêm dấu ngắt nghỉ tự nhiên sau tiêu đề tập và giữa các đoạn hội thoại
    """
    body = unicodedata.normalize("NFC", text or "")
    body = re.sub(r"https?://\S+", " ", body)
    body = re.sub(r"[*#_`~>|]+", " ", body)
    body = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", body)
    body = re.sub(r"[=_\-]{4,}", "\n", body)

    # Thay thế từ viết tắt tiếng Việt phổ biến
    abbr_rules: List[Tuple[str, str]] = [
        (r"\bTP\.?\s*HCM\b", "Thành phố Hồ Chí Minh"),
        (r"\bTP\.?\s*Hà Nội\b", "Thành phố Hà Nội"),
        (r"\bPGS\.?\s*TS\.?", "Phó giáo sư tiến sĩ "),
        (r"\bGS\.?\s*TS\.?", "Giáo sư tiến sĩ "),
        (r"\bPGS\.", "Phó giáo sư "),
        (r"\bGS\.", "Giáo sư "),
        (r"\bTS\.", "Tiến sĩ "),
        (r"\bThS\.", "Thạc sĩ "),
        (r"\bBS\.", "Bác sĩ "),
        (r"\bNXB\b", "Nhà xuất bản"),
        (r"\bVD\s*:", "Ví dụ:"),
        (r"\bSĐT\b", "số điện thoại"),
        (r"\btr\.\s*(\d+)", r"trang \1"),
        (r"(\d+(?:[.,]\d+)?)\s*%", r"\1 phần trăm"),
        (r"\s+&\s+", " và "),
    ]
    for pat, repl in abbr_rules:
        body = re.sub(pat, repl, body, flags=re.IGNORECASE)

    # Chuyển số La Mã sau Chương / Phần / Mục / Quyển / Tập / Bài / Đề mục đầu dòng
    def _repl_heading_roman(m: re.Match) -> str:
        prefix = m.group(1)
        roman = m.group(2)
        num = _roman_to_int(roman)
        if num is None:
            return m.group(0)
        return f"{prefix}{_int_to_vi_words(num)}"

    body = re.sub(
        r"\b(Chương\s+|CHƯƠNG\s+|Phần\s+|PHẦN\s+|Quyển\s+|QUYỂN\s+|Mục\s+|Tập\s+|Bài\s+)([IVXL]+)\b",
        _repl_heading_roman,
        body,
    )
    body = re.sub(
        r"(?m)^(\s*)([IVXL]{1,5})([\.\:\-\)]\s+)",
        lambda m: f"{m.group(1)}{_int_to_vi_words(_roman_to_int(m.group(2)) or 0)}{m.group(3)}"
        if _roman_to_int(m.group(2))
        else m.group(0),
        body,
    )

    # Chuẩn hóa hội thoại & ngắt nghỉ đoạn văn
    lines: List[str] = []
    for raw_line in body.splitlines():
        ln = re.sub(r"[ \t]{2,}", " ", raw_line).strip()
        if not ln:
            continue
        # Bỏ qua dòng chỉ toàn ký tự dấu câu hoặc số trang trơ trọi
        if re.fullmatch(r"[\d\.\-\–—\s/]+", ln) and len(ln) <= 8:
            continue
        # Thêm dấu chấm ngắt nhịp nếu dòng ngắn trông như tiêu đề mục chưa có dấu kết câu
        if len(ln) < 95 and not re.search(r"[.!?…:;,\"”)]$", ln):
            ln = ln + "."
        # Hội thoại mở đầu dấu gạch ngang: tạo nhịp nghỉ trước lượt nói
        if re.match(r"^[-–—]\s+", ln):
            ln = re.sub(r"^[-–—]\s+", ", ", ln)
        lines.append(ln)

    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    if episode_title:
        title_clean = re.sub(r"\s*\(End\)\s*$", " - phần kết", episode_title, flags=re.IGNORECASE).strip()
        if title_clean and not cleaned.lower().startswith(title_clean.lower()[:20]):
            cleaned = f"{title_clean}...\n\n{cleaned}" if cleaned else f"{title_clean}."

    return cleaned


def split_vbee_chunks(text: str, min_chars: int = 1500, max_chars: int = 1800) -> List[str]:
    """Chia văn bản dài thành các chunk 1.500 - 1.800 ký tự, cắt đúng tại dấu kết câu."""
    clean = re.sub(r"[ \t]{2,}", " ", text or "").strip()
    if not clean:
        return []
    if len(clean) <= max_chars:
        return [clean]

    paragraphs = [p.strip() for p in re.split(r"\n+", clean) if p.strip()]
    units: List[str] = []
    for p in paragraphs:
        sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", p) if s.strip()]
        for s in sents:
            if len(s) <= max_chars:
                units.append(s)
            else:
                # Câu quá dài -> tách nhẹ tại dấu phẩy / chấm phẩy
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
            continue
        candidate = f"{cur} {u}"
        if len(candidate) <= max_chars:
            cur = candidate
        else:
            chunks.append(cur)
            cur = u
    if cur:
        # Nếu chunk cuối quá ngắn (< 400 ký tự) và chunk trước còn đủ chỗ nối vẫn <= max_chars
        if chunks and len(cur) < 400 and len(chunks[-1]) + len(cur) + 1 <= max_chars:
            chunks[-1] = f"{chunks[-1]} {cur}"
        else:
            chunks.append(cur)

    # Tinh chỉnh: nếu có chunk giữa hơi non (< min_chars - 250) nhưng vẫn hợp lệ câu, chấp nhận để không bao giờ vượt max_chars
    return [c.strip() for c in chunks if c.strip()]


def concat_mp3_chunks(chunk_files: List[Path], output_raw_mp3: Path) -> float:
    """Nối liền mạch các chunk MP3 Vbee bằng FFmpeg concat & chuẩn hóa luồng MP3."""
    if not chunk_files:
        raise ValueError("Không có chunk MP3 nào để ghép.")
    output_raw_mp3.parent.mkdir(parents=True, exist_ok=True)
    if len(chunk_files) == 1:
        shutil.copy2(chunk_files[0], output_raw_mp3)
        return get_audio_duration_seconds(output_raw_mp3)

    ffmpeg_exe = find_ffmpeg_executable()
    list_file = output_raw_mp3.parent / f"_{output_raw_mp3.stem}_concat.txt"
    tmp_out = output_raw_mp3.with_suffix(".concat.tmp.mp3")
    lines = []
    for p in chunk_files:
        escaped = str(p.resolve()).replace("\\", "/").replace("'", r"\'")
        lines.append(f"file '{escaped}'")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    try:
        proc = subprocess.run(
            [
                ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(list_file),
                "-ar", "44100", "-ac", "1", "-b:a", "96k", "-codec:a", "libmp3lame",
                str(tmp_out),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if proc.returncode != 0 or not tmp_out.exists() or tmp_out.stat().st_size < 1024:
            raise RuntimeError(f"FFmpeg concat MP3 Vbee lỗi: {proc.stderr}")
        tmp_out.replace(output_raw_mp3)
    finally:
        list_file.unlink(missing_ok=True)
        tmp_out.unlink(missing_ok=True)

    return get_audio_duration_seconds(output_raw_mp3)


class VbeeCloudApiClient:
    """Phương thức 1: Gọi trực tiếp Vbee Cloud API v1 khi có VBEE_APP_ID và VBEE_TOKEN."""

    def __init__(self, app_id: str, token: str, api_url: str = DEFAULT_VBEE_API_URL) -> None:
        self.app_id = app_id.strip()
        self.token = token.strip()
        self.api_url = api_url.strip() or DEFAULT_VBEE_API_URL
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    def synthesize_chunk(
        self,
        text: str,
        voice_code: str,
        speed: float,
        out_path: Path,
        timeout_sec: int = 120,
    ) -> Path:
        payload = {
            "app_id": self.app_id,
            "response_type": "indirect",
            "input_text": text,
            "voice_code": voice_code,
            "audio_type": "mp3",
            "bitrate": 128,
            "speed_rate": round(float(speed), 2),
        }
        resp = self.session.post(self.api_url, json=payload, timeout=30)
        if resp.status_code in (401, 403):
            raise VbeeAuthError(f"Vbee API từ chối xác thực ({resp.status_code}): {resp.text[:300]}")
        if resp.status_code == 402 or "credit" in resp.text.lower() or "character" in resp.text.lower() and resp.status_code >= 400:
            raise VbeeQuotaExceededError(f"Vbee API hết hạn mức ký tự ({resp.status_code}): {resp.text[:300]}")
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") == 0:
            msg = str(data.get("error_message") or data.get("message") or data)
            if any(k in msg.lower() for k in ("credit", "balance", "character", "quota", "hết")):
                raise VbeeQuotaExceededError(f"Vbee API không đủ điểm: {msg}")
            raise VbeeError(f"Vbee API lỗi: {msg}")

        result = data.get("result") or {}
        audio_link = result.get("audio_link") or result.get("audioLink")
        req_id = result.get("request_id") or result.get("id")

        if not audio_link and req_id:
            status_url = f"{self.api_url.rstrip('/')}/{req_id}"
            deadline = time.time() + timeout_sec
            while time.time() < deadline:
                poll = self.session.get(status_url, timeout=20)
                if poll.status_code == 200:
                    pdata = poll.json()
                    pres = pdata.get("result") or {}
                    st = str(pres.get("status") or "").upper()
                    if st == "SUCCESS" and (pres.get("audio_link") or pres.get("audioLink")):
                        audio_link = pres.get("audio_link") or pres.get("audioLink")
                        break
                    if st in ("FAILURE", "FAILED", "ERROR"):
                        raise VbeeError(f"Vbee API request {req_id} thất bại: {pres}")
                time.sleep(2.5)

        if not audio_link:
            raise VbeeError(f"Không nhận được audio_link từ Vbee API: {data}")

        dl = requests.get(audio_link, timeout=60)
        dl.raise_for_status()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(dl.content)
        if out_path.stat().st_size < 1024:
            raise VbeeError(f"File MP3 tải từ Vbee API quá nhỏ: {out_path}")
        return out_path


class VbeeStudioCdpClient:
    r"""
    Phương thức 2: Kết nối Chrome CDP http://127.0.0.1:9222 (profile D:\Chrome_Profiles\Vbee_Auto)
    để chuyển đổi trực tiếp trên Vbee Studio khi chưa có VBEE_APP_ID / VBEE_TOKEN.
    Tôn trọng tuyệt đối rào chắn bảo mật: không giải/vượt CAPTCHA, không đóng Chrome cá nhân.
    """

    def __init__(
        self,
        cdp_url: str = DEFAULT_VBEE_CDP_URL,
        studio_url: str = DEFAULT_VBEE_STUDIO_URL,
        profile_dir: Path = DEFAULT_VBEE_PROFILE,
    ) -> None:
        self.cdp_url = cdp_url.rstrip("/")
        self.studio_url = studio_url
        self.profile_dir = profile_dir
        self._proc: Optional[subprocess.Popen] = None
        self._pw = None
        self._browser = None
        self._page = None
        self._selected_voice: Optional[str] = None
        self._auth_header: str = ""
        self._captured_user_tts: Optional[Dict[str, Any]] = None
        self._captured_requests: List[Dict[str, Any]] = []

    def _is_cdp_up(self) -> bool:
        try:
            r = requests.get(f"{self.cdp_url}/json/version", timeout=1.5)
            return r.status_code == 200
        except Exception:
            return False

    def _attach_listeners(self, page: Any) -> None:
        def _on_req(req: Any) -> None:
            if "vbee.vn/api/" in req.url:
                auth = req.headers.get("authorization") or req.headers.get("Authorization")
                if auth and auth.startswith("Bearer "):
                    self._auth_header = auth

        def _on_resp(resp: Any) -> None:
            if "vbee.vn/api/" not in resp.url:
                return
            try:
                if "/api/v1/user-tts" in resp.url or resp.url.endswith("/api/v1/me"):
                    data = resp.json()
                    if isinstance(data, dict) and isinstance(data.get("result"), dict):
                        self._captured_user_tts = data["result"]
                elif "/api/v2/requests" in resp.url:
                    data = resp.json()
                    reqs = (data.get("result") or {}).get("requests")
                    if isinstance(reqs, list):
                        self._captured_requests = reqs
            except Exception:
                pass

        page.on("request", _on_req)
        page.on("response", _on_resp)

    def __enter__(self) -> "VbeeStudioCdpClient":
        if not self._is_cdp_up():
            if not DEFAULT_CHROME_EXE.exists():
                raise VbeeAuthError(f"Không tìm thấy trình duyệt Chrome tại {DEFAULT_CHROME_EXE}")
            port_m = re.search(r":(\d+)$", self.cdp_url)
            port = port_m.group(1) if port_m else "9222"
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            self._proc = subprocess.Popen([
                str(DEFAULT_CHROME_EXE),
                f"--remote-debugging-port={port}",
                f"--user-data-dir={self.profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
            ])
            for _ in range(30):
                if self._is_cdp_up():
                    break
                time.sleep(0.5)
            if not self._is_cdp_up():
                raise VbeeAuthError(f"Không thể khởi động Chrome CDP tại {self.cdp_url}")

        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.connect_over_cdp(self.cdp_url)
        ctx = self._browser.contexts[0]
        self._page = next((pg for pg in ctx.pages if "studio.vbee.vn" in pg.url), None)
        need_goto = self._page is None
        if self._page is None:
            self._page = ctx.pages[0] if ctx.pages else ctx.new_page()
        self._attach_listeners(self._page)
        if need_goto:
            self._page.goto(self.studio_url, wait_until="domcontentloaded", timeout=35000)
        else:
            self._page.reload(wait_until="domcontentloaded", timeout=35000)

        for _ in range(30):
            if self._captured_user_tts:
                break
            has_pts_dom = self._page.evaluate("() => /Số điểm còn lại/i.test(document.body.innerText || '')")
            if has_pts_dom:
                break
            self._page.wait_for_timeout(500)

        self._dismiss_popups()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        # Chỉ đóng đúng tiến trình Chrome CDP do module này tự khởi chạy
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def _dismiss_popups(self) -> None:
        assert self._page is not None
        for _ in range(3):
            closed = self._page.evaluate("""() => {
                const dlg = document.querySelector('[role="dialog"]');
                if (!dlg) return false;
                const txt = (dlg.innerText || '');
                if (/chọn giọng|giọng vbee/i.test(txt)) return false;
                const btn = dlg.querySelector('button[aria-label*="close" i], button svg[data-testid="CloseIcon"]')?.closest('button')
                    || Array.from(dlg.querySelectorAll('button')).find(b => /close|đóng|bỏ qua|ẩn/i.test((b.innerText||'') + (b.className||'')));
                if (btn) { btn.click(); return true; }
                return false;
            }""")
            if not closed:
                break
            self._page.wait_for_timeout(600)

    def _check_captcha_challenge(self) -> None:
        assert self._page is not None
        has_challenge = self._page.evaluate("""() => {
            const frames = Array.from(document.querySelectorAll('iframe'));
            for (const f of frames) {
                const src = f.getAttribute('src') || '';
                const style = window.getComputedStyle(f);
                if ((src.includes('recaptcha/api2/bframe') || src.includes('turnstile')) &&
                    style.visibility !== 'hidden' && style.display !== 'none' && f.offsetWidth > 150 && f.offsetHeight > 150) {
                    return true;
                }
            }
            return false;
        }""")
        if has_challenge:
            raise VbeeCaptchaRequiredError(
                "Vbee Studio đang hiển thị hộp xác minh CAPTCHA/người dùng trên trình duyệt. "
                "Vui lòng hoàn tất xác minh thủ công trên Chrome CDP hoặc cấu hình VBEE_APP_ID / VBEE_TOKEN vào .env."
            )

    def _vbee_api_get(self, url: str) -> Optional[Dict[str, Any]]:
        if not self._auth_header:
            return None
        try:
            r = requests.get(
                url,
                headers={"Authorization": self._auth_header, "Accept": "application/json"},
                timeout=15,
            )
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        return None

    def get_account_quota(self) -> Dict[str, Any]:
        assert self._page is not None
        res = None
        fresh = self._vbee_api_get("https://vbee.vn/api/v1/user-tts")
        if fresh and isinstance(fresh.get("result"), dict):
            res = fresh["result"]
            self._captured_user_tts = res
        elif self._captured_user_tts:
            res = self._captured_user_tts

        if isinstance(res, dict):
            avail = int(res.get("bonus_characters") or 0) + int(res.get("remaining_characters") or 0)
            return {
                "email": res.get("email") or "",
                "package_code": res.get("package_code") or "",
                "available_points": avail,
                "max_length_input_text": int(res.get("max_length_input_text") or 3000),
                "api_remaining": int(((res.get("api_characters") or {}).get("remaining_characters")) or 0),
            }

        # Fallback đọc từ DOM nếu network API chưa về kịp
        dom_txt = self._page.evaluate("() => document.body.innerText || ''")
        m_pts = re.search(r"Số điểm còn lại[^\d]*([\d\.]+)\s*điểm", dom_txt, flags=re.IGNORECASE)
        m_mail = re.search(r"([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)", dom_txt)
        if m_pts or m_mail:
            pts = int(m_pts.group(1).replace(".", "")) if m_pts else 0
            return {
                "email": m_mail.group(1) if m_mail else "",
                "package_code": "STUDIO",
                "available_points": pts,
                "max_length_input_text": 3000,
                "api_remaining": 0,
            }
        raise VbeeAuthError(
            "Chrome profile D:\\Chrome_Profiles\\Vbee_Auto chưa đăng nhập Vbee Studio hoặc phiên hết hạn."
        )

    def select_voice(self, studio_name: str, narrator_name: str) -> None:
        assert self._page is not None
        target_key = studio_name or narrator_name
        if self._selected_voice == target_key:
            return
        cur_btn = self._page.locator("button#voice").first
        cur_txt = (cur_btn.inner_text() or "").strip()
        if narrator_name.lower() in cur_txt.lower() and (
            studio_name.lower() in cur_txt.lower() or " - " not in studio_name
        ):
            self._selected_voice = target_key
            return

        self._dismiss_popups()
        cur_btn.click(timeout=5000)
        self._page.wait_for_timeout(1200)

        # Tìm ô tìm kiếm trong hộp thoại Chọn giọng
        search_box = self._page.locator('[role="dialog"] input[type="text"], [role="dialog"] input[placeholder*="Tìm" i]').first
        if search_box.count() > 0:
            search_box.fill(narrator_name)
            self._page.wait_for_timeout(1000)

        # Bấm nút "Sử dụng" ở hàng khớp studio_name (hoặc narrator_name)
        clicked = self._page.evaluate("""([studioName, narName]) => {
            const dlg = document.querySelector('[role="dialog"]');
            if (!dlg) return false;
            const rows = Array.from(dlg.querySelectorAll('div, li')).filter(el => {
                const t = (el.innerText || '').trim();
                return t.includes(studioName) || t.includes(narName);
            });
            for (const row of rows.reverse()) {
                const useBtn = Array.from(row.querySelectorAll('button')).find(b => /sử dụng/i.test(b.innerText || ''));
                if (useBtn) { useBtn.click(); return true; }
            }
            return false;
        }""", [studio_name, narrator_name])
        if not clicked:
            raise VbeeError(f"Không chọn được giọng đọc '{studio_name}' trong Vbee Studio.")
        self._page.wait_for_timeout(800)
        self._selected_voice = target_key

    def synthesize_chunk(
        self,
        text: str,
        voice_profile: Dict[str, Any],
        title: str,
        out_path: Path,
        timeout_sec: int = 120,
    ) -> Path:
        assert self._page is not None
        quota = self.get_account_quota()
        needed = len(text)
        if quota["available_points"] < needed:
            raise VbeeQuotaExceededError(
                f"Tài khoản Vbee ({quota['email']}, gói {quota['package_code']}) chỉ còn {quota['available_points']:,} điểm, "
                f"không đủ chuyển đoạn {needed:,} ký tự. Hãy nâng cấp gói Vbee hoặc điền VBEE_APP_ID/VBEE_TOKEN vào .env.",
                available=quota["available_points"],
                needed=needed,
            )

        self.select_voice(voice_profile["studio_name"], voice_profile["narrator_name"])
        self._check_captcha_challenge()

        # Nhập tiêu đề đoạn & văn bản vào Draft.js editor
        title_input = self._page.locator("input.size-input, input[placeholder*='tiêu đề' i]").first
        if title_input.count() > 0:
            title_input.fill(title[:90])

        editor = self._page.locator("div.DraftEditor-root [contenteditable='true']").first
        editor.click(timeout=5000)
        self._page.keyboard.press("Control+A")
        self._page.keyboard.press("Backspace")
        self._page.wait_for_timeout(200)
        self._page.evaluate("""(txt) => {
            const ed = document.querySelector("div.DraftEditor-root [contenteditable='true']");
            if (!ed) return;
            ed.focus();
            const dt = new DataTransfer();
            dt.setData('text/plain', txt);
            ed.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
        }""", text)
        self._page.wait_for_timeout(600)
        if len((editor.inner_text() or "").strip()) < min(20, len(text)):
            editor.fill(text)
            self._page.wait_for_timeout(400)

        before_data = self._vbee_api_get("https://vbee.vn/api/v2/requests?limit=10&sort=createdAt_desc") or {}
        before_list = (before_data.get("result") or {}).get("requests") or self._captured_requests
        before_ids = {x.get("id") for x in before_list if isinstance(x, dict) and x.get("id")}

        create_btn = self._page.locator("button:has-text('Tạo audio')").first
        create_btn.click(timeout=8000)
        self._page.wait_for_timeout(1800)
        self._check_captcha_challenge()

        # Theo dõi danh sách yêu cầu qua Vbee API (dùng Bearer JWT thu được, không vướng CORS)
        deadline = time.time() + timeout_sec
        audio_link = ""
        req_url = "https://vbee.vn/api/v2/requests?limit=10&fields=id,title,characters,credits,createdAt,progress,status,voice,audioType,audioLink&sort=createdAt_desc"
        while time.time() < deadline:
            self._check_captcha_challenge()
            req_data = self._vbee_api_get(req_url) or {}
            reqs = (req_data.get("result") or {}).get("requests") or self._captured_requests
            for item in reqs:
                if not isinstance(item, dict):
                    continue
                if item.get("id") not in before_ids or (title and item.get("title") == title[:90]):
                    st = str(item.get("status") or "").upper()
                    if st == "SUCCESS" and item.get("audioLink"):
                        audio_link = item["audioLink"]
                        break
                    if st in ("FAILURE", "FAILED", "ERROR"):
                        raise VbeeError(f"Vbee Studio xử lý thất bại: {item}")
            if audio_link:
                break
            time.sleep(2.5)

        if not audio_link:
            raise VbeeError("Hết thời gian chờ Vbee Studio tạo file MP3.")

        dl = requests.get(audio_link, timeout=60)
        dl.raise_for_status()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(dl.content)
        if out_path.stat().st_size < 1024:
            raise VbeeError(f"File MP3 tải từ Vbee Studio rỗng: {out_path}")
        return out_path


def synthesize_episode_vbee(
    episode_title: str,
    raw_text: str,
    output_mp3_path: Path,
    voice_profile: Dict[str, Any],
    chapter_index: int = 1,
    skip_bgm: bool = False,
    studio_client: Optional[VbeeStudioCdpClient] = None,
    api_client: Optional[VbeeCloudApiClient] = None,
) -> Dict[str, Any]:
    """
    Chuyển 1 tập sách hoàn chỉnh bằng Vbee (Cloud API hoặc Studio CDP) + FFmpeg concat + BGM 12%.
    """
    ensure_default_bgm_tracks(BGM_DIR)
    processed_text = preprocess_text_for_vbee(raw_text, episode_title=episode_title)
    chunks = split_vbee_chunks(processed_text, min_chars=1500, max_chars=1800)
    if not chunks:
        raise ValueError(f"Tập '{episode_title}' không có nội dung để chuyển đổi.")

    tmp_dir = output_mp3_path.parent / f"_vbee_tmp_{output_mp3_path.stem}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    raw_concat_mp3 = output_mp3_path.with_suffix(".vbee_raw.mp3")
    chunk_files: List[Path] = []

    try:
        total_chars_needed = sum(len(c) for c in chunks)
        if studio_client is not None:
            quota = studio_client.get_account_quota()
            if quota["available_points"] < total_chars_needed:
                raise VbeeQuotaExceededError(
                    f"Tài khoản Vbee ({quota['email']}, gói {quota['package_code']}) chỉ còn {quota['available_points']:,} điểm, "
                    f"trong khi tập '{episode_title}' cần {total_chars_needed:,} ký tự ({len(chunks)} chunk). "
                    "Hãy nạp/nâng cấp gói Vbee hoặc cấu hình VBEE_APP_ID và VBEE_TOKEN vào .env.",
                    available=quota["available_points"],
                    needed=total_chars_needed,
                )

        for idx, chunk in enumerate(chunks, start=1):
            c_path = tmp_dir / f"chunk_{idx:04d}.mp3"
            if api_client is not None:
                api_client.synthesize_chunk(
                    text=chunk,
                    voice_code=voice_profile["voice_code"],
                    speed=voice_profile["speed"],
                    out_path=c_path,
                )
            elif studio_client is not None:
                studio_client.synthesize_chunk(
                    text=chunk,
                    voice_profile=voice_profile,
                    title=f"{episode_title[:60]} [{idx}/{len(chunks)}]",
                    out_path=c_path,
                )
            else:
                raise VbeeAuthError("Chưa khởi tạo Vbee Cloud API hoặc Chrome CDP Studio client.")
            chunk_files.append(c_path)

        concat_mp3_chunks(chunk_files, raw_concat_mp3)

        if skip_bgm:
            raw_concat_mp3.replace(output_mp3_path)
            dur_sec = get_audio_duration_seconds(output_mp3_path)
            bgm_file = ""
            bgm_mixed = False
        else:
            mix_res = mix_chapter_bgm(
                raw_concat_mp3,
                output_mp3_path,
                BgmMixConfig(
                    bgm_dir=BGM_DIR,
                    chapter_index=max(0, chapter_index - 1),
                    bgm_volume=float(load_config().get("vbee_bgm_volume", 0.12)),
                    channels=1,
                    bitrate="64k",
                ),
            )
            dur_sec = mix_res["mixed_duration_sec"]
            bgm_file = mix_res["bgm_file"]
            bgm_mixed = True

        return {
            "duration_sec": round(dur_sec, 2),
            "duration_display": format_mm_ss(dur_sec),
            "size_kb": round(output_mp3_path.stat().st_size / 1024, 1),
            "chunks_count": len(chunks),
            "total_chars": len(processed_text),
            "bgm_mixed": bgm_mixed,
            "bgm_file": bgm_file,
            "voice_code": voice_profile["voice_code"],
            "narrator_name": voice_profile["narrator_name"],
            "tts_engine": "vbee",
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raw_concat_mp3.unlink(missing_ok=True)


def open_best_vbee_client(cfg: Optional[Dict[str, Any]] = None) -> Tuple[str, Any]:
    """Ưu tiên Phương thức 1 (VBEE_APP_ID + VBEE_TOKEN trong .env), dự phòng Phương thức 2 (Chrome CDP 9222)."""
    load_dotenv(ENV_PATH)
    cfg = cfg if cfg is not None else load_config()
    app_id = os.getenv("VBEE_APP_ID", "").strip()
    token = os.getenv("VBEE_TOKEN", "").strip()
    if app_id and token:
        return "api", VbeeCloudApiClient(app_id=app_id, token=token, api_url=cfg.get("vbee_api_url", DEFAULT_VBEE_API_URL))
    cdp_url = cfg.get("vbee_cdp_url", DEFAULT_VBEE_CDP_URL)
    studio_url = cfg.get("vbee_studio_url", DEFAULT_VBEE_STUDIO_URL)
    profile_dir = Path(cfg.get("vbee_chrome_profile_dir", str(DEFAULT_VBEE_PROFILE)))
    return "cdp", VbeeStudioCdpClient(cdp_url=cdp_url, studio_url=studio_url, profile_dir=profile_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description="Kiểm tra ánh xạ giọng Vbee và quota hiện tại")
    parser.add_argument("--check", action="store_true", help="Kiểm tra bảng giọng Vbee & kết nối/quota Vbee")
    args = parser.parse_args()
    cfg = load_config()
    mapping = load_vbee_voice_mapping(cfg)
    print("=== BẢNG ÁNH XẠ GIỌNG ĐỌC VBEE THEO 6 CHỦ ĐỀ ===")
    for cat, p in mapping.items():
        print(f"  - {cat}: {p['narrator_name']} ({p['voice_code']}, speed={p['speed']})")

    if args.check:
        mode, client = open_best_vbee_client(cfg)
        print(f"Phương thức Vbee kích hoạt: {mode}")
        if mode == "cdp":
            with client as cdp:
                q = cdp.get_account_quota()
                print(f"Tài khoản Vbee CDP: {q}")


if __name__ == "__main__":
    main()
