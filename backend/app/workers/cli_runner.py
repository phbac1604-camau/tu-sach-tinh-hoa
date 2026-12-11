# -*- coding: utf-8 -*-
"""CLI runner for scheduled jobs (GitHub Actions / Cloud Run / Windows batch)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import select

from backend.app.config import get_config
from backend.app.constants import PipelineState, PodcastMode
from backend.app.db import init_db, session_scope
from backend.app.migrate_library import migrate_legacy_library
from backend.app.models import Book, ProcessingJob
from backend.app.workers.pipeline_runner import PipelineRunner

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Tu Sach Tinh Hoa Production Pipeline CLI")
    parser.add_argument("--migrate", action="store_true", help="Migrate legacy data/books_library.json into DB first")
    parser.add_argument("--book-id", type=str, default="", help="Process a specific book_id end-to-end")
    parser.add_argument("--mode", type=str, default=PodcastMode.TWENTY_MIN.value, help="5_min | 15_min | 20_min | 45_min | chapter")
    parser.add_argument("--max-books", type=int, default=0, help="Override MAX_BOOKS_PER_RUN")
    parser.add_argument("--max-pages", type=int, default=0, help="Optional page cap for fast verification runs")
    parser.add_argument("--ocr-limit", type=int, default=0, help="Optional max OCR pages per book")
    parser.add_argument("--retry-incomplete", action="store_true", help="Re-queue PARTIAL/FAILED jobs whose retries < max_retries")
    args = parser.parse_args()

    cfg = get_config()
    init_db(cfg)

    if args.migrate:
        mig_stats = migrate_legacy_library()
        print("Migration:", json.dumps(mig_stats, ensure_ascii=False))

    with session_scope() as session:
        runner = PipelineRunner(session, cfg)

        if args.retry_incomplete:
            stmt = select(ProcessingJob).where(
                ProcessingJob.status.in_([PipelineState.FAILED.value, PipelineState.PARTIAL.value]),
                ProcessingJob.retry_count < ProcessingJob.max_retries,
                ProcessingJob.paused.is_(False),
            )
            for job in session.execute(stmt).scalars().all():
                runner.retry_job(job.id)

        if args.book_id:
            book = session.get(Book, args.book_id)
            if book is None:
                raise SystemExit(f"Không tìm thấy book_id='{args.book_id}' trong database.")
            job = runner.enqueue_job(args.book_id, mode=args.mode, force_new=True)
            res_job = runner.run_job(
                job,
                max_pdf_pages=args.max_pages or None,
                ocr_page_limit=args.ocr_limit or None,
            )
            print(json.dumps({"job_id": res_job.id, "book_id": res_job.book_id, "status": res_job.status, "error": res_job.error_message}, ensure_ascii=False))
            return 0 if res_job.status in {PipelineState.COMPLETED.value, PipelineState.PARTIAL.value} else 1

        max_books = args.max_books or cfg.max_books_per_run
        # Auto-queue top DISCOVERED books up to max_books if queue is empty
        queued_cnt = session.query(ProcessingJob).filter(ProcessingJob.status == PipelineState.QUEUED.value).count()
        if queued_cnt == 0:
            discovered = (
                session.query(Book)
                .filter(Book.status == PipelineState.DISCOVERED.value)
                .limit(max_books)
                .all()
            )
            for b in discovered:
                runner.enqueue_job(b.id, mode=args.mode)

        batch_res = runner.run_pending_batch(max_books=max_books)
        print(json.dumps(batch_res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
