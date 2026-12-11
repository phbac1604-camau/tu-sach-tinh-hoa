# -*- coding: utf-8 -*-
"""Main FastAPI Application Entrypoint for Tủ Sách Tinh Hoa Production System."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.app.api import audio_stream, books, jobs, settings
from backend.app.config import get_config
from backend.app.db import init_db, list_table_names


@asynccontextmanager
async def lifespan(_app: FastAPI):
    cfg = get_config()
    init_db(cfg)
    yield


app = FastAPI(
    title="Tủ Sách Tinh Hoa — Smart Knowledge & Audiobook Platform",
    version="3.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(books.router)
app.include_router(audio_stream.router)
app.include_router(jobs.router)
app.include_router(settings.router)


@app.get("/api/health")
def health_check() -> Dict[str, object]:
    cfg = get_config()
    tables = list_table_names()
    return {
        "status": "ok",
        "database_backend": "postgresql" if cfg.is_postgres else "sqlite_local",
        "tables_count": len(tables),
        "tables": tables,
        "gemini_model": cfg.gemini_model,
        "tts_voice": cfg.tts_voice,
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#064E3B"/><text x="16" y="21" fill="#FDE68A" font-size="14" font-family="sans-serif" font-weight="bold" text-anchor="middle">TS</text></svg>'
    return Response(content=svg, media_type="image/svg+xml")


# Serve built React production bundle if present
_frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _frontend_dist.exists() and (_frontend_dist / "index.html").exists():
    assets_dir = _frontend_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/", include_in_schema=False)
    def serve_spa_root():
        return FileResponse(str(_frontend_dist / "index.html"))
