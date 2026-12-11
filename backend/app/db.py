# -*- coding: utf-8 -*-
"""Database engine, session management, SQLite WAL fallback, and schema init."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import AppConfig, get_config
from backend.app.models import Base, Setting

_ENGINE: Engine | None = None
_SESSION_FACTORY: sessionmaker[Session] | None = None


def build_engine(cfg: AppConfig | None = None) -> Engine:
    cfg = cfg or get_config()
    url = cfg.effective_database_url
    if url.startswith("sqlite"):
        cfg.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 60},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA busy_timeout=30000;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

        return engine

    return create_engine(url, pool_pre_ping=True, future=True)


def get_engine(cfg: AppConfig | None = None) -> Engine:
    global _ENGINE, _SESSION_FACTORY
    if _ENGINE is None:
        _ENGINE = build_engine(cfg)
        _SESSION_FACTORY = sessionmaker(bind=_ENGINE, autoflush=False, expire_on_commit=False, future=True)
    return _ENGINE


def get_session_factory() -> sessionmaker[Session]:
    global _SESSION_FACTORY
    if _SESSION_FACTORY is None:
        get_engine()
    assert _SESSION_FACTORY is not None
    return _SESSION_FACTORY


def reset_engine() -> None:
    global _ENGINE, _SESSION_FACTORY
    if _ENGINE is not None:
        _ENGINE.dispose()
    _ENGINE = None
    _SESSION_FACTORY = None


def init_db(cfg: AppConfig | None = None) -> Engine:
    cfg = cfg or get_config()
    engine = get_engine(cfg)
    Base.metadata.create_all(engine)

    # Seed default settings if missing
    defaults = [
        ("daily_cost_limit_usd", str(cfg.daily_cost_limit_usd), "float", "Hạn mức chi phí AI mỗi ngày (USD)"),
        ("monthly_cost_limit_usd", str(cfg.monthly_cost_limit_usd), "float", "Hạn mức chi phí AI mỗi tháng (USD)"),
        ("max_books_per_run", str(cfg.max_books_per_run), "int", "Giới hạn số sách xử lý mỗi lượt chạy"),
        ("gemini_model", cfg.gemini_model, "string", "Tên model Gemini đang cấu hình"),
        ("tts_voice", cfg.tts_voice, "string", "Giọng đọc Neural TTS cố định"),
        ("tts_rate", cfg.tts_rate, "string", "Tốc độ giọng đọc"),
        ("tts_pitch", cfg.tts_pitch, "string", "Cao độ giọng đọc"),
        ("tts_volume", cfg.tts_volume, "string", "Âm lượng giọng đọc"),
        ("target_loudness", str(cfg.target_loudness), "float", "Chuẩn âm lượng LUFS"),
        ("azure_speech_enabled", str(cfg.azure_speech_enabled).lower(), "bool", "Cho phép Azure Speech dự phòng"),
    ]
    factory = get_session_factory()
    with factory() as session:
        for k, v, vt, desc in defaults:
            if session.get(Setting, k) is None:
                session.add(Setting(key=k, value=v, value_type=vt, description=desc))
        session.commit()
    return engine


def list_table_names(engine: Engine | None = None) -> list[str]:
    engine = engine or get_engine()
    return sorted(inspect(engine).get_table_names())


def get_db() -> Iterator[Session]:
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
