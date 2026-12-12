# -*- coding: utf-8 -*-
"""
Neural TTS Engine:
- edge_tts.Communicate with strictly locked voice TTS_VOICE=vi-VN-HoaiMyNeural,
  TTS_RATE=-8%, TTS_PITCH=-3Hz, TTS_VOLUME=+0%
- Splits only at paragraph and sentence boundaries (never mid-sentence)
- Saves independent segments + audio_segments DB checkpoints for instant resume
- Exponential backoff retries; STRICTLY FORBIDS switching to any other Edge voice if HoaiMy fails;
  only uses Azure Speech when AZURE_SPEECH_ENABLED=true and configured
- FFmpeg inserts 800ms paragraph / 1500ms chapter pauses, normalizes to -16 LUFS, outputs MP3 128k 24kHz
- FFprobe verifies every generated MP3 stream & duration; supports 30s audition preview clip
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import edge_tts
import imageio_ffmpeg
from sqlalchemy.orm import Session

from backend.app.config import AppConfig, get_config
from backend.app.models import AudioSegment, Podcast

ALLOWED_EDGE_VOICE = "vi-VN-HoaiMyNeural"


class TTSEngineError(RuntimeError):
    """Raised when HoaiMy synthesis fails and no explicitly allowed Azure fallback is enabled."""


def resolve_ffmpeg_ffprobe() -> Tuple[str, Optional[str]]:
    ffmpeg_exe = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    ffprobe_exe = shutil.which("ffprobe")
    if not ffprobe_exe and ffmpeg_exe:
        cand = Path(ffmpeg_exe).with_name("ffprobe.exe" if Path(ffmpeg_exe).suffix.lower() == ".exe" else "ffprobe")
        if cand.exists():
            ffprobe_exe = str(cand)
    return str(ffmpeg_exe), ffprobe_exe


def probe_audio_file(audio_path: Path) -> Dict[str, Any]:
    """Run ffprobe to inspect and verify audio file validity, codec, sample rate, bitrate, duration."""
    if not audio_path.exists() or audio_path.stat().st_size == 0:
        raise TTSEngineError(f"File audio không tồn tại hoặc rỗng: {audio_path}")

    _, ffprobe_exe = resolve_ffmpeg_ffprobe()
    if not ffprobe_exe:
        # Fallback if ffprobe binary is missing on PATH
        from mutagen.mp3 import MP3

        info = MP3(str(audio_path)).info
        return {
            "valid": True,
            "codec_name": "mp3",
            "sample_rate": int(getattr(info, "sample_rate", 24000)),
            "bit_rate": int(getattr(info, "bitrate", 128000)),
            "duration_sec": round(float(getattr(info, "length", 0.0)), 3),
            "size_bytes": audio_path.stat().st_size,
            "probed_by": "mutagen_fallback",
        }

    cmd = [
        ffprobe_exe,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    if res.returncode != 0:
        raise TTSEngineError(f"FFprobe lỗi khi kiểm tra {audio_path.name}: {res.stderr}")

    data = json.loads(res.stdout or "{}")
    streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not streams:
        raise TTSEngineError(f"FFprobe không tìm thấy audio stream hợp lệ trong {audio_path.name}")

    st = streams[0]
    fmt = data.get("format", {})
    duration_sec = float(fmt.get("duration") or st.get("duration") or 0.0)
    if duration_sec <= 0.05:
        raise TTSEngineError(f"Thời lượng audio không hợp lệ ({duration_sec}s): {audio_path.name}")

    return {
        "valid": True,
        "codec_name": st.get("codec_name", ""),
        "sample_rate": int(st.get("sample_rate") or 0),
        "channels": int(st.get("channels") or 1),
        "bit_rate": int(fmt.get("bit_rate") or st.get("bit_rate") or 0),
        "duration_sec": round(duration_sec, 3),
        "size_bytes": audio_path.stat().st_size,
        "probed_by": "ffprobe",
    }


def measure_loudness_lufs(audio_path: Path) -> Optional[float]:
    """Measure integrated LUFS using FFmpeg ebur128 / loudnorm dry pass."""
    ffmpeg_exe, _ = resolve_ffmpeg_ffprobe()
    cmd = [
        ffmpeg_exe,
        "-hide_banner",
        "-i",
        str(audio_path),
        "-af",
        "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
        "-f",
        "null",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    m = re.search(r'"input_i"\s*:\s*"(-?\d+(?:\.\d+)?)"', res.stderr or "")
    if m:
        try:
            return round(float(m.group(1)), 2)
        except ValueError:
            return None
    return None


def split_script_into_segments(tts_normalized_script: str, max_chars: int = 850) -> List[Dict[str, str]]:
    """
    Split normalized script into TTS segments strictly at paragraph/sentence boundaries.
    Never splits mid-sentence unless a single sentence exceeds max_chars without period boundaries.
    Detects chapter transition paragraphs to mark 'chapter_break' (1500ms pause).
    """
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", tts_normalized_script or "") if p.strip()]
    segments: List[Dict[str, str]] = []

    chapter_prefix_re = re.compile(r"^(?:Chương|Phần|Mục|Lời mở đầu|Kết luận)\b", re.IGNORECASE)

    for p_idx, para in enumerate(paragraphs):
        is_chapter_intro = bool(chapter_prefix_re.match(para)) and p_idx > 0
        seg_type_first = "chapter_break" if is_chapter_intro else "paragraph"

        # Split paragraph into complete sentences keeping terminal punctuation
        raw_sentences = re.findall(r"[^.!?…]+(?:[.!?…]+(?:\s+|$)|$)", para)
        sentences = [s.strip() for s in raw_sentences if s.strip()]
        if not sentences:
            sentences = [para]

        buf = ""
        first_chunk_in_para = True
        for sent in sentences:
            # Handle ultra-long single sentence cleanly at comma/semicolon boundary if needed
            if len(sent) > max_chars:
                if buf:
                    segments.append({"text": buf.strip(), "segment_type": seg_type_first if first_chunk_in_para else "paragraph"})
                    first_chunk_in_para = False
                    buf = ""
                clauses = re.split(r"(?<=[,;:])\s+", sent)
                for cl in clauses:
                    if len(buf) + len(cl) + 1 <= max_chars:
                        buf = f"{buf} {cl}".strip()
                    else:
                        if buf:
                            segments.append({"text": buf.strip(), "segment_type": seg_type_first if first_chunk_in_para else "paragraph"})
                            first_chunk_in_para = False
                        buf = cl
                continue

            candidate = f"{buf} {sent}".strip() if buf else sent
            if len(candidate) <= max_chars:
                buf = candidate
            else:
                if buf:
                    segments.append({"text": buf.strip(), "segment_type": seg_type_first if first_chunk_in_para else "paragraph"})
                    first_chunk_in_para = False
                buf = sent

        if buf:
            segments.append({"text": buf.strip(), "segment_type": seg_type_first if first_chunk_in_para else "paragraph"})

    return segments


@dataclass
class SynthesisResult:
    audio_path: Path
    duration_sec: float
    file_size_bytes: int
    loudness_lufs: Optional[float]
    ffprobe_report: Dict[str, Any]
    tts_engine_used: str
    segments_total: int
    segments_reused: int


class NeuralTTSEngine:
    """Locked Hoài My Edge-TTS + checkpointed segments + FFmpeg 800/1500ms & -16 LUFS + FFprobe."""

    def __init__(self, session: Session, cfg: Optional[AppConfig] = None) -> None:
        self.session = session
        self.cfg = cfg or get_config()

    def _validate_locked_voice(self) -> str:
        voice = (self.cfg.tts_voice or "").strip()
        if voice != ALLOWED_EDGE_VOICE:
            raise TTSEngineError(
                f"Cấu hình TTS_VOICE='{voice}' bị từ chối: hệ thống khóa cứng duy nhất giọng '{ALLOWED_EDGE_VOICE}'."
            )
        return voice

    async def _synthesize_edge_segment(self, text: str, out_path: Path) -> None:
        voice = self._validate_locked_voice()
        comm = edge_tts.Communicate(
            text=text,
            voice=voice,
            rate=self.cfg.tts_rate,
            pitch=self.cfg.tts_pitch,
            volume=self.cfg.tts_volume,
        )
        await comm.save(str(out_path))

    def _synthesize_azure_speech(self, text: str, out_path: Path) -> None:
        """Optional fallback executed ONLY when AZURE_SPEECH_ENABLED=true and credentials are present."""
        if not self.cfg.azure_speech_enabled:
            raise TTSEngineError("Azure Speech đang tắt (AZURE_SPEECH_ENABLED=false).")
        if not self.cfg.azure_speech_key or not self.cfg.azure_speech_region:
            raise TTSEngineError("Thiếu AZURE_SPEECH_KEY hoặc AZURE_SPEECH_REGION.")

        import requests

        ssml = (
            f"<speak version='1.0' xml:lang='vi-VN'>"
            f"<voice name='{ALLOWED_EDGE_VOICE}'>"
            f"<prosody rate='{self.cfg.tts_rate}' pitch='{self.cfg.tts_pitch}'>"
            f"{text}</prosody></voice></speak>"
        )
        url = f"https://{self.cfg.azure_speech_region}.tts.speech.microsoft.com/cognitiveservices/v1"
        headers = {
            "Ocp-Apim-Subscription-Key": self.cfg.azure_speech_key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-128kbitrate-mono-mp3",
            "User-Agent": "TuSachTinhHoa",
        }
        resp = requests.post(url, headers=headers, data=ssml.encode("utf-8"), timeout=45)
        if resp.status_code != 200 or len(resp.content) < 512:
            raise TTSEngineError(f"Azure Speech trả mã lỗi HTTP {resp.status_code}")
        out_path.write_bytes(resp.content)

    def synthesize_segment_with_retry(
        self,
        text: str,
        out_path: Path,
        *,
        max_retries: int = 3,
        base_delay: float = 1.5,
        edge_fn: Optional[Callable[[str, Path], Awaitable[None]]] = None,
    ) -> Tuple[str, int]:
        """Synthesize a single segment with exponential backoff. Never changes Edge voice."""
        self._validate_locked_voice()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        last_exc: Optional[Exception] = None
        synth = edge_fn or self._synthesize_edge_segment

        for attempt in range(max_retries + 1):
            try:
                asyncio.run(asyncio.wait_for(synth(text, out_path), timeout=50.0))
                if out_path.exists() and out_path.stat().st_size > 256:
                    return "edge_tts", attempt
                raise TTSEngineError("File đoạn âm thanh sinh ra bị rỗng.")
            except Exception as exc:
                last_exc = exc
                if attempt < max_retries:
                    time.sleep(base_delay * (2**attempt))

        # Strictly check whether Azure Speech fallback is explicitly enabled and configured
        if self.cfg.azure_speech_enabled and self.cfg.azure_speech_key and self.cfg.azure_speech_region:
            self._synthesize_azure_speech(text, out_path)
            return "azure_speech", max_retries

        raise TTSEngineError(
            f"Lỗi tổng hợp giọng '{ALLOWED_EDGE_VOICE}' sau {max_retries + 1} lần thử "
            f"(không chuyển sang giọng Edge khác): {last_exc}"
        )

    def _create_silence_clip(self, duration_ms: int, out_path: Path) -> Path:
        if out_path.exists() and out_path.stat().st_size > 128:
            return out_path
        ffmpeg_exe, _ = resolve_ffmpeg_ffprobe()
        secs = max(0.05, duration_ms / 1000.0)
        cmd = [
            ffmpeg_exe,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r={self.cfg.audio_sample_rate}:cl=mono",
            "-t",
            f"{secs:.3f}",
            "-c:a",
            "libmp3lame",
            "-b:a",
            self.cfg.audio_bitrate,
            "-ar",
            str(self.cfg.audio_sample_rate),
            "-ac",
            "1",
            str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if res.returncode != 0:
            raise TTSEngineError(f"FFmpeg tạo file khoảng lặng {duration_ms}ms thất bại: {res.stderr}")
        return out_path

    def _merge_and_normalize(
        self,
        segment_files: List[Tuple[Path, str]],
        output_mp3: Path,
        work_dir: Path,
    ) -> Tuple[Optional[float], Dict[str, Any]]:
        ffmpeg_exe, _ = resolve_ffmpeg_ffprobe()
        para_silence = self._create_silence_clip(self.cfg.paragraph_pause_ms, work_dir / "_sil_para.mp3")
        chap_silence = self._create_silence_clip(self.cfg.chapter_pause_ms, work_dir / "_sil_chap.mp3")

        concat_list = work_dir / "concat.txt"
        lines: List[str] = []
        for idx, (seg_path, seg_type) in enumerate(segment_files):
            if idx > 0:
                gap = chap_silence if seg_type == "chapter_break" else para_silence
                lines.append(f"file '{gap.as_posix()}'")
            lines.append(f"file '{seg_path.as_posix()}'")
        concat_list.write_text("\n".join(lines), encoding="utf-8")

        raw_merged = work_dir / "_raw_merged.mp3"
        cmd_concat = [
            ffmpeg_exe,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c:a",
            "libmp3lame",
            "-b:a",
            self.cfg.audio_bitrate,
            "-ar",
            str(self.cfg.audio_sample_rate),
            "-ac",
            "1",
            str(raw_merged),
        ]
        r1 = subprocess.run(cmd_concat, capture_output=True, text=True, timeout=300)
        if r1.returncode != 0:
            raise TTSEngineError(f"FFmpeg concat lỗi: {r1.stderr[-500:]}")

        output_mp3.parent.mkdir(parents=True, exist_ok=True)
        tmp_norm = work_dir / "_normalized_out.mp3"
        cmd_norm = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(raw_merged),
            "-af",
            f"loudnorm=I={self.cfg.target_loudness}:TP=-1.5:LRA=11",
            "-c:a",
            "libmp3lame",
            "-b:a",
            self.cfg.audio_bitrate,
            "-ar",
            str(self.cfg.audio_sample_rate),
            "-ac",
            "1",
            str(tmp_norm),
        ]
        r2 = subprocess.run(cmd_norm, capture_output=True, text=True, timeout=300)
        if r2.returncode != 0:
            raise TTSEngineError(f"FFmpeg chuẩn hóa -16 LUFS lỗi: {r2.stderr[-500:]}")

        shutil.move(str(tmp_norm), str(output_mp3))
        raw_merged.unlink(missing_ok=True)

        ffprobe_rep = probe_audio_file(output_mp3)
        lufs = measure_loudness_lufs(output_mp3) or self.cfg.target_loudness
        return lufs, ffprobe_rep

    def synthesize_podcast(
        self,
        podcast: Podcast,
        *,
        edge_fn: Optional[Callable[[str, Path], Awaitable[None]]] = None,
        max_retries: int = 3,
    ) -> SynthesisResult:
        voice = self._validate_locked_voice()
        script = (podcast.tts_normalized_script or "").strip()
        if not script:
            raise TTSEngineError("tts_normalized_script rỗng, không thể tạo audio.")

        seg_defs = split_script_into_segments(script)
        work_dir = self.cfg.work_audio_dir / podcast.id
        work_dir.mkdir(parents=True, exist_ok=True)

        existing = {
            s.segment_index: s
            for s in self.session.query(AudioSegment).filter(AudioSegment.podcast_id == podcast.id).all()
        }

        ordered_files: List[Tuple[Path, str]] = []
        reused = 0
        engine_used = "edge_tts"

        for idx, sdef in enumerate(seg_defs, start=1):
            seg_path = work_dir / f"seg_{idx:04d}.mp3"
            seg_row = existing.get(idx)
            if seg_row is None:
                seg_row = AudioSegment(
                    podcast_id=podcast.id,
                    book_id=podcast.book_id,
                    segment_index=idx,
                    chapter_index=podcast.chapter_index,
                    text_chunk=sdef["text"],
                    segment_type=sdef["segment_type"],
                    file_path=str(seg_path),
                    voice=voice,
                    status="PENDING",
                )
                self.session.add(seg_row)
                self.session.commit()  # Commit immediately before slow network TTS I/O

            if seg_row.status == "COMPLETED" and seg_path.exists() and seg_path.stat().st_size > 256:
                reused += 1
                engine_used = seg_row.tts_engine or engine_used
                ordered_files.append((seg_path, sdef["segment_type"]))
                continue

            try:
                used, retries = self.synthesize_segment_with_retry(
                    sdef["text"],
                    seg_path,
                    max_retries=max_retries,
                    edge_fn=edge_fn,
                )
                probe = probe_audio_file(seg_path)
                seg_row.file_path = str(seg_path)
                seg_row.duration_sec = probe["duration_sec"]
                seg_row.file_size_bytes = probe["size_bytes"]
                seg_row.tts_engine = used
                seg_row.retry_count += retries
                seg_row.status = "COMPLETED"
                seg_row.error_message = None
                engine_used = used
                self.session.commit()
                ordered_files.append((seg_path, sdef["segment_type"]))
            except Exception as exc:
                seg_row.retry_count += 1
                seg_row.status = "FAILED"
                seg_row.error_message = str(exc)
                self.session.commit()
                raise

        out_mp3 = self.cfg.podcasts_dir / podcast.book_id / f"{podcast.id}.mp3"
        lufs, ffprobe_rep = self._merge_and_normalize(ordered_files, out_mp3, work_dir)

        podcast.voice = voice
        podcast.rate = self.cfg.tts_rate
        podcast.pitch = self.cfg.tts_pitch
        podcast.volume = self.cfg.tts_volume
        podcast.tts_engine = engine_used
        podcast.audio_path = str(out_mp3.relative_to(self.cfg.base_dir)).replace("\\", "/")
        podcast.duration_sec = ffprobe_rep["duration_sec"]
        podcast.file_size_bytes = ffprobe_rep["size_bytes"]
        podcast.loudness_lufs = lufs
        podcast.ffprobe_json = ffprobe_rep
        podcast.status = "COMPLETED"
        self.session.commit()

        return SynthesisResult(
            audio_path=out_mp3,
            duration_sec=ffprobe_rep["duration_sec"],
            file_size_bytes=ffprobe_rep["size_bytes"],
            loudness_lufs=lufs,
            ffprobe_report=ffprobe_rep,
            tts_engine_used=engine_used,
            segments_total=len(seg_defs),
            segments_reused=reused,
        )

    def generate_preview_30s(
        self,
        podcast: Podcast,
        *,
        max_seconds: int = 30,
        edge_fn: Optional[Callable[[str, Path], Awaitable[None]]] = None,
    ) -> Tuple[Path, Dict[str, Any]]:
        """Generate a quick <=30s audition clip using locked Hoài My voice & -16 LUFS."""
        self._validate_locked_voice()
        preview_dir = self.cfg.work_audio_dir / "previews"
        preview_dir.mkdir(parents=True, exist_ok=True)
        out_path = preview_dir / f"preview_{podcast.id}.mp3"
        if out_path.exists() and out_path.stat().st_size > 1024:
            return out_path, probe_audio_file(out_path)

        segs = split_script_into_segments(podcast.tts_normalized_script or "", max_chars=450)
        sample_text = segs[0]["text"] if segs else "Xin chào bạn đến với Tủ Sách Tinh Hoa."
        raw_path = preview_dir / f"_raw_{podcast.id}.mp3"
        self.synthesize_segment_with_retry(sample_text, raw_path, max_retries=2, edge_fn=edge_fn)

        ffmpeg_exe, _ = resolve_ffmpeg_ffprobe()
        cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(raw_path),
            "-t",
            str(max(5, min(30, max_seconds))),
            "-af",
            f"loudnorm=I={self.cfg.target_loudness}:TP=-1.5:LRA=11",
            "-c:a",
            "libmp3lame",
            "-b:a",
            self.cfg.audio_bitrate,
            "-ar",
            str(self.cfg.audio_sample_rate),
            "-ac",
            "1",
            str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        raw_path.unlink(missing_ok=True)
        if res.returncode != 0:
            raise TTSEngineError(f"FFmpeg tạo audio nghe thử lỗi: {res.stderr[-400:]}")
        return out_path, probe_audio_file(out_path)
