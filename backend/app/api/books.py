# -*- coding: utf-8 -*-
"""API routes for Dashboard 8 KPIs, Book Library, 8-Tab Book Details, Notes, Progress & Podcasts."""

from __future__ import annotations

import re
import unicodedata
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.auth import issue_stream_token
from backend.app.config import get_config
from backend.app.constants import (
    ACTIVE_PROCESSING_STATES,
    CATEGORIES,
    PODCAST_MODE_META,
    PipelineState,
    PodcastMode,
)
from backend.app.db import get_db, get_session_factory
from backend.app.engines.cost_guard import CostGuard
from backend.app.engines.knowledge_engine import KnowledgeEngine
from backend.app.engines.podcast_writer import PodcastWriter
from backend.app.engines.tts_engine import NeuralTTSEngine
from backend.app.models import (
    Book,
    Chapter,
    LearningProgress,
    Podcast,
    ProcessingJob,
    Summary,
    UserNote,
)
from backend.app.workers.pipeline_runner import PipelineRunner

router = APIRouter(prefix="/api", tags=["library"])


def _strip_accents(s: str) -> str:
    txt = unicodedata.normalize("NFC", s or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", txt)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _book_summary_card(book: Book, progress_status: str = "unread", pod_count: int = 0, total_dur: float = 0.0) -> Dict[str, Any]:
    # Never expose raw private Google Drive download/view links
    return {
        "id": book.id,
        "slug": book.slug,
        "title": book.title,
        "author": book.author,
        "category": book.category,
        "tags": book.tags_json or [],
        "cover_url": f"/api/books/{book.id}/cover",
        "page_count": book.page_count,
        "status": book.status,
        "needs_manual_review": book.needs_manual_review,
        "full_book_read": book.full_book_read,
        "has_private_source": bool(book.drive_file_id),
        "learning_status": progress_status,
        "podcasts_count": pod_count,
        "total_audio_duration_sec": round(total_dur, 2),
        "error_message": book.error_message,
        "updated_at": book.updated_at.isoformat() if book.updated_at else None,
    }


@router.get("/dashboard/kpis")
def get_dashboard_kpis(db: Session = Depends(get_db)) -> Dict[str, Any]:
    total_books = int(db.query(func.count(Book.id)).scalar() or 0)
    books_read = int(
        db.query(func.count(LearningProgress.id)).filter(LearningProgress.status == "completed").scalar() or 0
    )
    # Include books marked full_book_read or COMPLETED
    completed_books = int(db.query(func.count(Book.id)).filter(Book.status == PipelineState.COMPLETED.value).scalar() or 0)
    effective_read = max(books_read, completed_books)

    books_processing = int(
        db.query(func.count(Book.id)).filter(Book.status.in_(list(ACTIVE_PROCESSING_STATES))).scalar() or 0
    )
    books_failed = int(
        db.query(func.count(Book.id)).filter(Book.status == PipelineState.FAILED.value).scalar() or 0
    )
    books_partial = int(
        db.query(func.count(Book.id)).filter(Book.status == PipelineState.PARTIAL.value).scalar() or 0
    )

    audiobooks_ready = int(
        db.query(func.count(func.distinct(Podcast.book_id)))
        .filter(Podcast.status == "COMPLETED", Podcast.audio_path.is_not(None))
        .scalar()
        or 0
    )
    total_audio_sec = float(
        db.query(func.coalesce(func.sum(Podcast.duration_sec), 0.0))
        .filter(Podcast.status == "COMPLETED")
        .scalar()
        or 0.0
    )

    cost_guard = CostGuard(db)
    spend = cost_guard.get_spend_summary()

    # Weighted progress across COMPLETED (1.0) and PARTIAL (0.5)
    progress_pct = round(((completed_books + 0.5 * books_partial) / max(1, total_books)) * 100.0, 1)

    status_rows = db.query(Book.status, func.count(Book.id)).group_by(Book.status).all()
    status_breakdown = {st: int(cnt) for st, cnt in status_rows}

    return {
        "kpis": {
            "total_books": total_books,
            "books_read": effective_read,
            "books_processing": books_processing,
            "books_failed": books_failed,
            "audiobooks_ready": audiobooks_ready,
            "total_audio_duration_sec": round(total_audio_sec, 1),
            "estimated_api_cost_usd": spend["all_time"]["cost_usd"],
            "overall_progress_pct": progress_pct,
        },
        "status_breakdown": status_breakdown,
        "categories": CATEGORIES,
        "cost_guard": spend,
        "podcast_modes": PODCAST_MODE_META,
    }


@router.get("/books")
def list_books(
    q: str = Query(default="", description="Tìm theo tên sách, tác giả, chủ đề hoặc từ khóa"),
    category: str = Query(default=""),
    status: str = Query(default=""),
    has_audio: Optional[bool] = Query(default=None),
    needs_review: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=100),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    books = list(db.execute(select(Book).order_by(Book.updated_at.desc(), Book.title.asc())).scalars().all())

    # Pre-aggregate podcast stats and progress per book cleanly
    pod_stats_rows = (
        db.query(
            Podcast.book_id,
            func.count(Podcast.id),
            func.coalesce(func.sum(Podcast.duration_sec), 0.0),
        )
        .filter(Podcast.status == "COMPLETED", Podcast.audio_path.is_not(None))
        .group_by(Podcast.book_id)
        .all()
    )
    pod_stats = {bid: (int(cnt), float(dur)) for bid, cnt, dur in pod_stats_rows}

    prog_rows = (
        db.query(LearningProgress.book_id, LearningProgress.status)
        .filter(LearningProgress.user_id == "local_owner")
        .all()
    )
    prog_map = {bid: st for bid, st in prog_rows}

    q_norm = _strip_accents(q.strip())
    filtered: List[Dict[str, Any]] = []
    for b in books:
        if category and b.category != category:
            continue
        if status and b.status != status:
            continue
        if needs_review is not None and bool(b.needs_manual_review) != needs_review:
            continue
        cnt, dur = pod_stats.get(b.id, (0, 0.0))
        if has_audio is True and cnt == 0:
            continue
        if has_audio is False and cnt > 0:
            continue
        if q_norm:
            hay = _strip_accents(f"{b.title} {b.author} {b.category} {' '.join(b.tags_json or [])}")
            if q_norm not in hay:
                continue
        filtered.append(_book_summary_card(b, progress_status=prog_map.get(b.id, "unread"), pod_count=cnt, total_dur=dur))

    total = len(filtered)
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": filtered[start:end],
    }


@router.get("/books/{book_id}")
def get_book_detail(book_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy cuốn sách.")

    chapters = list(
        db.query(Chapter).filter(Chapter.book_id == book.id).order_by(Chapter.chapter_index.asc()).all()
    )
    summary = (
        db.query(Summary).filter(Summary.book_id == book.id).order_by(Summary.created_at.desc()).first()
    )
    podcasts = list(
        db.query(Podcast).filter(Podcast.book_id == book.id).order_by(Podcast.mode.asc(), Podcast.chapter_index.asc()).all()
    )
    notes = list(
        db.query(UserNote).filter(UserNote.book_id == book.id).order_by(UserNote.created_at.desc()).all()
    )
    progress = (
        db.query(LearningProgress)
        .filter(LearningProgress.book_id == book.id, LearningProgress.user_id == "local_owner")
        .first()
    )
    jobs = list(
        db.query(ProcessingJob).filter(ProcessingJob.book_id == book.id).order_by(ProcessingJob.created_at.desc()).limit(5).all()
    )

    pod_payloads = []
    total_dur = 0.0
    for p in podcasts:
        if p.status == "COMPLETED":
            total_dur += float(p.duration_sec or 0.0)
        tok = issue_stream_token(p.id, user_id="local_owner")
        pod_payloads.append(
            {
                "id": p.id,
                "mode": p.mode,
                "chapter_index": p.chapter_index,
                "title": p.title,
                "reading_script": p.reading_script,
                "tts_normalized_script": p.tts_normalized_script,
                "voice": p.voice,
                "rate": p.rate,
                "pitch": p.pitch,
                "tts_engine": p.tts_engine,
                "duration_sec": p.duration_sec,
                "file_size_bytes": p.file_size_bytes,
                "loudness_lufs": p.loudness_lufs,
                "status": p.status,
                "has_audio": bool(p.audio_path and p.status == "COMPLETED"),
                "stream_url": f"/api/audio/{p.id}/stream?stream_token={tok}" if p.audio_path else None,
                "download_url": f"/api/audio/{p.id}/stream?download=1&stream_token={tok}" if p.audio_path else None,
            }
        )

    return {
        "book": {
            **_book_summary_card(
                book,
                progress_status=(progress.status if progress else "unread"),
                pod_count=sum(1 for x in pod_payloads if x["has_audio"]),
                total_dur=total_dur,
            ),
            "toc": book.toc_json or [],
            "coverage_report": book.coverage_report_json or {},
            "content_checksum": book.content_checksum,
        },
        "knowledge": summary.knowledge_json if summary else None,
        "summary_meta": (
            {
                "model_name": summary.model_name,
                "prompt_version": summary.prompt_version,
                "generation_mode": summary.generation_mode,
                "cost_usd": summary.cost_usd,
                "is_verified": summary.is_verified,
            }
            if summary
            else None
        ),
        "chapters": [
            {
                "chapter_index": c.chapter_index,
                "title": c.title,
                "start_page": c.start_page,
                "end_page": c.end_page,
                "word_count": c.word_count,
                "summary": c.summary,
                "key_points": c.key_points_json or [],
                "quotes": c.quotes_json or [],
                "duration": c.duration,
                "duration_sec": c.duration_sec,
                "status": c.status,
            }
            for c in chapters
        ],
        "podcasts": pod_payloads,
        "notes": [
            {
                "id": n.id,
                "tab_name": n.tab_name,
                "note_title": n.note_title,
                "content": n.content,
                "highlight_quote": n.highlight_quote,
                "page_ref": n.page_ref,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notes
        ],
        "learning_progress": (
            {
                "podcast_id": progress.podcast_id,
                "last_chapter_index": progress.last_chapter_index,
                "position_sec": progress.position_sec,
                "duration_sec": progress.duration_sec,
                "playback_speed": progress.playback_speed,
                "status": progress.status,
                "checklist_21": progress.checklist_21_json or {},
            }
            if progress
            else {
                "podcast_id": None,
                "last_chapter_index": 1,
                "position_sec": 0.0,
                "duration_sec": 0.0,
                "playback_speed": 1.0,
                "status": "unread",
                "checklist_21": {},
            }
        ),
        "jobs": [
            {
                "id": j.id,
                "status": j.status,
                "current_stage": j.current_stage,
                "paused": j.paused,
                "retry_count": j.retry_count,
                "error_message": j.error_message,
                "updated_at": j.updated_at.isoformat() if j.updated_at else None,
            }
            for j in jobs
        ],
    }


@router.get("/books/{book_id}/cover")
def get_book_cover(book_id: str, db: Session = Depends(get_db)):
    cfg = get_config()
    book = db.get(Book, book_id)
    if book and book.cover_image:
        p = cfg.base_dir / book.cover_image
        if p.exists() and p.is_file():
            return FileResponse(str(p), media_type="image/jpeg")

    cand = cfg.covers_dir / f"{book_id}.jpg"
    if cand.exists():
        return FileResponse(str(cand), media_type="image/jpeg")

    title = (book.title if book else "Tủ Sách Tinh Hoa")[:42]
    safe_title = re.sub(r"[<>&\"']", "", title)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="460" viewBox="0 0 320 460">'
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#064E3B"/><stop offset="100%" stop-color="#047857"/></linearGradient></defs>'
        '<rect width="320" height="460" rx="14" fill="url(#g)"/>'
        '<rect x="18" y="18" width="284" height="424" rx="10" fill="none" stroke="#FDE68A" stroke-opacity="0.45" stroke-width="2"/>'
        f'<text x="160" y="210" fill="#FAF8F5" font-size="18" font-family="sans-serif" font-weight="bold" text-anchor="middle">{safe_title}</text>'
        '<text x="160" y="255" fill="#FDE68A" font-size="12" font-family="sans-serif" text-anchor="middle">TỦ SÁCH TINH HOA</text>'
        '</svg>'
    )
    return Response(content=svg, media_type="image/svg+xml")


class ProcessBookRequest(BaseModel):
    mode: str = PodcastMode.TWENTY_MIN.value
    chapter_index: Optional[int] = None
    run_async: bool = True


def _run_job_background(job_id: str) -> None:
    factory = get_session_factory()
    with factory() as s:
        from backend.app.models import ProcessingJob

        j = s.get(ProcessingJob, job_id)
        if j:
            PipelineRunner(s).run_job(j)


@router.post("/books/{book_id}/process")
def enqueue_and_process_book(
    book_id: str,
    body: ProcessBookRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    runner = PipelineRunner(db)
    job = runner.enqueue_job(book_id, mode=body.mode, chapter_index=body.chapter_index)
    if body.run_async:
        background_tasks.add_task(_run_job_background, job.id)
    else:
        job = runner.run_job(job)
    return {"job_id": job.id, "book_id": book_id, "status": job.status, "mode": body.mode}


class PodcastGenerateRequest(BaseModel):
    mode: str = PodcastMode.TWENTY_MIN.value
    chapter_index: Optional[int] = None
    synthesize_audio: bool = True


@router.post("/books/{book_id}/podcasts/generate")
def generate_podcast(
    book_id: str,
    body: PodcastGenerateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Không tìm thấy sách.")
    if body.mode not in PODCAST_MODE_META:
        raise HTTPException(status_code=400, detail="Chế độ podcast không hợp lệ.")

    cfg = get_config()
    cost_guard = CostGuard(db, cfg)
    summary = db.query(Summary).filter(Summary.book_id == book.id).order_by(Summary.created_at.desc()).first()
    if summary:
        from backend.app.schemas.knowledge import KnowledgeDocument15

        doc15 = KnowledgeDocument15.model_validate(summary.knowledge_json)
    else:
        ke = KnowledgeEngine(db, cfg)
        _, doc15, _ = ke.generate_for_book(book, [])

    ch = None
    if body.chapter_index:
        ch = db.query(Chapter).filter(Chapter.book_id == book.id, Chapter.chapter_index == body.chapter_index).first()

    writer = PodcastWriter(cost_guard, cfg)
    gen = writer.write_script(book, doc15, mode=body.mode, chapter=ch)

    pod_id = f"pod_{book.id[:20]}_{body.mode}_{body.chapter_index or 0}"
    pod = db.get(Podcast, pod_id)
    if pod is None:
        pod = Podcast(
            id=pod_id,
            book_id=book.id,
            mode=body.mode,
            chapter_index=body.chapter_index,
            title=gen.title,
            reading_script=gen.reading_script,
            tts_normalized_script=gen.tts_normalized_script,
            voice=cfg.tts_voice,
            rate=cfg.tts_rate,
            pitch=cfg.tts_pitch,
            volume=cfg.tts_volume,
            status="SCRIPT_READY",
        )
        db.add(pod)
    else:
        pod.title = gen.title
        pod.reading_script = gen.reading_script
        pod.tts_normalized_script = gen.tts_normalized_script
    db.commit()

    if body.synthesize_audio:
        tts = NeuralTTSEngine(db, cfg)
        tts.synthesize_podcast(pod)

    tok = issue_stream_token(pod.id, user_id="local_owner")
    return {
        "podcast_id": pod.id,
        "mode": pod.mode,
        "title": pod.title,
        "status": pod.status,
        "duration_sec": pod.duration_sec,
        "voice": pod.voice,
        "stream_url": f"/api/audio/{pod.id}/stream?stream_token={tok}" if pod.audio_path else None,
        "reading_script": pod.reading_script,
        "tts_normalized_script": pod.tts_normalized_script,
    }


@router.post("/books/{book_id}/podcasts/preview")
def generate_podcast_preview(
    book_id: str,
    mode: str = Query(default=PodcastMode.TWENTY_MIN.value),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Không tìm thấy sách.")
    cfg = get_config()
    pod = db.query(Podcast).filter(Podcast.book_id == book.id, Podcast.mode == mode).first()
    if pod is None:
        res = generate_podcast(
            book_id,
            PodcastGenerateRequest(mode=mode, synthesize_audio=False),
            db=db,
        )
        pod = db.get(Podcast, res["podcast_id"])
    assert pod is not None
    tts = NeuralTTSEngine(db, cfg)
    clip_path, info = tts.generate_preview_30s(pod, max_seconds=30)
    tok = issue_stream_token(pod.id, user_id="local_owner")
    return {
        "podcast_id": pod.id,
        "preview_url": f"/api/audio/preview/{pod.id}?stream_token={tok}",
        "duration_sec": info["duration_sec"],
        "voice": cfg.tts_voice,
        "file_name": clip_path.name,
    }


class NoteCreateRequest(BaseModel):
    note_title: str = ""
    content: str = Field(min_length=1)
    tab_name: str = "notes"
    highlight_quote: str = ""
    page_ref: str = ""


@router.get("/books/{book_id}/notes")
def list_book_notes(book_id: str, db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    rows = db.query(UserNote).filter(UserNote.book_id == book_id).order_by(UserNote.created_at.desc()).all()
    return [
        {
            "id": n.id,
            "tab_name": n.tab_name,
            "note_title": n.note_title,
            "content": n.content,
            "highlight_quote": n.highlight_quote,
            "page_ref": n.page_ref,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.post("/books/{book_id}/notes")
def create_book_note(book_id: str, body: NoteCreateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    if db.get(Book, book_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sách.")
    note = UserNote(
        id=f"note_{uuid.uuid4().hex[:14]}",
        book_id=book_id,
        tab_name=body.tab_name,
        note_title=body.note_title,
        content=body.content,
        highlight_quote=body.highlight_quote,
        page_ref=body.page_ref,
    )
    db.add(note)
    db.commit()
    return {
        "id": note.id,
        "note_title": note.note_title,
        "content": note.content,
        "highlight_quote": note.highlight_quote,
        "page_ref": note.page_ref,
        "created_at": note.created_at.isoformat() if note.created_at else None,
    }


@router.delete("/books/{book_id}/notes/{note_id}")
def delete_book_note(book_id: str, note_id: str, db: Session = Depends(get_db)) -> Dict[str, bool]:
    row = db.query(UserNote).filter(UserNote.id == note_id, UserNote.book_id == book_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy ghi chú.")
    db.delete(row)
    db.commit()
    return {"deleted": True}


class ProgressUpdateRequest(BaseModel):
    podcast_id: Optional[str] = None
    last_chapter_index: Optional[int] = None
    position_sec: Optional[float] = None
    duration_sec: Optional[float] = None
    playback_speed: Optional[float] = None
    status: Optional[str] = None
    checklist_21: Optional[Dict[str, bool]] = None


@router.put("/books/{book_id}/progress")
def update_learning_progress(book_id: str, body: ProgressUpdateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    if db.get(Book, book_id) is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy sách.")
    prog = (
        db.query(LearningProgress)
        .filter(LearningProgress.book_id == book_id, LearningProgress.user_id == "local_owner")
        .first()
    )
    if prog is None:
        prog = LearningProgress(id=f"prog_{book_id[:24]}", book_id=book_id, user_id="local_owner")
        db.add(prog)

    if body.podcast_id is not None:
        prog.podcast_id = body.podcast_id
    if body.last_chapter_index is not None:
        prog.last_chapter_index = body.last_chapter_index
    if body.position_sec is not None:
        prog.position_sec = body.position_sec
    if body.duration_sec is not None:
        prog.duration_sec = body.duration_sec
    if body.playback_speed is not None:
        prog.playback_speed = body.playback_speed
    if body.status is not None:
        prog.status = body.status
    if body.checklist_21 is not None:
        prog.checklist_21_json = body.checklist_21
    db.commit()
    return {
        "book_id": book_id,
        "podcast_id": prog.podcast_id,
        "last_chapter_index": prog.last_chapter_index,
        "position_sec": prog.position_sec,
        "playback_speed": prog.playback_speed,
        "status": prog.status,
        "checklist_21": prog.checklist_21_json or {},
    }
