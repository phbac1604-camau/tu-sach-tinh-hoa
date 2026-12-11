# -*- coding: utf-8 -*-
"""Tests for Podcast Writer normalization, Hoai My strict TTS guard, segment checkpoints & FFmpeg/FFprobe."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from backend.app.config import AppConfig
from backend.app.constants import PodcastMode
from backend.app.engines.podcast_writer import PodcastWriter, normalize_for_tts
from backend.app.engines.tts_engine import (
    NeuralTTSEngine,
    TTSEngineError,
    probe_audio_file,
    resolve_ffmpeg_ffprobe,
    split_script_into_segments,
)
from backend.app.models import Book, Podcast
from backend.app.schemas.knowledge import KnowledgeDocument15
from backend.tests.test_knowledge_and_cost_guard import _valid_15_section_payload


def test_tts_normalization_removes_markdown_urls_citations_and_expands_numbers():
    raw = (
        "# Chương IV: Bí mật 80/20\n"
        "- **Điểm cốt lõi**: Theo [bài viết](https://example.com/guide), tỷ lệ tăng **15%** với giá `$100`.\n"
        "VD: TP.HCM và CEO áp dụng trong 21 ngày, đi 5km [Trang 12] [AUTHOR_FACT].\n"
    )
    norm = normalize_for_tts(raw)
    assert "#" not in norm
    assert "**" not in norm
    assert "https://" not in norm
    assert "Trang 12" not in norm
    assert "AUTHOR_FACT" not in norm
    assert "Chương bốn" in norm
    assert "tám mươi hai mươi" in norm
    assert "mười lăm phần trăm" in norm
    assert "một trăm đô la Mỹ" in norm
    assert "Ví dụ:" in norm
    assert "Thành phố Hồ Chí Minh" in norm
    assert "giám đốc điều hành" in norm
    assert "hai mươi mốt ngày" in norm
    assert "năm ki lô mét" in norm


def test_podcast_writer_all_4_modes_and_sentence_boundary_splitting(db_session, isolated_env: AppConfig):
    book = Book(id="b_pod_01", slug="b-pod-01", title="Kế hoạch Bí ngô", author="Mike Michalowicz")
    db_session.add(book)
    db_session.commit()

    doc15 = KnowledgeDocument15.model_validate(_valid_15_section_payload())
    writer = PodcastWriter(cfg=isolated_env)

    lengths = {}
    for mode in (PodcastMode.FIVE_MIN.value, PodcastMode.FIFTEEN_MIN.value, PodcastMode.TWENTY_MIN.value, PodcastMode.FORTY_FIVE_MIN.value):
        res = writer.write_script(book, doc15, mode=mode, use_ai=False)
        assert res.reading_script
        assert res.tts_normalized_script
        assert "**" not in res.tts_normalized_script
        lengths[mode] = len(res.reading_script)

    assert lengths["45_min"] > lengths["20_min"] > lengths["5_min"]

    segs = split_script_into_segments("Câu thứ nhất rất trọn vẹn.\n\nChương một bắt đầu tại đây. Câu tiếp theo nối tiếp rõ ràng.")
    assert len(segs) == 2
    assert segs[0]["text"].endswith(".")
    assert segs[1]["segment_type"] == "chapter_break"


def _make_sine_mp3(path: Path, freq: int = 440, dur: float = 0.6) -> None:
    ffmpeg_exe, _ = resolve_ffmpeg_ffprobe()
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_exe,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency={freq}:sample_rate=24000:duration={dur}",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "128k",
        "-ar",
        "24000",
        "-ac",
        "1",
        str(path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def test_tts_strict_hoaimy_guard_checkpoint_resume_and_ffmpeg_ffprobe(db_session, isolated_env: AppConfig, monkeypatch):
    # Strictly forbid switching away from HoaiMy when edge_tts fails and AZURE_SPEECH_ENABLED=false
    isolated_env.azure_speech_enabled = False
    tts = NeuralTTSEngine(db_session, isolated_env)

    async def always_fail(_text: str, _out: Path):
        raise ConnectionError("Simulated Edge HoaiMy failure")

    with pytest.raises(TTSEngineError) as exc_info:
        tts.synthesize_segment_with_retry("Test câu lỗi", isolated_env.work_audio_dir / "fail.mp3", max_retries=0, edge_fn=always_fail)
    assert "không chuyển sang giọng Edge khác" in str(exc_info.value)

    # Disallow tampering voice setting away from HoaiMy
    isolated_env.tts_voice = "vi-VN-NamMinhNeural"
    with pytest.raises(TTSEngineError):
        tts._validate_locked_voice()
    isolated_env.tts_voice = "vi-VN-HoaiMyNeural"

    # When AZURE_SPEECH_ENABLED=true + configured, only then may Azure fallback activate
    isolated_env.azure_speech_enabled = True
    isolated_env.azure_speech_key = "fake-azure-key"
    isolated_env.azure_speech_region = "southeastasia"
    monkeypatch.setattr(tts, "_synthesize_azure_speech", lambda text, out: _make_sine_mp3(out, 528, 0.5))
    used, _ = tts.synthesize_segment_with_retry("Thử fallback Azure", isolated_env.work_audio_dir / "az.mp3", max_retries=0, edge_fn=always_fail)
    assert used == "azure_speech"
    isolated_env.azure_speech_enabled = False

    # Full podcast synthesis with FFmpeg silence (800ms / 1500ms) + -16 LUFS + FFprobe + segment checkpoint resume
    book = Book(id="b_tts_01", slug="b-tts-01", title="Test Sách", author="Tác giả")
    db_session.add(book)
    pod = Podcast(
        id="pod_b_tts_01_20_min_0",
        book_id=book.id,
        mode="20_min",
        title="Test Podcast",
        reading_script="Đoạn một.\n\nChương hai bắt đầu.",
        tts_normalized_script="Đoạn một.\n\nChương hai bắt đầu.",
        voice="vi-VN-HoaiMyNeural",
    )
    db_session.add(pod)
    db_session.commit()

    calls = {"count": 0}

    async def synth_ok(_text: str, out: Path):
        calls["count"] += 1
        _make_sine_mp3(out, freq=440 + calls["count"] * 50, dur=0.7)

    res1 = tts.synthesize_podcast(pod, edge_fn=synth_ok, max_retries=0)
    assert res1.audio_path.exists()
    assert res1.segments_total == 2
    assert res1.ffprobe_report["valid"] is True
    assert res1.ffprobe_report["sample_rate"] == 24000
    assert res1.duration_sec >= 2.5  # includes 1500ms chapter pause + 2 segments
    assert probe_audio_file(res1.audio_path)["codec_name"] == "mp3"

    # Second run reuses all checkpointed audio_segments (0 new Edge calls)
    calls["count"] = 0
    res2 = tts.synthesize_podcast(pod, edge_fn=synth_ok, max_retries=0)
    assert calls["count"] == 0
    assert res2.segments_reused == 2
