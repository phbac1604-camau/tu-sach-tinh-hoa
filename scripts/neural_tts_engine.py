# -*- coding: utf-8 -*-
r"""
Neural TTS Engine chuẩn mực cho hệ thống "Tủ Sách Tinh Hoa - Phạm Hoàng".

Đặc tả kỹ thuật:
- Đọc cấu hình mặc định từ `.env` và cho phép ghi đè linh hoạt qua `TTSConfig`.
- Dùng trực tiếp `edge_tts.Communicate(text=clean_text, voice=..., rate=..., pitch=..., volume=...)`
  với văn bản thuần túy (loại bỏ hoàn toàn XML/HTML/SSML tags & Markdown).
- Phân tách đoạn văn (`\n\n`) và ranh giới câu (`(?<=[.!?…])\s+`), tuyệt đối không cắt giữa câu.
- Lưu từng đoạn độc lập theo mã băm SHA-256 trong `work_audio/<book_id>/<episode_id>/seg_XXXX_<hash>.mp3`,
  kiểm định từng đoạn và file cuối bằng `ffprobe`.
- Retry exponential backoff 4 lần (2s -> 4s -> 8s -> 16s + jitter).
- Khóa giọng nghiêm ngặt (Strict Voice Lock): tuyệt đối KHÔNG tự chuyển sang giọng Edge TTS khác
  như `vi-VN-NamMinhNeural` khi `vi-VN-HoaiMyNeural` lỗi; chỉ chuyển sang Azure Speech SDK/REST
  (`vi-VN-HoaiMyNeural`, `Audio24Khz128KBitRateMonoMp3`) khi `AZURE_SPEECH_ENABLED=true` và có khóa hợp lệ.
- Ghép nối FFmpeg với khoảng lặng `anullsrc` (800ms đoạn / 1500ms chương), chuẩn hóa âm lượng `-16 LUFS`,
  xuất MP3 `-c:a libmp3lame -ar 24000 -b:a 128k -ac 1 -write_xing 1 -id3v2_version 3`.
- Hỗ trợ Preview Mode (`generate_preview`, CLI `--preview --text "..."`) xuất ra `audio_chapters/preview_hoaimy.mp3`.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import html
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import edge_tts

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"
WORK_AUDIO_DIR = ROOT_DIR / "work_audio"
AUDIO_CHAPTERS_DIR = ROOT_DIR / "audio_chapters"
DEFAULT_PREVIEW_PATH = AUDIO_CHAPTERS_DIR / "preview_hoaimy.mp3"

RATE_RE = re.compile(r"^[+-]\d+%$")
PITCH_RE = re.compile(r"^[+-]\d+Hz$")
VOLUME_RE = re.compile(r"^[+-]\d+%$")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")
CHAPTER_HEADING_RE = re.compile(
    r"^(?:chương|phần|hồi|tập|mục|lời\s+(?:mở\s+đầu|nói\s+đầu|tựa|kết)|kết\s+luận|chương\s+[ivxlcdm\d]+)\b",
    re.IGNORECASE,
)

DEFAULT_PREVIEW_TEXT = (
    "Chương 1: Nghệ thuật tĩnh tâm giữa dòng đời hối hả.\n\n"
    "Nhiều người trong chúng ta dành cả ngày để chạy theo những mục tiêu bên ngoài, "
    "nhưng lại quên mất cách lắng nghe nhịp thở và sự sáng suốt từ bên trong. "
    "Khi bạn dừng lại năm phút mỗi sáng để quan sát suy nghĩ của chính mình, "
    "mọi quyết định trong công việc và cuộc sống bỗng trở nên rõ ràng, điềm tĩnh và sâu sắc hơn rất nhiều.\n\n"
    "Hãy cùng Tủ Sách Tinh Hoa bắt đầu hành trình khám phá tri thức ngay hôm nay."
)


class TTSEngineError(RuntimeError):
    """Lỗi nghiêm trọng khi tổng hợp giọng đọc Neural TTS hoặc kiểm định FFprobe."""


def _parse_env_file(env_path: Path) -> dict[str, str]:
    """Đọc tệp `.env` chuẩn UTF-8 mà không làm thay đổi môi trường bên ngoài."""
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]
        values[key] = val
    return values


def _env_or_dotenv(name: str, default: str, dotenv_map: dict[str, str]) -> str:
    env_val = os.environ.get(name)
    if env_val is not None and env_val != "":
        return env_val.strip()
    dot_val = dotenv_map.get(name)
    if dot_val is not None and dot_val != "":
        return dot_val.strip()
    return default


def _parse_bool(val: str, default: bool = False) -> bool:
    if not val:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def find_ffmpeg_bin(tool_name: str = "ffmpeg") -> str:
    """Tìm đường dẫn `ffmpeg` hoặc `ffprobe` trên hệ thống Windows."""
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

    raise FileNotFoundError(f"Không tìm thấy công cụ `{tool_name}` trong PATH hoặc WinGet Packages.")


@dataclass(frozen=True)
class TTSConfig:
    """Cấu hình Neural TTS với cơ chế kiểm tra định dạng chặt chẽ."""

    voice: str = "vi-VN-HoaiMyNeural"
    rate: str = "-8%"
    pitch: str = "-3Hz"
    volume: str = "+0%"
    audio_format: str = "mp3"
    bitrate: str = "128k"
    sample_rate: int = 24000
    paragraph_pause_ms: int = 800
    chapter_pause_ms: int = 1500
    target_loudness: float = -16.0
    max_segment_chars: int = 1200
    max_retries: int = 4
    base_backoff_sec: float = 2.0
    azure_speech_enabled: bool = False
    azure_speech_key: str = ""
    azure_speech_region: str = "southeastasia"
    strict_voice_lock: bool = True

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if not self.voice or not self.voice.strip():
            raise ValueError("TTS voice không được để trống.")
        if not RATE_RE.match(self.rate):
            raise ValueError(f"TTS_RATE không hợp lệ ({self.rate!r}), bắt buộc khớp ^[+-]\\d+%$.")
        if not PITCH_RE.match(self.pitch):
            raise ValueError(f"TTS_PITCH không hợp lệ ({self.pitch!r}), bắt buộc khớp ^[+-]\\d+Hz$.")
        if not VOLUME_RE.match(self.volume):
            raise ValueError(f"TTS_VOLUME không hợp lệ ({self.volume!r}), bắt buộc khớp ^[+-]\\d+%$.")
        if self.audio_format.lower() != "mp3":
            raise ValueError(f"Chỉ hỗ trợ xuất định dạng MP3 chuẩn, nhận {self.audio_format!r}.")
        if self.sample_rate <= 0:
            raise ValueError(f"AUDIO_SAMPLE_RATE phải > 0, nhận {self.sample_rate}.")
        if self.paragraph_pause_ms < 0 or self.chapter_pause_ms < 0:
            raise ValueError("Thời gian nghỉ (pause_ms) không được âm.")
        if self.max_retries < 0:
            raise ValueError("max_retries không được âm.")

    @classmethod
    def from_env(cls, env_path: Path = ENV_PATH, **overrides: Any) -> "TTSConfig":
        """Tạo `TTSConfig` từ `.env` và cho phép ghi đè từng trường hợp lệ."""
        dotenv_map = _parse_env_file(env_path)
        kwargs: dict[str, Any] = {
            "voice": _env_or_dotenv("TTS_VOICE", "vi-VN-HoaiMyNeural", dotenv_map),
            "rate": _env_or_dotenv("TTS_RATE", "-8%", dotenv_map),
            "pitch": _env_or_dotenv("TTS_PITCH", "-3Hz", dotenv_map),
            "volume": _env_or_dotenv("TTS_VOLUME", "+0%", dotenv_map),
            "audio_format": _env_or_dotenv("AUDIO_FORMAT", "mp3", dotenv_map).lower(),
            "bitrate": _env_or_dotenv("AUDIO_BITRATE", "128k", dotenv_map),
            "sample_rate": int(_env_or_dotenv("AUDIO_SAMPLE_RATE", "24000", dotenv_map)),
            "paragraph_pause_ms": int(_env_or_dotenv("PARAGRAPH_PAUSE_MS", "800", dotenv_map)),
            "chapter_pause_ms": int(_env_or_dotenv("CHAPTER_PAUSE_MS", "1500", dotenv_map)),
            "target_loudness": float(_env_or_dotenv("TARGET_LOUDNESS", "-16", dotenv_map)),
            "azure_speech_enabled": _parse_bool(
                _env_or_dotenv("AZURE_SPEECH_ENABLED", "false", dotenv_map), False
            ),
            "azure_speech_key": _env_or_dotenv("AZURE_SPEECH_KEY", "", dotenv_map),
            "azure_speech_region": _env_or_dotenv("AZURE_SPEECH_REGION", "southeastasia", dotenv_map),
        }
        for key, val in overrides.items():
            if val is not None:
                kwargs[key] = val
        return cls(**kwargs)

    def with_overrides(self, **overrides: Any) -> "TTSConfig":
        clean = {k: v for k, v in overrides.items() if v is not None}
        return replace(self, **clean)

    def signature(self) -> str:
        """Chuỗi thông số giọng đọc dùng để tính SHA-256 cache cho từng đoạn."""
        return "|".join(
            [
                self.voice,
                self.rate,
                self.pitch,
                self.volume,
                str(self.sample_rate),
                self.bitrate,
            ]
        )

    def has_valid_azure_fallback(self) -> bool:
        key = (self.azure_speech_key or "").strip()
        if not self.azure_speech_enabled:
            return False
        if not key or key.lower().startswith("your_") or "placeholder" in key.lower() or len(key) < 12:
            return False
        return bool((self.azure_speech_region or "").strip())


def clean_plain_text_for_edge(text: str) -> str:
    """
    Làm sạch văn bản trước khi truyền vào `edge_tts.Communicate`.
    Loại bỏ hoàn toàn mọi thẻ XML/HTML/SSML (`<prosody>`, `<break>`, `<mstts:...>`)
    cũng như ký tự Markdown, URL và khoảng trắng thừa.
    """
    if not text:
        return ""

    s = html.unescape(text)
    s = s.replace("\r\n", "\n").replace("\r", "\n")

    # Loại bỏ các khối/thẻ XML, HTML, SSML (kể cả thẻ đóng/mở và tự đóng)
    s = re.sub(r"<!--.*?-->", " ", s, flags=re.DOTALL)
    s = re.sub(r"</?[a-zA-Z_:][\w:.-]*(?:\s+[^<>]*)?/?>", " ", s)

    # Loại bỏ URL và liên kết Markdown `[label](url)` -> `label`
    s = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = re.sub(r"https?://\S+", " ", s, flags=re.IGNORECASE)

    # Loại bỏ ký tự định dạng Markdown
    s = re.sub(r"^\s{0,3}#{1,6}\s+", "", s, flags=re.MULTILINE)
    s = re.sub(r"^\s*[-*_]{3,}\s*$", "", s, flags=re.MULTILINE)
    s = re.sub(r"^\s*>\s*", "", s, flags=re.MULTILINE)
    s = re.sub(r"[`*_~]+", "", s)

    # Chuẩn hóa ký tự điều khiển và khoảng trắng từng dòng nhưng giữ cấu trúc đoạn \n\n
    paragraphs = re.split(r"\n\s*\n", s)
    cleaned_paras: list[str] = []
    for para in paragraphs:
        lines = [re.sub(r"[ \t\u00a0]+", " ", ln).strip() for ln in para.splitlines()]
        lines = [ln for ln in lines if ln]
        if not lines:
            continue
        # Nếu dòng đầu là tiêu đề Chương/Phần, tách riêng thành đoạn độc lập để ngắt CHAPTER_PAUSE_MS
        if len(lines) > 1 and CHAPTER_HEADING_RE.match(lines[0]):
            cleaned_paras.append(_ensure_terminal_punctuation(lines[0]))
            body = " ".join(lines[1:])
            body = re.sub(r"\s+", " ", body).strip()
            if body:
                cleaned_paras.append(_ensure_terminal_punctuation(body))
        else:
            joined = " ".join(lines)
            joined = re.sub(r"\s+", " ", joined).strip()
            if joined:
                cleaned_paras.append(_ensure_terminal_punctuation(joined))

    return "\n\n".join(cleaned_paras)


def _ensure_terminal_punctuation(text: str) -> str:
    s = text.strip()
    if not s:
        return ""
    if s[-1] not in ".!?…:;\"'”’)]":
        s += "."
    return s


@dataclass(frozen=True)
class TextSegment:
    """Một phân đoạn văn bản độc lập chuẩn bị tổng hợp audio."""

    index: int
    text: str
    pause_after_ms: int
    is_chapter_heading: bool = False
    sha256_prefix: str = ""


def _split_long_paragraph_by_sentences(paragraph: str, max_chars: int) -> list[str]:
    """
    Chia đoạn văn dài theo đúng ranh giới câu `(?<=[.!?…])\\s+`.
    Tuyệt đối không cắt giữa câu.
    """
    sentences = [seg.strip() for seg in SENTENCE_SPLIT_RE.split(paragraph.strip()) if seg.strip()]
    if not sentences:
        return [paragraph.strip()] if paragraph.strip() else []

    chunks: list[str] = []
    current = ""
    for sent in sentences:
        if not current:
            current = sent
        elif len(current) + 1 + len(sent) <= max_chars:
            current = f"{current} {sent}"
        else:
            chunks.append(current)
            current = sent
    if current:
        chunks.append(current)
    return chunks


def split_paragraphs_and_sentences(
    text: str,
    cfg: TTSConfig,
) -> list[TextSegment]:
    """
    Phân tách văn bản đã làm sạch theo đoạn (`\\n\\n`) và ranh giới câu (`(?<=[.!?…])\\s+`).
    - Sau tiêu đề chương/phần (`Chương ...`, `Phần ...`): gắn `CHAPTER_PAUSE_MS` (1500ms).
    - Sau đoạn văn thường: gắn `PARAGRAPH_PAUSE_MS` (800ms).
    - Đoạn quá dài được chia theo ranh giới câu; không bao giờ cắt giữa câu.
    """
    clean_doc = clean_plain_text_for_edge(text)
    if not clean_doc:
        return []

    raw_paragraphs = [p.strip() for p in re.split(r"\n\s*\n", clean_doc) if p.strip()]
    segments: list[TextSegment] = []
    idx = 0

    for p_idx, para in enumerate(raw_paragraphs):
        is_last_para = p_idx == len(raw_paragraphs) - 1
        is_heading = bool(CHAPTER_HEADING_RE.match(para)) and len(para) <= 220

        sub_texts = _split_long_paragraph_by_sentences(para, cfg.max_segment_chars)
        for s_idx, sub in enumerate(sub_texts):
            is_end_of_para = s_idx == len(sub_texts) - 1
            if is_last_para and is_end_of_para:
                pause_ms = 0
            elif is_heading and is_end_of_para:
                pause_ms = cfg.chapter_pause_ms
            elif is_end_of_para:
                pause_ms = cfg.paragraph_pause_ms
            else:
                # Chia câu trong cùng một đoạn dài: nghỉ nhẹ 250ms giữa cụm câu
                pause_ms = min(250, cfg.paragraph_pause_ms)

            digest = hashlib.sha256(f"{sub}|{cfg.signature()}".encode("utf-8")).hexdigest()[:16]
            segments.append(
                TextSegment(
                    index=idx,
                    text=sub,
                    pause_after_ms=pause_ms,
                    is_chapter_heading=is_heading,
                    sha256_prefix=digest,
                )
            )
            idx += 1

    return segments


def probe_mp3(
    mp3_path: Path,
    expected_sample_rate: int = 24000,
    min_duration_sec: float = 0.2,
    min_size_bytes: int = 512,
    ffprobe_bin: str | None = None,
) -> dict[str, Any]:
    """
    Kiểm định tệp MP3 bằng FFprobe.
    Bắt buộc: `codec_name == "mp3"`, `sample_rate == str(expected_sample_rate)`,
    `duration > min_duration_sec`, `size > min_size_bytes`.
    """
    result: dict[str, Any] = {
        "valid": False,
        "path": str(mp3_path),
        "size_bytes": 0,
        "codec_name": None,
        "sample_rate": None,
        "channels": None,
        "bit_rate": None,
        "duration_sec": 0.0,
        "reason": "",
    }
    if not mp3_path.exists():
        result["reason"] = "file_not_found"
        return result

    size_bytes = mp3_path.stat().st_size
    result["size_bytes"] = size_bytes
    if size_bytes <= min_size_bytes:
        result["reason"] = f"size_too_small ({size_bytes} <= {min_size_bytes})"
        return result

    probe_exe = ffprobe_bin or find_ffmpeg_bin("ffprobe")
    cmd = [
        probe_exe,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(mp3_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        result["reason"] = f"ffprobe_failed: {proc.stderr.strip()}"
        return result

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        result["reason"] = f"ffprobe_json_error: {exc}"
        return result

    streams = payload.get("streams") or []
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not audio_stream:
        result["reason"] = "no_audio_stream"
        return result

    codec_name = str(audio_stream.get("codec_name") or "").lower()
    sample_rate = str(audio_stream.get("sample_rate") or "")
    channels = audio_stream.get("channels")
    fmt = payload.get("format") or {}
    bit_rate_raw = fmt.get("bit_rate") or audio_stream.get("bit_rate")
    duration_raw = fmt.get("duration") or audio_stream.get("duration") or "0"
    try:
        duration_sec = float(duration_raw)
    except (TypeError, ValueError):
        duration_sec = 0.0

    result.update(
        {
            "codec_name": codec_name,
            "sample_rate": sample_rate,
            "channels": channels,
            "bit_rate": int(bit_rate_raw) if bit_rate_raw else None,
            "duration_sec": duration_sec,
        }
    )

    if codec_name != "mp3":
        result["reason"] = f"unexpected_codec ({codec_name!r} != 'mp3')"
        return result
    if sample_rate != str(expected_sample_rate):
        result["reason"] = f"unexpected_sample_rate ({sample_rate!r} != {str(expected_sample_rate)!r})"
        return result
    if duration_sec <= min_duration_sec:
        result["reason"] = f"duration_too_short ({duration_sec:.3f}s <= {min_duration_sec}s)"
        return result

    result["valid"] = True
    result["reason"] = "ok"
    return result


class NeuralTTSEngine:
    """Bộ tổng hợp giọng đọc Neural TTS với cache từng đoạn và chuẩn hóa FFmpeg -16 LUFS."""

    def __init__(self, config: TTSConfig | None = None) -> None:
        self.config = config or TTSConfig.from_env()
        self.ffmpeg_bin = find_ffmpeg_bin("ffmpeg")
        self.ffprobe_bin = find_ffmpeg_bin("ffprobe")

    async def _synthesize_edge_once(self, clean_text: str, out_raw_mp3: Path) -> None:
        """Gọi `edge_tts.Communicate` trực tiếp bằng văn bản thuần túy."""
        out_raw_mp3.parent.mkdir(parents=True, exist_ok=True)
        comm = edge_tts.Communicate(
            text=clean_text,
            voice=self.config.voice,
            rate=self.config.rate,
            pitch=self.config.pitch,
            volume=self.config.volume,
        )
        await comm.save(str(out_raw_mp3))

    def _synthesize_azure_speech(self, clean_text: str, out_raw_mp3: Path) -> None:
        """
        Dự phòng Azure Speech (`vi-VN-HoaiMyNeural`, `Audio24Khz128KBitRateMonoMp3`).
        Chỉ được kích hoạt khi `AZURE_SPEECH_ENABLED=true` và có khóa hợp lệ trong `.env`.
        """
        if not self.config.has_valid_azure_fallback():
            raise TTSEngineError("Azure Speech chưa được bật hoặc thiếu AZURE_SPEECH_KEY hợp lệ.")

        if self.config.strict_voice_lock and self.config.voice != "vi-VN-HoaiMyNeural":
            raise TTSEngineError(
                f"Khóa giọng nghiêm ngặt: chỉ cho phép vi-VN-HoaiMyNeural, từ chối {self.config.voice}."
            )

        azure_ssml = (
            "<speak version='1.0' xml:lang='vi-VN'>"
            f"<voice name='{self.config.voice}'>"
            f"<prosody rate='{self.config.rate}' pitch='{self.config.pitch}' volume='{self.config.volume}'>"
            f"{html.escape(clean_text)}"
            "</prosody></voice></speak>"
        )

        # Ưu tiên Azure Speech SDK nếu đã cài, nếu không dùng HTTPS REST API chính thức
        try:
            import azure.cognitiveservices.speech as speechsdk  # type: ignore

            speech_config = speechsdk.SpeechConfig(
                subscription=self.config.azure_speech_key,
                region=self.config.azure_speech_region,
            )
            speech_config.set_speech_synthesis_output_format(
                speechsdk.SpeechSynthesisOutputFormat.Audio24Khz128KBitRateMonoMp3
            )
            audio_config = speechsdk.audio.AudioOutputConfig(filename=str(out_raw_mp3))
            synthesizer = speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=audio_config)
            res = synthesizer.speak_ssml_async(azure_ssml).get()
            if res.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
                raise TTSEngineError(f"Azure Speech SDK trả về trạng thái: {res.reason}")
            return
        except ImportError:
            pass

        endpoint = (
            f"https://{self.config.azure_speech_region}.tts.speech.microsoft.com/cognitiveservices/v1"
        )
        req = urllib.request.Request(
            endpoint,
            data=azure_ssml.encode("utf-8"),
            method="POST",
            headers={
                "Ocp-Apim-Subscription-Key": self.config.azure_speech_key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": "audio-24khz-128kbitrate-mono-mp3",
                "User-Agent": "TuSachTinhHoa-NeuralTTS/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="ignore")
            raise TTSEngineError(f"Azure Speech REST HTTP {exc.code}: {body[:200]}") from exc
        except Exception as exc:
            raise TTSEngineError(f"Azure Speech REST lỗi kết nối: {exc}") from exc

        out_raw_mp3.parent.mkdir(parents=True, exist_ok=True)
        out_raw_mp3.write_bytes(data)

    def _transcode_segment_standard(self, raw_mp3: Path, final_seg_mp3: Path) -> None:
        """Chuẩn hóa định dạng từng đoạn MP3 đúng 24kHz mono 128k để nối concat chuẩn xác."""
        final_seg_mp3.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            self.ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(raw_mp3),
            "-vn",
            "-c:a",
            "libmp3lame",
            "-ar",
            str(self.config.sample_rate),
            "-b:a",
            self.config.bitrate,
            "-ac",
            "1",
            "-write_xing",
            "1",
            "-id3v2_version",
            "3",
            str(final_seg_mp3),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise TTSEngineError(f"FFmpeg transcode đoạn thất bại: {proc.stderr.strip()}")

    async def _synthesize_segment_with_retry(
        self,
        segment: TextSegment,
        seg_path: Path,
        allow_reuse: bool = True,
    ) -> dict[str, Any]:
        """
        Tạo một đoạn audio độc lập với cơ chế kiểm tra FFprobe cache và retry exponential backoff.
        TUYỆT ĐỐI không tự đổi sang giọng Edge TTS khác nếu thất bại.
        """
        if allow_reuse and seg_path.exists():
            info = probe_mp3(
                seg_path,
                expected_sample_rate=self.config.sample_rate,
                ffprobe_bin=self.ffprobe_bin,
            )
            if info["valid"]:
                return {"path": seg_path, "cached": True, "engine": "cache", "probe": info}
            try:
                seg_path.unlink()
            except OSError:
                pass

        last_err: Exception | None = None
        total_attempts = self.config.max_retries + 1

        for attempt in range(total_attempts):
            tmp_raw = seg_path.with_suffix(".raw.mp3")
            tmp_std = seg_path.with_suffix(".tmp.mp3")
            try:
                await self._synthesize_edge_once(segment.text, tmp_raw)
                self._transcode_segment_standard(tmp_raw, tmp_std)
                info = probe_mp3(
                    tmp_std,
                    expected_sample_rate=self.config.sample_rate,
                    ffprobe_bin=self.ffprobe_bin,
                )
                if not info["valid"]:
                    raise TTSEngineError(f"Đoạn #{segment.index} không đạt FFprobe: {info['reason']}")
                tmp_std.replace(seg_path)
                if tmp_raw.exists():
                    tmp_raw.unlink(missing_ok=True)
                return {"path": seg_path, "cached": False, "engine": "edge_tts", "probe": info}
            except Exception as exc:
                last_err = exc
                for p in (tmp_raw, tmp_std):
                    if p.exists():
                        p.unlink(missing_ok=True)

                if attempt < self.config.max_retries:
                    delay = self.config.base_backoff_sec * (2**attempt) + random.uniform(0.05, 0.45)
                    await asyncio.sleep(delay)

        # Edge TTS đã thất bại qua toàn bộ lần retry.
        # Strict Voice Lock: KHÔNG chuyển giọng Edge khác; chỉ dùng Azure nếu được bật và có khóa hợp lệ.
        if self.config.has_valid_azure_fallback():
            tmp_az_raw = seg_path.with_suffix(".az.mp3")
            tmp_az_std = seg_path.with_suffix(".az.tmp.mp3")
            try:
                self._synthesize_azure_speech(segment.text, tmp_az_raw)
                self._transcode_segment_standard(tmp_az_raw, tmp_az_std)
                info = probe_mp3(
                    tmp_az_std,
                    expected_sample_rate=self.config.sample_rate,
                    ffprobe_bin=self.ffprobe_bin,
                )
                if not info["valid"]:
                    raise TTSEngineError(f"Đoạn Azure #{segment.index} không đạt FFprobe: {info['reason']}")
                tmp_az_std.replace(seg_path)
                return {"path": seg_path, "cached": False, "engine": "azure_speech", "probe": info}
            finally:
                for p in (tmp_az_raw, tmp_az_std):
                    if p.exists():
                        p.unlink(missing_ok=True)

        raise TTSEngineError(
            f"Edge TTS giọng {self.config.voice} thất bại sau {total_attempts} lần thử cho đoạn #{segment.index} "
            f"(Strict Voice Lock: từ chối tự đổi sang giọng Edge khác; "
            f"Azure fallback tắt/thiếu khóa). Chi tiết cuối: {last_err}"
        )

    def ensure_silence_mp3(self, duration_ms: int, cache_dir: Path) -> Path:
        """Tạo file khoảng lặng MP3 chuẩn thông số FFmpeg `anullsrc` và kiểm tra FFprobe."""
        cache_dir.mkdir(parents=True, exist_ok=True)
        sil_path = cache_dir / f"silence_{duration_ms}ms_{self.config.sample_rate}_{self.config.bitrate}.mp3"
        if sil_path.exists():
            info = probe_mp3(
                sil_path,
                expected_sample_rate=self.config.sample_rate,
                min_duration_sec=max(0.05, (duration_ms / 1000.0) * 0.5),
                min_size_bytes=128,
                ffprobe_bin=self.ffprobe_bin,
            )
            if info["valid"]:
                return sil_path
            sil_path.unlink(missing_ok=True)

        sec_str = f"{duration_ms / 1000.0:.3f}"
        cmd = [
            self.ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r={self.config.sample_rate}:cl=mono",
            "-t",
            sec_str,
            "-c:a",
            "libmp3lame",
            "-ar",
            str(self.config.sample_rate),
            "-b:a",
            self.config.bitrate,
            "-ac",
            "1",
            str(sil_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0 or not sil_path.exists():
            raise TTSEngineError(f"Không tạo được silence {duration_ms}ms: {proc.stderr.strip()}")
        return sil_path

    def _measure_loudness_stats(self, input_audio: Path) -> dict[str, Any] | None:
        """Đo thông số EBU R128 để chạy `loudnorm` 2-pass đạt chuẩn -16.0 LUFS chính xác."""
        target_i = self.config.target_loudness
        cmd = [
            self.ffmpeg_bin,
            "-hide_banner",
            "-i",
            str(input_audio),
            "-af",
            f"loudnorm=I={target_i}:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "NUL" if os.name == "nt" else "/dev/null",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            return None
        match = re.search(r"\{\s*\"input_i\".*?\}", proc.stderr or "", flags=re.DOTALL)
        if not match:
            return None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None

    def merge_and_normalize(
        self,
        segment_results: list[tuple[Path, int]],
        output_mp3_path: Path,
        work_dir: Path,
        title_meta: str = "",
        artist_meta: str = "Hoài My (Neural TTS)",
    ) -> dict[str, Any]:
        """
        Ghép tuần tự `[Đoạn audio] + [Khoảng lặng]` bằng FFmpeg concat,
        chuẩn hóa `-16 LUFS` và kiểm định đầu ra bằng FFprobe.
        """
        if not segment_results:
            raise TTSEngineError("Không có đoạn audio nào để ghép nối.")

        work_dir.mkdir(parents=True, exist_ok=True)
        output_mp3_path.parent.mkdir(parents=True, exist_ok=True)
        silence_dir = WORK_AUDIO_DIR / "_silence_cache"

        playlist: list[Path] = []
        for seg_path, pause_ms in segment_results:
            playlist.append(seg_path)
            if pause_ms > 0:
                playlist.append(self.ensure_silence_mp3(pause_ms, silence_dir))

        concat_txt = work_dir / "concat_list.txt"
        concat_lines = []
        for p in playlist:
            escaped = str(p.resolve()).replace("'", "'\\''")
            concat_lines.append(f"file '{escaped}'")
        concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

        raw_merged_wav = work_dir / "_merged_raw.wav"
        tmp_final_mp3 = output_mp3_path.with_suffix(".norm.tmp.mp3")

        try:
            # Bước 1: Giải mã nối các đoạn & khoảng lặng sang PCM trung gian để avoid codec seam & đo loudnorm chuẩn
            cmd_concat = [
                self.ffmpeg_bin,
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
                "-ar",
                str(self.config.sample_rate),
                "-ac",
                "1",
                str(raw_merged_wav),
            ]
            proc_cat = subprocess.run(cmd_concat, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if proc_cat.returncode != 0 or not raw_merged_wav.exists():
                raise TTSEngineError(f"FFmpeg concat thất bại: {proc_cat.stderr.strip()}")

            # Bước 2: Chuẩn hóa -16 LUFS (2-pass nếu đo được, fallback 1-pass loudnorm)
            target_i = self.config.target_loudness
            stats = self._measure_loudness_stats(raw_merged_wav)
            if stats and all(k in stats for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")):
                af_filter = (
                    f"loudnorm=I={target_i}:TP=-1.5:LRA=11:"
                    f"measured_I={stats['input_i']}:"
                    f"measured_TP={stats['input_tp']}:"
                    f"measured_LRA={stats['input_lra']}:"
                    f"measured_thresh={stats['input_thresh']}:"
                    f"offset={stats['target_offset']}:linear=true"
                )
            else:
                af_filter = f"loudnorm=I={target_i}:TP=-1.5:LRA=11"

            cmd_norm = [
                self.ffmpeg_bin,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(raw_merged_wav),
                "-af",
                af_filter,
                "-c:a",
                "libmp3lame",
                "-ar",
                str(self.config.sample_rate),
                "-b:a",
                self.config.bitrate,
                "-ac",
                "1",
                "-write_xing",
                "1",
                "-id3v2_version",
                "3",
                "-metadata",
                f"title={title_meta or output_mp3_path.stem}",
                "-metadata",
                f"artist={artist_meta}",
                "-metadata",
                "album=Tủ Sách Tinh Hoa - Phạm Hoàng",
                str(tmp_final_mp3),
            ]
            proc_norm = subprocess.run(cmd_norm, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if proc_norm.returncode != 0 or not tmp_final_mp3.exists():
                raise TTSEngineError(f"FFmpeg loudnorm & MP3 encode thất bại: {proc_norm.stderr.strip()}")

            final_probe = probe_mp3(
                tmp_final_mp3,
                expected_sample_rate=self.config.sample_rate,
                ffprobe_bin=self.ffprobe_bin,
            )
            if not final_probe["valid"]:
                raise TTSEngineError(f"File MP3 đầu ra không đạt kiểm định FFprobe: {final_probe['reason']}")

            measured_out = self._measure_loudness_stats(tmp_final_mp3) or {}
            tmp_final_mp3.replace(output_mp3_path)
            final_probe["path"] = str(output_mp3_path)

            return {
                "output_path": str(output_mp3_path),
                "probe": final_probe,
                "loudness_lufs": float(measured_out["input_i"]) if "input_i" in measured_out else target_i,
            }
        finally:
            raw_merged_wav.unlink(missing_ok=True)
            tmp_final_mp3.unlink(missing_ok=True)

    async def synthesize_async(
        self,
        text: str,
        output_mp3_path: Path,
        book_id: str = "preview",
        episode_id: str = "ep_00",
        title_meta: str = "",
        concurrency: int = 3,
        allow_reuse: bool = True,
    ) -> dict[str, Any]:
        """Tổng hợp toàn văn một tập sách nói hoặc đoạn nghe thử theo từng phân đoạn SHA-256."""
        segments = split_paragraphs_and_sentences(text, self.config)
        if not segments:
            raise TTSEngineError("Văn bản rỗng sau khi làm sạch.")

        episode_work_dir = WORK_AUDIO_DIR / book_id / episode_id
        episode_work_dir.mkdir(parents=True, exist_ok=True)

        sem = asyncio.Semaphore(max(1, min(concurrency, 4)))
        ordered_paths: list[tuple[Path, int] | None] = [None] * len(segments)
        engine_counts: dict[str, int] = {"cache": 0, "edge_tts": 0, "azure_speech": 0}

        async def _worker(seg: TextSegment) -> None:
            seg_file = episode_work_dir / f"seg_{seg.index:04d}_{seg.sha256_prefix}.mp3"
            async with sem:
                res = await self._synthesize_segment_with_retry(seg, seg_file, allow_reuse=allow_reuse)
            engine_counts[res["engine"]] = engine_counts.get(res["engine"], 0) + 1
            ordered_paths[seg.index] = (seg_file, seg.pause_after_ms)

        await asyncio.gather(*(_worker(seg) for seg in segments))
        pair_list = [item for item in ordered_paths if item is not None]

        merge_res = self.merge_and_normalize(
            pair_list,
            output_mp3_path=output_mp3_path,
            work_dir=episode_work_dir,
            title_meta=title_meta,
            artist_meta=f"{self.config.voice} (Neural TTS)",
        )

        probe_info = merge_res["probe"]
        return {
            "output_path": str(output_mp3_path),
            "voice": self.config.voice,
            "rate": self.config.rate,
            "pitch": self.config.pitch,
            "volume": self.config.volume,
            "sample_rate": self.config.sample_rate,
            "bitrate": self.config.bitrate,
            "duration_sec": round(float(probe_info["duration_sec"]), 2),
            "size_bytes": int(probe_info["size_bytes"]),
            "loudness_lufs": merge_res["loudness_lufs"],
            "segments_total": len(segments),
            "engine_counts": engine_counts,
            "tts_engine": "neural_tts_engine",
            "probe": probe_info,
        }


def synthesize_episode_neural(
    text: str,
    output_mp3_path: Path | str,
    book_id: str,
    episode_id: str,
    title_meta: str = "",
    config_overrides: dict[str, Any] | None = None,
    concurrency: int = 3,
    allow_reuse: bool = True,
) -> dict[str, Any]:
    """Hàm đồng bộ tiện dụng cho `batch_audiobook_worker.py`."""
    cfg = TTSConfig.from_env(**(config_overrides or {}))
    engine = NeuralTTSEngine(cfg)
    return asyncio.run(
        engine.synthesize_async(
            text=text,
            output_mp3_path=Path(output_mp3_path),
            book_id=book_id,
            episode_id=episode_id,
            title_meta=title_meta,
            concurrency=concurrency,
            allow_reuse=allow_reuse,
        )
    )


def _extract_book_preview_text(book_id: str) -> tuple[str, str]:
    """Trích 2-3 đoạn mở đầu thực tế từ sách trong `data/books_library.json` hoặc `data/chapters/`."""
    chap_file = ROOT_DIR / "data" / "chapters" / f"{book_id}.json"
    title = book_id
    raw_text = ""
    if chap_file.exists():
        data = json.loads(chap_file.read_text(encoding="utf-8"))
        title = data.get("title") or book_id
        episodes = data.get("episodes") or data.get("chapters") or []
        if episodes:
            raw_text = episodes[0].get("narration_text") or episodes[0].get("text_content") or ""
    if not raw_text:
        lib_path = ROOT_DIR / "data" / "books_library.json"
        if lib_path.exists():
            lib = json.loads(lib_path.read_text(encoding="utf-8"))
            for b in lib.get("books", []):
                if b.get("book_id") == book_id:
                    title = b.get("title") or title
                    raw_text = b.get("audio_script") or b.get("summary_short") or ""
                    break
    if not raw_text:
        return title, DEFAULT_PREVIEW_TEXT

    paras = [p.strip() for p in re.split(r"\n\s*\n", raw_text) if len(p.strip()) > 30]
    selected: list[str] = []
    total_chars = 0
    for p in paras[:4]:
        selected.append(p)
        total_chars += len(p)
        if total_chars >= 480:
            break
    snippet = "\n\n".join(selected) if selected else DEFAULT_PREVIEW_TEXT
    return title, snippet


def generate_preview(
    text: str | None = None,
    output_path: Path | str = DEFAULT_PREVIEW_PATH,
    book_id: str | None = None,
    config_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Tạo đoạn nghe thử (~25-35 giây) bằng giọng Hoài My (`-8%`, `-3Hz`, `-16 LUFS`)
    tại `D:\\Projects\\TuSach_TinhHoa\\audio_chapters\\preview_hoaimy.mp3`.
    """
    title = "Nghe thử giọng Hoài My (-16 LUFS)"
    if text and text.strip():
        preview_text = text.strip()
    elif book_id:
        book_title, preview_text = _extract_book_preview_text(book_id)
        title = f"Nghe thử: {book_title}"
    else:
        preview_text = DEFAULT_PREVIEW_TEXT

    return synthesize_episode_neural(
        text=preview_text,
        output_mp3_path=Path(output_path),
        book_id="_preview",
        episode_id="preview_hoaimy",
        title_meta=title,
        config_overrides=config_overrides,
        concurrency=2,
        allow_reuse=True,
    )


def _configure_console_utf8() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    _configure_console_utf8()
    parser = argparse.ArgumentParser(description="Neural TTS Engine - Tủ Sách Tinh Hoa")
    parser.add_argument("--preview", action="store_true", help="Tạo file nghe thử preview_hoaimy.mp3")
    parser.add_argument("--text", type=str, default=None, help="Văn bản đầu vào cho --preview")
    parser.add_argument("--book-id", type=str, default=None, help="Trích đoạn mở đầu từ book_id để --preview")
    parser.add_argument("--output", type=str, default=str(DEFAULT_PREVIEW_PATH), help="Đường dẫn file MP3 đầu ra")
    parser.add_argument("--voice", type=str, default=None, help="Ghi đè TTS_VOICE")
    parser.add_argument("--rate", type=str, default=None, help="Ghi đè TTS_RATE (vd: -8%%)")
    parser.add_argument("--pitch", type=str, default=None, help="Ghi đè TTS_PITCH (vd: -3Hz)")
    args = parser.parse_args()

    overrides = {
        "voice": args.voice,
        "rate": args.rate,
        "pitch": args.pitch,
    }

    if args.preview or args.text or args.book_id:
        res = generate_preview(
            text=args.text,
            output_path=args.output,
            book_id=args.book_id,
            config_overrides=overrides,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
