#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module Quản lý & Tổng hợp Nhạc Nền Thiền Tự Động (Studio BGM Mixer):
- Quét thư mục D:\\Projects\\TuSach_TinhHoa\\bgm\\ (.mp3, .wav, .m4a, .ogg).
- Nếu thư mục trống, tự động tổng hợp 2 bản nhạc nền thiền chuẩn 44.1kHz stereo:
  + bgm_thien_528hz.wav: Hợp âm 528Hz + 264Hz kết hợp chuông xoay Himalaya ngân nhẹ đầu & cuối.
  + bgm_thien_432hz.wav: Hợp âm 432Hz + 216Hz kết hợp tiếng suối/sóng hồng lọc tần số thấp cực êm.
- Trộn nhạc nền thiền vào Intro & Outro mỗi chương sách nói ở đúng 12% biên độ tuyến tính (volume=0.12, ~ -18.4 dB)
  với amix=inputs=2:duration=longest:normalize=0, xuất MP3 chuẩn 44.1kHz bitrate 96k.
"""

from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from mutagen import File as MutagenFile
from mutagen.mp3 import MP3

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_DIR = Path(__file__).resolve().parent.parent
BGM_DIR = BASE_DIR / "bgm"
SUPPORTED_BGM_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg"}
SAMPLE_RATE = 44100


@dataclass
class BgmMixConfig:
    bgm_dir: Path = BGM_DIR
    chapter_index: int = 0
    bgm_file: Optional[Path] = None
    bgm_volume: float = 0.12            # 12% biên độ tuyến tính (~ -18.4 dB)
    intro_lead_sec: float = 2.5         # Nhạc vào trước lời đọc 2.5s
    intro_fade_in_sec: float = 1.5      # Fade-in 0% -> 12% trong 1.5s đầu
    intro_bed_sec: float = 4.0          # Đệm 12% trong 4.0s đầu lời đọc
    intro_fade_out_sec: float = 2.0     # Fade-out 12% -> 0% trong 2.0s (tắt hẳn ở mốc 8.5s)
    outro_pre_end_sec: float = 3.0      # Outro bắt đầu fade-in 3.0s trước khi hết lời đọc
    outro_fade_in_sec: float = 2.0      # Fade-in 0% -> 12% trong 2.0s
    outro_tail_sec: float = 4.5         # Ngân vang thêm 4.5s sau khi dứt lời đọc
    outro_fade_out_sec: float = 2.0     # Fade-out 12% -> 0% trong 2.0s cuối
    sample_rate: int = 44100
    channels: int = 1                   # Mono 64k-96k giúp giọng ấm rõ & dung lượng gọn nhẹ
    bitrate: str = "64k"


def find_ffmpeg_executable() -> str:
    """Dò tìm FFmpeg trên PATH hoặc qua gói Python imageio-ffmpeg làm dự phòng."""
    on_path = shutil.which("ffmpeg")
    if on_path:
        return on_path

    try:
        import imageio_ffmpeg  # type: ignore

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass

    raise RuntimeError(
        "Không tìm thấy FFmpeg trên PATH hay qua imageio-ffmpeg. "
        "Hãy cài FFmpeg hoặc chạy `.venv\\Scripts\\pip install imageio-ffmpeg`."
    )


def get_audio_duration_seconds(audio_path: Path | str) -> float:
    """Đo chính xác thời lượng (giây) của file âm thanh bằng mutagen (dự phòng wave/ffmpeg)."""
    path = Path(audio_path)
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file âm thanh: {path}")

    if path.suffix.lower() == ".mp3":
        try:
            mp3 = MP3(str(path))
            if mp3.info and mp3.info.length > 0:
                return float(mp3.info.length)
        except Exception:
            pass

    try:
        mf = MutagenFile(str(path))
        if mf is not None and mf.info is not None and getattr(mf.info, "length", 0) > 0:
            return float(mf.info.length)
    except Exception:
        pass

    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate() or SAMPLE_RATE
            return frames / float(rate)

    raise RuntimeError(f"Không đo được thời lượng hợp lệ cho file: {path}")


def format_mm_ss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


def format_hh_mm_ss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hours:02d}:{mins:02d}:{secs:02d}"


def _write_stereo_wav(path: Path, left: np.ndarray, right: np.ndarray, sample_rate: int = SAMPLE_RATE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    target_peak = 0.72
    scale = target_peak / peak
    l_pcm = np.clip(left * scale * 32767.0, -32767, 32767).astype(np.int16)
    r_pcm = np.clip(right * scale * 32767.0, -32767, 32767).astype(np.int16)
    interleaved = np.empty(l_pcm.size * 2, dtype=np.int16)
    interleaved[0::2] = l_pcm
    interleaved[1::2] = r_pcm

    tmp_path = path.with_suffix(".wav.part")
    with wave.open(str(tmp_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(interleaved.tobytes())
    tmp_path.replace(path)
    return path


def _synthesize_himalayan_bowl(t_rel: np.ndarray) -> np.ndarray:
    """Mô phỏng âm sắc chuông xoay Himalaya ngân vang mượt mà với các bồi âm tự nhiên."""
    pos = np.maximum(t_rel, 0.0)
    mask = (t_rel >= 0.0).astype(np.float64)
    env = mask * np.exp(-pos / 2.2) * (1.0 - np.exp(-pos / 0.025))
    # Tần số cơ bản & bồi âm kim loại ấm đặc trưng của singing bowl
    sig = (
        0.55 * np.sin(2.0 * np.pi * 528.0 * pos)
        + 0.25 * np.sin(2.0 * np.pi * 264.0 * pos)
        + 0.14 * np.sin(2.0 * np.pi * 1056.0 * pos) * np.exp(-pos / 1.1)
        + 0.06 * np.sin(2.0 * np.pi * 1584.0 * pos) * np.exp(-pos / 0.7)
    )
    # Nhịp rung nhẹ (beating ~1.5Hz) tạo cảm giác ngân xa
    vibrato = 1.0 + 0.08 * np.sin(2.0 * np.pi * 1.5 * pos)
    return sig * env * vibrato


def generate_bgm_thien_528hz(output_path: Path, duration_sec: float = 30.0) -> Path:
    """Tạo bgm_thien_528hz.wav: Hợp âm sóng sin 528Hz + 264Hz và chuông xoay Himalaya đầu & cuối."""
    n = int(round(duration_sec * SAMPLE_RATE))
    t = np.linspace(0.0, duration_sec, n, endpoint=False, dtype=np.float64)

    # Nhịp thở chậm đồng bộ mượt qua biên 30s
    breath = 0.78 + 0.22 * np.sin(2.0 * np.pi * (1.0 / 10.0) * t)
    pad_l = breath * (
        0.48 * np.sin(2.0 * np.pi * 264.0 * t)
        + 0.34 * np.sin(2.0 * np.pi * 528.0 * t)
        + 0.12 * np.sin(2.0 * np.pi * 396.0 * t + 0.4)
        + 0.06 * np.sin(2.0 * np.pi * 792.0 * t)
    )
    pad_r = breath * (
        0.48 * np.sin(2.0 * np.pi * 264.0 * t + 0.35)
        + 0.34 * np.sin(2.0 * np.pi * 528.0 * t + 0.65)
        + 0.12 * np.sin(2.0 * np.pi * 396.0 * t + 0.9)
        + 0.06 * np.sin(2.0 * np.pi * 792.0 * t + 0.5)
    )

    # Tiếng chuông xoay Himalaya ngân nhẹ ở đầu (~0.5s) và cuối (~duration - 6.0s)
    bowl_start = _synthesize_himalayan_bowl(t - 0.5)
    bowl_end = _synthesize_himalayan_bowl(t - max(10.0, duration_sec - 6.0))
    bowl_layer = 0.75 * bowl_start + 0.65 * bowl_end

    # Fade đầu/cuối 0.08s chống tiếng tách khi lặp
    edge = min(int(0.08 * SAMPLE_RATE), n // 10)
    win = np.ones(n, dtype=np.float64)
    win[:edge] = np.linspace(0.0, 1.0, edge)
    win[-edge:] = np.linspace(1.0, 0.0, edge)

    left = (pad_l + 0.85 * bowl_layer) * win
    right = (pad_r + 0.90 * bowl_layer) * win
    return _write_stereo_wav(output_path, left, right)


def _generate_filtered_pink_noise(n: int, seed: int = 528432, cutoff_hz: float = 360.0) -> np.ndarray:
    """Tổng hợp tiếng suối/sóng hồng lọc thông thấp (1/f + làm mượt bậc 2) không bị chói tai."""
    rng = np.random.default_rng(seed)
    white = rng.standard_normal(n)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    spec = np.fft.rfft(white)
    # 1/sqrt(f) pink roll-off + low-pass mượt dưới cutoff_hz
    safe_f = np.maximum(freqs, 1.0)
    pink_scale = 1.0 / np.sqrt(safe_f)
    lp_scale = 1.0 / (1.0 + (freqs / cutoff_hz) ** 4)
    lp_scale[0] = 0.0
    filtered = np.fft.irfft(spec * pink_scale * lp_scale, n=n)
    filtered -= np.mean(filtered)
    std = float(np.std(filtered)) or 1.0
    return filtered / (std * 3.2)


def generate_bgm_thien_432hz(output_path: Path, duration_sec: float = 30.0) -> Path:
    """Tạo bgm_thien_432hz.wav: Hợp âm 432Hz + 216Hz kết hợp tiếng suối/sóng hồng lọc tần số thấp."""
    n = int(round(duration_sec * SAMPLE_RATE))
    t = np.linspace(0.0, duration_sec, n, endpoint=False, dtype=np.float64)

    breath = 0.75 + 0.25 * np.sin(2.0 * np.pi * (1.0 / 10.0) * t)
    chord_l = breath * (
        0.52 * np.sin(2.0 * np.pi * 216.0 * t)
        + 0.34 * np.sin(2.0 * np.pi * 432.0 * t)
        + 0.14 * np.sin(2.0 * np.pi * 324.0 * t + 0.5)
    )
    chord_r = breath * (
        0.52 * np.sin(2.0 * np.pi * 216.0 * t + 0.4)
        + 0.34 * np.sin(2.0 * np.pi * 432.0 * t + 0.75)
        + 0.14 * np.sin(2.0 * np.pi * 324.0 * t + 1.0)
    )

    stream_l = _generate_filtered_pink_noise(n, seed=43201, cutoff_hz=340.0)
    stream_r = _generate_filtered_pink_noise(n, seed=43202, cutoff_hz=340.0)
    # Gợn sóng suối rất chậm
    swell = 0.65 + 0.35 * np.sin(2.0 * np.pi * (1.0 / 7.5) * t + 0.3)

    edge = min(int(0.08 * SAMPLE_RATE), n // 10)
    win = np.ones(n, dtype=np.float64)
    win[:edge] = np.linspace(0.0, 1.0, edge)
    win[-edge:] = np.linspace(1.0, 0.0, edge)

    left = (chord_l + 0.38 * stream_l * swell) * win
    right = (chord_r + 0.38 * stream_r * swell) * win
    return _write_stereo_wav(output_path, left, right)


def ensure_default_bgm_tracks(bgm_dir: Path = BGM_DIR) -> List[Path]:
    """Quét bgm\\ tìm nhạc nền; nếu trống sẽ tự tạo sẵn 2 bản nhạc thiền 528Hz & 432Hz."""
    bgm_dir.mkdir(parents=True, exist_ok=True)
    tracks = sorted(
        p for p in bgm_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_BGM_EXTENSIONS and p.stat().st_size > 2048
    )
    if tracks:
        return tracks

    f528 = generate_bgm_thien_528hz(bgm_dir / "bgm_thien_528hz.wav", duration_sec=30.0)
    f432 = generate_bgm_thien_432hz(bgm_dir / "bgm_thien_432hz.wav", duration_sec=30.0)
    print(f"[BGM] Thư mục bgm trống -> Đã tạo sẵn 2 bản nhạc thiền: {f528.name}, {f432.name}", flush=True)
    return [f528, f432]


def select_bgm_for_chapter(
    bgm_dir: Path = BGM_DIR,
    chapter_index: int = 0,
    explicit_bgm: Optional[Path] = None,
) -> Path:
    if explicit_bgm is not None and Path(explicit_bgm).exists():
        return Path(explicit_bgm)
    tracks = ensure_default_bgm_tracks(bgm_dir)
    return tracks[chapter_index % len(tracks)]


def _to_cfg(config: Optional[BgmMixConfig | Dict[str, Any]]) -> BgmMixConfig:
    if config is None:
        return BgmMixConfig()
    if isinstance(config, BgmMixConfig):
        return config
    cfg = BgmMixConfig()
    for k, v in config.items():
        if hasattr(cfg, k) and v is not None:
            setattr(cfg, k, Path(v) if k in ("bgm_dir", "bgm_file") else v)
    return cfg


def mix_chapter_bgm(
    voice_mp3_path: Path | str,
    output_mp3_path: Path | str,
    config: Optional[BgmMixConfig | Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Trộn nhạc nền thiền mức 12% vào Intro & Outro của chương sách nói:
    - Intro: Nhạc vào trước 2.5s (fade-in 1.5s lên 12%), giọng đọc trễ 2.5s (adelay=2500|2500),
      đệm thêm 4.0s đầu lời đọc rồi fade-out 2.0s (tắt hẳn ở mốc 8.5s).
    - Outro: Nhạc fade-in từ 0% -> 12% (2.0s) trước khi dứt lời 3.0s, ngân thêm 4.5s sau lời đọc
      và fade-out mượt trong 2.0s cuối.
    - Trộn 2 luồng bằng amix=inputs=2:duration=longest:normalize=0 giữ nguyên 100% âm lượng giọng đọc.
    """
    voice_path = Path(voice_mp3_path)
    out_path = Path(output_mp3_path)
    cfg = _to_cfg(config)

    if not voice_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file giọng đọc gốc: {voice_path}")

    ffmpeg_exe = find_ffmpeg_executable()
    bgm_path = select_bgm_for_chapter(cfg.bgm_dir, cfg.chapter_index, cfg.bgm_file)
    d_voice = get_audio_duration_seconds(voice_path)

    intro_lead = float(cfg.intro_lead_sec)
    intro_fi = float(cfg.intro_fade_in_sec)
    intro_bed = float(cfg.intro_bed_sec)
    intro_fo = float(cfg.intro_fade_out_sec)
    outro_pre = float(cfg.outro_pre_end_sec)
    outro_fi = float(cfg.outro_fade_in_sec)
    outro_tail = float(cfg.outro_tail_sec)
    outro_fo = float(cfg.outro_fade_out_sec)
    vol = float(cfg.bgm_volume)

    voice_delay_ms = int(round(intro_lead * 1000))
    t_voice_end = intro_lead + d_voice
    d_total = t_voice_end + outro_tail

    t_intro_end_nominal = intro_lead + intro_bed + intro_fo  # 8.5s
    t_outro_start_nominal = t_voice_end - outro_pre

    # Đường dẫn siêu tốc cho tập sách nói dài (>= 20s):
    # Chỉ trộn BGM trên Intro (6s đầu giọng -> 8.5s) và Outro (3s cuối giọng -> 7.5s),
    # cắt phần giữa tinh khiết bằng -c copy (nếu cùng chuẩn) và ghép concat -c copy trong ~1-2 giây!
    intro_voice_cut = intro_bed + intro_fo  # 6.0s đầu giọng đọc
    if d_voice >= 20.0 and cfg.channels == 1 and int(cfg.sample_rate) == 44100:
        tmp_dir = out_path.parent / f"_bgm_tmp_{out_path.stem}"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        intro_seg = tmp_dir / "01_intro.mp3"
        mid_seg = tmp_dir / "02_mid.mp3"
        outro_seg = tmp_dir / "03_outro.mp3"
        concat_txt = tmp_dir / "concat.txt"
        try:
            tail_start = max(intro_voice_cut + 1.0, d_voice - outro_pre)
            d_outro = outro_pre + outro_tail
            intro_fc = (
                f"[0:a]aformat=sample_fmts=fltp:sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
                f"atrim=start=0:end={intro_voice_cut:.3f},asetpts=PTS-STARTPTS,"
                f"adelay={voice_delay_ms}|{voice_delay_ms}[vh];"
                f"[1:a]aformat=sample_fmts=fltp:sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
                f"volume={vol:.4f},atrim=start=0:end={t_intro_end_nominal:.3f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={intro_fi:.3f},"
                f"afade=t=out:st={(t_intro_end_nominal - intro_fo):.3f}:d={intro_fo:.3f}[bi];"
                f"[vh][bi]amix=inputs=2:duration=longest:normalize=0,"
                f"atrim=start=0:end={t_intro_end_nominal:.3f},asetpts=PTS-STARTPTS[out]"
            )
            p1 = subprocess.run(
                [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                 "-i", str(voice_path), "-stream_loop", "-1", "-t", f"{t_intro_end_nominal + 1:.2f}", "-i", str(bgm_path),
                 "-filter_complex", intro_fc, "-map", "[out]",
                 "-ar", str(cfg.sample_rate), "-ac", "1", "-b:a", cfg.bitrate, "-codec:a", "libmp3lame", str(intro_seg)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if p1.returncode != 0:
                raise RuntimeError(f"FFmpeg intro thất bại: {p1.stderr}")

            # Trích phần giữa nguyên gốc (từ 6.0s đến D_voice - 3.0s)
            v_info = MP3(str(voice_path)).info
            same_fmt = (getattr(v_info, "sample_rate", 0) == cfg.sample_rate and getattr(v_info, "channels", 0) == 1)
            mid_cmd = [
                ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{intro_voice_cut:.3f}", "-to", f"{tail_start:.3f}", "-i", str(voice_path),
            ]
            if same_fmt:
                mid_cmd += ["-c", "copy", str(mid_seg)]
            else:
                mid_cmd += ["-ar", str(cfg.sample_rate), "-ac", "1", "-b:a", cfg.bitrate, "-compression_level", "7", "-codec:a", "libmp3lame", str(mid_seg)]
            p2 = subprocess.run(mid_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if p2.returncode != 0:
                raise RuntimeError(f"FFmpeg mid thất bại: {p2.stderr}")

            outro_fc = (
                f"[0:a]aformat=sample_fmts=fltp:sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
                f"asetpts=PTS-STARTPTS[vt];"
                f"[1:a]aformat=sample_fmts=fltp:sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
                f"volume={vol:.4f},atrim=start=0:end={d_outro:.3f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={outro_fi:.3f},"
                f"afade=t=out:st={(d_outro - outro_fo):.3f}:d={outro_fo:.3f}[bo];"
                f"[vt][bo]amix=inputs=2:duration=longest:normalize=0,"
                f"atrim=start=0:end={d_outro:.3f},asetpts=PTS-STARTPTS[out]"
            )
            p3 = subprocess.run(
                [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                 "-ss", f"{tail_start:.3f}", "-i", str(voice_path),
                 "-stream_loop", "-1", "-t", f"{d_outro + 1:.2f}", "-i", str(bgm_path),
                 "-filter_complex", outro_fc, "-map", "[out]",
                 "-ar", str(cfg.sample_rate), "-ac", "1", "-b:a", cfg.bitrate, "-codec:a", "libmp3lame", str(outro_seg)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if p3.returncode != 0:
                raise RuntimeError(f"FFmpeg outro thất bại: {p3.stderr}")

            out_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_out = out_path.with_suffix(".mix_tmp.mp3")
            tmp_out.unlink(missing_ok=True)
            concat_txt.write_text(
                f"file '{intro_seg.as_posix()}'\nfile '{mid_seg.as_posix()}'\nfile '{outro_seg.as_posix()}'\n",
                encoding="utf-8",
            )
            p4 = subprocess.run(
                [ffmpeg_exe, "-y", "-hide_banner", "-loglevel", "error",
                 "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(tmp_out)],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if p4.returncode != 0 or not tmp_out.exists() or tmp_out.stat().st_size < 1024:
                raise RuntimeError(f"FFmpeg concat thất bại: {p4.stderr}")

            d_mixed = get_audio_duration_seconds(tmp_out)
            tmp_out.replace(out_path)
            size_kb = round(out_path.stat().st_size / 1024, 1)
            return {
                "voice_duration_sec": round(d_voice, 3),
                "mixed_duration_sec": round(d_mixed, 3),
                "delta_sec": round(d_mixed - d_voice, 3),
                "duration_display": format_mm_ss(d_mixed),
                "bgm_file": bgm_path.name,
                "bgm_volume": vol,
                "output_path": str(out_path),
                "size_kb": size_kb,
            }
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    # Đảm bảo không đè pha nếu gặp đoạn thử nghiệm ngắn (< 20s)
    if t_outro_start_nominal >= t_intro_end_nominal:
        t_intro_end = t_intro_end_nominal
        t_outro_start = t_outro_start_nominal
    else:
        t_outro_start = max(intro_lead + 0.5, t_outro_start_nominal)
        t_intro_end = min(t_intro_end_nominal, t_outro_start)

    intro_fi_eff = min(intro_fi, max(0.3, t_intro_end * 0.4))
    intro_fo_eff = min(intro_fo, max(0.4, t_intro_end - intro_fi_eff))
    intro_fo_start = max(intro_fi_eff, t_intro_end - intro_fo_eff)

    d_outro = max(1.0, d_total - t_outro_start)
    gap_sec = max(0.0, t_outro_start - t_intro_end)
    outro_fi_eff = min(outro_fi, max(0.3, d_outro * 0.35))
    outro_fo_eff = min(outro_fo, max(0.4, d_outro - outro_fi_eff))
    outro_fo_start = max(outro_fi_eff, d_outro - outro_fo_eff)

    # Dùng concat (Intro + Khoảng lặng + Outro) để đường tiếng BGM hữu hạn và trộn siêu nhanh cho tập dài 60+ phút
    bgm_loop_limit = max(15.0, t_intro_end + 1.0, d_outro + 1.0)
    if gap_sec > 0.02:
        bgm_chain = (
            f"[bgm_in_src]atrim=start=0:end={t_intro_end:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={intro_fi_eff:.3f},"
            f"afade=t=out:st={intro_fo_start:.3f}:d={intro_fo_eff:.3f}[bgm_intro];"
            f"anullsrc=channel_layout=stereo:sample_rate={cfg.sample_rate},"
            f"aformat=sample_fmts=fltp:sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
            f"atrim=start=0:end={gap_sec:.3f},asetpts=PTS-STARTPTS[bgm_gap];"
            f"[bgm_out_src]atrim=start=0:end={d_outro:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={outro_fi_eff:.3f},"
            f"afade=t=out:st={outro_fo_start:.3f}:d={outro_fo_eff:.3f}[bgm_outro];"
            f"[bgm_intro][bgm_gap][bgm_outro]concat=n=3:v=0:a=1[bgm];"
        )
    else:
        bgm_chain = (
            f"[bgm_in_src]atrim=start=0:end={t_intro_end:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={intro_fi_eff:.3f},"
            f"afade=t=out:st={intro_fo_start:.3f}:d={intro_fo_eff:.3f}[bgm_intro];"
            f"[bgm_out_src]atrim=start=0:end={d_outro:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={outro_fi_eff:.3f},"
            f"afade=t=out:st={outro_fo_start:.3f}:d={outro_fo_eff:.3f}[bgm_outro];"
            f"[bgm_intro][bgm_outro]concat=n=2:v=0:a=1[bgm];"
        )

    filter_complex = (
        f"[0:a]aformat=sample_fmts=fltp:sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
        f"adelay={voice_delay_ms}|{voice_delay_ms}[voice];"
        f"[1:a]aformat=sample_fmts=fltp:sample_rates={cfg.sample_rate}:channel_layouts=stereo,"
        f"volume={vol:.4f},asplit=2[bgm_in_src][bgm_out_src];"
        + bgm_chain
        + f"[voice][bgm]amix=inputs=2:duration=longest:normalize=0,"
        f"atrim=start=0:end={d_total:.3f},asetpts=PTS-STARTPTS[out]"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_suffix(".mix_tmp.mp3")
    tmp_out.unlink(missing_ok=True)

    cmd = [
        ffmpeg_exe,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(voice_path),
        "-stream_loop",
        "-1",
        "-t",
        f"{bgm_loop_limit:.2f}",
        "-i",
        str(bgm_path),
        "-filter_complex",
        filter_complex,
        "-map",
        "[out]",
        "-ar",
        str(cfg.sample_rate),
        "-ac",
        str(int(cfg.channels)),
        "-b:a",
        cfg.bitrate,
        "-codec:a",
        "libmp3lame",
        str(tmp_out),
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not tmp_out.exists() or tmp_out.stat().st_size < 1024:
        err = (proc.stderr or proc.stdout or "").strip()
        tmp_out.unlink(missing_ok=True)
        raise RuntimeError(f"FFmpeg trộn nhạc nền thất bại (exit={proc.returncode}): {err}")

    d_mixed = get_audio_duration_seconds(tmp_out)
    tmp_out.replace(out_path)
    size_kb = round(out_path.stat().st_size / 1024, 1)

    return {
        "voice_duration_sec": round(d_voice, 3),
        "mixed_duration_sec": round(d_mixed, 3),
        "delta_sec": round(d_mixed - d_voice, 3),
        "duration_display": format_mm_ss(d_mixed),
        "bgm_file": bgm_path.name,
        "bgm_volume": vol,
        "output_path": str(out_path),
        "size_kb": size_kb,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Quản lý & Trộn nhạc nền thiền 12% cho Sách Nói")
    parser.add_argument("--init-bgm", action="store_true", help="Tạo sẵn 2 bản nhạc thiền mẫu nếu thư mục bgm trống")
    parser.add_argument("--voice-in", default=None, help="File MP3 giọng đọc đầu vào để trộn thử")
    parser.add_argument("--out", default=None, help="File MP3 đầu ra sau khi trộn BGM")
    parser.add_argument("--chapter-index", type=int, default=0, help="Số thứ tự chương để luân phiên chọn BGM")
    args = parser.parse_args()

    tracks = ensure_default_bgm_tracks(BGM_DIR)
    print(f"[BGM] Sẵn sàng {len(tracks)} bản nhạc trong {BGM_DIR}: {[t.name for t in tracks]}", flush=True)

    if args.voice_in:
        out_path = Path(args.out) if args.out else Path(args.voice_in).with_suffix(".bgm_test.mp3")
        res = mix_chapter_bgm(
            args.voice_in,
            out_path,
            BgmMixConfig(chapter_index=args.chapter_index),
        )
        print(f"[MIX OK] {res}", flush=True)


if __name__ == "__main__":
    main()
