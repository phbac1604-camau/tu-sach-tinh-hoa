# -*- coding: utf-8 -*-
"""
14-State Processing Queue & Checkpointed Pipeline Runner:
- Supports states: DISCOVERED, QUEUED, DOWNLOADING, OCR_PROCESSING, ANALYZING, SUMMARIZING,
  VERIFYING, SCRIPT_WRITING, TTS_PROCESSING, AUDIO_MERGING, UPLOADING, COMPLETED, PARTIAL, FAILED
- Idempotency keys + atomic Job Leases (preventing duplicate runs)
- Resumes cleanly from last completed stage or audio segment
- Pause, Resume, Retry & Private Google Drive audio backup (never public!)
"""

from __future__ import annotations

import hashlib
import os
import sys
import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from backend.app.config import AppConfig, get_config
from backend.app.constants import PROMPT_VERSION, PipelineState, PodcastMode
from backend.app.engines.cost_guard import BudgetExceededError, CostGuard
from backend.app.engines.knowledge_engine import KnowledgeEngine
from backend.app.engines.pdf_reader import PdfIntelligentReader
from backend.app.engines.podcast_writer import PodcastWriter
from backend.app.engines.tts_engine import NeuralTTSEngine
from backend.app.models import Book, BookChunk, BookPage, Chapter, JobLog, Podcast, ProcessingJob, Summary
from backend.app.schemas.knowledge import KnowledgeDocument15


def _ensure_legacy_reader():
    scripts_dir = str(Path(__file__).resolve().parents[3] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import pdf_deep_reader  # type: ignore

    return pdf_deep_reader


class PipelineRunner:
    """Orchestrates end-to-end 14-state processing with checkpoints, leases, and CostGuard."""

    def __init__(
        self,
        session: Session,
        cfg: Optional[AppConfig] = None,
        worker_id: Optional[str] = None,
    ) -> None:
        self.session = session
        self.cfg = cfg or get_config()
        self.worker_id = worker_id or f"worker-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.cost_guard = CostGuard(session, self.cfg)
        self.pdf_reader = PdfIntelligentReader(self.cfg)
        self.knowledge_engine = KnowledgeEngine(session, self.cfg)
        self.podcast_writer = PodcastWriter(self.cost_guard, self.cfg)
        self.tts_engine = NeuralTTSEngine(session, self.cfg)

    def make_idempotency_key(self, book_id: str, mode: str, chapter_index: Optional[int] = None) -> str:
        raw = f"{book_id}:{mode}:{chapter_index or 0}:{PROMPT_VERSION}:{self.cfg.tts_voice}:{self.cfg.config_hash()}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:48]

    def enqueue_job(
        self,
        book_id: str,
        *,
        mode: str = PodcastMode.TWENTY_MIN.value,
        chapter_index: Optional[int] = None,
        job_type: str = "full_pipeline",
        force_new: bool = False,
    ) -> ProcessingJob:
        book = self.session.get(Book, book_id)
        if book is None:
            raise ValueError(f"Không tìm thấy sách {book_id}")

        self.cost_guard.assert_within_budget()

        idem_key = self.make_idempotency_key(book_id, mode, chapter_index)
        existing = self.session.execute(
            select(ProcessingJob).where(ProcessingJob.idempotency_key == idem_key)
        ).scalars().first()
        if existing is not None and not force_new:
            if existing.status in {PipelineState.FAILED.value, PipelineState.DISCOVERED.value}:
                existing.status = PipelineState.QUEUED.value
                existing.paused = False
                existing.error_message = None
                self.session.commit()
            return existing

        if force_new:
            idem_key = f"{idem_key}-{uuid.uuid4().hex[:8]}"

        job = ProcessingJob(
            id=f"job_{uuid.uuid4().hex[:16]}",
            book_id=book_id,
            job_type=job_type,
            status=PipelineState.QUEUED.value,
            current_stage=PipelineState.QUEUED.value,
            idempotency_key=idem_key,
            checkpoint_json={
                "mode": mode,
                "chapter_index": chapter_index,
                "completed_stages": [],
            },
        )
        self.session.add(job)
        if book.status == PipelineState.DISCOVERED.value:
            book.status = PipelineState.QUEUED.value
        self.cost_guard.record_usage(
            job_id=job.id,
            book_id=book_id,
            stage=PipelineState.QUEUED.value,
            message=f"Xếp hàng xử lý '{book.title}' (mode={mode})",
        )
        self.session.commit()
        return job

    def acquire_lease(self, job: ProcessingJob, lease_seconds: int = 900) -> bool:
        now = datetime.now(timezone.utc)
        exp = job.lease_expires_at
        if exp is not None and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if job.paused:
            return False
        if job.lease_owner and job.lease_owner != self.worker_id and exp and exp > now:
            return False
        job.lease_owner = self.worker_id
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        if job.started_at is None:
            job.started_at = now
        self.session.commit()
        return True

    def release_lease(self, job: ProcessingJob) -> None:
        if job.lease_owner == self.worker_id:
            job.lease_owner = None
            job.lease_expires_at = None
            self.session.commit()

    def _transition(
        self,
        job: ProcessingJob,
        book: Book,
        state: PipelineState,
        message: str,
        *,
        mark_stage_done: Optional[str] = None,
    ) -> None:
        cp = dict(job.checkpoint_json or {})
        done = list(cp.get("completed_stages") or [])
        if mark_stage_done and mark_stage_done not in done:
            done.append(mark_stage_done)
        cp["completed_stages"] = done
        job.checkpoint_json = cp
        job.status = state.value
        job.current_stage = state.value
        book.status = state.value
        self.cost_guard.record_usage(
            job_id=job.id,
            book_id=book.id,
            stage=state.value,
            message=message,
        )
        self.session.commit()

    def pause_job(self, job_id: str) -> ProcessingJob:
        job = self.session.get(ProcessingJob, job_id)
        if not job:
            raise ValueError(f"Không tìm thấy job {job_id}")
        job.paused = True
        job.lease_owner = None
        job.lease_expires_at = None
        self.cost_guard.record_usage(
            job_id=job.id,
            book_id=job.book_id,
            stage=job.current_stage,
            level="WARNING",
            message="Đã tạm dừng job theo yêu cầu API/Người dùng.",
        )
        self.session.commit()
        return job

    def resume_job(self, job_id: str) -> ProcessingJob:
        job = self.session.get(ProcessingJob, job_id)
        if not job:
            raise ValueError(f"Không tìm thấy job {job_id}")
        job.paused = False
        if job.status in {PipelineState.FAILED.value, PipelineState.DISCOVERED.value}:
            job.status = PipelineState.QUEUED.value
            job.error_message = None
        self.cost_guard.record_usage(
            job_id=job.id,
            book_id=job.book_id,
            stage=job.status,
            message="Khôi phục tiếp tục chạy job từ checkpoint gần nhất.",
        )
        self.session.commit()
        return job

    def retry_job(self, job_id: str) -> ProcessingJob:
        job = self.session.get(ProcessingJob, job_id)
        if not job:
            raise ValueError(f"Không tìm thấy job {job_id}")
        job.paused = False
        job.retry_count = 0
        job.error_message = None
        job.lease_owner = None
        job.lease_expires_at = None
        job.status = PipelineState.QUEUED.value
        self.cost_guard.record_usage(
            job_id=job.id,
            book_id=job.book_id,
            stage=PipelineState.QUEUED.value,
            message="Đưa job vào hàng đợi thử lại từ checkpoint chưa hoàn thành.",
        )
        self.session.commit()
        return job

    def _upload_audio_private_drive(self, local_mp3: Path, book: Book) -> Optional[str]:
        """Upload finished MP3 strictly to private Google Drive folder (NEVER shared publicly)."""
        creds_path = self.cfg.base_dir / self.cfg.google_drive_credentials_json
        token_path = self.cfg.base_dir / "token.json"
        if not creds_path.exists() or not token_path.exists():
            return None
        try:
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaFileUpload

            creds = Credentials.from_authorized_user_file(
                str(token_path),
                ["https://www.googleapis.com/auth/drive.file"],
            )
            if not creds or not creds.valid:
                return None
            service = build("drive", "v3", credentials=creds)
            folder_q = (
                f"name='{self.cfg.drive_audio_folder_name}' and "
                f"mimeType='application/vnd.google-apps.folder' and trashed=false"
            )
            folders = service.files().list(q=folder_q, fields="files(id)").execute().get("files", [])
            if folders:
                folder_id = folders[0]["id"]
            else:
                meta = {"name": self.cfg.drive_audio_folder_name, "mimeType": "application/vnd.google-apps.folder"}
                folder_id = service.files().create(body=meta, fields="id").execute()["id"]

            media = MediaFileUpload(str(local_mp3), mimetype="audio/mpeg", resumable=True)
            file_meta = {"name": f"{book.slug}_{local_mp3.name}", "parents": [folder_id]}
            uploaded = service.files().create(body=file_meta, media_body=media, fields="id").execute()
            return uploaded.get("id")
        except Exception:
            return None

    def run_job(
        self,
        job: ProcessingJob,
        *,
        max_pdf_pages: Optional[int] = None,
        ocr_page_limit: Optional[int] = None,
        edge_fn=None,
    ) -> ProcessingJob:
        book = self.session.get(Book, job.book_id)
        if book is None:
            raise ValueError(f"Book not found: {job.book_id}")
        if not self.acquire_lease(job):
            return job

        cp = dict(job.checkpoint_json or {})
        done_stages = set(cp.get("completed_stages") or [])
        mode = cp.get("mode") or PodcastMode.TWENTY_MIN.value
        chapter_index = cp.get("chapter_index")

        try:
            self.cost_guard.assert_within_budget()

            # Stage: DOWNLOADING + OCR_PROCESSING (PDF reading)
            chunks_db = list(
                self.session.query(BookChunk).filter(BookChunk.book_id == book.id).order_by(BookChunk.chunk_index).all()
            )
            if "PDF_READING" not in done_stages or not chunks_db:
                self._transition(job, book, PipelineState.DOWNLOADING, "Đang tìm/tải file PDF nguồn (chế độ riêng tư)...")
                legacy_mod = _ensure_legacy_reader()
                book_dict = {
                    "book_id": book.id,
                    "drive_file_id": book.drive_file_id or book.id,
                    "slug": book.slug,
                    "title": book.title,
                    "file_name": (book.legacy_data_json or {}).get("file_name") or f"{book.title}.pdf",
                }
                ctx = legacy_mod.acquire_pdf_for_book(book_dict)
                with ctx as (pdf_path, source_label):
                    if pdf_path is not None:
                        self._transition(
                            job,
                            book,
                            PipelineState.OCR_PROCESSING,
                            f"Đọc cấu trúc PyMuPDF + Tesseract OCR ({source_label})...",
                        )
                        report = self.pdf_reader.read_pdf(
                            pdf_path,
                            book_id=book.id,
                            max_pages=max_pdf_pages,
                            ocr_page_limit=ocr_page_limit,
                        )
                        # Persist pages & chunks cleanly
                        self.session.query(BookPage).filter(BookPage.book_id == book.id).delete()
                        self.session.query(BookChunk).filter(BookChunk.book_id == book.id).delete()
                        for pg in report.pages:
                            self.session.add(
                                BookPage(
                                    book_id=book.id,
                                    page_number=pg.page_number,
                                    printed_page_label=pg.printed_page_label,
                                    raw_text=pg.raw_text,
                                    clean_text=pg.clean_text,
                                    ocr_used=pg.ocr_used,
                                    ocr_confidence=pg.ocr_confidence,
                                    has_table=pg.has_table,
                                    has_image=pg.has_image,
                                    tables_json=pg.tables,
                                    images_json=pg.images,
                                    chapter_heading=pg.chapter_heading,
                                    is_error=pg.is_error,
                                    needs_manual_review=pg.needs_manual_review,
                                    error_reason=pg.error_reason,
                                )
                            )
                        for ch in report.chunks:
                            self.session.add(
                                BookChunk(
                                    book_id=book.id,
                                    chunk_index=ch.chunk_index,
                                    start_page=ch.start_page,
                                    end_page=ch.end_page,
                                    chapter_title=ch.chapter_title,
                                    content=ch.content,
                                    char_count=ch.char_count,
                                    token_estimate=ch.token_estimate,
                                    checksum=ch.checksum,
                                )
                            )
                        book.page_count = report.page_count
                        book.toc_json = report.toc
                        book.coverage_report_json = report.coverage_report
                        book.needs_manual_review = report.needs_manual_review
                        book.full_book_read = report.full_book_read
                        book.content_checksum = report.content_checksum
                        if report.cover_saved_path and not book.cover_image:
                            book.cover_image = report.cover_saved_path
                        ocr_pages_count = int(report.coverage_report.get("ocr_pages", 0))
                        if ocr_pages_count > 0:
                            self.cost_guard.record_usage(
                                job_id=job.id,
                                book_id=book.id,
                                stage=PipelineState.OCR_PROCESSING.value,
                                message=f"Ghi nhận {ocr_pages_count} trang OCR tiếng Việt+Anh (vie+eng).",
                                ocr_pages=ocr_pages_count,
                            )
                        self.session.commit()
                        chunks_db = list(
                            self.session.query(BookChunk)
                            .filter(BookChunk.book_id == book.id)
                            .order_by(BookChunk.chunk_index)
                            .all()
                        )
                    else:
                        if not chunks_db and not self.session.query(Chapter).filter(Chapter.book_id == book.id).first():
                            raise FileNotFoundError(f"Không truy cập được file PDF nguồn cho '{book.title}'")

                self._transition(
                    job,
                    book,
                    PipelineState.ANALYZING,
                    "Hoàn tất đọc/kiểm tra độ bao phủ PDF.",
                    mark_stage_done="PDF_READING",
                )

            if job.paused:
                return job

            # Stages: ANALYZING -> SUMMARIZING -> VERIFYING (15-section knowledge)
            if "KNOWLEDGE_SYNTHESIS" not in done_stages:
                self._transition(job, book, PipelineState.SUMMARIZING, "Đang chạy tổng hợp phân cấp 5 giai đoạn...")
                summary_row, knowledge_doc, cache_hit = self.knowledge_engine.generate_for_book(
                    book,
                    chunks_db,
                    job_id=job.id,
                )
                # Populate Chapter rows if empty
                if self.session.query(Chapter).filter(Chapter.book_id == book.id).count() == 0:
                    for ch_sum in knowledge_doc.chapter_summaries:
                        self.session.add(
                            Chapter(
                                book_id=book.id,
                                chapter_index=ch_sum.chapter_index,
                                title=ch_sum.title,
                                word_count=len(ch_sum.summary.split()),
                                summary=ch_sum.summary,
                                key_points_json=ch_sum.key_facts,
                                quotes_json=[ch_sum.quote_with_citation] if ch_sum.quote_with_citation else [],
                                status="summarized",
                            )
                        )
                    self.session.commit()

                self._transition(
                    job,
                    book,
                    PipelineState.VERIFYING,
                    f"Kiểm duyệt Pydantic 15 mục tri thức hoàn tất (cache_hit={cache_hit}).",
                    mark_stage_done="KNOWLEDGE_SYNTHESIS",
                )
            else:
                latest_sum = (
                    self.session.query(Summary)
                    .filter(Summary.book_id == book.id)
                    .order_by(Summary.created_at.desc())
                    .first()
                )
                if latest_sum is None:
                    raise RuntimeError("Thiếu dữ liệu Summary sau checkpoint KNOWLEDGE_SYNTHESIS.")
                knowledge_doc = KnowledgeDocument15.model_validate(latest_sum.knowledge_json)

            if job.paused:
                return job

            # Stage: SCRIPT_WRITING
            pod_id = f"pod_{book.id[:20]}_{mode}_{chapter_index or 0}"
            podcast = self.session.get(Podcast, pod_id)
            if "SCRIPT_WRITING" not in done_stages or podcast is None:
                self._transition(job, book, PipelineState.SCRIPT_WRITING, f"Biên soạn kịch bản podcast chế độ {mode}...")
                chapter_obj = None
                if chapter_index:
                    chapter_obj = (
                        self.session.query(Chapter)
                        .filter(Chapter.book_id == book.id, Chapter.chapter_index == chapter_index)
                        .first()
                    )
                gen_script = self.podcast_writer.write_script(book, knowledge_doc, mode=mode, chapter=chapter_obj)
                if podcast is None:
                    podcast = Podcast(
                        id=pod_id,
                        book_id=book.id,
                        mode=mode,
                        chapter_index=chapter_index,
                        title=gen_script.title,
                        reading_script=gen_script.reading_script,
                        tts_normalized_script=gen_script.tts_normalized_script,
                        voice=self.cfg.tts_voice,
                        rate=self.cfg.tts_rate,
                        pitch=self.cfg.tts_pitch,
                        volume=self.cfg.tts_volume,
                        status="SCRIPT_READY",
                    )
                    self.session.add(podcast)
                else:
                    podcast.title = gen_script.title
                    podcast.reading_script = gen_script.reading_script
                    podcast.tts_normalized_script = gen_script.tts_normalized_script
                self.session.commit()
                self._transition(
                    job,
                    book,
                    PipelineState.TTS_PROCESSING,
                    "Hoàn tất reading_script & tts_normalized_script.",
                    mark_stage_done="SCRIPT_WRITING",
                )

            if job.paused:
                return job

            # Stage: TTS_PROCESSING + AUDIO_MERGING
            if "TTS_AUDIO" not in done_stages or podcast.status != "COMPLETED":
                self._transition(job, book, PipelineState.TTS_PROCESSING, f"Tổng hợp giọng {self.cfg.tts_voice} theo từng đoạn...")
                synth_res = self.tts_engine.synthesize_podcast(podcast, edge_fn=edge_fn)
                self._transition(
                    job,
                    book,
                    PipelineState.AUDIO_MERGING,
                    f"FFmpeg ghép 800ms/1500ms & -16 LUFS ({synth_res.loudness_lufs} LUFS) + FFprobe OK ({synth_res.duration_sec}s).",
                    mark_stage_done="TTS_AUDIO",
                )

            # Stage: UPLOADING (Private Drive optional, never public)
            if "UPLOAD_PRIVATE" not in done_stages:
                self._transition(job, book, PipelineState.UPLOADING, "Kiểm tra đồng bộ lưu trữ riêng tư...")
                if podcast.audio_path:
                    full_audio = self.cfg.base_dir / podcast.audio_path
                    if full_audio.exists():
                        drive_up_id = self._upload_audio_private_drive(full_audio, book)
                        if drive_up_id:
                            podcast.drive_audio_file_id = drive_up_id
                self._transition(
                    job,
                    book,
                    PipelineState.UPLOADING,
                    "Hoàn tất bước đồng bộ lưu trữ an toàn.",
                    mark_stage_done="UPLOAD_PRIVATE",
                )

            # Final outcome: never mark COMPLETED if book has manual-review / unread error pages when PDF was read!
            final_state = (
                PipelineState.PARTIAL
                if (book.needs_manual_review or (book.page_count > 0 and not book.full_book_read))
                else PipelineState.COMPLETED
            )
            job.completed_at = datetime.now(timezone.utc)
            self._transition(
                job,
                book,
                final_state,
                (
                    "Hoàn tất podcast nhưng còn trang cần kiểm tra thủ công -> PARTIAL."
                    if final_state == PipelineState.PARTIAL
                    else f"Hoàn tất 100% pipeline sách '{book.title}'!"
                ),
            )
            return job

        except BudgetExceededError as bexc:
            job.status = PipelineState.PARTIAL.value if job.checkpoint_json.get("completed_stages") else PipelineState.FAILED.value
            job.error_message = str(bexc)
            book.status = job.status
            book.error_message = str(bexc)
            self.cost_guard.record_usage(
                job_id=job.id,
                book_id=book.id,
                stage=job.current_stage,
                level="WARNING",
                message=str(bexc),
            )
            self.session.commit()
            return job
        except Exception as exc:
            job.retry_count += 1
            job.error_message = str(exc)
            has_partial = bool((job.checkpoint_json or {}).get("completed_stages"))
            job.status = PipelineState.FAILED.value
            book.status = PipelineState.PARTIAL.value if has_partial else PipelineState.FAILED.value
            book.error_message = str(exc)
            self.cost_guard.record_usage(
                job_id=job.id,
                book_id=book.id,
                stage=job.current_stage,
                level="ERROR",
                message=f"Lỗi tại giai đoạn {job.current_stage}: {exc}",
            )
            self.session.commit()
            return job
        finally:
            self.release_lease(job)

    def run_pending_batch(self, *, max_books: Optional[int] = None) -> Dict[str, Any]:
        limit = max_books if max_books is not None else self.cfg.max_books_per_run
        now = datetime.now(timezone.utc)
        stmt = (
            select(ProcessingJob)
            .where(
                ProcessingJob.paused.is_(False),
                ProcessingJob.status.in_([PipelineState.QUEUED.value, PipelineState.DISCOVERED.value]),
                or_(ProcessingJob.lease_expires_at.is_(None), ProcessingJob.lease_expires_at < now),
            )
            .order_by(ProcessingJob.created_at.asc())
            .limit(max(1, limit))
        )
        jobs = list(self.session.execute(stmt).scalars().all())
        processed = []
        for j in jobs:
            self.cost_guard.assert_within_budget()
            done_j = self.run_job(j)
            processed.append({"job_id": done_j.id, "book_id": done_j.book_id, "status": done_j.status})
        return {"processed_count": len(processed), "jobs": processed}
