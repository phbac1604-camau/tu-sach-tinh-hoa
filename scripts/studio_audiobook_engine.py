#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Studio Audiobook Engine — Hệ thống Sách Nói Đồng Bộ Văn Bản (Karaoke Sync) chuẩn Studio.

Khắc phục triệt để 3 lỗi cũ:
1. Chống đoạn câm / file không thành tiếng:
   - Tiền xử lý tách `display_text` và `tts_text` (áp dụng `pronunciation_dict.json`, đổi chú thích `(1)`, `[2]` thành dấu phẩy,
     đổi số La Mã sau Chương/Phần sang số đếm tiếng Việt, xóa HTML/Markdown/URL/ký tự trang trí).
   - Bộ lọc chống đoạn câm: kiểm tra regex `[A-Za-zÀ-ỹ]`, loại bỏ/gộp đoạn có < 2 chữ cái hợp lệ trước khi gọi `edge-tts`.
   - Kiểm định năng lượng âm thanh thực tế trên từng đoạn WAV & MP3 cuối bằng `ffprobe` (`duration > 0.25s`)
     và `ffmpeg -af volumedetect` (`max_volume > -45.0 dB`, `mean_volume > -65.0 dB`).
2. Chống giọng đọc éo ó, méo tiếng:
   - Khóa cứng `pitch="+0Hz"` và `volume="+0%"` trong `edge_tts.Communicate`.
   - Chia câu dài > 900 ký tự đúng tại dấu kết câu, không cắt giữa câu.
   - Giải mã mọi đoạn sang WAV PCM trung gian đồng nhất (`24000Hz`, Mono, `pcm_s16le`), ghép cùng khoảng lặng WAV chuẩn
     (`silence_800ms.wav`, `silence_1400ms.wav`), chuẩn hóa `loudnorm=I=-16:TP=-1.5:LRA=11` và nén duy nhất 1 lần sang MP3 96k.
3. Tạo 2 bộ giọng đọc thực tế tách biệt (`hoai_my` & `nam_minh`) kèm mốc thời gian Karaoke chính xác đến 3 chữ số thập phân:
   - `audio_parts/<book_id>/hoai_my/part_001.mp3`
   - `audio_parts/<book_id>/nam_minh/part_001.mp3`
   - `data/sync_parts/<book_id>.json` & `sync_parts/<book_id>.js` (tương thích `file://` không lỗi CORS).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import edge_tts

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

CONFIG_PATH = ROOT_DIR / "config.json"
READING_RULES_PATH = ROOT_DIR / "data" / "reading_rules.json"
PRONUNCIATION_DICT_PATH = ROOT_DIR / "data" / "pronunciation_dict.json"
LIBRARY_JSON_PATH = ROOT_DIR / "data" / "books_library.json"
CHAPTERS_DIR = ROOT_DIR / "data" / "chapters"
SYNC_PARTS_JSON_DIR = ROOT_DIR / "data" / "sync_parts"
SYNC_PARTS_JS_DIR = ROOT_DIR / "sync_parts"
AUDIO_PARTS_DIR = ROOT_DIR / "audio_parts"
WORK_STUDIO_DIR = ROOT_DIR / "work_audio" / "studio"
SILENCE_CACHE_DIR = WORK_STUDIO_DIR / "_silence"
CLOUD_MAP_PATH = ROOT_DIR / "data" / "studio_audio_cloud_map.json"

LETTER_RE = re.compile(r"[A-Za-zÀ-ỹ]")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")
FOOTNOTE_RE = re.compile(r"\(\s*\d{1,3}\s*\)|\[\s*(?:\d{1,3}|[a-zA-Z])\s*\]")
DECORATIVE_LINE_RE = re.compile(r"^[\s\-_*=~•·.…✦✧★☆◆◇►▶]+$")
DECORATIVE_RUN_RE = re.compile(r"[-_*=~]{3,}|[•✦✧★☆]{2,}")
HEADING_PREFIX_RE = re.compile(
    r"^(?:chương|phần|hồi|mục|quyển|bài|nghịch\s+lý|nguyên\s+tắc|quy\s+luật|lời\s+(?:mở\s+đầu|nói\s+đầu|giới\s+thiệu|tựa|kết)|kết\s+luận)\b",
    re.IGNORECASE,
)
ROMAN_AFTER_HEADING_RE = re.compile(
    r"\b(Chương|Phần|Hồi|Mục|Quyển|Bài)\s+([IVXLCDM]{1,8})\b",
    re.IGNORECASE,
)
STANDALONE_PAGE_RE = re.compile(
    r"^\s*(?:trang|page|tr\.?)?\s*\d{1,4}\s*$",
    re.IGNORECASE,
)
MAX_SEGMENT_CHARS = 900


class StudioAudioError(RuntimeError):
    """Lỗi tổng hợp hoặc kiểm định âm thanh Studio."""


def find_media_tool(tool_name: str) -> str:
    found = shutil.which(tool_name)
    if found:
        return found
    if tool_name == "ffmpeg":
        try:
            import imageio_ffmpeg  # type: ignore

            exe = imageio_ffmpeg.get_ffmpeg_exe()
            if exe and Path(exe).exists():
                return exe
        except Exception:
            pass
    winget_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget_root.exists():
        exe_name = f"{tool_name}.exe" if os.name == "nt" else tool_name
        matches = list(winget_root.rglob(exe_name))
        if matches:
            return str(matches[0])
    raise FileNotFoundError(f"Không tìm thấy `{tool_name}` trong PATH.")


FFMPEG_BIN = find_media_tool("ffmpeg")
FFPROBE_BIN = find_media_tool("ffprobe")


def load_studio_config() -> Dict[str, Any]:
    cfg: Dict[str, Any] = {}
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    studio = dict(cfg.get("studio_audiobook") or {})
    studio.setdefault("target_part_minutes", 5)
    studio.setdefault("max_words_per_part", 780)
    studio.setdefault("default_voice_id", "hoai_my")
    studio.setdefault("min_max_volume_db", -45.0)
    studio.setdefault("min_mean_volume_db", -65.0)
    studio.setdefault("audio_sample_rate", 24000)
    studio.setdefault("audio_bitrate", "96k")
    studio.setdefault("paragraph_pause_ms", 800)
    studio.setdefault("chapter_pause_ms", 1400)
    studio.setdefault("github_pages_max_mb", 500)
    studio.setdefault("skip_toc_and_frontmatter", True)
    studio.setdefault("skip_inline_titles_in_tts", True)
    studio.setdefault("announce_chapter_once", True)
    if READING_RULES_PATH.exists():
        try:
            rr = json.loads(READING_RULES_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(rr, dict):
                for rk in ("skip_toc_and_frontmatter", "skip_inline_titles_in_tts", "announce_chapter_once"):
                    if rk in rr:
                        studio[rk] = bool(rr[rk])
        except Exception:
            pass
    if not studio.get("voices"):
        studio["voices"] = [
            {
                "id": "hoai_my",
                "label": "Giọng: Nữ miền Nam ấm áp (Hoài My)",
                "voice_id": "vi-VN-HoaiMyNeural",
                "rate": "-5%",
                "pitch": "+0Hz",
                "volume": "+0%",
            },
            {
                "id": "nam_minh",
                "label": "Giọng: Nam miền Bắc trầm ấm (Nam Minh)",
                "voice_id": "vi-VN-NamMinhNeural",
                "rate": "-4%",
                "pitch": "+0Hz",
                "volume": "+0%",
            },
        ]
    return studio


def load_pronunciation_rules() -> List[Tuple[re.Pattern[str], str]]:
    if not PRONUNCIATION_DICT_PATH.exists():
        return []
    raw_map = json.loads(PRONUNCIATION_DICT_PATH.read_text(encoding="utf-8-sig"))
    if not isinstance(raw_map, dict):
        return []
    rules: List[Tuple[re.Pattern[str], str]] = []
    # Sắp xếp từ dài đến ngắn để ưu tiên cụm dài hơn trước
    for term in sorted(raw_map.keys(), key=lambda x: len(str(x)), reverse=True):
        spoken = str(raw_map[term] or "").strip()
        clean_term = str(term or "").strip()
        if not clean_term or not spoken:
            continue
        escaped = re.escape(clean_term)
        # Từ viết tắt IN HOA ngắn (như AI, IQ, EQ, CEO): khớp phân biệt hoa-thường để không đụng chữ "ai" tiếng Việt
        if clean_term.isupper() and len(clean_term) <= 6:
            pat = re.compile(rf"(?<![A-Za-zÀ-ỹ]){escaped}(?![A-Za-zÀ-ỹ])")
        else:
            pat = re.compile(rf"(?<![A-Za-zÀ-ỹ]){escaped}(?![A-Za-zÀ-ỹ])", re.IGNORECASE)
        rules.append((pat, spoken))
    return rules


def roman_to_int(roman: str) -> Optional[int]:
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    s = roman.upper().strip()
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
    return total if 0 < total < 4000 else None


def _replace_roman_headings(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        prefix = m.group(1)
        num = roman_to_int(m.group(2))
        return f"{prefix} {num}" if num is not None else m.group(0)

    return ROMAN_AFTER_HEADING_RE.sub(_repl, text)


def clean_display_text(raw: str) -> str:
    """Chuẩn hóa văn bản hiển thị rõ đẹp trên trang giấy kem Karaoke."""
    if not raw:
        return ""
    s = html.unescape(raw)
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.DOTALL)
    s = re.sub(r"</?[a-zA-Z_:][\w:.-]*(?:\s+[^<>]*)?/?>", " ", s)
    s = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"^\s{0,3}#{1,6}\s+", "", s, flags=re.MULTILINE)
    lines = []
    for ln in s.splitlines():
        ln_clean = re.sub(r"[ \t]+", " ", ln).strip()
        if not ln_clean or DECORATIVE_LINE_RE.match(ln_clean) or STANDALONE_PAGE_RE.match(ln_clean):
            continue
        lines.append(ln_clean)
    joined = " ".join(lines)
    joined = DECORATIVE_RUN_RE.sub(" ", joined)
    joined = re.sub(r"\s+", " ", joined).strip()
    return joined


def build_tts_text(display_text: str, pron_rules: List[Tuple[re.Pattern[str], str]]) -> str:
    """Chuyển `display_text` thành `tts_text` sạch hoàn toàn cho giọng Neural TTS."""
    if not display_text:
        return ""
    s = display_text
    # Xóa URL & Markdown còn sót
    s = re.sub(r"https?://\S+|www\.\S+", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"[`*_~]+", " ", s)
    # Đổi chú thích (1), [2] thành dấu phẩy ngắt nhịp
    s = FOOTNOTE_RE.sub(", ", s)
    # Đổi số La Mã sau Chương/Phần sang số đếm tiếng Việt
    s = _replace_roman_headings(s)
    # Áp dụng từ điển phát âm
    for pat, spoken in pron_rules:
        s = pat.sub(spoken, s)
    # Làm sạch ký tự trang trí & chuẩn hóa dấu câu
    s = DECORATIVE_RUN_RE.sub(", ", s)
    s = re.sub(r"[“”\"«»]", " ", s)
    s = re.sub(r"\.{2,}|…+", ". ", s)
    s = re.sub(r"\s*,\s*(?:,\s*)+", ", ", s)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—•·\t\n")
    if not s:
        return ""
    if s[-1] not in ".!?":
        s += "."
    return s


def count_valid_letters(text: str) -> int:
    return len(LETTER_RE.findall(text or ""))


def _split_pair_by_sentence_limit(
    disp: str,
    pron_rules: List[Tuple[re.Pattern[str], str]],
    max_chars: int = MAX_SEGMENT_CHARS,
) -> List[Tuple[str, str]]:
    """Chia đoạn dài > 900 ký tự đúng tại dấu kết câu, tuyệt đối không cắt giữa câu."""
    tts_full = build_tts_text(disp, pron_rules)
    if count_valid_letters(tts_full) < 2:
        return []
    if len(tts_full) <= max_chars and len(disp) <= max_chars:
        return [(disp, tts_full)]

    sentences = [x.strip() for x in SENTENCE_SPLIT_RE.split(disp) if x.strip()]
    if len(sentences) <= 1:
        # Nếu câu cực dài không có dấu chấm, thử tách nhẹ theo dấu chấm phẩy/hai chấm
        sentences = [x.strip() for x in re.split(r"(?<=[;:])\s+", disp) if x.strip()]
    if len(sentences) <= 1:
        return [(disp, tts_full)]

    out: List[Tuple[str, str]] = []
    cur_disp = ""
    for sent in sentences:
        candidate = f"{cur_disp} {sent}".strip() if cur_disp else sent
        cand_tts = build_tts_text(candidate, pron_rules)
        if cur_disp and (len(candidate) > max_chars or len(cand_tts) > max_chars):
            prev_tts = build_tts_text(cur_disp, pron_rules)
            if count_valid_letters(prev_tts) >= 2:
                out.append((cur_disp, prev_tts))
            cur_disp = sent
        else:
            cur_disp = candidate
    if cur_disp:
        last_tts = build_tts_text(cur_disp, pron_rules)
        if count_valid_letters(last_tts) >= 2:
            out.append((cur_disp, last_tts))
    return out


@dataclass
class PreparedSegment:
    seg_index: int
    display_text: str
    tts_text: str
    is_heading: bool


@dataclass
class PreparedPart:
    part_index: int
    part_id: str
    title: str
    chapter_index: int
    chapter_title: str
    word_count: int
    segments: List[PreparedSegment]


TOC_TITLE_RE = re.compile(
    r"^(?:mục\s+lục|table\s+of\s+contents|contents|trang\s+bìa|bìa\s+sách|bản\s+quyền|copyright|"
    r"thông\s+tin\s+xuất\s+bản|nhà\s+xuất\s+bản|lời\s+cảm\s+ơn|tài\s+liệu\s+tham\s+khảo|phụ\s+lục)\b",
    re.IGNORECASE,
)
TOC_DOT_LINE_RE = re.compile(r"(?:\.{3,}|…{2,})\s*\d{1,4}\s*$|\btrang\s+\d{1,4}\s*$", re.IGNORECASE)
FRONTMATTER_META_RE = re.compile(
    r"\b(?:nhà\s+xuất\s+bản|nxb\b|tái\s+bản|biên\s+tập|chịu\s+trách\s+nhiệm\s+xuất\s+bản|"
    r"giấy\s+phép|isbn|in\s+\d+\s+cuốn|bản\s+quyền|copyright|dịch\s+giả|nguyên\s+tác)\b",
    re.IGNORECASE,
)
PART_SUFFIX_RE = re.compile(r"\s*[\(\[]\s*(?:phần|part|tiếp(?:\s+theo)?)\s*\d*\s*[\)\]]\s*$", re.IGNORECASE)
PURE_ROMAN_RE = re.compile(r"^[IVXLCDM]{1,8}$", re.IGNORECASE)


def _canonical_chapter_title(raw_title: str) -> str:
    clean_t = clean_display_text(raw_title or "").rstrip(".…:")
    clean_t = PART_SUFFIX_RE.sub("", clean_t).strip().rstrip(".…:")
    return clean_t


def _normalize_chapter_heading_label(ch_idx: int, raw_title: str) -> str:
    clean_t = _canonical_chapter_title(raw_title)
    if not clean_t:
        return f"Chương {ch_idx}"
    if PURE_ROMAN_RE.match(clean_t):
        num = roman_to_int(clean_t)
        return f"Chương {num}" if num is not None else f"Chương {ch_idx}"
    if re.match(r"^(?:chương|phần|lời\s+|kết\s+luận|nghịch\s+lý|nguyên\s+tắc|gửi\s+)\b", clean_t, re.IGNORECASE):
        return clean_t
    if re.match(r"^\d+[\.\)]\s+", clean_t):
        return f"Chương {clean_t}"
    return f"Chương {ch_idx}: {clean_t}"


def _is_toc_or_frontmatter_chapter(raw_ch_title: str, raw_body: str, ch_idx: int, book_title: str) -> bool:
    canon = _canonical_chapter_title(raw_ch_title)
    if canon and TOC_TITLE_RE.match(canon):
        return True
    lines = [ln.strip() for ln in (raw_body or "").splitlines() if ln.strip()]
    if lines:
        toc_hits = sum(1 for ln in lines if TOC_DOT_LINE_RE.search(ln))
        if toc_hits >= 3 and (toc_hits / len(lines) >= 0.25 or len(lines) <= 60):
            return True
    words = (raw_body or "").split()
    if ch_idx <= 2 and len(words) < 320:
        if FRONTMATTER_META_RE.search(raw_body or ""):
            return True
        if canon and book_title and canon.lower() == clean_display_text(book_title).rstrip(".…:").lower() and len(words) < 220:
            return True
    return False


def _is_standalone_title_or_toc_para(disp: str, raw_ch_title: str, canon_ch_title: str, book_title: str) -> bool:
    if not disp:
        return True
    if TOC_DOT_LINE_RE.search(disp):
        return True
    norm_d = disp.rstrip(".…:!?").strip().lower()
    for ref in (raw_ch_title, canon_ch_title, book_title):
        ref_norm = clean_display_text(ref or "").rstrip(".…:!?").strip().lower()
        if ref_norm and norm_d == ref_norm:
            return True
    if PURE_ROMAN_RE.match(disp.strip().rstrip(".…:")):
        return True
    words = disp.split()
    if len(words) <= 14:
        if HEADING_PREFIX_RE.match(disp) and len(SENTENCE_SPLIT_RE.split(disp)) <= 1:
            return True
        letters = LETTER_RE.findall(disp)
        if len(letters) >= 2 and disp == disp.upper() and not re.search(r"[a-zà-ỹ]", disp):
            return True
    return False


def _strip_leading_title_prefix(disp: str, raw_ch_title: str, canon_ch_title: str) -> str:
    s = disp
    for ref in sorted({clean_display_text(raw_ch_title or ""), canon_ch_title}, key=len, reverse=True):
        ref_c = ref.rstrip(".…:").strip()
        if not ref_c:
            continue
        if PURE_ROMAN_RE.match(ref_c):
            m_rom = re.match(rf"^{re.escape(ref_c)}\s+(?=[A-ZÀ-Ỹ“\"])", s)
            if m_rom and len(s) > m_rom.end() + 10:
                s = s[m_rom.end() :].strip()
            continue
        if len(ref_c) < 3:
            continue
        pat = re.compile(
            rf"^{re.escape(ref_c)}(?:\s*\([^)]{{2,40}}\))?(?:[\s\.…:\-–—]+)(?=[A-ZÀ-Ỹa-zà-ỹ0-9“\"])",
            re.IGNORECASE,
        )
        m = pat.match(s)
        if m and len(s) > m.end() + 10:
            s = s[m.end() :].strip()
    # Nếu đầu đoạn vẫn dính sub-title IN HOA đứng trước câu thường (vd: "KHI NÀO CHỈ CÓ TÀI NĂNG LÀ ĐỦ? Tài năng...")
    m_sub = re.match(r"^([A-ZÀ-Ỹ0-9\s,\.\-:?!]{8,110}[?!:])\s+([A-ZÀ-Ỹ][a-zà-ỹ].+)$", s)
    if m_sub and not re.search(r"[a-zà-ỹ]", m_sub.group(1)):
        s = m_sub.group(2).strip()
    return s


def prepare_book_parts(
    book: Dict[str, Any],
    chapter_payload: Optional[Dict[str, Any]],
    pron_rules: List[Tuple[re.Pattern[str], str]],
    max_words_per_part: int = 780,
    studio_cfg: Optional[Dict[str, Any]] = None,
) -> List[PreparedPart]:
    """
    Chia nội dung chính các chương của sách thành các phần ngắn ~750-780 từ/phần (~4-6 phút nghe):
    - Bỏ qua Mục lục, trang bìa/bản quyền và các tiêu đề phụ đứng riêng trong thân bài.
    - Chỉ thông báo tên chương ĐÚNG 1 LẦN duy nhất khi chuyển sang chương mới;
      các phần tiếp theo đọc tuần tự liền mạch đến hết sách.
    """
    cfg = studio_cfg or load_studio_config()
    skip_toc = bool(cfg.get("skip_toc_and_frontmatter", True))
    skip_inline_titles = bool(cfg.get("skip_inline_titles_in_tts", True))
    announce_once = bool(cfg.get("announce_chapter_once", True))
    book_title = str(book.get("title") or "").strip()

    raw_chapters: List[Dict[str, Any]] = []
    if chapter_payload and isinstance(chapter_payload.get("chapters"), list) and chapter_payload["chapters"]:
        raw_chapters = chapter_payload["chapters"]
    else:
        fallback_text = (
            book.get("audio_script")
            or (book.get("knowledge_card") or {}).get("audio_script")
            or book.get("summary_short")
            or book.get("core_message")
            or book_title
        )
        raw_chapters = [
            {
                "chapter_index": 1,
                "chapter_title": book_title or "Nội dung chính",
                "text_content": fallback_text,
            }
        ]

    parts: List[PreparedPart] = []
    global_part_idx = 1
    last_announced_key: Optional[str] = None
    is_multi_chapter = len(raw_chapters) > 1

    for c_pos, ch in enumerate(raw_chapters, start=1):
        ch_idx = int(ch.get("chapter_index") or c_pos)
        raw_ch_title = str(ch.get("chapter_title") or ch.get("title") or f"Chương {ch_idx}").strip()
        canon_title = _canonical_chapter_title(raw_ch_title) or f"Chương {ch_idx}"
        canon_key = re.sub(r"\s+", " ", canon_title).strip().lower()
        ch_label = _normalize_chapter_heading_label(ch_idx, raw_ch_title)
        raw_body = str(ch.get("text_content") or ch.get("narration_text") or "").strip()
        if not raw_body:
            continue

        if skip_toc and _is_toc_or_frontmatter_chapter(raw_ch_title, raw_body, ch_idx, book_title):
            continue

        raw_paras = [p.strip() for p in re.split(r"\n\s*\n", raw_body) if p.strip()]
        valid_pairs: List[Tuple[str, str, bool]] = []

        for p_i, rp in enumerate(raw_paras):
            disp = clean_display_text(rp)
            if not disp:
                continue
            if skip_inline_titles:
                if _is_standalone_title_or_toc_para(disp, raw_ch_title, canon_title, book_title):
                    continue
                if p_i <= 1:
                    disp = _strip_leading_title_prefix(disp, raw_ch_title, canon_title)
                    if not disp or _is_standalone_title_or_toc_para(disp, raw_ch_title, canon_title, book_title):
                        continue
            elif p_i == 0 and disp.rstrip(".…:!").lower() == clean_display_text(raw_ch_title).rstrip(".…:!").lower():
                continue

            sub_pairs = _split_pair_by_sentence_limit(disp, pron_rules, MAX_SEGMENT_CHARS)
            for s_disp, s_tts in sub_pairs:
                if count_valid_letters(s_tts) < 2:
                    continue
                valid_pairs.append((s_disp, s_tts, False))

        if not valid_pairs:
            continue

        # Chia các đoạn của chương này thành các phần ~750-780 từ
        chapter_chunks: List[List[Tuple[str, str, bool]]] = []
        cur_chunk: List[Tuple[str, str, bool]] = []
        cur_words = 0
        target_words = max(450, min(760, max_words_per_part - 20))

        for item in valid_pairs:
            w_cnt = len(item[0].split())
            if cur_chunk and (cur_words + w_cnt > max_words_per_part) and cur_words >= 320:
                chapter_chunks.append(cur_chunk)
                cur_chunk = [item]
                cur_words = w_cnt
            else:
                cur_chunk.append(item)
                cur_words += w_cnt
                if cur_words >= target_words:
                    chapter_chunks.append(cur_chunk)
                    cur_chunk = []
                    cur_words = 0

        if cur_chunk:
            if chapter_chunks and cur_words < 160:
                chapter_chunks[-1].extend(cur_chunk)
            else:
                chapter_chunks.append(cur_chunk)

        num_sub = len(chapter_chunks)
        chapter_is_new = canon_key != last_announced_key
        for sub_i, chunk_items in enumerate(chapter_chunks, start=1):
            part_id = f"part_{global_part_idx:03d}"
            body_words = sum(len(x[0].split()) for x in chunk_items)
            est_min = max(1, int(round(body_words / 145.0)))
            part_title = f"{ch_label} — Phần {sub_i} (~{est_min}p)" if num_sub > 1 else f"{ch_label} (~{est_min}p)"

            seg_list: List[PreparedSegment] = []
            seg_idx = 0

            # Chỉ giữ thông báo tên chương ĐÚNG 1 LẦN khi chuyển sang chương mới
            should_announce = is_multi_chapter and ((sub_i == 1 and chapter_is_new) if announce_once else True)
            if should_announce:
                heading_disp = f"{ch_label}."
                heading_tts = build_tts_text(heading_disp, pron_rules)
                if count_valid_letters(heading_tts) >= 2:
                    seg_list.append(
                        PreparedSegment(
                            seg_index=seg_idx,
                            display_text=ch_label,
                            tts_text=heading_tts,
                            is_heading=True,
                        )
                    )
                    seg_idx += 1
                last_announced_key = canon_key

            for s_disp, s_tts, is_h in chunk_items:
                seg_list.append(
                    PreparedSegment(
                        seg_index=seg_idx,
                        display_text=s_disp,
                        tts_text=s_tts,
                        is_heading=is_h,
                    )
                )
                seg_idx += 1

            total_w = sum(len(s.display_text.split()) for s in seg_list)
            parts.append(
                PreparedPart(
                    part_index=global_part_idx,
                    part_id=part_id,
                    title=part_title,
                    chapter_index=ch_idx,
                    chapter_title=ch_label,
                    word_count=total_w,
                    segments=seg_list,
                )
            )
            global_part_idx += 1

    return parts


def probe_audio_file(audio_path: Path) -> Dict[str, Any]:
    """Đọc chính xác codec, sample_rate, channels và thời lượng (3 chữ số thập phân) qua ffprobe."""
    if not audio_path.exists() or audio_path.stat().st_size < 128:
        return {"valid": False, "reason": "missing_or_too_small", "duration_sec": 0.0}

    cmd = [
        FFPROBE_BIN,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(audio_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    if proc.returncode != 0:
        return {"valid": False, "reason": f"ffprobe_rc_{proc.returncode}", "duration_sec": 0.0}

    data = json.loads(proc.stdout or "{}")
    streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        return {"valid": False, "reason": "no_audio_stream", "duration_sec": 0.0}
    st = streams[0]
    fmt = data.get("format") or {}
    dur = float(fmt.get("duration") or st.get("duration") or 0.0)
    br = int(float(fmt.get("bit_rate") or st.get("bit_rate") or 0))
    return {
        "valid": True,
        "codec_name": str(st.get("codec_name") or "").lower(),
        "sample_rate": int(st.get("sample_rate") or 0),
        "channels": int(st.get("channels") or 0),
        "bit_rate": br,
        "duration_sec": round(dur, 3),
        "size_bytes": audio_path.stat().st_size,
    }


def detect_volume_db(audio_path: Path) -> Dict[str, float]:
    """Chạy `ffmpeg -af volumedetect` đo `max_volume` và `mean_volume` thực tế (dB)."""
    null_sink = "NUL" if os.name == "nt" else "/dev/null"
    cmd = [
        FFMPEG_BIN,
        "-hide_banner",
        "-i",
        str(audio_path),
        "-af",
        "volumedetect",
        "-f",
        "null",
        null_sink,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    stderr = proc.stderr or ""
    m_max = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", stderr)
    m_mean = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", stderr)
    max_v = float(m_max.group(1)) if m_max else -99.0
    mean_v = float(m_mean.group(1)) if m_mean else -99.0
    return {"max_volume_db": round(max_v, 2), "mean_volume_db": round(mean_v, 2)}


def verify_acoustic_health(
    audio_path: Path,
    *,
    expected_codec: str,
    expected_sr: int = 24000,
    min_duration_sec: float = 0.25,
    min_max_vol_db: float = -45.0,
    min_mean_vol_db: float = -65.0,
) -> Dict[str, Any]:
    """Kiểm định kép ffprobe + volumedetect chống file câm hoặc sai định dạng."""
    info = probe_audio_file(audio_path)
    if not info.get("valid"):
        return {**info, "healthy": False}
    if info["codec_name"] != expected_codec:
        return {**info, "healthy": False, "reason": f"codec={info['codec_name']}!={expected_codec}"}
    if info["sample_rate"] != expected_sr:
        return {**info, "healthy": False, "reason": f"sr={info['sample_rate']}!={expected_sr}"}
    if info["channels"] != 1:
        return {**info, "healthy": False, "reason": f"channels={info['channels']}!=1"}
    if info["duration_sec"] <= min_duration_sec:
        return {**info, "healthy": False, "reason": f"duration={info['duration_sec']}<= {min_duration_sec}"}

    vol = detect_volume_db(audio_path)
    info.update(vol)
    if vol["max_volume_db"] <= min_max_vol_db or vol["mean_volume_db"] <= min_mean_vol_db:
        return {
            **info,
            "healthy": False,
            "reason": f"silent_audio(max={vol['max_volume_db']}dB, mean={vol['mean_volume_db']}dB)",
        }
    info["healthy"] = True
    info["reason"] = "ok"
    return info


def ensure_silence_wav(duration_ms: int, sample_rate: int = 24000) -> Tuple[Path, float]:
    """Tạo file khoảng lặng WAV chuẩn `24000Hz Mono 16-bit PCM` và đo thời lượng chính xác."""
    SILENCE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = SILENCE_CACHE_DIR / f"silence_{duration_ms}ms_{sample_rate}hz.wav"
    expected_sec = round(duration_ms / 1000.0, 3)
    if wav_path.exists():
        pr = probe_audio_file(wav_path)
        if (
            pr.get("valid")
            and pr.get("codec_name") == "pcm_s16le"
            and pr.get("sample_rate") == sample_rate
            and abs(pr["duration_sec"] - expected_sec) < 0.02
        ):
            return wav_path, pr["duration_sec"]
        wav_path.unlink(missing_ok=True)

    cmd = [
        FFMPEG_BIN,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r={sample_rate}:cl=mono",
        "-t",
        f"{expected_sec:.3f}",
        "-ar",
        str(sample_rate),
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(wav_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    if proc.returncode != 0 or not wav_path.exists():
        raise StudioAudioError(f"Không thể tạo silence WAV {duration_ms}ms: {proc.stderr.strip()}")
    pr = probe_audio_file(wav_path)
    return wav_path, float(pr["duration_sec"])


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def fmt_mm_ss(sec: float) -> str:
    total = max(0, int(round(sec)))
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"


def fmt_hh_mm_ss(sec: float) -> str:
    total = max(0, int(round(sec)))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


_TTS_PACE_LOCK: Optional[asyncio.Lock] = None
_TTS_PACE_LOOP: Optional[asyncio.AbstractEventLoop] = None
_TTS_LAST_REQ_MONOTONIC: float = 0.0
_TTS_COOLDOWN_UNTIL: float = 0.0


def _get_tts_pace_lock() -> asyncio.Lock:
    global _TTS_PACE_LOCK, _TTS_PACE_LOOP
    loop = asyncio.get_running_loop()
    if _TTS_PACE_LOCK is None or _TTS_PACE_LOOP is not loop:
        _TTS_PACE_LOCK = asyncio.Lock()
        _TTS_PACE_LOOP = loop
    return _TTS_PACE_LOCK


async def _wait_tts_slot(min_gap_sec: float = 0.12) -> None:
    global _TTS_LAST_REQ_MONOTONIC
    async with _get_tts_pace_lock():
        now = time.monotonic()
        elapsed = now - _TTS_LAST_REQ_MONOTONIC
        if elapsed < min_gap_sec:
            await asyncio.sleep(min_gap_sec - elapsed)
        _TTS_LAST_REQ_MONOTONIC = time.monotonic()


async def _edge_tts_to_raw_mp3(
    tts_text: str,
    voice_id: str,
    rate: str,
    raw_mp3_path: Path,
    max_retries: int = 12,
) -> None:
    """
    Gọi `edge_tts.Communicate` với `pitch="+0Hz"` và `volume="+0%"` cố định (chống méo tiếng/éo ó),
    retry nhanh với backoff hợp lý khi máy chủ Edge ngắt kết nối 1006 tạm thời.
    """
    raw_mp3_path.parent.mkdir(parents=True, exist_ok=True)
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            await _wait_tts_slot(0.25)
            comm = edge_tts.Communicate(
                text=tts_text,
                voice=voice_id,
                rate=rate,
                pitch="+0Hz",
                volume="+0%",
                connect_timeout=10,
                receive_timeout=26,
                max_retries=0,
            )
            await asyncio.wait_for(comm.save(str(raw_mp3_path)), timeout=28.0)
            if raw_mp3_path.exists() and raw_mp3_path.stat().st_size > 256:
                return
            raise StudioAudioError("File raw MP3 từ edge-tts rỗng hoặc quá nhỏ.")
        except Exception as exc:
            last_exc = exc
            raw_mp3_path.unlink(missing_ok=True)
            if attempt < max_retries:
                delay = min(4.0, (0.35 * (1.22**attempt)) + random.uniform(0.1, 0.5))
                await asyncio.sleep(delay)
    err_detail = str(last_exc).strip() or repr(last_exc)
    raise StudioAudioError(f"edge-tts thất bại sau {max_retries + 1} lần thử ({voice_id}): {err_detail}")


def _decode_raw_mp3_to_checked_wav_sync(
    raw_mp3_path: Path,
    wav_path: Path,
    sr: int,
    min_max_db: float,
    min_mean_db: float,
) -> Dict[str, Any]:
    """Chạy FFmpeg giải mã sang WAV PCM + ffprobe + volumedetect trên worker thread để không khóa event loop."""
    cmd_dec = [
        FFMPEG_BIN,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(raw_mp3_path),
        "-ar",
        str(sr),
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(wav_path),
    ]
    proc = subprocess.run(cmd_dec, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    raw_mp3_path.unlink(missing_ok=True)
    if proc.returncode != 0 or not wav_path.exists():
        raise StudioAudioError(f"Giải mã WAV thất bại: {proc.stderr.strip()}")

    return verify_acoustic_health(
        wav_path,
        expected_codec="pcm_s16le",
        expected_sr=sr,
        min_duration_sec=0.25,
        min_max_vol_db=min_max_db,
        min_mean_vol_db=min_mean_db,
    )


def _split_sentences_for_tts_retry(text: str, max_chars: int = 240, include_commas: bool = False) -> List[str]:
    """Chia đoạn dài thành các cụm câu ngắn (<= max_chars) để tránh Edge TTS ngắt/timeout trên đoạn dài."""
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned:
        return []
    sep_pat = r"(?<=[.!?…;,:])\s+" if include_commas else r"(?<=[.!?…;])\s+"
    raw_parts = [p.strip() for p in re.split(sep_pat, cleaned) if p.strip()]
    merged: List[str] = []
    for part in raw_parts:
        if merged and (len(re.findall(r"[A-Za-zÀ-ỹ]", part)) < 2 or len(part) < 18):
            merged[-1] = f"{merged[-1]} {part}".strip()
        elif merged and (len(merged[-1]) + 1 + len(part)) <= max_chars:
            merged[-1] = f"{merged[-1]} {part}".strip()
        else:
            merged.append(part)
    if merged and len(re.findall(r"[A-Za-zÀ-ỹ]", merged[0])) < 2 and len(merged) > 1:
        merged[1] = f"{merged[0]} {merged[1]}".strip()
        merged.pop(0)
    return [c for c in merged if len(re.findall(r"[A-Za-zÀ-ỹ]", c)) >= 2]


def _concat_sub_wavs_sync(sub_wavs: List[Path], out_wav: Path, sr: int) -> None:
    """Ghép các sub-WAV cùng định dạng 24kHz Mono PCM sang đúng 1 file WAV segment."""
    list_file = out_wav.with_name(f"{out_wav.stem}_subconcat.txt")
    lines = [f"file '{str(w.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for w in sub_wavs]
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        cmd = [
            FFMPEG_BIN,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-ar",
            str(sr),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        if proc.returncode != 0 or not out_wav.exists():
            raise StudioAudioError(f"Ghép sub-WAV thất bại: {proc.stderr.strip()}")
    finally:
        list_file.unlink(missing_ok=True)


async def _tts_fetch_resilient(
    tts_text: str,
    voice_id: str,
    rate: str,
    raw_mp3_path: Path,
    *,
    primary_retries: int = 4,
    allow_prosody_fallback: bool = False,
) -> None:
    """
    Tổng hợp TTS với retry chuẩn; nếu cụm từ cụ thể bị Edge vocoder ngắt `1006` liên tiếp ở tốc độ
    cấu hình, tự động thử tốc độ tự nhiên (`+0%`, `+2%`) và chuẩn hóa dấu ngắt nhịp trên đúng
    `voice_id` đó (`pitch="+0Hz"` cố định) để vượt lỗi treo phoneme của máy chủ.
    """
    try:
        await _edge_tts_to_raw_mp3(tts_text, voice_id, rate, raw_mp3_path, max_retries=primary_retries)
        return
    except Exception as primary_exc:
        if not allow_prosody_fallback:
            raise primary_exc

        clean_txt = tts_text.strip()
        punct_alt = re.sub(r"\s+", " ", clean_txt)
        if punct_alt.endswith(","):
            punct_alt = punct_alt[:-1] + "."
        elif "," in punct_alt:
            punct_alt = punct_alt.replace(", ", "; ", 1)
        elif " mà " in punct_alt:
            punct_alt = punct_alt.replace(" mà ", ", mà ", 1)
        elif not punct_alt.endswith("..."):
            punct_alt = punct_alt.rstrip(".!?") + "..."

        cap_alt = punct_alt[0].upper() + punct_alt[1:] if punct_alt else punct_alt
        fallback_plans = [
            (clean_txt, "+0%", 5),
            (cap_alt, "+0%", 5),
            (clean_txt, "+2%", 4),
            (cap_alt, "-2%", 4),
        ]
        last_err: Exception = primary_exc
        for fb_txt, fb_rate, fb_tries in fallback_plans:
            if not fb_txt or len(re.findall(r"[A-Za-zÀ-ỹ]", fb_txt)) < 2:
                continue
            try:
                await _edge_tts_to_raw_mp3(fb_txt, voice_id, fb_rate, raw_mp3_path, max_retries=fb_tries)
                return
            except Exception as fb_exc:
                last_err = fb_exc
        raise last_err


async def synthesize_segment_wav_checked(
    seg: PreparedSegment,
    voice_cfg: Dict[str, Any],
    part_work_dir: Path,
    studio_cfg: Dict[str, Any],
) -> Tuple[Path, float]:
    """
    Sinh đoạn WAV trung gian `24000Hz Mono pcm_s16le` cho 1 segment và kiểm định năng lượng âm thanh.
    Nếu đoạn dài thất bại, tự động tách cụm câu <= 120 ký tự và kích hoạt fallback prosody cùng voice_id.
    """
    sr = int(studio_cfg.get("audio_sample_rate") or 24000)
    min_max_db = float(studio_cfg.get("min_max_volume_db") or -45.0)
    min_mean_db = float(studio_cfg.get("min_mean_volume_db") or -65.0)
    voice_id = str(voice_cfg["voice_id"])
    rate = str(voice_cfg.get("rate") or "+0%")

    seg_hash = hashlib.sha256(f"{voice_id}|{rate}|+0Hz|{sr}|{seg.tts_text}".encode("utf-8")).hexdigest()[:12]
    wav_path = part_work_dir / f"seg_{seg.seg_index:04d}_{seg_hash}.wav"
    raw_mp3_path = part_work_dir / f"raw_{seg.seg_index:04d}_{seg_hash}.mp3"

    if wav_path.exists():
        chk = await asyncio.to_thread(
            verify_acoustic_health,
            wav_path,
            expected_codec="pcm_s16le",
            expected_sr=sr,
            min_duration_sec=0.25,
            min_max_vol_db=min_max_db,
            min_mean_vol_db=min_mean_db,
        )
        if chk.get("healthy"):
            return wav_path, float(chk["duration_sec"])
        wav_path.unlink(missing_ok=True)

    sent_chunks = _split_sentences_for_tts_retry(seg.tts_text, max_chars=240, include_commas=False)
    clause_chunks = _split_sentences_for_tts_retry(seg.tts_text, max_chars=120, include_commas=True)
    last_reason = ""
    for outer_try in range(1, 4):
        try:
            if outer_try == 1:
                active_chunks = sent_chunks if (len(seg.tts_text) > 260 and len(sent_chunks) > 1) else [seg.tts_text]
                chunk_tag = "s1"
                retry_budget = 4
                allow_fb = False
            elif outer_try == 2:
                active_chunks = clause_chunks if len(clause_chunks) > 1 else sent_chunks
                chunk_tag = "c2"
                retry_budget = 3
                allow_fb = True
            else:
                active_chunks = clause_chunks if len(clause_chunks) > 1 else [seg.tts_text]
                chunk_tag = "c3"
                retry_budget = 5
                allow_fb = True

            if len(active_chunks) <= 1:
                await _tts_fetch_resilient(
                    seg.tts_text,
                    voice_id,
                    rate,
                    raw_mp3_path,
                    primary_retries=retry_budget,
                    allow_prosody_fallback=allow_fb,
                )
                chk = await asyncio.to_thread(
                    _decode_raw_mp3_to_checked_wav_sync,
                    raw_mp3_path,
                    wav_path,
                    sr,
                    min_max_db,
                    min_mean_db,
                )
            else:
                sub_wavs: List[Path] = []
                for idx, chunk_txt in enumerate(active_chunks):
                    c_hash = hashlib.sha256(chunk_txt.encode("utf-8")).hexdigest()[:8]
                    sub_raw = part_work_dir / f"{chunk_tag}raw_{seg.seg_index:04d}_{idx:02d}_{c_hash}_{seg_hash}.mp3"
                    sub_wav = part_work_dir / f"{chunk_tag}wav_{seg.seg_index:04d}_{idx:02d}_{c_hash}_{seg_hash}.wav"
                    if not sub_wav.exists():
                        await _tts_fetch_resilient(
                            chunk_txt,
                            voice_id,
                            rate,
                            sub_raw,
                            primary_retries=retry_budget,
                            allow_prosody_fallback=allow_fb,
                        )
                        sub_chk = await asyncio.to_thread(
                            _decode_raw_mp3_to_checked_wav_sync,
                            sub_raw,
                            sub_wav,
                            sr,
                            min_max_db,
                            min_mean_db,
                        )
                        if not sub_chk.get("healthy"):
                            sub_wav.unlink(missing_ok=True)
                            raise StudioAudioError(f"Sub-chunk #{idx} không đạt: {sub_chk.get('reason')}")
                    sub_wavs.append(sub_wav)
                await asyncio.to_thread(_concat_sub_wavs_sync, sub_wavs, wav_path, sr)
                for sw in sub_wavs:
                    sw.unlink(missing_ok=True)
                chk = await asyncio.to_thread(
                    verify_acoustic_health,
                    wav_path,
                    expected_codec="pcm_s16le",
                    expected_sr=sr,
                    min_duration_sec=0.25,
                    min_max_vol_db=min_max_db,
                    min_mean_vol_db=min_mean_db,
                )

            if chk.get("healthy"):
                return wav_path, float(chk["duration_sec"])

            last_reason = str(chk.get("reason"))
            wav_path.unlink(missing_ok=True)
        except Exception as exc:
            last_reason = str(exc)
            raw_mp3_path.unlink(missing_ok=True)
            wav_path.unlink(missing_ok=True)
        if outer_try < 3:
            await asyncio.sleep(1.5 * outer_try)

    raise StudioAudioError(
        f"Đoạn #{seg.seg_index} ({voice_id}) không đạt kiểm định âm thanh sau 3 lần tạo lại: {last_reason}"
    )


async def synthesize_part_for_voice(
    book_id: str,
    part: PreparedPart,
    voice_cfg: Dict[str, Any],
    studio_cfg: Dict[str, Any],
    *,
    concurrency: int = 6,
    force: bool = False,
    cleanup_wav: bool = True,
) -> Dict[str, Any]:
    """
    Tổng hợp trọn vẹn 1 phần (`part_XXX.mp3`) cho 1 giọng đọc (`hoai_my` hoặc `nam_minh`)
    qua pipeline WAV PCM trung gian + `loudnorm` 1 lần + kiểm định `ffprobe` & `volumedetect`.
    """
    voice_key = str(voice_cfg["id"])
    voice_id = str(voice_cfg["voice_id"])
    voice_label = str(voice_cfg["label"])
    sr = int(studio_cfg.get("audio_sample_rate") or 24000)
    bitrate = str(studio_cfg.get("audio_bitrate") or "96k")
    para_pause_ms = int(studio_cfg.get("paragraph_pause_ms") or 800)
    chap_pause_ms = int(studio_cfg.get("chapter_pause_ms") or 1400)
    min_max_db = float(studio_cfg.get("min_max_volume_db") or -45.0)
    min_mean_db = float(studio_cfg.get("min_mean_volume_db") or -65.0)

    out_mp3 = AUDIO_PARTS_DIR / book_id / voice_key / f"{part.part_id}.mp3"
    web_rel_url = f"./audio_parts/{book_id}/{voice_key}/{part.part_id}.mp3"
    part_work_dir = WORK_STUDIO_DIR / book_id / voice_key / part.part_id
    part_work_dir.mkdir(parents=True, exist_ok=True)

    sil_para_wav, sil_para_sec = ensure_silence_wav(para_pause_ms, sr)
    sil_chap_wav, sil_chap_sec = ensure_silence_wav(chap_pause_ms, sr)

    sem = asyncio.Semaphore(max(1, min(concurrency, 8)))
    seg_results: List[Optional[Tuple[Path, float]]] = [None] * len(part.segments)

    async def _run_seg(s: PreparedSegment) -> None:
        async with sem:
            w_path, dur_s = await synthesize_segment_wav_checked(s, voice_cfg, part_work_dir, studio_cfg)
            seg_results[s.seg_index] = (w_path, dur_s)

    await asyncio.gather(*(_run_seg(s) for s in part.segments))

    concat_lines: List[str] = []
    timeline_segments: List[Dict[str, Any]] = []
    cursor_sec = 0.0

    for s in part.segments:
        res_pair = seg_results[s.seg_index]
        if res_pair is None:
            raise StudioAudioError(f"Thiếu kết quả WAV của đoạn #{s.seg_index}")
        w_path, seg_dur = res_pair
        sil_wav, sil_dur = (sil_chap_wav, sil_chap_sec) if s.is_heading else (sil_para_wav, sil_para_sec)

        start_t = round(cursor_sec, 3)
        end_t = round(cursor_sec + seg_dur + sil_dur, 3)
        cursor_sec += seg_dur + sil_dur

        esc_seg = str(w_path.resolve()).replace("'", "'\\''")
        esc_sil = str(sil_wav.resolve()).replace("'", "'\\''")
        concat_lines.append(f"file '{esc_seg}'")
        concat_lines.append(f"file '{esc_sil}'")

        timeline_segments.append(
            {
                "seg_index": s.seg_index,
                "display_text": s.display_text,
                "is_heading": s.is_heading,
                "start_sec": start_t,
                "end_sec": end_t,
            }
        )

    concat_txt = part_work_dir / "concat_wav.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp3 = out_mp3.with_name(f"._tmp_{part.part_id}.mp3")

    try:
        cmd_merge = [
            FFMPEG_BIN,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_txt),
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-c:a",
            "libmp3lame",
            "-ar",
            str(sr),
            "-b:a",
            bitrate,
            "-ac",
            "1",
            "-write_xing",
            "1",
            "-id3v2_version",
            "3",
            str(tmp_mp3),
        ]
        proc = subprocess.run(cmd_merge, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        if proc.returncode != 0 or not tmp_mp3.exists():
            raise StudioAudioError(f"FFmpeg concat + loudnorm thất bại ({out_mp3.name}): {proc.stderr.strip()}")

        final_chk = verify_acoustic_health(
            tmp_mp3,
            expected_codec="mp3",
            expected_sr=sr,
            min_duration_sec=0.5,
            min_max_vol_db=min_max_db,
            min_mean_vol_db=min_mean_db,
        )
        if not final_chk.get("healthy"):
            raise StudioAudioError(f"MP3 đầu ra không đạt kiểm định ({out_mp3}): {final_chk}")

        shutil.move(str(tmp_mp3), str(out_mp3))
        if cleanup_wav and part_work_dir.exists():
            shutil.rmtree(part_work_dir, ignore_errors=True)
    finally:
        tmp_mp3.unlink(missing_ok=True)

    sha256_hex = compute_sha256(out_mp3)
    final_dur = float(final_chk["duration_sec"])
    if timeline_segments and final_dur > 0:
        timeline_segments[-1]["end_sec"] = round(max(timeline_segments[-1]["start_sec"] + 0.2, final_dur), 3)

    cloud_map: Dict[str, str] = {}
    if CLOUD_MAP_PATH.exists():
        try:
            cloud_map = json.loads(CLOUD_MAP_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            cloud_map = {}
    rel_key = f"audio_parts/{book_id}/{voice_key}/{part.part_id}.mp3"

    return {
        "voice_key": voice_key,
        "voice_id": voice_id,
        "label": voice_label,
        "audio_url": web_rel_url,
        "audio_cloud_url": cloud_map.get(rel_key, ""),
        "duration_sec": round(final_dur, 3),
        "duration": fmt_mm_ss(final_dur),
        "size_bytes": int(final_chk["size_bytes"]),
        "sha256": sha256_hex,
        "sample_rate": sr,
        "bitrate": bitrate,
        "max_volume_db": final_chk["max_volume_db"],
        "mean_volume_db": final_chk["mean_volume_db"],
        "segments": timeline_segments,
    }


def _write_sync_part_files(book_id: str, sync_doc: Dict[str, Any]) -> None:
    """Lưu đồng thời `data/sync_parts/<book_id>.json` và `sync_parts/<book_id>.js` (UTF-8 không BOM)."""
    SYNC_PARTS_JSON_DIR.mkdir(parents=True, exist_ok=True)
    SYNC_PARTS_JS_DIR.mkdir(parents=True, exist_ok=True)

    json_path = SYNC_PARTS_JSON_DIR / f"{book_id}.json"
    tmp_json = json_path.with_suffix(".tmp.json")
    tmp_json.write_text(json.dumps(sync_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_json.replace(json_path)

    js_path = SYNC_PARTS_JS_DIR / f"{book_id}.js"
    tmp_js = js_path.with_suffix(".tmp.js")
    compact = json.dumps(sync_doc, ensure_ascii=False, separators=(",", ":"))
    js_body = (
        "window.TUSACH_SYNC_PARTS = window.TUSACH_SYNC_PARTS || {};\n"
        f"window.TUSACH_SYNC_PARTS[{json.dumps(book_id)}] = {compact};\n"
    )
    tmp_js.write_text(js_body, encoding="utf-8")
    tmp_js.replace(js_path)


def _update_library_book_entry(book_id: str, sync_doc: Dict[str, Any], default_voice_key: str = "hoai_my") -> None:
    """Đồng bộ tiến độ sách nói Studio ngược vào `data/books_library.json` tương thích ngược qua `.get()`."""
    if not LIBRARY_JSON_PATH.exists():
        return
    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books = payload.get("books", []) if isinstance(payload, dict) else payload

    for b in books:
        bid = str(b.get("book_id") or b.get("drive_file_id") or b.get("slug") or "").strip()
        if bid != book_id:
            continue
        parts = sync_doc.get("parts") or []
        total_parts = len(parts)
        hoai_my_ready = sum(1 for p in parts if "hoai_my" in (p.get("voices") or {}))
        nam_minh_ready = sum(1 for p in parts if "nam_minh" in (p.get("voices") or {}))
        dual_ready = sum(
            1 for p in parts if "hoai_my" in (p.get("voices") or {}) and "nam_minh" in (p.get("voices") or {})
        )
        total_dur_sec = 0.0
        for p in parts:
            voices_map = p.get("voices") or {}
            v_item = voices_map.get(default_voice_key) or next(iter(voices_map.values()), None)
            if v_item:
                total_dur_sec += float(v_item.get("duration_sec") or 0.0)

        b["has_studio_sync"] = dual_ready > 0 or hoai_my_ready > 0 or nam_minh_ready > 0
        b["studio_total_parts"] = total_parts
        b["studio_dual_ready_parts"] = dual_ready
        b["studio_voices_counts"] = {"hoai_my": hoai_my_ready, "nam_minh": nam_minh_ready}
        b["studio_sync_complete"] = (total_parts > 0 and dual_ready == total_parts)
        if b["has_studio_sync"]:
            b["has_audio"] = True
            b["has_mp3"] = True
            b["total_audio_duration_sec"] = round(total_dur_sec, 2)
            b["total_duration"] = fmt_hh_mm_ss(total_dur_sec)
            b["total_audio_duration"] = b["total_duration"]
        break

    out = payload if isinstance(payload, dict) else {"books": books}
    if isinstance(out, dict):
        out["books"] = books
    tmp_lib = LIBRARY_JSON_PATH.with_suffix(".tmp.json")
    tmp_lib.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_lib.replace(LIBRARY_JSON_PATH)


def _is_existing_voice_part_valid(
    book_id: str,
    part_id: str,
    voice_key: str,
    existing_voice_entry: Optional[Dict[str, Any]],
    expected_seg_count: int,
    studio_cfg: Dict[str, Any],
    expected_seg_texts: Optional[List[str]] = None,
) -> bool:
    if not existing_voice_entry or not isinstance(existing_voice_entry, dict):
        return False
    segs = existing_voice_entry.get("segments") or []
    if len(segs) != expected_seg_count:
        return False
    if expected_seg_texts is not None:
        old_texts = [str(s.get("display_text") or "") for s in segs]
        if old_texts != expected_seg_texts:
            return False
    mp3_path = AUDIO_PARTS_DIR / book_id / voice_key / f"{part_id}.mp3"
    if not mp3_path.exists() or mp3_path.stat().st_size < 1024:
        return False
    pr = probe_audio_file(mp3_path)
    return (
        bool(pr.get("valid"))
        and pr.get("codec_name") == "mp3"
        and pr.get("sample_rate") == int(studio_cfg.get("audio_sample_rate") or 24000)
        and pr.get("duration_sec", 0) > 0.5
    )


def process_book_studio(
    book_id: str,
    *,
    max_parts: Optional[int] = None,
    voice_filter: Optional[List[str]] = None,
    concurrency: int = 3,
    force: bool = False,
    on_part_checkpoint: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Xử lý tạo Sách Nói Karaoke Sync đầy đủ 2 giọng (`hoai_my` & `nam_minh`) cho 1 cuốn sách,
    lưu checkpoint liên tục sau từng `(phần, giọng)`.
    """
    studio_cfg = load_studio_config()
    pron_rules = load_pronunciation_rules()

    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy {LIBRARY_JSON_PATH}")
    lib_payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books = lib_payload.get("books", []) if isinstance(lib_payload, dict) else lib_payload

    book = next(
        (
            b
            for b in books
            if str(b.get("book_id") or b.get("drive_file_id") or "").strip() == book_id
            or str(b.get("slug") or "").strip() == book_id
        ),
        None,
    )
    if book is None:
        raise ValueError(f"Không tìm thấy sách `{book_id}` trong books_library.json")

    real_bid = str(book.get("book_id") or book.get("drive_file_id") or book.get("slug") or "").strip()
    slug = str(book.get("slug") or real_bid).strip()
    title = str(book.get("title") or slug).strip()

    chap_json = CHAPTERS_DIR / f"{real_bid}.json"
    if not chap_json.exists():
        try:
            from chapter_splitter import process_books_chapters

            process_books_chapters(book_id=real_bid)
        except Exception as exc:
            print(f"[WARN] Không tách được chương từ PDF gốc cho '{title}' ({exc}); dùng nội dung tóm tắt dự phòng.", flush=True)

    chap_payload = json.loads(chap_json.read_text(encoding="utf-8-sig")) if chap_json.exists() else None
    prepared_parts = prepare_book_parts(
        book,
        chap_payload,
        pron_rules,
        max_words_per_part=int(studio_cfg.get("max_words_per_part") or 780),
        studio_cfg=studio_cfg,
    )
    if not prepared_parts:
        raise StudioAudioError(f"Sách '{title}' không có đoạn văn bản hợp lệ nào sau khi lọc.")

    existing_doc: Dict[str, Any] = {}
    existing_sync_path = SYNC_PARTS_JSON_DIR / f"{real_bid}.json"
    if existing_sync_path.exists():
        try:
            existing_doc = json.loads(existing_sync_path.read_text(encoding="utf-8-sig"))
        except Exception:
            existing_doc = {}

    existing_parts_map: Dict[str, Dict[str, Any]] = {
        str(p.get("part_id")): p for p in (existing_doc.get("parts") or []) if isinstance(p, dict) and p.get("part_id")
    }

    voices_cfg: List[Dict[str, Any]] = [
        v for v in studio_cfg["voices"] if not voice_filter or v["id"] in voice_filter
    ]

    sync_parts_out: List[Dict[str, Any]] = []
    for pp in prepared_parts:
        prev_p = existing_parts_map.get(pp.part_id) or {}
        prev_voices = dict(prev_p.get("voices") or {})
        sync_parts_out.append(
            {
                "part_index": pp.part_index,
                "part_id": pp.part_id,
                "title": pp.title,
                "chapter_index": pp.chapter_index,
                "chapter_title": pp.chapter_title,
                "word_count": pp.word_count,
                "segment_count": len(pp.segments),
                "voices": prev_voices,
            }
        )

    sync_doc: Dict[str, Any] = {
        "book_id": real_bid,
        "slug": slug,
        "title": title,
        "author": book.get("author", ""),
        "category": book.get("category", ""),
        "total_parts": len(prepared_parts),
        "default_voice_id": studio_cfg.get("default_voice_id", "hoai_my"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "parts": sync_parts_out,
    }

    limit_parts = prepared_parts[:max_parts] if max_parts is not None else prepared_parts
    synthesized_count = 0
    skipped_count = 0

    for p_pos, pp in enumerate(limit_parts, start=1):
        out_entry = sync_parts_out[pp.part_index - 1]
        pending_voices: List[Dict[str, Any]] = []
        for v_cfg in voices_cfg:
            v_key = str(v_cfg["id"])
            if not force and _is_existing_voice_part_valid(
                real_bid,
                pp.part_id,
                v_key,
                out_entry["voices"].get(v_key),
                len(pp.segments),
                studio_cfg,
                expected_seg_texts=[s.display_text for s in pp.segments],
            ):
                skipped_count += 1
            else:
                pending_voices.append(v_cfg)

        if not pending_voices:
            continue

        async def _run_part_voices() -> None:
            async def _one_voice(v_cfg_item: Dict[str, Any]) -> Tuple[str, Dict[str, Any], float]:
                t0 = time.time()
                res_v = await synthesize_part_for_voice(
                    book_id=real_bid,
                    part=pp,
                    voice_cfg=v_cfg_item,
                    studio_cfg=studio_cfg,
                    concurrency=concurrency,
                    force=force,
                )
                return str(v_cfg_item["id"]), res_v, round(time.time() - t0, 1)

            for vc in pending_voices:
                v_key_done, voice_res, dt = await _one_voice(vc)
                out_entry["voices"][v_key_done] = voice_res
                sync_doc["updated_at"] = datetime.now(timezone.utc).isoformat()
                _write_sync_part_files(real_bid, sync_doc)
                _update_library_book_entry(real_bid, sync_doc, studio_cfg.get("default_voice_id", "hoai_my"))
                nonlocal_synth = True
                _ = nonlocal_synth
                print(
                    f"[STUDIO OK] {title} | {pp.part_id}/{len(prepared_parts):03d} ({pp.title}) | "
                    f"Giọng: {v_key_done} | Thời lượng: {voice_res['duration']} ({voice_res['duration_sec']}s) | "
                    f"Max/Mean: {voice_res['max_volume_db']}/{voice_res['mean_volume_db']} dB | {dt}s",
                    flush=True,
                )

        asyncio.run(_run_part_voices())
        synthesized_count += len(pending_voices)
        if on_part_checkpoint is not None:
            try:
                on_part_checkpoint(p_pos, len(prepared_parts), synthesized_count)
            except Exception as cb_exc:
                print(f"[WARN] Checkpoint callback lỗi (không ảnh hưởng âm thanh): {cb_exc}", flush=True)

    _write_sync_part_files(real_bid, sync_doc)
    _update_library_book_entry(real_bid, sync_doc, studio_cfg.get("default_voice_id", "hoai_my"))
    return {
        "book_id": real_bid,
        "slug": slug,
        "title": title,
        "total_parts": len(prepared_parts),
        "processed_parts": len(limit_parts),
        "synthesized": synthesized_count,
        "skipped": skipped_count,
        "sync_json": str(SYNC_PARTS_JSON_DIR / f"{real_bid}.json"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Studio Audiobook Karaoke Sync Engine (2 Giọng WAV PCM -> MP3)")
    parser.add_argument("--book-id", type=str, required=True, help="book_id hoặc slug cuốn sách cần tạo")
    parser.add_argument("--max-parts", type=int, default=None, help="Giới hạn số phần cần tạo (mặc định: toàn bộ sách)")
    parser.add_argument("--voices", nargs="*", default=None, help="Lọc giọng (mặc định: cả hoai_my và nam_minh)")
    parser.add_argument("--concurrency", type=int, default=3, help="Số đoạn song song mỗi phần (mặc định: 3)")
    parser.add_argument("--force", action="store_true", help="Tạo lại kể cả phần đã tồn tại")
    args = parser.parse_args()

    res = process_book_studio(
        book_id=args.book_id,
        max_parts=args.max_parts,
        voice_filter=args.voices,
        concurrency=args.concurrency,
        force=args.force,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
