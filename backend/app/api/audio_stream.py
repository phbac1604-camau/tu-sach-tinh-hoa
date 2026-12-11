# -*- coding: utf-8 -*-
"""Authenticated HTTP Range (206 Partial Content) Audio Proxy — never exposes private Drive URLs."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, Tuple

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.app.auth import require_audio_auth
from backend.app.config import get_config
from backend.app.db import get_db
from backend.app.models import Podcast

router = APIRouter(prefix="/api/audio", tags=["audio"])

RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


def parse_byte_range(range_header: str, file_size: int) -> Tuple[int, int]:
    m = RANGE_RE.match((range_header or "").strip())
    if not m:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="Invalid Range header format.",
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    start_s, end_s = m.group(1), m.group(2)
    if start_s == "" and end_s == "":
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    if start_s == "":
        suffix_len = int(end_s)
        if suffix_len <= 0:
            raise HTTPException(status_code=416, headers={"Content-Range": f"bytes */{file_size}"})
        start = max(0, file_size - suffix_len)
        end = file_size - 1
    else:
        start = int(start_s)
        end = int(end_s) if end_s else (file_size - 1)

    if start >= file_size or end < start:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    end = min(end, file_size - 1)
    return start, end


def _iter_file_range(path: Path, start: int, end: int, chunk_size: int = 65536) -> Iterator[bytes]:
    remaining = end - start + 1
    with path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            data = fh.read(min(chunk_size, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data


def _resolve_podcast_file(podcast: Podcast) -> Path:
    cfg = get_config()
    if not podcast.audio_path:
        raise HTTPException(status_code=404, detail="Podcast chưa có file âm thanh.")
    p = Path(podcast.audio_path)
    if not p.is_absolute():
        p = cfg.base_dir / p
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="File âm thanh không tồn tại trên máy chủ.")
    return p


def _serve_ranged_audio(
    file_path: Path,
    request: Request,
    range_header: str | None,
    download: bool,
    filename: str,
) -> Response:
    file_size = file_path.stat().st_size
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, max-age=3600",
        "X-Content-Type-Options": "nosniff",
    }
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    else:
        headers["Content-Disposition"] = f'inline; filename="{filename}"'

    if request.method == "HEAD":
        headers["Content-Length"] = str(file_size)
        return Response(status_code=status.HTTP_200_OK, media_type="audio/mpeg", headers=headers)

    if range_header:
        start, end = parse_byte_range(range_header, file_size)
        length = end - start + 1
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
        headers["Content-Length"] = str(length)
        return StreamingResponse(
            _iter_file_range(file_path, start, end),
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type="audio/mpeg",
            headers=headers,
        )

    headers["Content-Length"] = str(file_size)
    return StreamingResponse(
        _iter_file_range(file_path, 0, file_size - 1),
        status_code=status.HTTP_200_OK,
        media_type="audio/mpeg",
        headers=headers,
    )


@router.api_route("/{podcast_id}/stream", methods=["GET", "HEAD"])
def stream_podcast_audio(
    podcast_id: str,
    request: Request,
    download: bool = Query(default=False),
    range_hdr: str | None = Header(default=None, alias="Range"),
    user_id: str = Depends(require_audio_auth),
    db: Session = Depends(get_db),
):
    podcast = db.get(Podcast, podcast_id)
    if podcast is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản podcast.")
    audio_file = _resolve_podcast_file(podcast)
    safe_name = f"{podcast.id}.mp3"
    return _serve_ranged_audio(audio_file, request, range_hdr, download=download, filename=safe_name)


@router.api_route("/preview/{podcast_id}", methods=["GET", "HEAD"])
def stream_preview_clip(
    podcast_id: str,
    request: Request,
    range_hdr: str | None = Header(default=None, alias="Range"),
    user_id: str = Depends(require_audio_auth),
):
    cfg = get_config()
    preview_path = cfg.work_audio_dir / "previews" / f"preview_{podcast_id}.mp3"
    if not preview_path.exists():
        raise HTTPException(status_code=404, detail="Chưa có đoạn nghe thử cho podcast này.")
    return _serve_ranged_audio(preview_path, request, range_hdr, download=False, filename=preview_path.name)
