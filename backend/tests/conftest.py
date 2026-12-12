# -*- coding: utf-8 -*-
"""Pytest fixtures isolating DB, filesystem paths, and config per test."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.app.config import AppConfig, build_config, reset_config_cache
from backend.app.db import get_session_factory, init_db, reset_engine


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[AppConfig]:
    db_file = tmp_path / "data" / "test_tusach.db"
    monkeypatch.setenv("LOCAL_SQLITE_PATH", str(db_file))
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")
    monkeypatch.setenv("TTS_VOICE", "vi-VN-HoaiMyNeural")
    monkeypatch.setenv("TTS_RATE", "-8%")
    monkeypatch.setenv("TTS_PITCH", "-3Hz")
    monkeypatch.setenv("TTS_VOLUME", "+0%")
    monkeypatch.setenv("AZURE_SPEECH_ENABLED", "false")
    monkeypatch.setenv("DAILY_COST_LIMIT_USD", "5.0")
    monkeypatch.setenv("MONTHLY_COST_LIMIT_USD", "50.0")
    monkeypatch.setenv("API_AUTH_TOKEN", "test-secret-token-123")

    reset_engine()
    reset_config_cache()
    cfg = build_config(tmp_path)
    # Keep shared tessdata pointing to repo vendor tessdata so OCR tests don't re-download
    repo_tess = Path(__file__).resolve().parents[2] / "vendor" / "tessdata"
    if repo_tess.exists():
        cfg.tessdata_dir = repo_tess

    monkeypatch.setattr("backend.app.config.get_config", lambda: cfg)
    monkeypatch.setattr("backend.app.db.get_config", lambda: cfg)
    monkeypatch.setattr("backend.app.auth.get_config", lambda: cfg)
    monkeypatch.setattr("backend.app.api.audio_stream.get_config", lambda: cfg)
    monkeypatch.setattr("backend.app.api.books.get_config", lambda: cfg)
    monkeypatch.setattr("backend.app.api.settings.get_config", lambda: cfg)
    monkeypatch.setattr("backend.app.main.get_config", lambda: cfg)

    init_db(cfg)
    yield cfg
    reset_engine()
    reset_config_cache()


@pytest.fixture()
def db_session(isolated_env: AppConfig):
    factory = get_session_factory()
    with factory() as session:
        yield session


@pytest.fixture()
def api_client(isolated_env: AppConfig) -> Iterator[TestClient]:
    from backend.app.main import app

    with TestClient(app) as client:
        yield client
