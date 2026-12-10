#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Bộ Tổng Hợp Tiếng Việt Ngoại Tuyến Thuần Python + Piper Neural ONNX (0 VNĐ, Không Giới Hạn Mạng):
D:\Projects\TuSach_TinhHoa\scripts\offline_vi_piper.py

Dùng mô hình vi_VN-vais1000-medium.onnx qua onnxruntime (không phụ thuộc DLL espeakbridge bị Windows
App Control chặn), ánh xạ trực tiếp âm vị chuẩn Bắc (espeak-ng ph_vietnam) & FFmpeg định hình
âm sắc theo hồ sơ khóa của từng cuốn sách.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import unicodedata
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from bgm_mixer import find_ffmpeg_executable, get_audio_duration_seconds  # noqa: E402

BASE_DIR = SCRIPT_DIR.parent
MODELS_DIR = BASE_DIR / "models"
DEFAULT_ONNX_PATH = MODELS_DIR / "vi_VN-vais1000-medium.onnx"
DEFAULT_JSON_PATH = MODELS_DIR / "vi_VN-vais1000-medium.onnx.json"

_VOICE_CACHE: Dict[str, Any] = {}

# Bảng dấu thanh -> mã thanh espeak-ng ph_vietnam (1: ngang, 2: huyền, 3: sắc, 4: hỏi, 5: ngã, 6: nặng)
_TONE_CHAR_MAP: Dict[str, Tuple[str, str]] = {
    "à": ("a", "2"), "á": ("a", "3"), "ả": ("a", "4"), "ã": ("a", "5"), "ạ": ("a", "6"),
    "ằ": ("ă", "2"), "ắ": ("ă", "3"), "ẳ": ("ă", "4"), "ẵ": ("ă", "5"), "ặ": ("ă", "6"),
    "ầ": ("â", "2"), "ấ": ("â", "3"), "ẩ": ("â", "4"), "ẫ": ("â", "5"), "ậ": ("â", "6"),
    "è": ("e", "2"), "é": ("e", "3"), "ẻ": ("e", "4"), "ẽ": ("e", "5"), "ẹ": ("e", "6"),
    "ề": ("ê", "2"), "ế": ("ê", "3"), "ể": ("ê", "4"), "ễ": ("ê", "5"), "ệ": ("ê", "6"),
    "ì": ("i", "2"), "í": ("i", "3"), "ỉ": ("i", "4"), "ĩ": ("i", "5"), "ị": ("i", "6"),
    "ò": ("o", "2"), "ó": ("o", "3"), "ỏ": ("o", "4"), "õ": ("o", "5"), "ọ": ("o", "6"),
    "ồ": ("ô", "2"), "ố": ("ô", "3"), "ổ": ("ô", "4"), "ỗ": ("ô", "5"), "ộ": ("ô", "6"),
    "ờ": ("ơ", "2"), "ớ": ("ơ", "3"), "ở": ("ơ", "4"), "ỡ": ("ơ", "5"), "ợ": ("ơ", "6"),
    "ù": ("u", "2"), "ú": ("u", "3"), "ủ": ("u", "4"), "ũ": ("u", "5"), "ụ": ("u", "6"),
    "ừ": ("ư", "2"), "ứ": ("ư", "3"), "ử": ("ư", "4"), "ữ": ("ư", "5"), "ự": ("ư", "6"),
    "ỳ": ("y", "2"), "ý": ("y", "3"), "ỷ": ("y", "4"), "ỹ": ("y", "5"), "ỵ": ("y", "6"),
}

_VI_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def is_piper_available() -> bool:
    return (
        DEFAULT_ONNX_PATH.exists()
        and DEFAULT_ONNX_PATH.stat().st_size > 1_000_000
        and DEFAULT_JSON_PATH.exists()
    )


def get_piper_voice() -> Any:
    key = str(DEFAULT_ONNX_PATH)
    if key not in _VOICE_CACHE:
        from piper_tts import PiperVoice
        _VOICE_CACHE[key] = PiperVoice.load(str(DEFAULT_ONNX_PATH), config_path=str(DEFAULT_JSON_PATH))
    return _VOICE_CACHE[key]


def _read_three_digits(num: int, full: bool = False) -> str:
    h = num // 100
    t = (num % 100) // 10
    o = num % 10
    parts: List[str] = []
    if h > 0 or full:
        parts.extend([_VI_DIGITS[h], "trăm"])
    if t > 1:
        parts.extend([_VI_DIGITS[t], "mươi"])
        if o == 1:
            parts.append("mốt")
        elif o == 4:
            parts.append("tư")
        elif o == 5:
            parts.append("lăm")
        elif o > 0:
            parts.append(_VI_DIGITS[o])
    elif t == 1:
        parts.append("mười")
        if o == 5:
            parts.append("lăm")
        elif o > 0:
            parts.append(_VI_DIGITS[o])
    else:
        if (h > 0 or full) and o > 0:
            parts.extend(["lẻ", _VI_DIGITS[o]])
        elif o > 0 or (not parts and not full):
            parts.append(_VI_DIGITS[o])
    return " ".join(parts)


def int_to_vietnamese_words(n: int) -> str:
    if n < 0:
        return "âm " + int_to_vietnamese_words(-n)
    if n == 0:
        return "không"
    if n >= 1_000_000_000_000:
        return " ".join(_VI_DIGITS[int(ch)] for ch in str(n))
    units = ["", "nghìn", "triệu", "tỷ"]
    groups: List[int] = []
    tmp = n
    while tmp > 0:
        groups.append(tmp % 1000)
        tmp //= 1000
    words: List[str] = []
    top_idx = len(groups) - 1
    for i in range(top_idx, -1, -1):
        val = groups[i]
        if val == 0:
            continue
        words.append(_read_three_digits(val, full=(i < top_idx)))
        if units[i]:
            words.append(units[i])
    return " ".join(words).strip()


def normalize_numbers_for_speech(text: str) -> str:
    def _repl_dec(m: re.Match) -> str:
        whole = int(m.group(1))
        frac = m.group(2)
        frac_words = " ".join(_VI_DIGITS[int(c)] for c in frac)
        return f"{int_to_vietnamese_words(whole)} phẩy {frac_words}"

    out = re.sub(r"\b(\d{1,7})[.,](\d{1,3})\b", _repl_dec, text)
    out = re.sub(r"\b(\d{1,9})\b", lambda m: int_to_vietnamese_words(int(m.group(1))), out)
    return out


def _strip_tone_syllable(word: str) -> Tuple[str, str]:
    chars: List[str] = []
    tone = "1"
    for ch in unicodedata.normalize("NFC", word.lower()):
        if ch in _TONE_CHAR_MAP:
            base, t = _TONE_CHAR_MAP[ch]
            chars.append(base)
            tone = t
        else:
            chars.append(ch)
    return "".join(chars), tone


def _vi_syllable_to_ipa_tokens(raw_word: str) -> List[str]:
    base, tone = _strip_tone_syllable(raw_word)
    if not base:
        return []

    # Tách âm đầu tiếng Việt chuẩn Hà Nội
    onset_tokens: List[str] = []
    rest = base

    if rest.startswith("ngh"):
        onset_tokens = ["ŋ"]
        rest = rest[3:]
    elif rest.startswith("ng"):
        onset_tokens = ["ŋ"]
        rest = rest[2:]
    elif rest.startswith("nh"):
        onset_tokens = ["ɲ"]
        rest = rest[2:]
    elif rest.startswith("gh"):
        onset_tokens = ["ɣ"]
        rest = rest[2:]
    elif rest.startswith("gi"):
        onset_tokens = ["z"]
        after_gi = rest[2:]
        if not after_gi or after_gi in ("n", "m", "p", "t", "c", "u", "a"):
            rest = "i" + after_gi
        elif after_gi[0] == "ê":
            rest = "i" + after_gi
        else:
            rest = after_gi
    elif rest.startswith("qu"):
        onset_tokens = ["k", "w"]
        rest = rest[2:]
    elif rest.startswith("kh"):
        onset_tokens = ["x"]
        rest = rest[2:]
    elif rest.startswith("ph"):
        onset_tokens = ["f"]
        rest = rest[2:]
    elif rest.startswith("th"):
        onset_tokens = ["t", "ʰ"]
        rest = rest[2:]
    elif rest.startswith("tr") or rest.startswith("ch"):
        onset_tokens = ["t", "ɕ"]
        rest = rest[2:]
    elif rest.startswith("b"):
        onset_tokens = ["ɓ"]
        rest = rest[1:]
    elif rest.startswith("đ"):
        onset_tokens = ["ɗ"]
        rest = rest[1:]
    elif rest[0] in ("d", "r"):
        onset_tokens = ["z"]
        rest = rest[1:]
    elif rest[0] in ("s", "x"):
        onset_tokens = ["s"]
        rest = rest[1:]
    elif rest[0] in ("c", "k"):
        onset_tokens = ["k"]
        rest = rest[1:]
    elif rest[0] == "g":
        onset_tokens = ["ɣ"]
        rest = rest[1:]
    elif rest[0] == "v":
        onset_tokens = ["v"]
        rest = rest[1:]
    elif rest[0] == "l":
        onset_tokens = ["l"]
        rest = rest[1:]
    elif rest[0] == "m":
        onset_tokens = ["m"]
        rest = rest[1:]
    elif rest[0] == "n":
        onset_tokens = ["n"]
        rest = rest[1:]
    elif rest[0] == "h":
        onset_tokens = ["h"]
        rest = rest[1:]
    elif rest[0] == "p":
        onset_tokens = ["p"]
        rest = rest[1:]
    elif rest[0] == "t":
        onset_tokens = ["t"]
        rest = rest[1:]
    elif rest[0] in ("f", "j", "w", "z"):
        map_foreign = {"f": "f", "j": "z", "w": "w", "z": "z"}
        onset_tokens = [map_foreign[rest[0]]]
        rest = rest[1:]

    if not rest:
        # Từ tắt nước ngoài không có nguyên âm (vd: "cd", "km") -> đánh vần nhẹ hoặc trả âm đầu
        return onset_tokens + [tone]

    # Tách âm đệm -o- / -u- trước nguyên âm khác (vd: hoa, khỏe, quy, tuần, tuyết)
    glide: List[str] = []
    if len(rest) >= 2 and rest[0] in ("o", "u") and rest[1] in ("a", "ă", "e", "ê", "y", "ơ"):
        glide = ["w"]
        rest = rest[1:]
    elif rest == "y" and onset_tokens == ["k", "w"]:
        rest = "i"

    # Tách âm cuối (coda)
    coda_tokens: List[str] = []
    coda_raw = ""
    if rest.endswith("nh") and len(rest) > 2:
        coda_raw = "nh"
        rest = rest[:-2]
        coda_tokens = ["ɲ"]
    elif rest.endswith("ch") and len(rest) > 2:
        coda_raw = "ch"
        rest = rest[:-2]
        coda_tokens = ["c"]
    elif rest.endswith("ng") and len(rest) > 2:
        coda_raw = "ng"
        rest = rest[:-2]
        coda_tokens = ["ŋ"]
    elif rest.endswith(("m", "n", "p", "t", "c")) and len(rest) > 1:
        coda_raw = rest[-1]
        rest = rest[:-1]
        coda_tokens = [{"m": "m", "n": "n", "p": "p", "t": "t", "c": "k"}[coda_raw]]

    # Vần chính (nucleus + offglide)
    nuc_map: Dict[str, List[str]] = {
        "a": ["a", "ː"] if not coda_tokens else (["ɛ"] if coda_raw in ("nh", "ch") else ["a", "ː"]),
        "ă": ["ɐ"],
        "â": ["ə"],
        "e": ["ɛ"],
        "ê": ["e"],
        "i": ["i"],
        "y": ["i"],
        "o": ["ɔ"],
        "ô": ["o"],
        "ơ": ["ə", "ː"],
        "u": ["u"],
        "ư": ["ɯ"],
        # Nguyên âm đôi mở
        "ia": ["i", "ə"],
        "iê": ["i", "ə"],
        "yê": ["i", "ə"],
        "ua": ["u", "ə"],
        "uô": ["u", "ə"],
        "ưa": ["ɯ", "ə"],
        "ươ": ["ɯ", "ə"],
        # Vần có bán âm cuối
        "ai": ["a", "ː", "j"],
        "ay": ["ɐ", "j"],
        "ây": ["ə", "j"],
        "ao": ["a", "ː", "w"],
        "au": ["ɐ", "w"],
        "âu": ["ə", "w"],
        "eo": ["ɛ", "w"],
        "êu": ["e", "w"],
        "iu": ["i", "w"],
        "oi": ["ɔ", "j"],
        "ôi": ["o", "j"],
        "ơi": ["ə", "ː", "j"],
        "ui": ["u", "j"],
        "ưi": ["ɯ", "j"],
        "ưu": ["ɯ", "w"],
        "iêu": ["i", "ə", "w"],
        "yêu": ["i", "ə", "w"],
        "uôi": ["u", "ə", "j"],
        "ươi": ["ɯ", "ə", "j"],
        "ươu": ["ɯ", "ə", "w"],
        "oai": ["w", "a", "ː", "j"],
        "oay": ["w", "ɐ", "j"],
        "uây": ["w", "ə", "j"],
        "uya": ["w", "i", "ə"],
        "uyê": ["w", "i", "ə"],
        "uơi": ["w", "ə", "ː", "j"],
    }

    if rest in nuc_map:
        nuc_tokens = list(nuc_map[rest])
    else:
        # Dự phòng âm tiết lạ / từ mượn tiếng Anh chưa Việt hóa
        fallback_map = {
            "a": "a", "b": "ɓ", "c": "k", "d": "d", "e": "ɛ", "f": "f", "g": "ɡ",
            "h": "h", "i": "i", "j": "j", "k": "k", "l": "l", "m": "m", "n": "n",
            "o": "ɔ", "p": "p", "q": "k", "r": "z", "s": "s", "t": "t", "u": "u",
            "v": "v", "w": "w", "x": "s", "y": "i", "z": "z",
            "ă": "ɐ", "â": "ə", "ê": "e", "ô": "o", "ơ": "ə", "ư": "ɯ",
        }
        nuc_tokens = [fallback_map[ch] for ch in rest if ch in fallback_map]

    return onset_tokens + glide + nuc_tokens + coda_tokens + [tone]


def text_to_piper_phonemes(sentence: str, valid_pmap: Dict[str, Any]) -> List[str]:
    norm = normalize_numbers_for_speech(unicodedata.normalize("NFC", sentence))
    # Tách từ tiếng Việt & dấu ngắt nghỉ
    pieces = re.findall(r"[A-Za-zÀ-ỹ]+|[.,!?;:\-]+", norm)
    tokens: List[str] = []
    need_space = False
    for pc in pieces:
        if re.fullmatch(r"[.,!?;:\-]+", pc):
            punc = "." if pc.startswith("...") or pc == "." else ("," if pc in (",", ";", ":") else pc[0])
            if punc in valid_pmap:
                tokens.append(punc)
                need_space = True
            continue
        syl = _vi_syllable_to_ipa_tokens(pc)
        if not syl:
            continue
        if need_space and " " in valid_pmap:
            tokens.append(" ")
        for tk in syl:
            if tk in valid_pmap:
                tokens.append(tk)
        need_space = True
    return tokens


def _shape_wav_to_profile_mp3(raw_wav_path: Path, out_mp3_path: Path, profile: Dict[str, str]) -> float:
    is_male = "NamMinh" in profile.get("voice_id", "")
    # vais1000-medium là giọng nữ miền Bắc (~22050 Hz); định hình trầm ấm cho Nam Minh và êm dịu cho Hoài My
    pitch_factor = 0.855 if is_male else 0.99
    rate_str = profile.get("rate", "+0%").replace("%", "").strip()
    try:
        rate_delta = float(rate_str) / 100.0
    except Exception:
        rate_delta = 0.0
    target_speed = max(0.86, min(1.12, (0.97 if is_male else 0.95) + rate_delta))
    tempo_comp = target_speed / pitch_factor
    af = f"asetrate={int(22050 * pitch_factor)},aresample=44100,atempo={tempo_comp:.4f}"

    ffmpeg_exe = find_ffmpeg_executable()
    tmp_out = out_mp3_path.with_suffix(".piper_shaped.mp3")
    last_err = ""
    for attempt in range(1, 4):
        proc = subprocess.run(
            [
                ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(raw_wav_path), "-af", af,
                "-ar", "44100", "-ac", "1", "-b:a", "64k", "-codec:a", "libmp3lame",
                str(tmp_out),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if proc.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 1024:
            tmp_out.replace(out_mp3_path)
            return get_audio_duration_seconds(out_mp3_path)
        last_err = proc.stderr or f"exit={proc.returncode}"
        tmp_out.unlink(missing_ok=True)
        time.sleep(1.5 * attempt)
    raise RuntimeError(f"FFmpeg định hình Piper MP3 lỗi: {last_err}")


def synthesize_text_piper_offline(
    shaped_text: str,
    raw_mp3_out: Path,
    profile: Dict[str, str],
) -> float:
    """Tổng hợp toàn bộ văn bản tập bằng Piper ONNX thuần Python -> 1 lần FFmpeg định hình âm sắc."""
    from piper_tts import SynthesisConfig

    voice = get_piper_voice()
    pmap = voice.config.phoneme_id_map
    sr = int(voice.config.sample_rate or 22050)
    syn_cfg = SynthesisConfig(length_scale=1.04, noise_scale=0.667, noise_w_scale=0.8, normalize_audio=True, volume=0.95)

    # Chia theo câu để chèn nhịp thở êm dịu (0.28s giữa câu, 0.55s giữa đoạn)
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", shaped_text or "") if p.strip()]
    pcm_segments: List[np.ndarray] = []
    short_pause = np.zeros(int(sr * 0.28), dtype=np.float32)
    para_pause = np.zeros(int(sr * 0.55), dtype=np.float32)

    for p_idx, para in enumerate(paragraphs):
        sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", para) if s.strip()]
        for s_idx, sent in enumerate(sentences):
            tokens = text_to_piper_phonemes(sent, pmap)
            if not tokens:
                continue
            ids = voice.phonemes_to_ids(tokens)
            if not ids:
                continue
            arr = voice.phoneme_ids_to_audio(ids, syn_config=syn_cfg)
            if isinstance(arr, tuple):
                arr = arr[0]
            pcm_segments.append(np.asarray(arr, dtype=np.float32))
            if s_idx + 1 < len(sentences):
                pcm_segments.append(short_pause)
        if p_idx + 1 < len(paragraphs):
            pcm_segments.append(para_pause)

    if not pcm_segments:
        raise ValueError("Không tạo được âm vị Piper hợp lệ từ nội dung tập.")

    full_audio = np.concatenate(pcm_segments)
    pcm16 = np.clip(full_audio * 32767.0, -32768.0, 32767.0).astype(np.int16)

    raw_mp3_out.parent.mkdir(parents=True, exist_ok=True)
    tmp_wav = raw_mp3_out.with_suffix(".piper_raw.wav")
    try:
        with wave.open(str(tmp_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm16.tobytes())
        return _shape_wav_to_profile_mp3(tmp_wav, raw_mp3_out, profile)
    finally:
        tmp_wav.unlink(missing_ok=True)
