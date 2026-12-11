# -*- coding: utf-8 -*-
"""Centralized configuration loading from .env with safe defaults for local dev."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
ENV_PATH = BASE_DIR / ".env"

# Load project .env without overwriting explicit process environment variables (e.g. pytest overrides)
load_dotenv(ENV_PATH, override=False)


def _as_bool(val: str | None, default: bool = False) -> bool:
    if val is None or not str(val).strip():
        return default
    return str(val).strip().lower() in {"1", "true", "yes", "on"}


def _as_float(val: str | None, default: float) -> float:
    try:
        return float(str(val).strip()) if val is not None and str(val).strip() else default
    except ValueError:
        return default


def _as_int(val: str | None, default: int) -> int:
    try:
        return int(str(val).strip()) if val is not None and str(val).strip() else default
    except ValueError:
        return default


@dataclass
class AppConfig:
    base_dir: Path
    data_dir: Path
    pdfs_dir: Path
    temp_pdfs_dir: Path
    covers_dir: Path
    work_audio_dir: Path
    audio_chapters_dir: Path
    podcasts_dir: Path
    tessdata_dir: Path
    sqlite_path: Path

    gemini_api_key: str
    gemini_model: str

    database_url: str
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str

    google_drive_credentials_json: str
    drive_source_folder_name: str
    drive_audio_folder_name: str

    tts_voice: str
    tts_rate: str
    tts_pitch: str
    tts_volume: str
    audio_format: str
    audio_bitrate: str
    audio_sample_rate: int
    paragraph_pause_ms: int
    chapter_pause_ms: int
    target_loudness: float

    azure_speech_enabled: bool
    azure_speech_key: str
    azure_speech_region: str

    daily_cost_limit_usd: float
    monthly_cost_limit_usd: float
    max_books_per_run: int

    api_auth_token: str
    allow_local_extractive_fallback: bool

    @property
    def effective_database_url(self) -> str:
        url = (self.database_url or "").strip()
        if url:
            if url.startswith("postgres://"):
                url = "postgresql+psycopg://" + url[len("postgres://") :]
            elif url.startswith("postgresql://") and "+psycopg" not in url:
                url = "postgresql+psycopg://" + url[len("postgresql://") :]
            return url
        return f"sqlite:///{self.sqlite_path.as_posix()}"

    @property
    def is_postgres(self) -> bool:
        return self.effective_database_url.startswith("postgresql")

    def ensure_dirs(self) -> None:
        for d in (
            self.data_dir,
            self.pdfs_dir,
            self.temp_pdfs_dir,
            self.covers_dir,
            self.work_audio_dir,
            self.audio_chapters_dir,
            self.podcasts_dir,
            self.tessdata_dir,
        ):
            d.mkdir(parents=True, exist_ok=True)

    def config_hash(self) -> str:
        payload = {
            "gemini_model": self.gemini_model,
            "tts_voice": self.tts_voice,
            "tts_rate": self.tts_rate,
            "tts_pitch": self.tts_pitch,
            "audio_bitrate": self.audio_bitrate,
            "audio_sample_rate": self.audio_sample_rate,
            "target_loudness": self.target_loudness,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:16]

    def masked_env_summary(self) -> Dict[str, object]:
        return {
            "database_backend": "postgresql" if self.is_postgres else "sqlite_local",
            "gemini_model": self.gemini_model,
            "gemini_key_configured": bool(self.gemini_api_key),
            "supabase_configured": bool(self.supabase_url and self.supabase_service_role_key),
            "tts_voice": self.tts_voice,
            "tts_rate": self.tts_rate,
            "tts_pitch": self.tts_pitch,
            "tts_volume": self.tts_volume,
            "audio_bitrate": self.audio_bitrate,
            "audio_sample_rate": self.audio_sample_rate,
            "paragraph_pause_ms": self.paragraph_pause_ms,
            "chapter_pause_ms": self.chapter_pause_ms,
            "target_loudness": self.target_loudness,
            "azure_speech_enabled": self.azure_speech_enabled,
            "daily_cost_limit_usd": self.daily_cost_limit_usd,
            "monthly_cost_limit_usd": self.monthly_cost_limit_usd,
            "max_books_per_run": self.max_books_per_run,
        }


def build_config(base_dir: Path = BASE_DIR) -> AppConfig:
    data_dir = base_dir / "data"
    sqlite_override = os.getenv("LOCAL_SQLITE_PATH", "").strip()
    sqlite_path = Path(sqlite_override) if sqlite_override else (data_dir / "tusach_production.db")

    # Deterministic local fallback auth token derived from machine path + .env if API_AUTH_TOKEN is unset
    raw_token = os.getenv("API_AUTH_TOKEN", "").strip()
    if not raw_token:
        seed = f"{base_dir}:{os.getenv('GEMINI_API_KEY', 'local')}:tusach-auth"
        raw_token = "ts-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]

    cfg = AppConfig(
        base_dir=base_dir,
        data_dir=data_dir,
        pdfs_dir=base_dir / "pdfs",
        temp_pdfs_dir=base_dir / "temp_pdfs",
        covers_dir=base_dir / "covers",
        work_audio_dir=base_dir / "work_audio",
        audio_chapters_dir=base_dir / "audio_chapters",
        podcasts_dir=data_dir / "podcasts",
        tessdata_dir=base_dir / "vendor" / "tessdata",
        sqlite_path=sqlite_path,
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
        database_url=os.getenv("DATABASE_URL", "").strip(),
        supabase_url=os.getenv("SUPABASE_URL", "").strip(),
        supabase_anon_key=os.getenv("SUPABASE_ANON_KEY", "").strip(),
        supabase_service_role_key=os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip(),
        google_drive_credentials_json=os.getenv("GOOGLE_DRIVE_CREDENTIALS_JSON", "credentials.json").strip(),
        drive_source_folder_name=os.getenv("DRIVE_SOURCE_FOLDER_NAME", "Sách quý PTBT_THAY TUAN TU TE TU TAM").strip(),
        drive_audio_folder_name=os.getenv("DRIVE_AUDIO_FOLDER_NAME", "TuSach_TinhHoa_Audio_Private").strip(),
        tts_voice=os.getenv("TTS_VOICE", "vi-VN-HoaiMyNeural").strip() or "vi-VN-HoaiMyNeural",
        tts_rate=os.getenv("TTS_RATE", "-8%").strip() or "-8%",
        tts_pitch=os.getenv("TTS_PITCH", "-3Hz").strip() or "-3Hz",
        tts_volume=os.getenv("TTS_VOLUME", "+0%").strip() or "+0%",
        audio_format=os.getenv("AUDIO_FORMAT", "mp3").strip() or "mp3",
        audio_bitrate=os.getenv("AUDIO_BITRATE", "128k").strip() or "128k",
        audio_sample_rate=_as_int(os.getenv("AUDIO_SAMPLE_RATE"), 24000),
        paragraph_pause_ms=_as_int(os.getenv("PARAGRAPH_PAUSE_MS"), 800),
        chapter_pause_ms=_as_int(os.getenv("CHAPTER_PAUSE_MS"), 1500),
        target_loudness=_as_float(os.getenv("TARGET_LOUDNESS"), -16.0),
        azure_speech_enabled=_as_bool(os.getenv("AZURE_SPEECH_ENABLED"), False),
        azure_speech_key=os.getenv("AZURE_SPEECH_KEY", "").strip(),
        azure_speech_region=os.getenv("AZURE_SPEECH_REGION", "southeastasia").strip() or "southeastasia",
        daily_cost_limit_usd=_as_float(os.getenv("DAILY_COST_LIMIT_USD"), 5.0),
        monthly_cost_limit_usd=_as_float(os.getenv("MONTHLY_COST_LIMIT_USD"), 50.0),
        max_books_per_run=_as_int(os.getenv("MAX_BOOKS_PER_RUN"), 1),
        api_auth_token=raw_token,
        allow_local_extractive_fallback=_as_bool(os.getenv("ALLOW_LOCAL_EXTRACTIVE_FALLBACK"), True),
    )
    cfg.ensure_dirs()
    return cfg


@lru_cache(maxsize=1)
def get_config() -> AppConfig:
    return build_config()


def reset_config_cache() -> None:
    if hasattr(get_config, "cache_clear"):
        get_config.cache_clear()
