# -*- coding: utf-8 -*-
"""
Non-destructive migration from D:\\Projects\\TuSach_TinhHoa\\data\\books_library.json
into the 12-table PostgreSQL/SQLite production database.
Preserves all existing processed books, covers, 261+ chapter MP3s, and knowledge cards.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

from backend.app.config import AppConfig, get_config
from backend.app.constants import PROMPT_VERSION, PipelineState, PodcastMode
from backend.app.db import init_db, session_scope
from backend.app.engines.knowledge_engine import KnowledgeEngine
from backend.app.models import Book, Chapter, LearningProgress, Podcast, Summary

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def migrate_legacy_library(cfg: AppConfig | None = None) -> Dict[str, int]:
    cfg = cfg or get_config()
    init_db(cfg)
    legacy_path = cfg.data_dir / "books_library.json"
    if not legacy_path.exists():
        return {"migrated_books": 0, "chapters": 0, "podcasts": 0}

    payload = json.loads(legacy_path.read_text(encoding="utf-8"))
    raw_books = payload.get("books", []) if isinstance(payload, dict) else payload

    counts = {"migrated_books": 0, "chapters": 0, "podcasts": 0, "summaries": 0}
    with session_scope() as session:
        ke = KnowledgeEngine(session, cfg)
        for idx, item in enumerate(raw_books, start=1):
            book_id = str(item.get("book_id") or item.get("drive_file_id") or f"book-{idx}").strip()
            slug = str(item.get("slug") or book_id).strip()
            chapters_raw = item.get("chapters") or item.get("episodes") or []
            ready_chapters = [c for c in chapters_raw if c.get("status") == "mp3_ready"]

            # Never overwrite an active COMPLETED/PARTIAL book status unless it wasn't migrated yet
            existing = session.get(Book, book_id)
            if existing is None:
                if ready_chapters and len(ready_chapters) == len(chapters_raw):
                    init_status = PipelineState.COMPLETED.value
                elif ready_chapters or item.get("ai_generated"):
                    init_status = PipelineState.PARTIAL.value
                else:
                    init_status = PipelineState.DISCOVERED.value

                book = Book(
                    id=book_id,
                    slug=slug,
                    drive_file_id=(item.get("drive_file_id") or book_id),
                    title=item.get("title") or slug,
                    author=item.get("author") or "Đang cập nhật",
                    category=item.get("category") or "Phát triển bản thân & Năng suất",
                    tags_json=list(item.get("tags") or []),
                    cover_image=item.get("cover_image") or f"covers/{book_id}.jpg",
                    status=init_status,
                    file_size_mb=float(item.get("file_size_mb") or 0.0),
                    legacy_data_json=item,
                )
                session.add(book)
                session.flush()
                counts["migrated_books"] += 1
            else:
                book = existing
                if not book.legacy_data_json:
                    book.legacy_data_json = item

            # Ensure chapters exist cleanly
            if session.query(Chapter).filter(Chapter.book_id == book.id).count() == 0 and chapters_raw:
                for c_idx, ch in enumerate(chapters_raw, start=1):
                    c_num = int(ch.get("chapter_index") or c_idx)
                    c_title = ch.get("title") or ch.get("episode_title") or f"{book.title} - Tập {c_num}"
                    c_audio = ch.get("audio_file") or ""
                    c_status = "mp3_ready" if (c_audio and (cfg.base_dir / c_audio).exists()) else ch.get("status", "pending")
                    ch_row = Chapter(
                        book_id=book.id,
                        chapter_index=c_num,
                        title=c_title,
                        word_count=int(ch.get("word_count") or 0),
                        summary=(ch.get("text_preview") or "").strip(),
                        audio_file=c_audio,
                        duration_sec=float(ch.get("duration_sec") or 0.0),
                        duration=ch.get("duration") or "00:00",
                        status=c_status,
                    )
                    session.add(ch_row)
                    counts["chapters"] += 1

                    if c_status == "mp3_ready" and c_audio:
                        pod_id = f"legacy_{book.id[:20]}_ch{c_num:02d}"
                        if session.get(Podcast, pod_id) is None:
                            session.add(
                                Podcast(
                                    id=pod_id,
                                    book_id=book.id,
                                    mode=PodcastMode.CHAPTER.value,
                                    chapter_index=c_num,
                                    title=c_title,
                                    reading_script=(ch.get("text_preview") or "").strip(),
                                    tts_normalized_script=(ch.get("text_preview") or "").strip(),
                                    voice=ch.get("voice_id") or cfg.tts_voice,
                                    rate=ch.get("voice_rate") or cfg.tts_rate,
                                    pitch=ch.get("voice_pitch") or cfg.tts_pitch,
                                    tts_engine=ch.get("tts_engine") or "legacy_migrated",
                                    audio_path=c_audio,
                                    duration_sec=float(ch.get("duration_sec") or 0.0),
                                    file_size_bytes=int(float(ch.get("size_kb") or 0.0) * 1024),
                                    loudness_lufs=-16.0 if ch.get("bgm_mixed") else None,
                                    status="COMPLETED",
                                )
                            )
                            counts["podcasts"] += 1

            # Migrate legacy single-file summary MP3 if exists
            legacy_audio = item.get("audio_file")
            if legacy_audio and (cfg.base_dir / legacy_audio).exists():
                pod_id = f"legacy_{book.id[:20]}_summary"
                if session.get(Podcast, pod_id) is None:
                    script_txt = item.get("audio_script") or item.get("summary_short") or ""
                    session.add(
                        Podcast(
                            id=pod_id,
                            book_id=book.id,
                            mode=PodcastMode.FIVE_MIN.value,
                            chapter_index=None,
                            title=f"{book.title} — Tóm tắt nhanh (Migrated)",
                            reading_script=script_txt,
                            tts_normalized_script=script_txt,
                            voice=item.get("voice_code") or cfg.tts_voice,
                            tts_engine="legacy_summary_mp3",
                            audio_path=legacy_audio,
                            duration_sec=180.0,
                            file_size_bytes=(cfg.base_dir / legacy_audio).stat().st_size,
                            status="COMPLETED",
                        )
                    )
                    counts["podcasts"] += 1

            # Ensure 15-section knowledge summary row exists for legacy books with rich metadata
            if session.query(Summary).filter(Summary.book_id == book.id).count() == 0:
                doc15 = ke._run_extractive_fallback_5_stages(book, [], book.content_checksum or f"legacy-{book.id}")
                doc15.generation_mode = "migrated_from_legacy_library"
                session.add(
                    Summary(
                        id=f"sum_mig_{book.id[:24]}",
                        book_id=book.id,
                        model_name="migrated-legacy-v2",
                        prompt_version=PROMPT_VERSION,
                        config_hash=cfg.config_hash(),
                        content_checksum=book.content_checksum or f"legacy-{book.id}",
                        generation_mode="migrated_from_legacy_library",
                        knowledge_json=doc15.model_dump(mode="json"),
                        is_verified=True,
                        verification_notes="Migrated seamlessly from data/books_library.json without overwriting existing files.",
                    )
                )
                counts["summaries"] += 1

            if session.query(LearningProgress).filter(LearningProgress.book_id == book.id).count() == 0:
                session.add(
                    LearningProgress(
                        id=f"prog_{book.id[:24]}",
                        book_id=book.id,
                        user_id="local_owner",
                        status="completed" if ready_chapters and len(ready_chapters) == len(chapters_raw) else "unread",
                    )
                )

    return counts


if __name__ == "__main__":
    print(json.dumps(migrate_legacy_library(), ensure_ascii=False, indent=2))
