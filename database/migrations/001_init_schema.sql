-- ============================================================================
-- Tu Sach Tinh Hoa - Production Schema Migration (PostgreSQL / Supabase)
-- Gom 12 bang dong bo & State Machine 14 trang thai
-- ============================================================================

CREATE TABLE IF NOT EXISTS books (
    id VARCHAR(128) PRIMARY KEY,
    slug VARCHAR(255) NOT NULL UNIQUE,
    drive_file_id VARCHAR(128),
    title VARCHAR(500) NOT NULL,
    author VARCHAR(300) DEFAULT 'Dang cap nhat',
    category VARCHAR(200) DEFAULT 'Phat trien ban than & Nang suat',
    tags_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    cover_image VARCHAR(500),
    page_count INTEGER NOT NULL DEFAULT 0,
    toc_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    coverage_report_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    needs_manual_review BOOLEAN NOT NULL DEFAULT FALSE,
    full_book_read BOOLEAN NOT NULL DEFAULT FALSE,
    status VARCHAR(32) NOT NULL DEFAULT 'DISCOVERED' CHECK (
        status IN (
            'DISCOVERED', 'QUEUED', 'DOWNLOADING', 'OCR_PROCESSING',
            'ANALYZING', 'SUMMARIZING', 'VERIFYING', 'SCRIPT_WRITING',
            'TTS_PROCESSING', 'AUDIO_MERGING', 'UPLOADING',
            'COMPLETED', 'PARTIAL', 'FAILED'
        )
    ),
    error_message TEXT,
    file_size_mb DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    content_checksum VARCHAR(128),
    legacy_data_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_books_status ON books(status);
CREATE INDEX IF NOT EXISTS idx_books_category ON books(category);
CREATE INDEX IF NOT EXISTS idx_books_drive_file_id ON books(drive_file_id);

CREATE TABLE IF NOT EXISTS book_pages (
    id BIGSERIAL PRIMARY KEY,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    printed_page_label VARCHAR(64),
    raw_text TEXT NOT NULL DEFAULT '',
    clean_text TEXT NOT NULL DEFAULT '',
    ocr_used BOOLEAN NOT NULL DEFAULT FALSE,
    ocr_confidence DOUBLE PRECISION,
    has_table BOOLEAN NOT NULL DEFAULT FALSE,
    has_image BOOLEAN NOT NULL DEFAULT FALSE,
    tables_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    images_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    chapter_heading VARCHAR(500),
    is_error BOOLEAN NOT NULL DEFAULT FALSE,
    needs_manual_review BOOLEAN NOT NULL DEFAULT FALSE,
    error_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_book_pages_book_page UNIQUE (book_id, page_number)
);

CREATE INDEX IF NOT EXISTS idx_book_pages_book_id ON book_pages(book_id);
CREATE INDEX IF NOT EXISTS idx_book_pages_review ON book_pages(book_id, needs_manual_review);

CREATE TABLE IF NOT EXISTS book_chunks (
    id BIGSERIAL PRIMARY KEY,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    start_page INTEGER NOT NULL,
    end_page INTEGER NOT NULL,
    chapter_title VARCHAR(500),
    content TEXT NOT NULL,
    char_count INTEGER NOT NULL DEFAULT 0,
    token_estimate INTEGER NOT NULL DEFAULT 0,
    checksum VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_book_chunks_book_idx UNIQUE (book_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_book_chunks_book_id ON book_chunks(book_id);

CREATE TABLE IF NOT EXISTS chapters (
    id BIGSERIAL PRIMARY KEY,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    chapter_index INTEGER NOT NULL,
    title VARCHAR(500) NOT NULL,
    start_page INTEGER,
    end_page INTEGER,
    word_count INTEGER NOT NULL DEFAULT 0,
    summary TEXT,
    key_points_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    author_facts_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    quotes_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    audio_file VARCHAR(500),
    duration_sec DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    duration VARCHAR(32) DEFAULT '00:00',
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_chapters_book_idx UNIQUE (book_id, chapter_index)
);

CREATE INDEX IF NOT EXISTS idx_chapters_book_id ON chapters(book_id);

CREATE TABLE IF NOT EXISTS summaries (
    id VARCHAR(128) PRIMARY KEY,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    model_name VARCHAR(128) NOT NULL,
    prompt_version VARCHAR(64) NOT NULL,
    config_hash VARCHAR(64) NOT NULL,
    content_checksum VARCHAR(128) NOT NULL,
    generation_mode VARCHAR(64) NOT NULL DEFAULT 'gemini_5_stage',
    knowledge_json JSONB NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    verification_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_summaries_lookup
    ON summaries(book_id, content_checksum, model_name, prompt_version, config_hash);

CREATE TABLE IF NOT EXISTS podcasts (
    id VARCHAR(128) PRIMARY KEY,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    mode VARCHAR(32) NOT NULL DEFAULT '20_min',
    chapter_index INTEGER,
    title VARCHAR(500) NOT NULL,
    reading_script TEXT NOT NULL DEFAULT '',
    tts_normalized_script TEXT NOT NULL DEFAULT '',
    voice VARCHAR(128) NOT NULL DEFAULT 'vi-VN-HoaiMyNeural',
    rate VARCHAR(32) NOT NULL DEFAULT '-8%',
    pitch VARCHAR(32) NOT NULL DEFAULT '-3Hz',
    volume VARCHAR(32) NOT NULL DEFAULT '+0%',
    tts_engine VARCHAR(64) NOT NULL DEFAULT 'edge_tts',
    audio_path VARCHAR(600),
    drive_audio_file_id VARCHAR(128),
    duration_sec DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    loudness_lufs DOUBLE PRECISION,
    ffprobe_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_podcasts_book_mode ON podcasts(book_id, mode);

CREATE TABLE IF NOT EXISTS audio_segments (
    id BIGSERIAL PRIMARY KEY,
    podcast_id VARCHAR(128) NOT NULL REFERENCES podcasts(id) ON DELETE CASCADE,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    segment_index INTEGER NOT NULL,
    chapter_index INTEGER,
    text_chunk TEXT NOT NULL,
    segment_type VARCHAR(32) NOT NULL DEFAULT 'paragraph',
    file_path VARCHAR(600),
    duration_sec DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    voice VARCHAR(128) NOT NULL,
    tts_engine VARCHAR(64) NOT NULL DEFAULT 'edge_tts',
    status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
    retry_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_audio_segments_pod_idx UNIQUE (podcast_id, segment_index)
);

CREATE INDEX IF NOT EXISTS idx_audio_segments_podcast ON audio_segments(podcast_id);

CREATE TABLE IF NOT EXISTS processing_jobs (
    id VARCHAR(128) PRIMARY KEY,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    job_type VARCHAR(64) NOT NULL DEFAULT 'full_pipeline',
    status VARCHAR(32) NOT NULL DEFAULT 'DISCOVERED' CHECK (
        status IN (
            'DISCOVERED', 'QUEUED', 'DOWNLOADING', 'OCR_PROCESSING',
            'ANALYZING', 'SUMMARIZING', 'VERIFYING', 'SCRIPT_WRITING',
            'TTS_PROCESSING', 'AUDIO_MERGING', 'UPLOADING',
            'COMPLETED', 'PARTIAL', 'FAILED'
        )
    ),
    current_stage VARCHAR(64) NOT NULL DEFAULT 'DISCOVERED',
    idempotency_key VARCHAR(128) NOT NULL UNIQUE,
    lease_owner VARCHAR(128),
    lease_expires_at TIMESTAMPTZ,
    checkpoint_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    paused BOOLEAN NOT NULL DEFAULT FALSE,
    error_message TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_processing_jobs_status ON processing_jobs(status, paused);
CREATE INDEX IF NOT EXISTS idx_processing_jobs_book ON processing_jobs(book_id);

CREATE TABLE IF NOT EXISTS job_logs (
    id BIGSERIAL PRIMARY KEY,
    job_id VARCHAR(128) REFERENCES processing_jobs(id) ON DELETE CASCADE,
    book_id VARCHAR(128) REFERENCES books(id) ON DELETE CASCADE,
    stage VARCHAR(64) NOT NULL,
    level VARCHAR(16) NOT NULL DEFAULT 'INFO',
    message TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    api_calls INTEGER NOT NULL DEFAULT 0,
    ocr_pages INTEGER NOT NULL DEFAULT 0,
    cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_job_logs_created ON job_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_job_logs_book ON job_logs(book_id);

CREATE TABLE IF NOT EXISTS user_notes (
    id VARCHAR(128) PRIMARY KEY,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    user_id VARCHAR(128) NOT NULL DEFAULT 'local_owner',
    tab_name VARCHAR(64) NOT NULL DEFAULT 'notes',
    note_title VARCHAR(300) NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    highlight_quote TEXT DEFAULT '',
    page_ref VARCHAR(64) DEFAULT '',
    checklist_progress_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_notes_book_user ON user_notes(book_id, user_id);

CREATE TABLE IF NOT EXISTS learning_progress (
    id VARCHAR(128) PRIMARY KEY,
    book_id VARCHAR(128) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    user_id VARCHAR(128) NOT NULL DEFAULT 'local_owner',
    podcast_id VARCHAR(128),
    last_chapter_index INTEGER NOT NULL DEFAULT 1,
    position_sec DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    duration_sec DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    playback_speed DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    status VARCHAR(32) NOT NULL DEFAULT 'unread',
    checklist_21_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_learning_progress_book_user UNIQUE (book_id, user_id)
);

CREATE TABLE IF NOT EXISTS settings (
    key VARCHAR(128) PRIMARY KEY,
    value TEXT NOT NULL,
    value_type VARCHAR(32) NOT NULL DEFAULT 'string',
    description TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
