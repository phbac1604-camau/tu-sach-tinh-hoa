# -*- coding: utf-8 -*-
"""Tests for 14-state Queue/Leases, Authenticated HTTP Range Audio Proxy, and 8-Tab API privacy."""

from __future__ import annotations

from pathlib import Path

from backend.app.config import AppConfig
from backend.app.constants import ALL_PIPELINE_STATES, PipelineState
from backend.app.db import get_session_factory, list_table_names
from backend.app.models import Book, Podcast
from backend.app.workers.pipeline_runner import PipelineRunner
from backend.tests.test_podcast_and_tts import _make_sine_mp3


def test_12_tables_and_14_state_queue_lease_and_pause_resume(db_session, isolated_env: AppConfig):
    tables = set(list_table_names())
    expected_12 = {
        "books",
        "book_pages",
        "book_chunks",
        "chapters",
        "summaries",
        "podcasts",
        "audio_segments",
        "processing_jobs",
        "job_logs",
        "user_notes",
        "learning_progress",
        "settings",
    }
    assert expected_12.issubset(tables)
    assert len(ALL_PIPELINE_STATES) == 14

    book = Book(id="b_queue_1", slug="b-queue-1", title="Test Queue Book", drive_file_id="secret_drive_id_999")
    db_session.add(book)
    db_session.commit()

    w1 = PipelineRunner(db_session, isolated_env, worker_id="worker-1")
    w2 = PipelineRunner(db_session, isolated_env, worker_id="worker-2")

    j1 = w1.enqueue_job(book.id, mode="20_min")
    # Duplicate enqueue returns same idempotent job
    j2 = w2.enqueue_job(book.id, mode="20_min")
    assert j1.id == j2.id

    assert w1.acquire_lease(j1) is True
    # Concurrent worker blocked while lease held
    assert w2.acquire_lease(j1) is False

    w1.pause_job(j1.id)
    assert j1.paused is True
    assert w2.acquire_lease(j1) is False

    w1.resume_job(j1.id)
    assert j1.paused is False
    assert w2.acquire_lease(j1) is True
    assert PipelineState.COMPLETED.value in ALL_PIPELINE_STATES


def test_authenticated_http_range_audio_proxy_and_private_drive_protection(api_client, isolated_env: AppConfig):
    factory = get_session_factory()
    mp3_path = isolated_env.podcasts_dir / "b_proxy_1" / "pod_proxy_1.mp3"
    _make_sine_mp3(mp3_path, freq=500, dur=2.0)

    with factory() as s:
        b = Book(
            id="b_proxy_1",
            slug="b-proxy-1",
            drive_file_id="PRIVATE_DRIVE_SECRET_ID",
            title="Sách Bảo Mật Audio",
            author="Phạm Hoàng",
            legacy_data_json={"drive_download_url": "https://drive.google.com/uc?id=PRIVATE"},
        )
        p = Podcast(
            id="pod_proxy_1",
            book_id=b.id,
            mode="20_min",
            title="Podcast Bảo Mật",
            audio_path=str(mp3_path.relative_to(isolated_env.base_dir)).replace("\\", "/"),
            duration_sec=2.0,
            file_size_bytes=mp3_path.stat().st_size,
            status="COMPLETED",
        )
        s.add_all([b, p])
        s.commit()

    # 1. Library & Book Detail API never expose private Drive URLs
    books_resp = api_client.get("/api/books").json()
    assert books_resp["total"] == 1
    assert "drive.google.com" not in str(books_resp)
    detail_resp = api_client.get("/api/books/b_proxy_1").json()
    assert "drive.google.com" not in str(detail_resp)
    assert "PRIVATE_DRIVE_SECRET_ID" not in str(detail_resp["book"])

    # 2. Dashboard KPI endpoint returns all 8 keys
    kpis = api_client.get("/api/dashboard/kpis").json()["kpis"]
    for key in (
        "total_books",
        "books_read",
        "books_processing",
        "books_failed",
        "audiobooks_ready",
        "total_audio_duration_sec",
        "estimated_api_cost_usd",
        "overall_progress_pct",
    ):
        assert key in kpis

    # 3. Audio proxy rejects unauthenticated access with 401
    unauth = api_client.get("/api/audio/pod_proxy_1/stream")
    assert unauth.status_code == 401

    # 4. Authenticated byte Range request returns HTTP 206 Partial Content
    headers = {"Authorization": f"Bearer {isolated_env.api_auth_token}", "Range": "bytes=0-1023"}
    ranged = api_client.get("/api/audio/pod_proxy_1/stream", headers=headers)
    assert ranged.status_code == 206
    assert ranged.headers["accept-ranges"] == "bytes"
    assert ranged.headers["content-range"].startswith(f"bytes 0-1023/{mp3_path.stat().st_size}")
    assert len(ranged.content) == 1024

    # 5. Signed stream_token returned inside book detail also authenticates HTTP Range
    signed_url = detail_resp["podcasts"][0]["stream_url"]
    signed_ranged = api_client.get(signed_url, headers={"Range": "bytes=512-1023"})
    assert signed_ranged.status_code == 206
    assert len(signed_ranged.content) == 512

    # 6. Notes & 21-day progress endpoints work end-to-end
    n_res = api_client.post(
        "/api/books/b_proxy_1/notes",
        json={"note_title": "Ý hay", "content": "Áp dụng ngay sáng mai", "highlight_quote": "Quote 1", "page_ref": "Tr. 5"},
    )
    assert n_res.status_code == 200
    prog_res = api_client.put(
        "/api/books/b_proxy_1/progress",
        json={"position_sec": 42.5, "playback_speed": 1.25, "checklist_21": {"day_1": True}},
    )
    assert prog_res.status_code == 200
    assert prog_res.json()["checklist_21"]["day_1"] is True
