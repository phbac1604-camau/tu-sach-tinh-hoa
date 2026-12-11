# -*- coding: utf-8 -*-
"""System-wide constants, 14 pipeline states, podcast modes, and pricing."""

from __future__ import annotations

from enum import Enum


class PipelineState(str, Enum):
    """Exact 14-state processing lifecycle for books and jobs."""

    DISCOVERED = "DISCOVERED"
    QUEUED = "QUEUED"
    DOWNLOADING = "DOWNLOADING"
    OCR_PROCESSING = "OCR_PROCESSING"
    ANALYZING = "ANALYZING"
    SUMMARIZING = "SUMMARIZING"
    VERIFYING = "VERIFYING"
    SCRIPT_WRITING = "SCRIPT_WRITING"
    TTS_PROCESSING = "TTS_PROCESSING"
    AUDIO_MERGING = "AUDIO_MERGING"
    UPLOADING = "UPLOADING"
    COMPLETED = "COMPLETED"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


ALL_PIPELINE_STATES = tuple(s.value for s in PipelineState)
ACTIVE_PROCESSING_STATES = {
    PipelineState.QUEUED.value,
    PipelineState.DOWNLOADING.value,
    PipelineState.OCR_PROCESSING.value,
    PipelineState.ANALYZING.value,
    PipelineState.SUMMARIZING.value,
    PipelineState.VERIFYING.value,
    PipelineState.SCRIPT_WRITING.value,
    PipelineState.TTS_PROCESSING.value,
    PipelineState.AUDIO_MERGING.value,
    PipelineState.UPLOADING.value,
}


class PodcastMode(str, Enum):
    FIVE_MIN = "5_min"
    FIFTEEN_MIN = "15_min"
    TWENTY_MIN = "20_min"
    FORTY_FIVE_MIN = "45_min"
    CHAPTER = "chapter"


PODCAST_MODE_META = {
    PodcastMode.FIVE_MIN.value: {
        "label": "5 phút Tinh hoa",
        "target_words": 750,
        "duration_minutes": 5,
        "description": "Đúc kết sắc bén thông điệp lõi, 80/20 và 1 hành động ngay.",
    },
    PodcastMode.FIFTEEN_MIN.value: {
        "label": "15 phút Tiêu chuẩn",
        "target_words": 2200,
        "duration_minutes": 15,
        "description": "Kể chuyện mạch lạc theo trục chương, ví dụ thực tế và bài học.",
    },
    PodcastMode.TWENTY_MIN.value: {
        "label": "20 phút Phân tích & ứng dụng (Mặc định)",
        "target_words": 3000,
        "duration_minutes": 20,
        "description": "Phân tích mô hình tư duy, góc khuất ít người thấy và ứng dụng 21 ngày.",
    },
    PodcastMode.FORTY_FIVE_MIN.value: {
        "label": "45 phút Chuyên sâu",
        "target_words": 6500,
        "duration_minutes": 45,
        "description": "Đi sâu từng chương, phân tích phản biện, câu chuyện nguồn và chuyển hóa.",
    },
    PodcastMode.CHAPTER.value: {
        "label": "Đọc theo chương",
        "target_words": 1800,
        "duration_minutes": 12,
        "description": "Chuyển thể chi tiết từng chương hoặc tập sách.",
    },
}

PROMPT_VERSION = "v3.0-15sec-hier"

# USD per 1M tokens (configurable/updateable lookup)
MODEL_PRICING_USD_PER_1M = {
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00},
    "gemini-2.0-flash": {"input": 0.10, "output": 0.40},
    "gemini-1.5-flash": {"input": 0.075, "output": 0.30},
    "gemini-1.5-pro": {"input": 1.25, "output": 5.00},
    "gemini-3.8-flash": {"input": 0.15, "output": 0.60},
    "default": {"input": 0.30, "output": 1.20},
}

OCR_COST_PER_PAGE_USD = 0.0005  # Local Tesseract electricity/ops accounting benchmark

CATEGORIES = [
    "Tư duy & Tâm lý hành vi",
    "Kinh doanh & Chiến lược",
    "Bán hàng & Nghệ thuật thuyết phục",
    "Phát triển bản thân & Năng suất",
    "Tâm hồn & Lẽ sống",
    "Kỹ năng & Giao tiếp",
]
