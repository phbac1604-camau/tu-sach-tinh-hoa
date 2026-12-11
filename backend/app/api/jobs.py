# -*- coding: utf-8 -*-
"""Queue Jobs API: list, pause, resume, retry, inspect granular logs & token accounting."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.db import get_db, get_session_factory
from backend.app.models import Book, JobLog, ProcessingJob
from backend.app.workers.pipeline_runner import PipelineRunner

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("")
def list_jobs(
    limit: int = Query(default=40, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    jobs = db.query(ProcessingJob).order_by(ProcessingJob.updated_at.desc()).limit(limit).all()
    book_titles = {b.id: b.title for b in db.query(Book.id, Book.title).all()}
    return [
        {
            "id": j.id,
            "book_id": j.book_id,
            "book_title": book_titles.get(j.book_id, j.book_id),
            "status": j.status,
            "current_stage": j.current_stage,
            "paused": j.paused,
            "retry_count": j.retry_count,
            "checkpoint": j.checkpoint_json or {},
            "lease_owner": j.lease_owner,
            "error_message": j.error_message,
            "updated_at": j.updated_at.isoformat() if j.updated_at else None,
        }
        for j in jobs
    ]


@router.post("/{job_id}/pause")
def pause_job(job_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        j = PipelineRunner(db).pause_job(job_id)
        return {"id": j.id, "status": j.status, "paused": j.paused}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{job_id}/resume")
def resume_job(job_id: str, background_tasks: BackgroundTasks, run_now: bool = Query(default=False), db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        j = PipelineRunner(db).resume_job(job_id)
        if run_now:
            def _bg():
                with get_session_factory()() as s:
                    job_obj = s.get(ProcessingJob, j.id)
                    if job_obj:
                        PipelineRunner(s).run_job(job_obj)
            background_tasks.add_task(_bg)
        return {"id": j.id, "status": j.status, "paused": j.paused}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{job_id}/retry")
def retry_job(job_id: str, background_tasks: BackgroundTasks, run_now: bool = Query(default=False), db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        j = PipelineRunner(db).retry_job(job_id)
        if run_now:
            def _bg():
                with get_session_factory()() as s:
                    job_obj = s.get(ProcessingJob, j.id)
                    if job_obj:
                        PipelineRunner(s).run_job(job_obj)
            background_tasks.add_task(_bg)
        return {"id": j.id, "status": j.status, "paused": j.paused}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{job_id}/logs")
def get_job_logs(job_id: str, limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    rows = db.query(JobLog).filter(JobLog.job_id == job_id).order_by(JobLog.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "stage": r.stage,
            "level": r.level,
            "message": r.message,
            "input_tokens": r.input_tokens,
            "output_tokens": r.output_tokens,
            "api_calls": r.api_calls,
            "ocr_pages": r.ocr_pages,
            "cost_usd": r.cost_usd,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
