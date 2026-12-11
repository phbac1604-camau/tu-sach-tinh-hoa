# -*- coding: utf-8 -*-
"""SQLAlchemy 2.x ORM definitions matching 12-table PostgreSQL / Supabase schema."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from backend.app.constants import ALL_PIPELINE_STATES, PipelineState


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


_STATE_SQL_LIST = ", ".join(f"'{s}'" for s in ALL_PIPELINE_STATES)


class Base(DeclarativeBase):
    pass


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATE_SQL_LIST})", name="ck_books_status"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    slug: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    drive_file_id: Mapped[Optional[str]] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str] = mapped_column(String(300), default="Đang cập nhật")
    category: Mapped[str] = mapped_column(String(200), default="Phát triển bản thân & Năng suất", index=True)
    tags_json: Mapped[List[Any]] = mapped_column(JSON, default=list)
    cover_image: Mapped[Optional[str]] = mapped_column(String(500))
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    toc_json: Mapped[List[Any]] = mapped_column(JSON, default=list)
    coverage_report_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    needs_manual_review: Mapped[bool] = mapped_column(Boolean, default=False)
    full_book_read: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32), default=PipelineState.DISCOVERED.value, index=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    file_size_mb: Mapped[float] = mapped_column(Float, default=0.0)
    content_checksum: Mapped[Optional[str]] = mapped_column(String(128))
    legacy_data_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    pages: Mapped[List["BookPage"]] = relationship(back_populates="book", cascade="all, delete-orphan")
    chunks: Mapped[List["BookChunk"]] = relationship(back_populates="book", cascade="all, delete-orphan")
    chapters: Mapped[List["Chapter"]] = relationship(back_populates="book", cascade="all, delete-orphan")
    summaries: Mapped[List["Summary"]] = relationship(back_populates="book", cascade="all, delete-orphan")
    podcasts: Mapped[List["Podcast"]] = relationship(back_populates="book", cascade="all, delete-orphan")
    jobs: Mapped[List["ProcessingJob"]] = relationship(back_populates="book", cascade="all, delete-orphan")


class BookPage(Base):
    __tablename__ = "book_pages"
    __table_args__ = (
        UniqueConstraint("book_id", "page_number", name="uq_book_pages_book_page"),
        Index("idx_book_pages_review", "book_id", "needs_manual_review"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    printed_page_label: Mapped[Optional[str]] = mapped_column(String(64))
    raw_text: Mapped[str] = mapped_column(Text, default="")
    clean_text: Mapped[str] = mapped_column(Text, default="")
    ocr_used: Mapped[bool] = mapped_column(Boolean, default=False)
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float)
    has_table: Mapped[bool] = mapped_column(Boolean, default=False)
    has_image: Mapped[bool] = mapped_column(Boolean, default=False)
    tables_json: Mapped[List[Any]] = mapped_column(JSON, default=list)
    images_json: Mapped[List[Any]] = mapped_column(JSON, default=list)
    chapter_heading: Mapped[Optional[str]] = mapped_column(String(500))
    is_error: Mapped[bool] = mapped_column(Boolean, default=False)
    needs_manual_review: Mapped[bool] = mapped_column(Boolean, default=False)
    error_reason: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    book: Mapped["Book"] = relationship(back_populates="pages")


class BookChunk(Base):
    __tablename__ = "book_chunks"
    __table_args__ = (
        UniqueConstraint("book_id", "chunk_index", name="uq_book_chunks_book_idx"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_page: Mapped[int] = mapped_column(Integer, nullable=False)
    end_page: Mapped[int] = mapped_column(Integer, nullable=False)
    chapter_title: Mapped[Optional[str]] = mapped_column(String(500))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    token_estimate: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    book: Mapped["Book"] = relationship(back_populates="chunks")


class Chapter(Base):
    __tablename__ = "chapters"
    __table_args__ = (
        UniqueConstraint("book_id", "chapter_index", name="uq_chapters_book_idx"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    chapter_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    start_page: Mapped[Optional[int]] = mapped_column(Integer)
    end_page: Mapped[Optional[int]] = mapped_column(Integer)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[Optional[str]] = mapped_column(Text)
    key_points_json: Mapped[List[Any]] = mapped_column(JSON, default=list)
    author_facts_json: Mapped[List[Any]] = mapped_column(JSON, default=list)
    quotes_json: Mapped[List[Any]] = mapped_column(JSON, default=list)
    audio_file: Mapped[Optional[str]] = mapped_column(String(500))
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    duration: Mapped[str] = mapped_column(String(32), default="00:00")
    status: Mapped[str] = mapped_column(String(32), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    book: Mapped["Book"] = relationship(back_populates="chapters")


class Summary(Base):
    __tablename__ = "summaries"
    __table_args__ = (
        Index(
            "idx_summaries_lookup",
            "book_id",
            "content_checksum",
            "model_name",
            "prompt_version",
            "config_hash",
        ),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    generation_mode: Mapped[str] = mapped_column(String(64), default="gemini_5_stage")
    knowledge_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    book: Mapped["Book"] = relationship(back_populates="summaries")


class Podcast(Base):
    __tablename__ = "podcasts"
    __table_args__ = (Index("idx_podcasts_book_mode", "book_id", "mode"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(32), default="20_min")
    chapter_index: Mapped[Optional[int]] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    reading_script: Mapped[str] = mapped_column(Text, default="")
    tts_normalized_script: Mapped[str] = mapped_column(Text, default="")
    voice: Mapped[str] = mapped_column(String(128), default="vi-VN-HoaiMyNeural")
    rate: Mapped[str] = mapped_column(String(32), default="-8%")
    pitch: Mapped[str] = mapped_column(String(32), default="-3Hz")
    volume: Mapped[str] = mapped_column(String(32), default="+0%")
    tts_engine: Mapped[str] = mapped_column(String(64), default="edge_tts")
    audio_path: Mapped[Optional[str]] = mapped_column(String(600))
    drive_audio_file_id: Mapped[Optional[str]] = mapped_column(String(128))
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    loudness_lufs: Mapped[Optional[float]] = mapped_column(Float)
    ffprobe_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    book: Mapped["Book"] = relationship(back_populates="podcasts")
    segments: Mapped[List["AudioSegment"]] = relationship(back_populates="podcast", cascade="all, delete-orphan")


class AudioSegment(Base):
    __tablename__ = "audio_segments"
    __table_args__ = (
        UniqueConstraint("podcast_id", "segment_index", name="uq_audio_segments_pod_idx"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    podcast_id: Mapped[str] = mapped_column(ForeignKey("podcasts.id", ondelete="CASCADE"), index=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chapter_index: Mapped[Optional[int]] = mapped_column(Integer)
    text_chunk: Mapped[str] = mapped_column(Text, nullable=False)
    segment_type: Mapped[str] = mapped_column(String(32), default="paragraph")
    file_path: Mapped[Optional[str]] = mapped_column(String(600))
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    voice: Mapped[str] = mapped_column(String(128), nullable=False)
    tts_engine: Mapped[str] = mapped_column(String(64), default="edge_tts")
    status: Mapped[str] = mapped_column(String(32), default="PENDING")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    podcast: Mapped["Podcast"] = relationship(back_populates="segments")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATE_SQL_LIST})", name="ck_processing_jobs_status"),
        Index("idx_processing_jobs_status", "status", "paused"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    job_type: Mapped[str] = mapped_column(String(64), default="full_pipeline")
    status: Mapped[str] = mapped_column(String(32), default=PipelineState.DISCOVERED.value)
    current_stage: Mapped[str] = mapped_column(String(64), default=PipelineState.DISCOVERED.value)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    lease_owner: Mapped[Optional[str]] = mapped_column(String(128))
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    checkpoint_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    book: Mapped["Book"] = relationship(back_populates="jobs")
    logs: Mapped[List["JobLog"]] = relationship(back_populates="job", cascade="all, delete-orphan")


class JobLog(Base):
    __tablename__ = "job_logs"
    __table_args__ = (Index("idx_job_logs_created", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[Optional[str]] = mapped_column(ForeignKey("processing_jobs.id", ondelete="CASCADE"), index=True)
    book_id: Mapped[Optional[str]] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(String(16), default="INFO")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    api_calls: Mapped[int] = mapped_column(Integer, default=0)
    ocr_pages: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    job: Mapped[Optional["ProcessingJob"]] = relationship(back_populates="logs")


class UserNote(Base):
    __tablename__ = "user_notes"
    __table_args__ = (Index("idx_user_notes_book_user", "book_id", "user_id"),)

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(String(128), default="local_owner")
    tab_name: Mapped[str] = mapped_column(String(64), default="notes")
    note_title: Mapped[str] = mapped_column(String(300), default="")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    highlight_quote: Mapped[Optional[str]] = mapped_column(Text, default="")
    page_ref: Mapped[Optional[str]] = mapped_column(String(64), default="")
    checklist_progress_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class LearningProgress(Base):
    __tablename__ = "learning_progress"
    __table_args__ = (
        UniqueConstraint("book_id", "user_id", name="uq_learning_progress_book_user"),
    )

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    book_id: Mapped[str] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(String(128), default="local_owner")
    podcast_id: Mapped[Optional[str]] = mapped_column(String(128))
    last_chapter_index: Mapped[int] = mapped_column(Integer, default=1)
    position_sec: Mapped[float] = mapped_column(Float, default=0.0)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    playback_speed: Mapped[float] = mapped_column(Float, default=1.0)
    status: Mapped[str] = mapped_column(String(32), default="unread")
    checklist_21_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    value_type: Mapped[str] = mapped_column(String(32), default="string")
    description: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
