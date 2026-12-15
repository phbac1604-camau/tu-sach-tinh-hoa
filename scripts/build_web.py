#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 4: Trình đóng gói Website tĩnh "Tủ Sách Tinh Hoa - Phạm Hoàng".
- Xuất D:\\Projects\\TuSach_TinhHoa\\books_data.js và D:\\Projects\\TuSach_TinhHoa\\index.html
  chạy mượt mà trên cả file:// (Zero-CORS) lẫn GitHub Pages.
- Đồng bộ âm thanh MP3 duy nhất 1 giọng đọc cho toàn bộ kho sách.
- TẮT hoàn toàn chức năng mở Google Drive trực tiếp (không tạo bất kỳ nút hay liên kết nào mở thẳng file Drive gốc,
  ẩn drive_view_url/drive_download_url khỏi books_data.js, dùng sandbox + corner-shield chặn pop-out trên iframe).
- Nâng cấp Khung Xem Sách Lật Toàn Văn 3D:
  + Mặc định hiển thị TOÀN BỘ nội dung sách từ link Google Drive (/preview) trong khung sách 3D có gáy sách & lớp chắn Drive pop-out,
    hoặc tự động dựng PDF.js + StPageFlip nếu có apps_script_reader_url / PDF cục bộ.
  + Cho phép chuyển đổi tức thì qua lại với chế độ ✨ Lật trang 3D (StPageFlip) và 📂 Nạp PDF từ máy tính.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from expressive_tts_processor import get_locked_expressive_profile, load_expressive_profiles  # noqa: E402
from neural_tts_engine import TTSConfig, probe_mp3 as neural_probe_mp3  # noqa: E402

BASE_DIR = SCRIPT_DIR.parent
CONFIG_PATH = BASE_DIR / "config.json"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
AUDIO_CLOUD_MAP_PATH = BASE_DIR / "data" / "audio_cloud_map.json"
STUDIO_CLOUD_MAP_PATH = BASE_DIR / "data" / "studio_audio_cloud_map.json"
AUDIO_DIR = BASE_DIR / "audio"
AUDIO_CHAPTERS_DIR = BASE_DIR / "audio_chapters"
AUDIO_PARTS_DIR = BASE_DIR / "audio_parts"
SYNC_PARTS_JSON_DIR = BASE_DIR / "data" / "sync_parts"
SYNC_PARTS_JS_DIR = BASE_DIR / "sync_parts"
AUDIO_OVER_LIMIT_MB = 750.0
STUDIO_OVER_LIMIT_MB = 500.0
BOOKS_DATA_JS_PATH = BASE_DIR / "books_data.js"
INDEX_HTML_PATH = BASE_DIR / "index.html"

DEFAULT_CATEGORIES = [
    "Tư duy & Tâm lý hành vi",
    "Kinh doanh & Chiến lược",
    "Bán hàng & Nghệ thuật thuyết phục",
    "Phát triển bản thân & Năng suất",
    "Tâm hồn & Lẽ sống",
    "Kỹ năng & Giao tiếp",
]

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="vi" data-theme="light" data-font="normal">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Tủ Sách Tinh Hoa - Phạm Hoàng</title>
  <meta name="description" content="Tủ Sách Tinh Hoa - Phạm Hoàng: Thư viện sách lật 3D toàn văn, Thẻ tri thức 5 phút và Audio tóm tắt tiếng Việt đồng bộ một giọng đọc." />
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='14' fill='%238b5e34'/%3E%3Cpath d='M16 18c8-3 14-1 16 3 2-4 8-6 16-3v28c-8-3-14-1-16 3-2-4-8-6-16-3V18z' fill='%23fff8ee'/%3E%3C/svg%3E" />
  <style>
    :root {
      --bg-main: #f7f4ee;
      --bg-surface: #ffffff;
      --bg-elevated: #fcfaf6;
      --bg-hero: linear-gradient(135deg, #2c1e12 0%, #4a321d 55%, #6e4826 100%);
      --text-primary: #1f1a15;
      --text-secondary: #5c5146;
      --text-muted: #877a6c;
      --accent: #9c6628;
      --accent-hover: #7d501d;
      --accent-soft: #f5ead9;
      --accent-border: #e3ccb0;
      --border: #e6dfd5;
      --badge-0-bg: #eef4ff; --badge-0-fg: #1e40af;
      --badge-1-bg: #ecfdf5; --badge-1-fg: #065f46;
      --badge-2-bg: #fff7ed; --badge-2-fg: #9a3412;
      --badge-3-bg: #f5f3ff; --badge-3-fg: #5b21b6;
      --badge-4-bg: #fdf2f8; --badge-4-fg: #9d174d;
      --badge-5-bg: #ecfeff; --badge-5-fg: #155e75;
      --shadow-sm: 0 2px 8px rgba(31, 26, 21, 0.05);
      --shadow-md: 0 10px 26px rgba(31, 26, 21, 0.09);
      --shadow-lg: 0 22px 48px rgba(18, 14, 10, 0.22);
      --player-bg: rgba(255, 252, 247, 0.96);
      --radius-md: 12px;
      --radius-lg: 18px;
      --font-scale: 1;
    }

    html[data-theme="dark"] {
      --bg-main: #121316;
      --bg-surface: #1b1d22;
      --bg-elevated: #23262d;
      --bg-hero: linear-gradient(135deg, #161310 0%, #2a2017 55%, #3d2c1b 100%);
      --text-primary: #f3efe9;
      --text-secondary: #c2bab0;
      --text-muted: #8e867c;
      --accent: #d99b4e;
      --accent-hover: #ebb167;
      --accent-soft: rgba(217, 155, 78, 0.16);
      --accent-border: rgba(217, 155, 78, 0.36);
      --border: #2d3039;
      --badge-0-bg: rgba(59, 130, 246, 0.16); --badge-0-fg: #93c5fd;
      --badge-1-bg: rgba(16, 185, 129, 0.16); --badge-1-fg: #6ee7b7;
      --badge-2-bg: rgba(249, 115, 22, 0.16); --badge-2-fg: #fdba74;
      --badge-3-bg: rgba(139, 92, 246, 0.16); --badge-3-fg: #c4b5fd;
      --badge-4-bg: rgba(236, 72, 153, 0.16); --badge-4-fg: #f9a8d4;
      --badge-5-bg: rgba(6, 182, 212, 0.16);  --badge-5-fg: #67e8f9;
      --shadow-sm: 0 2px 10px rgba(0, 0, 0, 0.28);
      --shadow-md: 0 12px 30px rgba(0, 0, 0, 0.42);
      --shadow-lg: 0 26px 60px rgba(0, 0, 0, 0.65);
      --player-bg: rgba(25, 27, 33, 0.96);
    }

    html[data-font="normal"] { --font-scale: 1; }
    html[data-font="large"]  { --font-scale: 1.11; }
    html[data-font="xlarge"] { --font-scale: 1.22; }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      font-family: "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, Roboto, "Helvetica Neue", Arial, sans-serif;
      background: var(--bg-main);
      color: var(--text-primary);
      font-size: calc(16px * var(--font-scale));
      line-height: 1.6;
      padding-bottom: 132px;
      transition: background-color 0.2s ease, color 0.2s ease;
    }

    /* Top Utility Bar */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 40;
      background: var(--player-bg);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
    }

    .topbar-inner {
      max-width: 1280px;
      margin: 0 auto;
      padding: 10px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }

    .brand-mini {
      display: flex;
      align-items: center;
      gap: 10px;
      font-weight: 700;
      color: var(--text-primary);
      letter-spacing: -0.01em;
    }

    .brand-icon {
      width: 34px;
      height: 34px;
      border-radius: 10px;
      background: var(--accent);
      color: #fff;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-size: 18px;
      flex-shrink: 0;
    }

    .toolbar-controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }

    .font-group {
      display: inline-flex;
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      background: var(--bg-surface);
    }

    .font-btn {
      border: none;
      background: transparent;
      color: var(--text-secondary);
      padding: 6px 11px;
      font-weight: 600;
      font-size: 13px;
      cursor: pointer;
      transition: all 0.15s ease;
    }

    .font-btn + .font-btn { border-left: 1px solid var(--border); }
    .font-btn.active { background: var(--accent); color: #fff; }

    .icon-toggle-btn {
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-primary);
      padding: 6px 12px;
      border-radius: 10px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.15s ease;
    }

    .icon-toggle-btn:hover { border-color: var(--accent); color: var(--accent); }

    /* Hero Banner */
    .hero {
      background: var(--bg-hero);
      color: #fdf8f0;
      padding: 34px 20px 28px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }

    .hero-inner {
      max-width: 1280px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }

    .hero-badge {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      width: fit-content;
      padding: 5px 13px;
      border-radius: 999px;
      background: rgba(255, 240, 214, 0.14);
      border: 1px solid rgba(255, 232, 195, 0.25);
      color: #f7d9aa;
      font-size: 0.82rem;
      font-weight: 600;
    }

    .hero h1 { font-size: clamp(1.75rem, 3.2vw, 2.45rem); line-height: 1.2; font-weight: 800; letter-spacing: -0.02em; }
    .hero-sub { color: rgba(253, 248, 240, 0.84); max-width: 820px; font-size: 0.98rem; }
    .stats-row { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 2px; }

    .stat-pill {
      background: rgba(255, 255, 255, 0.1);
      border: 1px solid rgba(255, 255, 255, 0.14);
      padding: 7px 14px;
      border-radius: 12px;
      font-size: 0.86rem;
      color: #fff8ee;
    }

    .stat-pill strong { color: #ffd596; font-weight: 700; }

    .hero-preview-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
      margin-top: 4px;
    }

    .hero-preview-btn {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 16px;
      border-radius: 999px;
      border: 1px solid rgba(255, 213, 150, 0.55);
      background: linear-gradient(135deg, rgba(217, 155, 78, 0.28), rgba(156, 102, 40, 0.42));
      color: #fff8ee;
      font-size: 0.88rem;
      font-weight: 700;
      cursor: pointer;
      transition: transform 0.15s ease, background 0.15s ease, border-color 0.15s ease;
    }

    .hero-preview-btn:hover {
      transform: translateY(-1px);
      background: linear-gradient(135deg, rgba(217, 155, 78, 0.45), rgba(156, 102, 40, 0.6));
      border-color: #ffd596;
    }

    .hero-preview-btn.is-playing {
      background: linear-gradient(135deg, #d99b4e, #9c6628);
      border-color: #fde68a;
      color: #1f1a15;
    }

    .hero-preview-meta {
      font-size: 0.82rem;
      color: rgba(255, 240, 214, 0.85);
    }

    /* Main Container & Filters */
    .container { max-width: 1280px; margin: 0 auto; padding: 22px 20px; }

    .filter-panel {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 18px;
      box-shadow: var(--shadow-sm);
      margin-bottom: 18px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .search-status-row { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; }
    .search-box { flex: 1 1 300px; position: relative; }

    .search-box input {
      width: 100%;
      padding: 11px 38px 11px 40px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-primary);
      font-size: 0.95rem;
      outline: none;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }

    .search-box input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }

    .search-icon {
      position: absolute;
      left: 13px;
      top: 50%;
      transform: translateY(-50%);
      color: var(--text-muted);
      pointer-events: none;
      font-size: 15px;
    }

    .clear-search-btn {
      position: absolute;
      right: 10px;
      top: 50%;
      transform: translateY(-50%);
      border: none;
      background: transparent;
      color: var(--text-muted);
      font-size: 18px;
      cursor: pointer;
      display: none;
      padding: 2px 6px;
    }

    .status-tabs { display: flex; gap: 6px; flex-wrap: wrap; }

    .status-tab {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-secondary);
      padding: 8px 13px;
      border-radius: 10px;
      font-size: 0.85rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }

    .status-tab:hover { border-color: var(--accent); }
    .status-tab.active { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }

    .category-bar { display: flex; gap: 8px; flex-wrap: wrap; }

    .cat-chip {
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-secondary);
      padding: 7px 13px;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 7px;
      transition: all 0.15s ease;
    }

    .cat-chip:hover { border-color: var(--accent); color: var(--accent); }
    .cat-chip.active { background: var(--accent); border-color: var(--accent); color: #fff; }
    .cat-count { font-size: 0.75rem; padding: 1px 7px; border-radius: 999px; background: rgba(128, 128, 128, 0.15); }
    .cat-chip.active .cat-count { background: rgba(255, 255, 255, 0.25); color: #fff; }

    /* Pagination Toolbar (Top & Bottom) */
    .pagination-bar {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 11px 16px;
      margin: 14px 0;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      box-shadow: var(--shadow-sm);
    }

    .pagination-summary { font-size: 0.88rem; color: var(--text-secondary); display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
    .per-page-wrap { display: inline-flex; align-items: center; gap: 6px; font-size: 0.84rem; color: var(--text-muted); }

    .per-page-select {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-primary);
      padding: 5px 9px;
      border-radius: 8px;
      font-size: 0.84rem;
      font-weight: 700;
      cursor: pointer;
    }

    .page-buttons { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }

    .pg-btn {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-primary);
      min-width: 34px;
      height: 34px;
      padding: 0 10px;
      border-radius: 9px;
      font-size: 0.84rem;
      font-weight: 700;
      cursor: pointer;
      transition: all 0.15s ease;
    }

    .pg-btn:hover:not(:disabled) { border-color: var(--accent); color: var(--accent); }
    .pg-btn.active { background: var(--accent); border-color: var(--accent); color: #fff; }
    .pg-btn:disabled { opacity: 0.42; cursor: not-allowed; }
    .pg-ellipsis { color: var(--text-muted); padding: 0 4px; font-weight: 700; }

    /* Book Grid & Designer 3D Book Covers */
    .books-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 22px; }
    @media (max-width: 420px) { .books-grid { grid-template-columns: 1fr; } }

    .book-card {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 0;
      box-shadow: var(--shadow-sm);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      overflow: hidden;
      transition: transform 0.22s ease, box-shadow 0.22s ease, border-color 0.22s ease;
    }

    .book-card:hover { transform: translateY(-4px); box-shadow: var(--shadow-md); border-color: var(--accent-border); }
    .book-card.is-playing { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent-soft), var(--shadow-md); }

    /* Showcase Stage + 3D Hardcover Book Mockup */
    .book-cover-stage {
      position: relative;
      height: 256px;
      padding: 18px 18px 16px;
      display: flex;
      align-items: center;
      justify-content: center;
      background:
        radial-gradient(circle at 50% 44%, rgba(255, 224, 174, 0.22) 0%, transparent 68%),
        linear-gradient(180deg, #efe7d8 0%, #e4d8c3 100%);
      border-bottom: 1px solid var(--border);
      cursor: pointer;
      overflow: hidden;
      perspective: 1000px;
    }

    html[data-theme="dark"] .book-cover-stage {
      background:
        radial-gradient(circle at 50% 42%, rgba(217, 155, 78, 0.2) 0%, transparent 68%),
        linear-gradient(180deg, #1b1d24 0%, #14161b 100%);
    }

    .cover-stage-shelf {
      position: absolute;
      bottom: 10px;
      width: 170px;
      height: 16px;
      border-radius: 50%;
      background: radial-gradient(ellipse at center, rgba(20, 14, 6, 0.42) 0%, rgba(20, 14, 6, 0) 74%);
      pointer-events: none;
      transition: transform 0.28s ease, opacity 0.28s ease;
    }

    .book-cover-stage:hover .cover-stage-shelf {
      transform: scaleX(1.12);
      opacity: 0.72;
    }

    .stage-pill {
      position: absolute;
      top: 10px;
      z-index: 4;
      font-size: 0.7rem;
      font-weight: 700;
      padding: 3px 9px;
      border-radius: 999px;
      backdrop-filter: blur(6px);
      pointer-events: none;
    }
    .stage-pill-left { left: 10px; background: rgba(255, 250, 240, 0.88); color: #6e4516; border: 1px solid rgba(156, 102, 40, 0.28); }
    .stage-pill-right { right: 10px; background: rgba(24, 21, 18, 0.78); color: #ffd99e; border: 1px solid rgba(255, 217, 158, 0.35); }
    html[data-theme="dark"] .stage-pill-left { background: rgba(30, 33, 41, 0.86); color: #ffd596; border-color: rgba(217, 155, 78, 0.35); }

    .book-3d-cover {
      position: relative;
      display: inline-block;
      line-height: 0;
      max-width: 198px;
      max-height: 224px;
      border-radius: 3px 8px 8px 3px;
      transform-style: preserve-3d;
      transform: rotateY(-11deg) rotateX(2deg);
      transition: transform 0.34s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.34s ease;
      box-shadow:
        -4px 6px 14px rgba(18, 12, 6, 0.28),
        10px 14px 24px rgba(18, 12, 6, 0.34);
      z-index: 2;
    }

    .book-cover-stage:hover .book-3d-cover {
      transform: rotateY(-1deg) rotateX(0deg) translateY(-6px) scale(1.045);
      box-shadow:
        -2px 10px 22px rgba(18, 12, 6, 0.25),
        14px 20px 32px rgba(18, 12, 6, 0.42);
    }

    /* Khối gáy giấy dày 3D bên cạnh phải bìa sách */
    .book-3d-cover::after {
      content: "";
      position: absolute;
      top: 4px;
      bottom: 4px;
      right: -9px;
      width: 10px;
      background: repeating-linear-gradient(180deg, #faf3e4 0px, #faf3e4 2px, #d8cab1 3px);
      border-top: 1px solid #d5c3a3;
      border-bottom: 1px solid #b59f79;
      border-right: 1px solid #baa57f;
      border-radius: 0 3px 3px 0;
      transform: skewY(4deg);
      box-shadow: inset 2px 0 4px rgba(0, 0, 0, 0.14);
      z-index: 1;
    }

    .book-cover-frame {
      position: relative;
      display: inline-block;
      border-radius: 3px 8px 8px 3px;
      overflow: hidden;
      background: #ffffff;
      box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.12);
      z-index: 2;
    }

    .book-cover-img {
      display: block;
      width: auto;
      height: auto;
      max-width: 196px;
      max-height: 222px;
      object-fit: contain;
    }

    /* Đường nếp gáy sách 3D tinh tế bên trái — không che nội dung bìa gốc */
    .book-spine-crease {
      position: absolute;
      top: 0;
      bottom: 0;
      left: 0;
      width: 10px;
      background: linear-gradient(
        90deg,
        rgba(0, 0, 0, 0.28) 0%,
        rgba(255, 255, 255, 0.2) 38%,
        rgba(0, 0, 0, 0.12) 72%,
        transparent 100%
      );
      pointer-events: none;
      z-index: 3;
    }

    /* Bìa sách gốc toàn khung trong trang 1 của Sách Lật 3D */
    .fb-cover-original {
      width: 100%;
      height: 100%;
      background: #171410;
      display: flex;
      align-items: center;
      justify-content: center;
      position: relative;
      overflow: hidden;
    }
    .fb-cover-original img {
      width: 100%;
      height: 100%;
      object-fit: contain;
      display: block;
    }

    .book-card-body {
      padding: 16px 18px 18px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      flex: 1;
      gap: 12px;
    }

    .card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }

    .cat-badge { font-size: 0.74rem; font-weight: 700; padding: 4px 10px; border-radius: 999px; display: inline-block; }
    .cat-idx-0 { background: var(--badge-0-bg); color: var(--badge-0-fg); }
    .cat-idx-1 { background: var(--badge-1-bg); color: var(--badge-1-fg); }
    .cat-idx-2 { background: var(--badge-2-bg); color: var(--badge-2-fg); }
    .cat-idx-3 { background: var(--badge-3-bg); color: var(--badge-3-fg); }
    .cat-idx-4 { background: var(--badge-4-bg); color: var(--badge-4-fg); }
    .cat-idx-5 { background: var(--badge-5-bg); color: var(--badge-5-fg); }

    .status-select {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-secondary);
      border-radius: 8px;
      padding: 4px 8px;
      font-size: 0.75rem;
      font-weight: 600;
      cursor: pointer;
    }

    .status-select.st-favorite { border-color: #e11d48; color: #e11d48; background: rgba(225, 29, 72, 0.08); }
    .status-select.st-listening { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }

    .book-title { font-size: 1.1rem; font-weight: 800; line-height: 1.32; color: var(--text-primary); margin-top: 8px; cursor: pointer; }
    .book-title:hover { color: var(--accent); }

    .book-meta { font-size: 0.82rem; color: var(--text-muted); margin-top: 5px; display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
    .audio-ready-tag { font-size: 0.72rem; padding: 2px 7px; border-radius: 6px; background: var(--accent-soft); color: var(--accent); font-weight: 600; }
    .flipbook-ready-tag { font-size: 0.72rem; padding: 2px 7px; border-radius: 6px; background: rgba(16, 185, 129, 0.14); color: #059669; font-weight: 700; }
    html[data-theme="dark"] .flipbook-ready-tag { background: rgba(16, 185, 129, 0.18); color: #6ee7b7; }

    .core-quote {
      background: var(--bg-elevated);
      border-left: 3px solid var(--accent);
      padding: 9px 11px;
      border-radius: 0 10px 10px 0;
      font-size: 0.87rem;
      color: var(--text-secondary);
      margin-top: 9px;
      display: -webkit-box;
      -webkit-line-clamp: 3;
      -webkit-box-orient: vertical;
      overflow: hidden;
    }

    .tags-list { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 9px; }
    .tag-item { font-size: 0.72rem; color: var(--text-muted); background: var(--bg-elevated); border: 1px solid var(--border); padding: 2px 7px; border-radius: 6px; }

    .card-actions { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; padding-top: 12px; border-top: 1px solid var(--border); }

    .btn {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-primary);
      padding: 8px 10px;
      border-radius: 10px;
      font-size: 0.83rem;
      font-weight: 700;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 5px;
      transition: all 0.15s ease;
      text-align: center;
    }

    .btn:hover { border-color: var(--accent); color: var(--accent); }
    .btn-primary { background: var(--accent); border-color: var(--accent); color: #fff; }
    .btn-primary:hover { background: var(--accent-hover); border-color: var(--accent-hover); color: #fff; }

    .btn-audiobook {
      grid-column: 1 / -1;
      background: linear-gradient(135deg, #c25e1a 0%, #e07a38 100%);
      border-color: #c25e1a;
      color: #ffffff;
      box-shadow: 0 4px 12px rgba(224, 122, 56, 0.28);
    }
    .btn-audiobook:hover {
      background: linear-gradient(135deg, #a74c10 0%, #d06725 100%);
      border-color: #a74c10;
      color: #ffffff;
    }

    .btn-pdf {
      background: linear-gradient(135deg, rgba(156, 102, 40, 0.12), rgba(217, 155, 78, 0.22));
      border-color: var(--accent-border);
      color: var(--accent);
    }

    .btn-pdf:hover { background: var(--accent); border-color: var(--accent); color: #fff; }

    .empty-state {
      text-align: center;
      padding: 54px 20px;
      background: var(--bg-surface);
      border: 1px dashed var(--border);
      border-radius: var(--radius-lg);
      color: var(--text-secondary);
    }

    /* Knowledge Card Modal */
    .modal-backdrop {
      position: fixed;
      inset: 0;
      z-index: 94;
      background: rgba(12, 10, 8, 0.66);
      backdrop-filter: blur(4px);
      -webkit-backdrop-filter: blur(4px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 18px;
    }

    .modal-backdrop.open { display: flex; }

    .modal-dialog {
      background: var(--bg-surface);
      color: var(--text-primary);
      width: 100%;
      max-width: 820px;
      max-height: 88vh;
      border-radius: 20px;
      border: 1px solid var(--border);
      box-shadow: var(--shadow-lg);
      display: flex;
      flex-direction: column;
      overflow: hidden;
    }

    .modal-header {
      padding: 18px 24px;
      border-bottom: 1px solid var(--border);
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 14px;
      background: var(--bg-elevated);
    }

    .modal-close {
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-primary);
      width: 36px;
      height: 36px;
      border-radius: 10px;
      font-size: 20px;
      cursor: pointer;
      flex-shrink: 0;
    }

    .modal-body { padding: 24px; overflow-y: auto; display: flex; flex-direction: column; gap: 20px; }

    .kc-section { background: var(--bg-elevated); border: 1px solid var(--border); border-radius: 14px; padding: 16px 18px; }
    .kc-section h3 { font-size: 0.98rem; color: var(--accent); margin-bottom: 10px; display: flex; align-items: center; gap: 8px; text-transform: uppercase; letter-spacing: 0.03em; }
    .kc-core { font-size: 1.08rem; font-weight: 700; line-height: 1.5; }
    .kc-list { padding-left: 20px; display: flex; flex-direction: column; gap: 8px; }
    .kc-script { white-space: pre-line; color: var(--text-secondary); line-height: 1.75; }

    .modal-footer {
      padding: 14px 24px;
      border-top: 1px solid var(--border);
      background: var(--bg-elevated);
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      justify-content: space-between;
      align-items: center;
    }

    /* ==========================================================================
       Modal Flipbook Viewer 3D Tự Chủ (Đọc Toàn Văn + Lật Trang 3D — Không Mở Drive)
       ========================================================================== */
    .flipbook-backdrop {
      position: fixed;
      inset: 0;
      z-index: 98;
      background: rgba(10, 9, 8, 0.84);
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 2vh 2.5vw;
      opacity: 0;
      visibility: hidden;
      pointer-events: none;
      transition: opacity 0.22s ease, visibility 0.22s ease;
    }

    .flipbook-backdrop.open { opacity: 1; visibility: visible; pointer-events: auto; }

    .flipbook-dialog {
      width: 95vw;
      max-width: 1700px;
      height: 92vh;
      background: #14161b;
      color: #f5f2ec;
      border-radius: 18px;
      border: 1px solid rgba(255, 236, 209, 0.16);
      box-shadow: 0 28px 72px rgba(0, 0, 0, 0.72);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      transform: scale(0.97) translateY(10px);
      transition: transform 0.24s cubic-bezier(0.16, 1, 0.3, 1);
    }

    .flipbook-backdrop.open .flipbook-dialog { transform: scale(1) translateY(0); }

    .flipbook-dialog:fullscreen,
    .flipbook-dialog:-webkit-full-screen {
      width: 100vw;
      height: 100vh;
      max-width: none;
      border-radius: 0;
      border: none;
    }

    .flipbook-header {
      padding: 8px 14px;
      background: linear-gradient(180deg, #22252d 0%, #191b21 100%);
      border-bottom: 1px solid rgba(255, 255, 255, 0.1);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      flex-shrink: 0;
    }

    .flipbook-title-group { display: flex; align-items: center; gap: 8px; min-width: 0; flex: 1 1 220px; }
    .flipbook-book-info { min-width: 0; }

    .flipbook-book-title { font-size: 0.95rem; font-weight: 800; color: #fff9f0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 24vw; }
    .flipbook-book-author { font-size: 0.75rem; color: #b7b0a6; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

    .flipbook-mode-badge { font-size: 0.72rem; font-weight: 700; padding: 3px 9px; border-radius: 999px; white-space: nowrap; }
    .flipbook-mode-badge.mode-full { background: rgba(16, 185, 129, 0.2); border: 1px solid rgba(52, 211, 153, 0.45); color: #a7f3d0; }
    .flipbook-mode-badge.mode-3d { background: rgba(217, 155, 78, 0.22); border: 1px solid rgba(235, 177, 103, 0.52); color: #ffd596; }

    .flipbook-controls { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

    .fb-btn {
      border: 1px solid rgba(255, 255, 255, 0.16);
      background: rgba(255, 255, 255, 0.07);
      color: #f3efe9;
      padding: 5px 9px;
      border-radius: 9px;
      font-size: 0.77rem;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 4px;
      transition: all 0.15s ease;
      white-space: nowrap;
    }

    .fb-btn:hover { background: rgba(217, 155, 78, 0.24); border-color: #ebb167; color: #fff; }
    .fb-btn.active-mode { background: rgba(217, 155, 78, 0.3); border-color: #ebb167; color: #ffe3b8; }

    .fb-btn-close { background: rgba(225, 29, 72, 0.2); border-color: rgba(244, 63, 94, 0.48); color: #fecdd3; }
    .fb-btn-close:hover { background: #e11d48; border-color: #e11d48; color: #fff; }

    .flipbook-stage {
      position: relative;
      flex: 1;
      width: 100%;
      background: radial-gradient(ellipse at center, #262933 0%, #14161c 70%, #0e1014 100%);
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }

    /* Khung Sách 3D bao quanh trình đọc toàn văn */
    .fullbook-3d-frame {
      display: none;
      flex: 1;
      flex-direction: column;
      width: 100%;
      height: 100%;
      padding: 12px 22px 10px;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }

    .fullbook-3d-frame.active { display: flex; }

    .fullbook-status-bar {
      width: 100%;
      max-width: 1240px;
      background: rgba(28, 31, 39, 0.9);
      border: 1px solid rgba(255, 255, 255, 0.1);
      border-radius: 10px;
      padding: 6px 14px;
      font-size: 0.78rem;
      color: #c8c0b4;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      flex-shrink: 0;
    }

    .book-casing-3d {
      position: relative;
      width: 100%;
      max-width: 1240px;
      height: 100%;
      background: #23262f;
      border-radius: 12px;
      padding: 8px 12px;
      border: 2px solid rgba(217, 155, 78, 0.34);
      box-shadow:
        -10px 0 0 -2px #dcd2be,
        -14px 0 0 -4px #b8ab92,
        10px 0 0 -2px #dcd2be,
        14px 0 0 -4px #b8ab92,
        0 24px 52px rgba(0, 0, 0, 0.65);
      overflow: hidden;
      display: flex;
    }

    .flipbook-iframe {
      width: 100%;
      height: 100%;
      border: 0;
      border-radius: 6px;
      background: #1b1d22;
      flex: 1;
    }

    /* Lớp chắn góc trên phải để ngăn tuyệt đối nút Pop-out mở trực tiếp Drive */
    .drive-popout-shield {
      position: absolute;
      top: 8px;
      right: 12px;
      width: 68px;
      height: 54px;
      z-index: 5;
      background: linear-gradient(135deg, rgba(28, 30, 38, 0.94), rgba(20, 22, 28, 0.98));
      border-bottom-left-radius: 12px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: #d99b4e;
      font-size: 0.85rem;
      font-weight: 700;
      pointer-events: auto;
      user-select: none;
      box-shadow: -2px 2px 10px rgba(0, 0, 0, 0.45);
    }

    .native-3d-workspace {
      display: none;
      flex: 1;
      flex-direction: column;
      align-items: center;
      justify-content: space-between;
      width: 100%;
      height: 100%;
      padding: 12px 14px 10px;
      overflow: hidden;
      position: relative;
    }

    .native-3d-workspace.active { display: flex; }

    .native-3d-viewport {
      flex: 1;
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: auto;
      perspective: 2200px;
      padding: 6px;
    }

    .book-3d-shell { transition: transform 0.2s ease; transform-origin: center center; filter: drop-shadow(0 24px 36px rgba(0, 0, 0, 0.62)); }

    .fb-page { background: #fbf7ee; color: #211b15; overflow: hidden; user-select: none; border: 1px solid #dfd3bd; }
    .fb-page.--left { border-right: 0; box-shadow: inset -12px 0 22px -12px rgba(45, 30, 10, 0.22); }
    .fb-page.--right { border-left: 0; box-shadow: inset 12px 0 22px -12px rgba(45, 30, 10, 0.22); }

    .fb-page-pdf { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; background: #fdfaf3; position: relative; }
    .fb-page-pdf canvas { max-width: 100%; max-height: 100%; width: auto; height: auto; display: block; }

    .fb-page-spinner {
      position: absolute;
      inset: 0;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 8px;
      color: #7c6d5c;
      font-size: 0.85rem;
      background: #fbf7ee;
    }

    .fb-cover {
      width: 100%;
      height: 100%;
      background: linear-gradient(145deg, #2d1d10 0%, #56361b 52%, #392312 100%);
      color: #fff6e6;
      padding: 26px 22px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      position: relative;
      border: 2px solid #b58446;
      box-shadow: inset 0 0 0 6px rgba(219, 174, 108, 0.18), inset 14px 0 28px rgba(0, 0, 0, 0.45);
    }

    .fb-cover-ribbon { font-size: 0.72rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #f4cc8e; border-bottom: 1px solid rgba(244, 204, 142, 0.35); padding-bottom: 8px; }
    .fb-cover-main { text-align: center; padding: 14px 8px; }
    .fb-cover-cat { display: inline-block; padding: 4px 12px; border-radius: 999px; background: rgba(244, 204, 142, 0.16); border: 1px solid rgba(244, 204, 142, 0.42); color: #ffe0ae; font-size: 0.74rem; font-weight: 700; margin-bottom: 14px; }
    .fb-cover-title { font-family: "Segoe UI", system-ui, sans-serif; font-size: clamp(1.24rem, 2.1vw, 1.75rem); font-weight: 800; line-height: 1.28; color: #fff5df; text-shadow: 0 2px 10px rgba(0, 0, 0, 0.4); margin-bottom: 10px; }
    .fb-cover-author { font-size: 0.92rem; color: #ebd0a3; }
    .fb-cover-footer { border-top: 1px solid rgba(244, 204, 142, 0.28); padding-top: 10px; font-size: 0.76rem; color: rgba(255, 243, 222, 0.8); display: flex; justify-content: space-between; align-items: center; }

    .fb-sheet {
      width: 100%;
      height: 100%;
      padding: 15px 18px 13px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      background:
        radial-gradient(circle at 20% 20%, rgba(255, 255, 255, 0.45), transparent 55%),
        linear-gradient(180deg, #fdfaf3 0%, #f4ebd9 100%);
      color: #261e16;
      overflow-y: auto;
    }
    .fb-sheet-header { font-size: 0.69rem; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: #8f5c23; border-bottom: 1px solid #e4d6be; padding-bottom: 5px; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .fb-sheet-header span:first-child { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .fb-sheet-header span:last-child { white-space: nowrap; flex-shrink: 0; }
    .fb-sheet-content { flex: 1; font-size: 0.85rem; line-height: 1.56; }
    .fb-sheet-content h4 { font-family: "Segoe UI", system-ui, sans-serif; font-size: 0.98rem; font-weight: 800; color: #5e3811; margin-bottom: 7px; }
    .fb-quote-box { background: #f2e7d2; border-left: 4px solid #9c6628; padding: 9px 12px; border-radius: 0 10px 10px 0; font-size: 0.88rem; font-weight: 600; color: #2f2316; margin-bottom: 11px; }
    .fb-dropcap::first-letter { float: left; font-family: "Segoe UI", system-ui, sans-serif; font-size: 2.3rem; line-height: 0.88; font-weight: 800; color: #8f5c23; padding: 3px 7px 0 0; }
    .fb-prose-para { margin-bottom: 9px; color: #2f261c; text-align: justify; }
    .fb-bullet-list { padding-left: 18px; display: flex; flex-direction: column; gap: 6px; }
    .fb-toc-list { list-style: none; padding: 0; display: flex; flex-direction: column; gap: 5px; margin: 7px 0 8px; }
    .fb-toc-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 5px 9px;
      border-radius: 8px;
      background: rgba(156, 102, 40, 0.08);
      border: 1px solid rgba(156, 102, 40, 0.18);
      color: #4f2f0d;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
      transition: background 0.15s ease;
    }
    .fb-toc-item span:last-child { white-space: nowrap; flex-shrink: 0; }
    .fb-toc-item:hover { background: rgba(156, 102, 40, 0.18); }
    .fb-cta-card {
      background: linear-gradient(135deg, #2d1d10 0%, #4d3017 100%);
      color: #fff6e6;
      border-radius: 12px;
      padding: 14px 16px;
      border: 1px solid rgba(235, 177, 103, 0.45);
      display: flex;
      flex-direction: column;
      gap: 10px;
      margin-top: 8px;
    }
    .fb-inline-btn {
      border: 1px solid rgba(235, 177, 103, 0.65);
      background: rgba(235, 177, 103, 0.22);
      color: #ffe5b8;
      padding: 8px 12px;
      border-radius: 9px;
      font-size: 0.82rem;
      font-weight: 700;
      cursor: pointer;
      text-align: center;
      transition: all 0.15s ease;
    }
    .fb-inline-btn:hover { background: #c58435; color: #fff; }
    .fb-sheet-footer { border-top: 1px solid #e4d6be; padding-top: 8px; margin-top: 10px; font-size: 0.74rem; color: #7d6d5a; display: flex; justify-content: space-between; align-items: center; }

    /* Bảng cấu hình kết nối Apps Script PDF 3D ngay trong Modal */
    .apps-script-drawer {
      display: none;
      width: 100%;
      background: #1d2028;
      border-bottom: 1px solid rgba(235, 177, 103, 0.3);
      padding: 12px 16px;
      font-size: 0.82rem;
      color: #dfd8cd;
      gap: 10px;
      flex-direction: column;
    }
    .apps-script-drawer.open { display: flex; }
    .apps-script-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .apps-script-input {
      flex: 1 1 320px;
      padding: 7px 11px;
      border-radius: 9px;
      border: 1px solid rgba(255, 255, 255, 0.2);
      background: rgba(0, 0, 0, 0.32);
      color: #fff;
      font-size: 0.82rem;
      outline: none;
    }
    .apps-script-input:focus { border-color: #ebb167; }

    .native-3d-bar {
      width: 100%;
      max-width: 1020px;
      background: rgba(28, 31, 39, 0.92);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 14px;
      padding: 7px 12px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      margin-top: 8px;
      flex-shrink: 0;
    }

    .nav-3d-group { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
    .page-jump-input { width: 56px; padding: 4px 6px; border-radius: 7px; border: 1px solid rgba(255, 255, 255, 0.22); background: rgba(255, 255, 255, 0.08); color: #fff; font-size: 0.82rem; font-weight: 700; text-align: center; }

    .flipbook-loader {
      position: absolute;
      inset: 0;
      z-index: 6;
      background: rgba(18, 19, 24, 0.92);
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 14px;
      color: #e7dfd3;
      transition: opacity 0.22s ease, visibility 0.22s ease;
    }

    .flipbook-loader.hidden { opacity: 0; visibility: hidden; pointer-events: none; }
    .spinner-3d { width: 44px; height: 44px; border-radius: 50%; border: 3px solid rgba(217, 155, 78, 0.22); border-top-color: #ebb167; animation: flipbookSpin 0.85s linear infinite; }
    @keyframes flipbookSpin { to { transform: rotate(360deg); } }

    .drop-hint-banner {
      position: absolute;
      inset: 14px;
      z-index: 8;
      border: 2px dashed #ebb167;
      border-radius: 16px;
      background: rgba(20, 22, 28, 0.9);
      display: none;
      align-items: center;
      justify-content: center;
      flex-direction: column;
      gap: 10px;
      color: #ffe3b8;
      font-weight: 700;
      pointer-events: none;
    }
    .drop-hint-banner.active { display: flex; }

    @media (max-width: 480px) { .fb-btn span.hide-mobile { display: none; } }

    @media (max-width: 768px) {
      .flipbook-backdrop { padding: 0; }
      .flipbook-dialog { width: 100vw; height: 100dvh; max-height: 100dvh; border-radius: 0; border: none; }
      .flipbook-header { padding: 8px 12px; }
      .flipbook-book-title { max-width: 82vw; font-size: 0.92rem; }
      .fullbook-3d-frame { padding: 6px; }
      .book-casing-3d { padding: 4px; box-shadow: none; }
      .native-3d-workspace { padding: 6px; }
      .fb-sheet { padding: 14px 16px; }
      .book-cover-stage { height: 230px; }
      .book-3d-cover { width: 142px; height: 200px; }
    }

    /* Sticky Bottom Audio Player (Hiển thị xuyên suốt cả trên trang chủ và khung đọc Karaoke) */
    .audio-bar {
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      z-index: 91;
      background: var(--player-bg);
      backdrop-filter: blur(16px);
      border-top: 1px solid var(--accent-border);
      box-shadow: 0 -8px 26px rgba(0, 0, 0, 0.16);
      padding: 10px 16px;
    }

    .audio-inner { max-width: 1360px; margin: 0 auto; display: grid; grid-template-columns: minmax(180px, 1.05fr) minmax(260px, 1.75fr) auto; align-items: center; gap: 12px; }
    @media (max-width: 960px) {
      .audio-inner { grid-template-columns: 1fr; gap: 8px; }
      body { padding-bottom: 215px; }
      .ab-container { margin-bottom: 225px; }
      .studio-toast { bottom: 205px; right: 12px; left: 12px; max-width: none; }
    }

    .track-info { min-width: 0; }
    .track-title { font-weight: 700; font-size: 0.94rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .track-sub { font-size: 0.8rem; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .player-center { display: flex; flex-direction: column; gap: 5px; }
    .transport-btns { display: flex; align-items: center; justify-content: center; gap: 10px; }

    .ctrl-btn { border: 1px solid var(--border); background: var(--bg-surface); color: var(--text-primary); padding: 5px 10px; border-radius: 9px; font-size: 0.8rem; font-weight: 700; cursor: pointer; }
    .ctrl-btn:hover { border-color: var(--accent); color: var(--accent); }
    .play-main-btn { background: var(--accent); border-color: var(--accent); color: #fff; padding: 7px 18px; border-radius: 999px; font-size: 0.88rem; }
    .play-main-btn:hover { background: var(--accent-hover); color: #fff; }

    .timeline-row { display: flex; align-items: center; gap: 10px; font-size: 0.78rem; color: var(--text-muted); font-variant-numeric: tabular-nums; }
    .timeline-row input[type="range"] { flex: 1; accent-color: var(--accent); cursor: pointer; height: 5px; }
    .player-extra { display: flex; align-items: center; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }

    .speed-select { border: 1px solid var(--border); background: var(--bg-surface); color: var(--text-primary); padding: 5px 8px; border-radius: 8px; font-size: 0.8rem; font-weight: 700; cursor: pointer; }
    .autonext-btn.active { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
    .bgm-mixer-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 3px 8px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--bg-surface);
    }
    .bgm-toggle-btn.active {
      background: rgba(16, 185, 129, 0.14);
      border-color: rgba(16, 185, 129, 0.45);
      color: #059669;
    }
    html[data-theme="dark"] .bgm-toggle-btn.active { color: #6ee7b7; }
    .bgm-vol-slider {
      width: 68px;
      accent-color: var(--accent);
      cursor: pointer;
      height: 4px;
    }
    .bgm-vol-label {
      font-size: 0.74rem;
      font-weight: 700;
      color: var(--text-muted);
      min-width: 30px;
      font-variant-numeric: tabular-nums;
    }

    /* ==========================================================================
       Giao diện Sách Nói (Chuẩn mẫu RadioSach.Com)
       ========================================================================== */
    .ab-backdrop {
      position: fixed;
      inset: 0;
      z-index: 88;
      background: #141416;
      color: #f4f4f5;
      display: none;
      flex-direction: column;
      overflow-y: auto;
    }
    .ab-backdrop.open { display: flex; }

    .ab-topbar {
      position: sticky;
      top: 0;
      z-index: 5;
      background: #141416;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
      padding: 10px 20px;
    }
    .ab-topbar-inner {
      max-width: 1120px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }
    .ab-brand {
      display: flex;
      align-items: center;
      gap: 9px;
      font-weight: 800;
      font-size: 1rem;
      color: #facc15;
      white-space: nowrap;
    }
    .ab-nav-filters {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .ab-nav-select {
      background: #232328;
      color: #e4e4e7;
      border: 1px solid rgba(255, 255, 255, 0.14);
      border-radius: 8px;
      padding: 6px 10px;
      font-size: 0.8rem;
      font-weight: 600;
      max-width: 175px;
      cursor: pointer;
    }
    .ab-back-btn {
      background: rgba(224, 122, 56, 0.18);
      border: 1px solid rgba(224, 122, 56, 0.52);
      color: #fed7aa;
      border-radius: 999px;
      padding: 7px 14px;
      font-size: 0.82rem;
      font-weight: 700;
      cursor: pointer;
    }
    .ab-back-btn:hover { background: #e07a38; color: #fff; }

    .ab-container {
      width: 100%;
      max-width: 1140px;
      margin: 18px auto 155px;
      padding: 0 18px;
      display: flex;
      flex-direction: column;
      gap: 0;
    }

    .ab-hero-card {
      background: #1e1e22;
      border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 14px 14px 0 0;
      padding: 24px;
      display: grid;
      grid-template-columns: 205px 1fr;
      gap: 26px;
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.42);
    }
    @media (max-width: 720px) {
      .ab-hero-card { grid-template-columns: 1fr; padding: 18px; gap: 18px; }
      .ab-cover-col { max-width: 205px; margin: 0 auto; }
    }

    .ab-cover-col { display: flex; flex-direction: column; align-items: center; gap: 10px; }
    .ab-cover-box {
      position: relative;
      width: 100%;
      border-radius: 8px;
      overflow: hidden;
      background: #141416;
      box-shadow: 0 14px 30px rgba(0, 0, 0, 0.55);
      border: 1px solid rgba(255, 255, 255, 0.12);
    }
    .ab-cover-box img { display: block; width: 100%; height: auto; object-fit: cover; }
    .ab-duration-badge {
      position: absolute;
      top: 8px;
      left: 8px;
      background: rgba(20, 20, 22, 0.9);
      color: #facc15;
      border: 1px solid rgba(250, 204, 21, 0.48);
      border-radius: 6px;
      padding: 3px 8px;
      font-size: 0.76rem;
      font-weight: 800;
      font-variant-numeric: tabular-nums;
      backdrop-filter: blur(4px);
    }
    .ab-listen-meta {
      font-size: 0.85rem;
      color: #d4d4d8;
      display: flex;
      align-items: center;
      gap: 7px;
      font-weight: 600;
    }

    .ab-meta-col { display: flex; flex-direction: column; justify-content: space-between; gap: 12px; }
    .ab-book-title { font-size: clamp(1.38rem, 2.4vw, 1.85rem); font-weight: 800; color: #ffffff; line-height: 1.25; }
    .ab-meta-list { display: flex; flex-direction: column; gap: 6px; font-size: 0.9rem; color: #a1a1aa; }
    .ab-meta-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .ab-meta-label { color: #a1a1aa; font-weight: 600; }
    .ab-meta-orange { color: #e07a38; font-weight: 700; }
    .ab-summary { font-size: 0.94rem; color: #d4d4d8; line-height: 1.65; }
    .ab-flip-pill {
      background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
      color: #ffffff;
      border: none;
      border-radius: 999px;
      padding: 6px 16px;
      font-size: 0.84rem;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      margin-left: 8px;
      vertical-align: middle;
      box-shadow: 0 6px 16px rgba(37, 99, 235, 0.35);
    }
    .ab-flip-pill:hover { background: #1e40af; }

    /* Copper Audio Player (#8c583a) + Episode List (#6e4228) */
    .ab-player-card {
      background: #8c583a;
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-top: none;
      border-radius: 0 0 14px 14px;
      box-shadow: 0 22px 48px rgba(0, 0, 0, 0.5);
      overflow: hidden;
    }
    .ab-top-seek-track {
      width: 100%;
      line-height: 0;
      background: rgba(0, 0, 0, 0.28);
    }
    .ab-seek-slider {
      width: 100%;
      display: block;
      -webkit-appearance: none;
      appearance: none;
      height: 8px;
      background: rgba(255, 255, 255, 0.24);
      outline: none;
      cursor: pointer;
      margin: 0;
    }
    .ab-seek-slider::-webkit-slider-thumb {
      -webkit-appearance: none;
      appearance: none;
      width: 16px;
      height: 14px;
      border-radius: 3px;
      background: #facc15;
      border: 1px solid #fef08a;
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.45);
      cursor: pointer;
    }
    .ab-seek-slider::-moz-range-thumb {
      width: 16px;
      height: 14px;
      border-radius: 3px;
      background: #facc15;
      border: 1px solid #fef08a;
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.45);
      cursor: pointer;
    }

    .ab-player-controls-box {
      background: #8c583a;
      padding: 12px 22px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .ab-time-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.9rem;
      font-style: italic;
      color: #ffffff;
      font-variant-numeric: tabular-nums;
      font-weight: 700;
    }
    .ab-now-center {
      text-align: center;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 10px;
      padding: 4px 0 6px;
    }
    .ab-now-chapter { font-weight: 800; font-size: 0.98rem; color: #fffbeb; }
    .ab-play-big {
      width: 70px;
      height: 54px;
      border-radius: 14px;
      border: 1px solid rgba(255, 255, 255, 0.85);
      background: linear-gradient(180deg, #ffffff 0%, #e4e4e7 100%);
      color: #18181b;
      font-size: 1.55rem;
      font-weight: 900;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      box-shadow: 0 10px 22px rgba(0, 0, 0, 0.32);
      transition: transform 0.14s ease;
    }
    .ab-play-big:hover { transform: scale(1.05); }

    .ab-sub-controls-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      font-size: 0.8rem;
      color: #fef3c7;
    }
    .ab-sub-right { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; justify-content: flex-end; margin-left: auto; }
    .ab-ctrl-btn {
      background: rgba(0, 0, 0, 0.24);
      border: 1px solid rgba(255, 255, 255, 0.22);
      color: #fff7ed;
      padding: 5px 10px;
      border-radius: 8px;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
    }
    .ab-ctrl-btn:hover { background: rgba(250, 204, 21, 0.24); border-color: #facc15; }
    .ab-speed-select {
      background: rgba(0, 0, 0, 0.26);
      border: 1px solid rgba(255, 255, 255, 0.25);
      color: #fff7ed;
      border-radius: 8px;
      padding: 4px 8px;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
    }
    .ab-switch-label {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      cursor: pointer;
      font-weight: 700;
      background: rgba(0, 0, 0, 0.22);
      border: 1px solid rgba(255, 255, 255, 0.2);
      padding: 4px 10px;
      border-radius: 8px;
    }
    .ab-bgm-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      background: rgba(0, 0, 0, 0.24);
      border: 1px solid rgba(255, 255, 255, 0.22);
      padding: 4px 9px;
      border-radius: 8px;
    }
    .ab-bgm-slider {
      width: 72px;
      accent-color: #facc15;
      cursor: pointer;
      height: 4px;
    }

    .ab-chapters-head {
      padding: 10px 22px;
      background: #5b3620;
      border-top: 1px solid rgba(255, 255, 255, 0.14);
      border-bottom: 1px solid rgba(255, 255, 255, 0.12);
      display: flex;
      justify-content: space-between;
      align-items: center;
      font-size: 0.84rem;
      font-weight: 800;
      color: #fde68a;
    }
    .ab-chapters-list {
      max-height: 360px;
      overflow-y: auto;
      background: #6e4228;
      display: flex;
      flex-direction: column;
    }
    .ab-chapter-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 12px 22px;
      border: none;
      border-bottom: 1px solid rgba(255, 255, 255, 0.11);
      background: transparent;
      color: #f5f5f4;
      text-align: left;
      cursor: pointer;
      font-size: 0.92rem;
      transition: background 0.14s ease;
    }
    .ab-chapter-item:hover { background: rgba(255, 255, 255, 0.08); }
    .ab-chapter-item.active {
      background: rgba(255, 255, 255, 0.13);
      border-left: 4px solid #facc15;
      color: #facc15;
      font-weight: 800;
    }
    .ab-ch-left { display: flex; align-items: center; gap: 10px; min-width: 0; }
    .ab-ch-title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .ab-ch-right { display: flex; align-items: center; gap: 8px; flex-shrink: 0; font-size: 0.82rem; font-variant-numeric: tabular-nums; opacity: 0.92; }
    .ab-ch-tag { padding: 2px 7px; border-radius: 6px; background: rgba(0, 0, 0, 0.24); font-size: 0.72rem; }
    .ab-manual-fallback-btn { background: rgba(245, 158, 11, 0.2); border: 1px solid rgba(251, 191, 36, 0.55); color: #fde68a; border-radius: 999px; padding: 6px 14px; font-size: 0.8rem; font-weight: 700; cursor: pointer; }
    .ab-manual-fallback-btn:hover { background: rgba(245, 158, 11, 0.36); }

    /* ==========================================================================
       Khung Đọc Sách Nói Đồng Bộ Văn Bản (Karaoke Sync) Nền Giấy Kem Ấm Áp (#faf6eb)
       ========================================================================== */
    .voice-select {
      border: 1.5px solid var(--accent-border);
      background: var(--accent-soft);
      color: var(--text-primary);
      padding: 5px 10px;
      border-radius: 9px;
      font-size: 0.8rem;
      font-weight: 700;
      cursor: pointer;
      max-width: 280px;
    }
    .voice-select:focus { outline: 2px solid var(--accent); outline-offset: 1px; }

    .stop-btn {
      border-color: rgba(220, 38, 38, 0.35);
      color: #b91c1c;
    }
    html[data-theme="dark"] .stop-btn { color: #fca5a5; border-color: rgba(248, 113, 113, 0.35); }
    .stop-btn:hover { background: rgba(220, 38, 38, 0.12); border-color: #dc2626; color: #dc2626; }

    .karaoke-paper-card {
      background: #faf6eb;
      color: #2b2118;
      border: 1px solid #e2d2b5;
      border-top: none;
      box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.65);
      display: flex;
      flex-direction: column;
    }
    .karaoke-paper-header {
      background: #f1e8d4;
      border-bottom: 1px solid #dfd0b2;
      padding: 11px 22px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      color: #5a3c20;
      font-size: 0.85rem;
      font-weight: 700;
    }
    .karaoke-header-left {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .karaoke-voice-pill {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      background: #fff8e6;
      border: 1px solid #dec393;
      color: #7c4716;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 800;
    }
    .karaoke-seg-counter {
      background: rgba(140, 88, 58, 0.12);
      color: #6e3b16;
      padding: 3px 9px;
      border-radius: 7px;
      font-size: 0.78rem;
      font-variant-numeric: tabular-nums;
    }
    .karaoke-scroll-viewport {
      background: #faf6eb;
      color: #2b2118;
      max-height: 52vh;
      min-height: 290px;
      overflow-y: auto;
      padding: 22px 26px;
      scroll-behavior: smooth;
    }
    .karaoke-seg {
      background: transparent;
      padding: 12px 16px;
      margin-bottom: 10px;
      border-radius: 10px;
      border-left: 4px solid transparent;
      font-size: calc(1.06rem * var(--font-scale));
      line-height: 1.84;
      color: #2b2118;
      cursor: pointer;
      transition: background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
    }
    .karaoke-seg:hover {
      background-color: #f2ead5;
      border-left-color: #d9a76c;
    }
    .karaoke-seg.is-heading {
      font-weight: 800;
      font-size: calc(1.16rem * var(--font-scale));
      color: #6b3710;
      padding-top: 14px;
      padding-bottom: 12px;
    }
    .karaoke-seg.active {
      background-color: #fef08a;
      border-left: 4px solid #c26a27;
      box-shadow: 0 4px 14px rgba(194, 106, 39, 0.18);
      color: #1c130b;
      font-weight: 600;
    }
    .karaoke-seg-idx {
      display: inline-block;
      font-size: 0.73rem;
      font-weight: 800;
      color: #8c583a;
      background: rgba(140, 88, 58, 0.11);
      border-radius: 5px;
      padding: 1px 6px;
      margin-right: 8px;
      font-variant-numeric: tabular-nums;
      vertical-align: middle;
    }
    .karaoke-seg.active .karaoke-seg-idx {
      background: #c26a27;
      color: #ffffff;
    }
    .karaoke-empty-note {
      padding: 28px 18px;
      text-align: center;
      color: #6e5a44;
      font-size: 0.95rem;
      line-height: 1.7;
    }

    .studio-toast {
      position: fixed;
      right: 20px;
      bottom: 118px;
      z-index: 120;
      background: #1f1710;
      color: #fef3c7;
      border: 1.5px solid #e0913e;
      border-radius: 12px;
      padding: 11px 18px;
      font-size: 0.88rem;
      font-weight: 700;
      box-shadow: 0 14px 32px rgba(0, 0, 0, 0.42);
      max-width: min(92vw, 520px);
      opacity: 0;
      transform: translateY(12px);
      pointer-events: none;
      transition: opacity 0.2s ease, transform 0.2s ease;
    }
    .studio-toast.visible {
      opacity: 1;
      transform: translateY(0);
    }

    @media (max-width: 640px) {
      .ctrl-btn { min-height: 44px; min-width: 44px; padding: 8px 12px; font-size: 0.88rem; }
      .play-main-btn { min-height: 46px; padding: 9px 22px; font-size: 0.95rem; }
      .ab-ctrl-btn { min-height: 44px; padding: 8px 12px; font-size: 0.86rem; }
      .ab-play-big { width: 78px; height: 60px; font-size: 1.7rem; }
      .ab-chapter-item { min-height: 54px; padding: 14px 14px; font-size: 0.9rem; }
      .ab-seek-slider { height: 14px; }
      .ab-seek-slider::-webkit-slider-thumb { width: 24px; height: 22px; border-radius: 6px; }
      .ab-seek-slider::-moz-range-thumb { width: 24px; height: 22px; border-radius: 6px; }
      .timeline-row input[type="range"] { height: 10px; }
      .timeline-row input[type="range"]::-webkit-slider-thumb { width: 20px; height: 20px; }
      .ab-player-controls-box { padding: 12px 14px 16px; }
      .speed-select, .ab-speed-select { min-height: 40px; padding: 6px 10px; font-size: 0.86rem; }
    }
  </style>
</head>
<body>
  <!-- Thanh tiện ích đầu trang -->
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand-mini">
        <span class="brand-icon" aria-hidden="true">📖</span>
        <span>Tủ Sách Tinh Hoa - Phạm Hoàng</span>
      </div>
      <div class="toolbar-controls">
        <div class="font-group" role="group" aria-label="Điều chỉnh cỡ chữ">
          <button type="button" class="font-btn active" data-size="normal" title="Cỡ chữ tiêu chuẩn">A</button>
          <button type="button" class="font-btn" data-size="large" title="Cỡ chữ lớn">A+</button>
          <button type="button" class="font-btn" data-size="xlarge" title="Cỡ chữ rất lớn">A++</button>
        </div>
        <button type="button" class="icon-toggle-btn" id="themeToggleBtn" title="Chuyển chế độ Sáng / Tối">
          <span id="themeIcon">🌙</span>
          <span id="themeLabel">Giao diện Tối</span>
        </button>
      </div>
    </div>
  </header>

  <!-- Banner thương hiệu -->
  <section class="hero">
    <div class="hero-inner">
      <div class="hero-badge">✨ Thư viện Sách Lật 3D Toàn Văn • Sách Nói Karaoke Sync 2 Giọng Chuẩn Studio</div>
      <h1>Tủ Sách Tinh Hoa - Phạm Hoàng</h1>
      <p class="hero-sub">
        Kho tri thức tinh tuyển với trình đọc sách lật 3D toàn văn ngay trong trang, Thẻ tri thức 5 phút và Sách Nói đồng bộ từng đoạn văn (Karaoke Sync) 2 giọng đọc tự nhiên Hoài My &amp; Nam Minh.
      </p>
      <div class="stats-row" id="heroStats"></div>
      <div class="hero-preview-row" id="heroPreviewRow" style="display:none;">
        <button type="button" class="hero-preview-btn" id="heroPreviewBtn">🎙️ Nghe thử giọng Hoài My (-16 LUFS)</button>
        <span class="hero-preview-meta" id="heroPreviewMeta"></span>
      </div>
    </div>
  </section>

  <!-- Nội dung chính -->
  <main class="container">
    <section class="filter-panel" aria-label="Bộ lọc và tìm kiếm sách">
      <div class="search-status-row">
        <div class="search-box">
          <span class="search-icon" aria-hidden="true">🔍</span>
          <input
            type="search"
            id="searchInput"
            placeholder="Tìm kiếm tức thì (có dấu hoặc không dấu): tên sách, tác giả, từ khóa, tóm tắt..."
            autocomplete="off"
          />
          <button type="button" class="clear-search-btn" id="clearSearchBtn" aria-label="Xóa từ khóa">×</button>
        </div>
        <div class="status-tabs" id="statusTabs" role="tablist" aria-label="Lọc theo trạng thái đọc">
          <button type="button" class="status-tab active" data-status="all">Tất cả</button>
          <button type="button" class="status-tab" data-status="unread">Chưa đọc</button>
          <button type="button" class="status-tab" data-status="listening">Đang nghe</button>
          <button type="button" class="status-tab" data-status="favorite">❤️ Tâm đắc</button>
        </div>
      </div>
      <div class="category-bar" id="categoryBar" role="tablist" aria-label="Lọc theo 6 nhóm chủ đề"></div>
    </section>

    <div id="resultsAnchor"></div>
    <nav class="pagination-bar" id="paginationTop" aria-label="Phân trang đầu danh sách"></nav>

    <section class="books-grid" id="booksGrid" aria-live="polite"></section>

    <nav class="pagination-bar" id="paginationBottom" aria-label="Phân trang cuối danh sách"></nav>
  </main>

  <!-- Hộp thoại đọc Thẻ tri thức 5 phút -->
  <div class="modal-backdrop" id="knowledgeModal" role="dialog" aria-modal="true" aria-labelledby="modalTitle">
    <div class="modal-dialog">
      <div class="modal-header">
        <div>
          <span class="cat-badge" id="modalCatBadge"></span>
          <h2 id="modalTitle" style="margin-top:6px;font-size:1.35rem;"></h2>
          <p id="modalAuthor" style="color:var(--text-muted);font-size:0.9rem;margin-top:2px;"></p>
        </div>
        <button type="button" class="modal-close" id="closeModalBtn" aria-label="Đóng hộp thoại">×</button>
      </div>
      <div class="modal-body" id="modalBody"></div>
      <div class="modal-footer" id="modalFooter"></div>
    </div>
  </div>

  <!-- Trình Đọc Sách Lật 3D Toàn Văn & Toàn Bộ Nội Dung (Không cho phép mở trực tiếp Drive) -->
  <div class="flipbook-backdrop" id="flipbookModal" role="dialog" aria-modal="true" aria-labelledby="flipbookTitle">
    <div class="flipbook-dialog" id="flipbookDialog">
      <div class="flipbook-header">
        <div class="flipbook-title-group">
          <span class="flipbook-mode-badge mode-3d" id="flipbookModeBadge">✨ Sách Lật 3D</span>
          <div class="flipbook-book-info">
            <div class="flipbook-book-title" id="flipbookTitle">Đang mở sách...</div>
            <div class="flipbook-book-author" id="flipbookAuthor"></div>
          </div>
        </div>
        <div class="flipbook-controls">
          <button type="button" class="fb-btn active-mode" id="modeFlip3DBtn" title="Đọc toàn bộ nội dung sách ở chế độ Sách Lật 3D StPageFlip">
            <span aria-hidden="true">✨</span>
            <span>Lật 3D</span>
          </button>
          <button type="button" class="fb-btn" id="modeFullBookBtn" title="Xem bản PDF gốc từ Google Drive ngay trong khung bảo vệ">
            <span aria-hidden="true">📚</span>
            <span>PDF Drive</span>
          </button>
          <button type="button" class="fb-btn" id="configAppsScriptBtn" title="Kết nối Google Apps Script để tự động chuyển 100% file PDF trên Drive sang Lật Trang 3D">
            <span aria-hidden="true">🔗</span>
            <span class="hide-mobile">Luồng 3D</span>
          </button>
          <button type="button" class="fb-btn" id="pickLocalPdfBtn" title="Chọn hoặc kéo thả file PDF từ máy tính để lật trang 3D">
            <span aria-hidden="true">📂</span>
            <span class="hide-mobile">Nạp PDF</span>
          </button>
          <input type="file" id="localPdfFileInput" accept=".pdf,application/pdf" style="display:none;" />

          <button type="button" class="fb-btn" id="flipbookFullscreenBtn" title="Chế độ đọc Toàn màn hình">
            <span aria-hidden="true">⛶</span>
            <span id="flipbookFullscreenLabel" class="hide-mobile">Toàn MH</span>
          </button>
          <button type="button" class="fb-btn fb-btn-close" id="closeFlipbookBtn" title="Đóng khung đọc sách (Phím ESC)">
            <span aria-hidden="true">✕</span>
            <span>Đóng</span>
          </button>
        </div>
      </div>

      <div class="apps-script-drawer" id="appsScriptDrawer">
        <div>
          <strong style="color:#ffd596;">🔗 Tự động chuyển 100% PDF từ Google Drive thành Sách Lật 3D (Apps Script Bridge):</strong>
          Dán URL Web App <code>/exec</code> được triển khai từ <code>scripts/apps_script_export.gs</code> (<em>Execute as: Me • Access: Anyone</em>) để trình đọc tự động nạp toàn bộ số trang PDF gốc vào StPageFlip 3D cho cả 241 cuốn.
        </div>
        <div class="apps-script-row">
          <input type="url" id="appsScriptUrlInput" class="apps-script-input" placeholder="https://script.google.com/macros/s/.../exec" />
          <button type="button" class="fb-btn active-mode" id="saveAppsScriptUrlBtn">💾 Lưu & Tải PDF 3D Ngay</button>
          <button type="button" class="fb-btn" id="closeAppsScriptDrawerBtn">Đóng</button>
        </div>
      </div>

      <div class="flipbook-stage" id="flipbookStage">
        <div class="flipbook-loader hidden" id="flipbookLoader">
          <div class="spinner-3d" aria-hidden="true"></div>
          <div id="flipbookLoaderText" style="font-size:0.92rem;font-weight:600;">Đang dựng không gian Sách Lật 3D...</div>
        </div>

        <div class="drop-hint-banner" id="dropPdfHint">
          <div style="font-size:2.4rem;">📖</div>
          <div>Thả file PDF vào đây để chuyển đổi thành Sách Lật 3D ngay lập tức!</div>
        </div>

        <!-- Khung đọc bản gốc PDF từ link Google Drive (bị khóa mở tab Drive ngoài) -->
        <div class="fullbook-3d-frame" id="fullbook3dFrame">
          <div class="book-casing-3d">
            <div class="drive-popout-shield" title="Chế độ đọc bảo vệ ngay trong trang — đã tắt mở trực tiếp sang Google Drive">🔒</div>
            <iframe
              id="flipbookIframe"
              class="flipbook-iframe"
              title="Trình đọc bản gốc PDF"
              src="about:blank"
              sandbox="allow-scripts allow-same-origin allow-forms"
              allowfullscreen="allowfullscreen"
              loading="lazy"
            ></iframe>
          </div>
          <div class="fullbook-status-bar">
            <span>🔒 Chế độ đọc khép kín ngay trong trang — đã tắt chức năng mở trực tiếp Google Drive</span>
            <span>Dùng <strong>✨ Sách Lật 3D</strong> hoặc kết nối <strong>🔗 Luồng PDF 3D</strong> để lật từng trang hiệu ứng 3D</span>
          </div>
        </div>

        <!-- Vùng Sách Lật 3D (StPageFlip + PDF.js Lazy Rendering) -->
        <div class="native-3d-workspace" id="native3dWorkspace">
          <div class="native-3d-viewport" id="native3dViewport">
            <div class="book-3d-shell" id="book3dShell"></div>
          </div>
          <div class="native-3d-bar" id="native3dBar">
            <div class="nav-3d-group">
              <button type="button" class="fb-btn" id="fbPrevPageBtn" title="Trang trước (Mũi tên trái)">◀ Trước</button>
              <span style="font-size:0.82rem;color:#d6cfc4;display:inline-flex;align-items:center;gap:5px;">
                Trang
                <input type="number" id="fbPageJumpInput" class="page-jump-input" min="1" value="1" aria-label="Nhập số trang nhảy nhanh" />
                <span id="fbTotalPagesLabel">/ 1</span>
              </span>
              <button type="button" class="fb-btn" id="fbNextPageBtn" title="Trang sau (Mũi tên phải)">Sau ▶</button>
            </div>
            <div class="nav-3d-group">
              <button type="button" class="fb-btn" id="fbLayoutModeBtn" title="Chuyển chế độ 1 trang / 2 trang mở đôi">📖 2 trang</button>
              <button type="button" class="fb-btn" id="fbZoomOutBtn" title="Thu nhỏ">➖</button>
              <span id="fbZoomLabel" style="font-size:0.8rem;color:#d6cfc4;min-width:44px;text-align:center;">100%</span>
              <button type="button" class="fb-btn" id="fbZoomInBtn" title="Phóng to">➕</button>
              <button type="button" class="fb-btn" id="fbSoundToggleBtn" title="Bật/Tắt âm thanh lật trang">🔊 Tiếng lật: Bật</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Giao diện Sách Nói Online (Chuẩn mẫu RadioSach.Com) -->
  <div class="ab-backdrop" id="audiobookModal" role="dialog" aria-modal="true" aria-labelledby="abBookTitle">
    <nav class="ab-topbar" aria-label="Điều hướng Sách Nói">
      <div class="ab-topbar-inner">
        <div class="ab-brand">
          <span aria-hidden="true">🎧</span>
          <span>Tủ Sách Tinh Hoa • Sách Nói</span>
        </div>
        <div class="ab-nav-filters">
          <select id="abNavCategory" class="ab-nav-select" aria-label="Danh Mục">
            <option value="all">Danh Mục ▾</option>
          </select>
          <select id="abNavGenre" class="ab-nav-select" aria-label="Thể Loại">
            <option value="all">Thể Loại ▾</option>
          </select>
          <select id="abNavAuthor" class="ab-nav-select" aria-label="Tác Giả">
            <option value="all">Tác Giả ▾</option>
          </select>
          <select id="abNavNarrator" class="ab-nav-select" aria-label="Giọng Đọc">
            <option value="all">Giọng Đọc ▾</option>
          </select>
          <select id="abQuickBookPicker" class="ab-nav-select" aria-label="Chọn sách nói">
            <option value="">📚 Chuyển sách...</option>
          </select>
        </div>
        <button type="button" class="ab-back-btn" id="abCloseBtn">← Quay lại Tủ Sách</button>
      </div>
    </nav>

    <div class="ab-container">
      <section class="ab-hero-card">
        <div class="ab-cover-col">
          <div class="ab-cover-box">
            <span class="ab-duration-badge" id="abDurationBadge">🕒 00:00:00</span>
            <img id="abCoverImg" src="" alt="Bìa sách nói" />
          </div>
          <div class="ab-listen-meta">
            <span>🎧</span>
            <span id="abListenStats">0 lượt nghe</span>
          </div>
        </div>
        <div class="ab-meta-col">
          <div>
            <h2 class="ab-book-title" id="abBookTitle">Đang tải sách nói...</h2>
            <div class="ab-meta-list" style="margin-top:12px;">
              <div class="ab-meta-row"><span>📂</span><span class="ab-meta-label">Danh Mục:</span><span class="ab-meta-orange" id="abMetaCategory">-</span></div>
              <div class="ab-meta-row"><span>🏷️</span><span class="ab-meta-label">Thể Loại:</span><span class="ab-meta-orange" id="abMetaGenre">-</span></div>
              <div class="ab-meta-row"><span>✍️</span><span class="ab-meta-label">Tác Giả:</span><span class="ab-meta-orange" id="abMetaAuthor">-</span></div>
              <div class="ab-meta-row"><span>🎙️</span><span class="ab-meta-label">Giọng Đọc:</span><span class="ab-meta-orange" id="abMetaNarrator">Hoài My (Trầm Ấm)</span></div>
            </div>
            <p class="ab-summary" style="margin-top:14px;">
              <span id="abSummary"></span>
              <button type="button" class="ab-flip-pill" id="abOpenFlipbookBtn">📖 Đọc Sách Hay</button>
            </p>
          </div>
          <div>
            <button type="button" class="ab-ctrl-btn" id="abOpenKnowledgeBtn" style="padding:7px 14px;">📝 Xem Thẻ Tri Thức 5 Phút</button>
          </div>
        </div>
      </section>

      <section class="karaoke-paper-card" id="karaokePaperCard" aria-label="Trang đọc sách nói đồng bộ văn bản Karaoke">
        <div class="karaoke-paper-header">
          <div class="karaoke-header-left">
            <span>📜 Đồng bộ Karaoke</span>
            <span class="karaoke-voice-pill" id="karaokeVoicePill">🎙️ Giọng: Nữ miền Nam ấm áp (Hoài My)</span>
            <span class="karaoke-seg-counter" id="karaokeSegCounter">Đoạn 0 / 0</span>
          </div>
          <span style="font-size:0.78rem;color:#7a5835;">👆 Bấm vào đoạn văn bất kỳ để tua đến đúng câu đang đọc</span>
        </div>
        <div class="karaoke-scroll-viewport" id="karaokeScrollViewport">
          <div class="karaoke-empty-note">Chọn một phần bên dưới hoặc bấm <strong>▶ Phát</strong> để đọc đồng bộ từng đoạn văn.</div>
        </div>
      </section>

      <section class="ab-player-card" aria-label="Trình phát sách nói và danh sách phần">
        <div class="ab-top-seek-track">
          <input type="range" id="abSeekSlider" class="ab-seek-slider" min="0" max="100" value="0" step="0.01" aria-label="Thanh tua tiến độ phần sách nói" />
        </div>
        <div class="ab-player-controls-box">
          <div class="ab-time-row">
            <span id="abCurrentTimeLabel">0:00:00</span>
            <span id="abTotalTimeLabel">0:00:00</span>
          </div>
          <div class="ab-now-center">
            <div class="ab-now-chapter" id="abNowChapterTitle">Chọn một phần bên dưới để bắt đầu nghe</div>
            <button type="button" class="ab-play-big" id="abPlayPauseBtn" aria-label="Phát hoặc Tạm dừng">▶</button>
            <div id="abNowModeLabel" style="font-size:0.84rem;color:#fde68a;font-weight:700;">🎙️ Sẵn sàng</div>
            <button type="button" class="ab-manual-fallback-btn" id="abManualFallbackBtn" style="display:none;">🗣️ Đọc văn bản dự phòng</button>
          </div>
          <div class="ab-sub-controls-row">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <button type="button" class="ab-ctrl-btn" id="abPrevChapterBtn" title="Phần trước">⏮ Phần trước</button>
              <button type="button" class="ab-ctrl-btn" id="abRewind15Btn" title="Lùi 15 giây">-15s</button>
              <button type="button" class="ab-ctrl-btn" id="abStopBtn" title="Dừng và về đầu phần">⏹ Dừng</button>
              <button type="button" class="ab-ctrl-btn" id="abForward15Btn" title="Tiến 15 giây">+15s</button>
              <button type="button" class="ab-ctrl-btn" id="abNextChapterBtn" title="Phần sau">Phần sau ⏭</button>
            </div>
            <div class="ab-sub-right">
              <select id="abSpeedSelect" class="ab-speed-select" aria-label="Tốc độ đọc">
                <option value="0.8">Tốc độ: 0.8x</option>
                <option value="1" selected>Tốc độ: 1.0x</option>
                <option value="1.15">Tốc độ: 1.15x</option>
                <option value="1.25">Tốc độ: 1.25x</option>
                <option value="1.5">Tốc độ: 1.5x</option>
                <option value="1.75">Tốc độ: 1.75x</option>
              </select>
              <select id="abSleepTimerSelect" class="ab-speed-select" aria-label="Hẹn giờ tắt">
                <option value="0" selected>⏰ Hẹn giờ: Tắt</option>
                <option value="15">⏰ Tắt sau 15p</option>
                <option value="30">⏰ Tắt sau 30p</option>
                <option value="45">⏰ Tắt sau 45p</option>
                <option value="60">⏰ Tắt sau 60p</option>
              </select>
              <span class="ab-bgm-pill" id="abBgmPill" title="Kênh 2: Nhạc nền thiền Dual-Channel (0% - 30%)">
                <button type="button" class="ab-ctrl-btn" id="abBgmToggleBtn" style="padding:2px 7px;border:none;background:transparent;">🪷 Thiền: Bật</button>
                <input type="range" id="abBgmVolumeSlider" class="ab-bgm-slider" min="0" max="30" value="12" step="1" aria-label="Âm lượng nhạc nền thiền" />
                <span id="abBgmVolumeLabel" style="font-size:0.75rem;font-weight:700;min-width:28px;">12%</span>
              </span>
              <label class="ab-switch-label">
                <input type="checkbox" id="abAutoNextCheckbox" checked />
                <span id="abAutoReadStatusLabel">Nghe liên tiếp: BẬT</span>
              </label>
            </div>
          </div>
        </div>
        <div class="ab-chapters-head">
          <span>📑 DANH SÁCH CÁC PHẦN SÁCH NÓI (~5 PHÚT / PHẦN)</span>
          <span id="abChaptersCountBadge">0 phần</span>
        </div>
        <div class="ab-chapters-list" id="abChaptersList"></div>
      </section>
    </div>
  </div>

  <div id="studioToast" class="studio-toast" role="status" aria-live="polite"></div>

  <!-- Thanh điều khiển Studio Karaoke cố định đáy màn hình -->
  <footer class="audio-bar" aria-label="Thanh điều khiển Sách Nói Studio Karaoke">
    <audio id="ch-voice" preload="metadata" playsinline webkit-playsinline="true" x-webkit-airplay="allow"></audio>
    <audio id="ch-bgm" loop preload="none" playsinline webkit-playsinline="true"></audio>
    <audio id="ch-preload" preload="auto" muted playsinline hidden></audio>
    <input type="file" id="localAudioFileInput" accept="audio/mpeg,audio/mp3,audio/*" hidden />
    <div class="audio-inner">
      <div class="track-info" id="trackInfoBox" style="cursor:pointer;" title="Bấm để mở trang đọc đồng bộ văn bản Karaoke">
        <div class="track-title" id="playerTitle">Chọn một cuốn sách để nghe Sách Nói Karaoke</div>
        <div class="track-sub" id="playerSub">🎙️ Studio 24kHz • Giọng: Nữ miền Nam ấm áp (Hoài My)</div>
      </div>

      <div class="player-center">
        <div class="transport-btns">
          <button type="button" class="ctrl-btn" id="prevTrackBtn" title="Phần trước">⏮</button>
          <button type="button" class="ctrl-btn" id="rewind15Btn" title="Lùi 15 giây">-15s</button>
          <button type="button" class="ctrl-btn play-main-btn" id="playPauseBtn">▶ Phát</button>
          <button type="button" class="ctrl-btn stop-btn" id="stopAudioBtn" title="Dừng phát và trở về đầu phần">⏹ Dừng</button>
          <button type="button" class="ctrl-btn" id="forward15Btn" title="Tiến 15 giây">+15s</button>
          <button type="button" class="ctrl-btn" id="nextTrackBtn" title="Phần tiếp theo">⏭</button>
        </div>
        <div class="timeline-row">
          <span id="currentTimeLabel">00:00</span>
          <input type="range" id="seekSlider" min="0" max="100" value="0" step="0.01" aria-label="Thanh tua thời gian" />
          <span id="durationLabel">00:00</span>
        </div>
      </div>

      <div class="player-extra">
        <select id="voice-select" class="voice-select" aria-label="Chọn giọng đọc">
          <option value="hoai_my">Giọng: Nữ miền Nam ấm áp (Hoài My)</option>
          <option value="nam_minh">Giọng: Nam miền Bắc trầm ấm (Nam Minh)</option>
        </select>
        <select id="speedSelect" class="speed-select" aria-label="Tốc độ phát">
          <option value="0.8">0.8x</option>
          <option value="1" selected>1.0x</option>
          <option value="1.15">1.15x</option>
          <option value="1.25">1.25x</option>
          <option value="1.5">1.5x</option>
          <option value="1.75">1.75x</option>
        </select>
        <button type="button" class="ctrl-btn autonext-btn active" id="autoNextBtn" title="Nghe liên tiếp tự chuyển phần (Preload 75%)">
          🔁 Liên tiếp: Bật
        </button>
        <select id="sleepTimerSelect" class="speed-select" aria-label="Hẹn giờ tắt ngủ">
          <option value="0" selected>⏰ Ngủ: Tắt</option>
          <option value="15">⏰ 15p</option>
          <option value="30">⏰ 30p</option>
          <option value="45">⏰ 45p</option>
          <option value="60">⏰ 60p</option>
        </select>
        <button type="button" class="ctrl-btn" id="openKaraokeBarBtn" title="Mở khung đọc đồng bộ Karaoke nền giấy kem">
          📜 Karaoke
        </button>
        <span class="bgm-mixer-pill" id="bgmMixerPill" style="display:none;" title="Kênh 2: Nhạc nền thiền (0% - 30%)">
          <button type="button" class="ctrl-btn bgm-toggle-btn active" id="bgmToggleBtn">🪷 Thiền: Bật</button>
          <input type="range" id="bgmVolumeSlider" class="bgm-vol-slider" min="0" max="30" value="12" step="1" aria-label="Âm lượng nhạc nền thiền" />
          <span class="bgm-vol-label" id="bgmVolumeLabel">12%</span>
        </span>
        <button type="button" class="ctrl-btn" id="pickLocalMp3Btn" title="Chọn file MP3 trực tiếp từ bộ nhớ máy qua Blob URL (Zero-CORS)">
          📂 MP3
        </button>
      </div>
    </div>
  </footer>

  <!-- Nạp dữ liệu & thư viện cục bộ chuẩn UTF-8 Zero-CORS; tự động fallback CDN nếu thiếu file cục bộ -->
  <script src="./vendor/page-flip.browser.min.js" onerror="var s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/page-flip@2.0.7/dist/js/page-flip.browser.min.js';document.head.appendChild(s);"></script>
  <script src="./vendor/pdf.min.js" onerror="var s=document.createElement('script');s.src='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js';document.head.appendChild(s);"></script>
  <script src="./books_data.js?v=__BUILD_TS__"></script>
  <script>
    (function () {
      "use strict";

      const META = window.TUSACH_META || {};
      const BOOKS = Array.isArray(window.BOOKS_DATA) ? window.BOOKS_DATA : [];
      const CATEGORIES = Array.isArray(META.categories) && META.categories.length
        ? META.categories
        : [
            "Tư duy & Tâm lý hành vi",
            "Kinh doanh & Chiến lược",
            "Bán hàng & Nghệ thuật thuyết phục",
            "Phát triển bản thân & Năng suất",
            "Tâm hồn & Lẽ sống",
            "Kỹ năng & Giao tiếp"
          ];
      if (window.pdfjsLib && window.location.protocol !== "file:") {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = "./vendor/pdf.worker.min.js";
      }

      const LS_THEME = "tusach_theme_v1";
      const LS_FONT = "tusach_fontsize_v1";
      const LS_STATUS = "tusach_book_status_v1";
      const LS_SPEED = "tusach_audio_speed_v1";
      const LS_AUTONEXT = "tusach_autonext_v1";
      const LS_FLIP_SOUND = "tusach_flip_sound_v1";
      const LS_PER_PAGE = "tusach_per_page_v1";
      const LS_APPS_SCRIPT = "tusach_apps_script_url_v1";
      const LS_AB_PROGRESS = "tusach_audiobook_progress_v1";
      const LS_BGM_ENABLED = "tusach_bgm_enabled_v1";
      const LS_BGM_VOL = "tusach_bgm_volume_v1";
      const LS_STUDIO_VOICE = "tusach_studio_voice_v1";
      window.TUSACH_SYNC_PARTS = window.TUSACH_SYNC_PARTS || {};

      function safeGetStorage(key, fallback) {
        try { const v = localStorage.getItem(key); return v !== null ? v : fallback; }
        catch (_) { return fallback; }
      }
      function safeSetStorage(key, val) {
        try { localStorage.setItem(key, val); } catch (_) {}
      }

      function getAppsScriptReaderUrl() {
        return String(safeGetStorage(LS_APPS_SCRIPT, "") || META.apps_script_reader_url || "").trim();
      }

      const PDF_BYTES_CACHE = new Map();

      let statusMap = {};
      try { statusMap = JSON.parse(safeGetStorage(LS_STATUS, "{}")) || {}; } catch (_) { statusMap = {}; }
      let abProgressMap = {};
      try { abProgressMap = JSON.parse(safeGetStorage(LS_AB_PROGRESS, "{}")) || {}; } catch (_) { abProgressMap = {}; }

      function saveAbProgress(slug, chapterIndex, currentTime, incListen) {
        if (!slug) return;
        const prev = abProgressMap[slug] || { chapterIndex: 0, currentTime: 0, listens: 0 };
        abProgressMap[slug] = {
          chapterIndex: Math.max(0, chapterIndex),
          currentTime: Math.max(0, Math.floor(currentTime || 0)),
          listens: (prev.listens || 0) + (incListen ? 1 : 0),
          updatedAt: Date.now()
        };
        safeSetStorage(LS_AB_PROGRESS, JSON.stringify(abProgressMap));
      }

      const defaultPerPage = parseInt(safeGetStorage(LS_PER_PAGE, String(META.books_per_page || 12)), 10);

      let state = {
        category: "all",
        status: "all",
        query: "",
        filteredBooks: [...BOOKS],
        currentPage: 1,
        perPage: [12, 24, 48].includes(defaultPerPage) ? defaultPerPage : 12,
        currentSlug: null,
        currentChapterIndex: -1,
        activeAudiobookSlug: null,
        narratorFilter: "all",
        pendingResumeSec: 0,
        currentChapterCloudUrl: "",
        currentChapterTextFallback: "",
        currentChapterHasMp3: false,
        currentBookHasMp3: false,
        currentChapterArtist: "",
        currentChapterBgm: false,
        currentChapterDurLabel: "00:00",
        currentVoiceId: safeGetStorage(LS_STUDIO_VOICE, (META.studio_audiobook && META.studio_audiobook.default_voice_id) || "hoai_my") || "hoai_my",
        activeSyncDoc: null,
        currentPartObj: null,
        activeSegments: [],
        currentSegIdx: 0,
        preloadedNextKey: "",
        isSwitchingVoice: false,
        toastTimerId: null,
        isScrubbing: false,
        lastSavedProgressAt: 0,
        speechQueueToken: 0,
        sleepTimerId: null,
        autoNextTimerId: null,
        isPlaying: false,
        usingWebSpeech: false,
        speechUtterance: null,
        speechStartTimestamp: 0,
        speechTimer: null,
        autoNext: safeGetStorage(LS_AUTONEXT, "1") !== "0",
        playbackRate: parseFloat(safeGetStorage(LS_SPEED, "1")) || 1.0,
        flipbookOpen: false,
        flipbookLoadTimer: null,
        activeFlipSlug: null,
        activeViewMode: "3d", // "3d" (mặc định) | "full"
        pageFlipInstance: null,
        pdfDoc: null,
        renderedPdfPages: new Set(),
        renderingPdfPages: new Set(),
        zoomLevel: 1.0,
        forceSinglePage: window.innerWidth <= 768,
        currentAspectRatio: 0.71,
        flipSoundEnabled: safeGetStorage(LS_FLIP_SOUND, "1") !== "0",
        audioCtx: null
      };

      const SEARCH_INDEX = new Map();
      function normalizeSearch(str) {
        return String(str || "")
          .toLowerCase()
          .normalize("NFD")
          .replace(/[\\u0300-\\u036f]/g, "")
          .replace(/đ/g, "d");
      }
      BOOKS.forEach((b) => {
        const card = b.knowledge_card || {};
        const key = b.book_id || b.slug;
        SEARCH_INDEX.set(
          key,
          normalizeSearch([
            b.title,
            b.author,
            b.category,
            (b.tags || []).join(" "),
            b.core_message || card.core_message || "",
            b.summary_short || (card.three_line_summary || []).join(" ")
          ].join(" "))
        );
      });

      // DOM Elements
      const heroStatsEl = document.getElementById("heroStats");
      const categoryBarEl = document.getElementById("categoryBar");
      const statusTabsEl = document.getElementById("statusTabs");
      const searchInputEl = document.getElementById("searchInput");
      const clearSearchBtnEl = document.getElementById("clearSearchBtn");
      const resultsAnchorEl = document.getElementById("resultsAnchor");
      const paginationTopEl = document.getElementById("paginationTop");
      const paginationBottomEl = document.getElementById("paginationBottom");
      const booksGridEl = document.getElementById("booksGrid");

      const chVoiceEl = document.getElementById("ch-voice");
      const chBgmEl = document.getElementById("ch-bgm");
      const chPreloadEl = document.getElementById("ch-preload");
      const audioEl = chVoiceEl;
      const localAudioFileInputEl = document.getElementById("localAudioFileInput");
      const bgmMixerPillEl = document.getElementById("bgmMixerPill");
      const abBgmPillEl = document.getElementById("abBgmPill");
      const bgmToggleBtnEl = document.getElementById("bgmToggleBtn");
      const bgmVolumeSliderEl = document.getElementById("bgmVolumeSlider");
      const bgmVolumeLabelEl = document.getElementById("bgmVolumeLabel");
      const abBgmToggleBtnEl = document.getElementById("abBgmToggleBtn");
      const abBgmVolumeSliderEl = document.getElementById("abBgmVolumeSlider");
      const abBgmVolumeLabelEl = document.getElementById("abBgmVolumeLabel");
      const pickLocalMp3BtnEl = document.getElementById("pickLocalMp3Btn");
      const trackInfoBoxEl = document.getElementById("trackInfoBox");
      const playerTitleEl = document.getElementById("playerTitle");
      const playerSubEl = document.getElementById("playerSub");
      const playPauseBtnEl = document.getElementById("playPauseBtn");
      const stopAudioBtnEl = document.getElementById("stopAudioBtn");
      const rewind15BtnEl = document.getElementById("rewind15Btn");
      const forward15BtnEl = document.getElementById("forward15Btn");
      const prevTrackBtnEl = document.getElementById("prevTrackBtn");
      const nextTrackBtnEl = document.getElementById("nextTrackBtn");
      const seekSliderEl = document.getElementById("seekSlider");
      const currentTimeLabelEl = document.getElementById("currentTimeLabel");
      const durationLabelEl = document.getElementById("durationLabel");
      const voiceSelectEl = document.getElementById("voice-select");
      const speedSelectEl = document.getElementById("speedSelect");
      const sleepTimerSelectEl = document.getElementById("sleepTimerSelect");
      const autoNextBtnEl = document.getElementById("autoNextBtn");
      const openKaraokeBarBtnEl = document.getElementById("openKaraokeBarBtn");
      const studioToastEl = document.getElementById("studioToast");
      const karaokePaperCardEl = document.getElementById("karaokePaperCard");
      const karaokeVoicePillEl = document.getElementById("karaokeVoicePill");
      const karaokeSegCounterEl = document.getElementById("karaokeSegCounter");
      const karaokeScrollViewportEl = document.getElementById("karaokeScrollViewport");

      /* ==========================================================================
         Blob URL Registry & HTML5 Dual-Channel Audio Mixer (Voice + BGM 12%)
         ========================================================================== */
      class BlobAudioRegistry {
        constructor() {
          this.map = new Map();
          this._onUnload = () => this.revokeAll();
          window.addEventListener("beforeunload", this._onUnload);
          window.addEventListener("pagehide", this._onUnload);
        }

        register(key, blob) {
          this.revoke(key);
          const url = URL.createObjectURL(blob);
          this.map.set(String(key), {
            url,
            size: blob && blob.size ? Number(blob.size) : 0,
            type: (blob && blob.type) || "audio/mpeg",
            createdAt: Date.now()
          });
          return url;
        }

        registerLocalFile(key, file) {
          return this.register(key, file);
        }

        get(key) {
          const entry = this.map.get(String(key));
          return entry ? entry.url : "";
        }

        has(key) {
          return this.map.has(String(key));
        }

        revoke(key) {
          const k = String(key);
          const entry = this.map.get(k);
          if (entry && entry.url) {
            try { URL.revokeObjectURL(entry.url); } catch (_) {}
          }
          this.map.delete(k);
        }

        revokeByPrefix(prefix, keepKey) {
          const p = String(prefix);
          for (const k of Array.from(this.map.keys())) {
            if (k.startsWith(p) && k !== String(keepKey || "")) {
              this.revoke(k);
            }
          }
        }

        revokeAll() {
          for (const k of Array.from(this.map.keys())) {
            this.revoke(k);
          }
        }

        size() {
          return this.map.size;
        }

        isSameOriginHttp(url) {
          if (!url || window.location.protocol === "file:") return false;
          try {
            const parsed = new URL(url, window.location.href);
            return (parsed.protocol === "http:" || parsed.protocol === "https:") && parsed.origin === window.location.origin;
          } catch (_) {
            return false;
          }
        }

        async fetchAndRegisterBlob(key, url) {
          if (!url || window.location.protocol === "file:") return "";
          if (!this.isSameOriginHttp(url)) return "";
          const existing = this.get(key);
          if (existing) return existing;
          try {
            const resp = await fetch(url, { mode: "cors", cache: "default" });
            if (!resp.ok) return "";
            const blob = await resp.blob();
            return this.register(key, blob);
          } catch (_) {
            return "";
          }
        }

        resolvePlaybackUrl(key, primaryUrl, fallbackUrl) {
          const cached = this.get(key);
          if (cached) {
            return { url: cached, isBlob: true, rawUrl: primaryUrl || fallbackUrl || "" };
          }
          return { url: primaryUrl || fallbackUrl || "", isBlob: false, rawUrl: primaryUrl || fallbackUrl || "" };
        }
      }

      class DualChannelAudioMixer {
        constructor(voiceEl, bgmEl, registry, bgmTracks) {
          this.voiceEl = voiceEl;
          this.bgmEl = bgmEl;
          this.registry = registry;
          this.bgmTracks = Array.isArray(bgmTracks) ? bgmTracks.filter(Boolean) : [];
          this.hasBgmFiles = this.bgmTracks.length > 0;
          this.currentBgmIdx = 0;
          this.bgmEnabled = this.hasBgmFiles && safeGetStorage(LS_BGM_ENABLED, "1") !== "0";
          const storedVol = parseFloat(safeGetStorage(LS_BGM_VOL, "0.12"));
          this.bgmBaseVolume = Number.isFinite(storedVol) ? Math.min(0.30, Math.max(0.0, storedVol)) : 0.12;
          this.unlocked = false;
          this.hasVoiceSession = false;
          this.isSwitching = false;
          this.fadeRafId = 0;
          this.SILENT_WAV_URI = "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

          this._prepareInitialBgmSource();
          this.syncBgmControlsUI();
          this._bindFirstGestureUnlock();
        }

        _bindFirstGestureUnlock() {
          const onFirstGesture = () => {
            this.unlockAllAudioChannels(false);
          };
          window.addEventListener("pointerdown", onFirstGesture, { capture: true, once: true, passive: true });
          window.addEventListener("click", onFirstGesture, { capture: true, once: true, passive: true });
          window.addEventListener("keydown", onFirstGesture, { capture: true, once: true, passive: true });
        }

        getActiveBgmRawUrl() {
          if (!this.hasBgmFiles) return "";
          return this.bgmTracks[this.currentBgmIdx % this.bgmTracks.length] || "";
        }

        _prepareInitialBgmSource() {
          if (!this.hasBgmFiles) {
            if (bgmMixerPillEl) bgmMixerPillEl.style.display = "none";
            if (abBgmPillEl) abBgmPillEl.style.display = "none";
            return;
          }
          if (bgmMixerPillEl) bgmMixerPillEl.style.display = "inline-flex";
          if (abBgmPillEl) abBgmPillEl.style.display = "inline-flex";
          const rawBgm = this.getActiveBgmRawUrl();
          if (this.bgmEl && rawBgm && !this.bgmEl.getAttribute("src")) {
            this.bgmEl.src = rawBgm;
            try { this.bgmEl.volume = this.bgmBaseVolume; } catch (_) {}
          }
          if (rawBgm && this.registry.isSameOriginHttp(rawBgm)) {
            this.registry.fetchAndRegisterBlob("bgm:" + rawBgm, rawBgm).then((blobUrl) => {
              if (blobUrl && this.bgmEl && this.bgmEl.paused && !this.bgmEl.currentTime) {
                this.bgmEl.src = blobUrl;
              }
            });
          }
        }

        _primeElement(el, keepSrc) {
          if (!el) return;
          const hadSrc = Boolean(el.getAttribute("src"));
          const primeSrc = hadSrc ? el.getAttribute("src") : (keepSrc || this.SILENT_WAV_URI);
          el.dataset.priming = "1";
          if (!hadSrc) {
            el.src = primeSrc;
          }
          const prevVol = el.volume;
          try { el.volume = 0; } catch (_) {}
          try {
            const p = el.play();
            if (p && typeof p.then === "function") {
              p.then(() => {
                if (el === this.voiceEl) {
                  if (!this.hasVoiceSession && !hadSrc && el.src === primeSrc) {
                    el.pause();
                    el.removeAttribute("src");
                    try { el.currentTime = 0; } catch (_) {}
                  }
                } else if (!this.hasVoiceSession) {
                  el.pause();
                  try { el.currentTime = 0; } catch (_) {}
                }
                delete el.dataset.priming;
                try { el.volume = (el === this.bgmEl) ? this.bgmBaseVolume : prevVol; } catch (_) {}
              }).catch(() => {
                if (!hadSrc && el.src === primeSrc) el.removeAttribute("src");
                delete el.dataset.priming;
                try { el.volume = (el === this.bgmEl) ? this.bgmBaseVolume : prevVol; } catch (_) {}
              });
            } else {
              delete el.dataset.priming;
            }
          } catch (_) {
            delete el.dataset.priming;
            try { el.volume = (el === this.bgmEl) ? this.bgmBaseVolume : prevVol; } catch (_) {}
          }
        }

        unlockAllAudioChannels(skipVoiceChannel) {
          if (this.unlocked && skipVoiceChannel) return;
          this.unlocked = true;
          if (!skipVoiceChannel && this.voiceEl && this.voiceEl.paused && !this.voiceEl.getAttribute("src")) {
            this._primeElement(this.voiceEl, this.SILENT_WAV_URI);
          }
          if (this.hasBgmFiles && this.bgmEl && this.bgmEl.paused) {
            const rawBgm = this.getActiveBgmRawUrl();
            const bgmSrc = this.registry.get("bgm:" + rawBgm) || this.bgmEl.getAttribute("src") || rawBgm;
            if (bgmSrc) this._primeElement(this.bgmEl, bgmSrc);
          }
        }

        getElevatedDuckVolume() {
          if (!this.bgmEnabled || this.bgmBaseVolume <= 0) return 0;
          return Math.min(0.30, Math.max(0.18, Math.round(this.bgmBaseVolume * 150) / 100));
        }

        isVoicePlaying() {
          return Boolean(this.voiceEl && !this.voiceEl.paused && !this.voiceEl.ended);
        }

        rampBgmVolume(targetVol, durationMs, onComplete) {
          if (!this.bgmEl) return;
          const clampedTarget = Math.min(0.30, Math.max(0, Number(targetVol) || 0));
          if (this.fadeRafId) {
            cancelAnimationFrame(this.fadeRafId);
            this.fadeRafId = 0;
          }
          let startVol = 0;
          try { startVol = Number(this.bgmEl.volume) || 0; } catch (_) { startVol = clampedTarget; }
          if (!durationMs || Math.abs(clampedTarget - startVol) < 0.004) {
            try { this.bgmEl.volume = clampedTarget; } catch (_) {}
            if (typeof onComplete === "function") onComplete();
            return;
          }
          const t0 = performance.now();
          const step = (now) => {
            const prog = Math.min(1, (now - t0) / durationMs);
            const eased = prog < 0.5 ? 2 * prog * prog : 1 - Math.pow(-2 * prog + 2, 2) / 2;
            const nextV = startVol + (clampedTarget - startVol) * eased;
            try { this.bgmEl.volume = Math.min(0.30, Math.max(0, nextV)); } catch (_) {}
            if (prog < 1) {
              this.fadeRafId = requestAnimationFrame(step);
            } else {
              this.fadeRafId = 0;
              if (typeof onComplete === "function") onComplete();
            }
          };
          this.fadeRafId = requestAnimationFrame(step);
        }

        ensureBgmSourceReady() {
          if (!this.bgmEl || !this.hasBgmFiles) return "";
          const rawBgm = this.getActiveBgmRawUrl();
          if (!rawBgm) return "";
          const cached = this.registry.get("bgm:" + rawBgm);
          const chosen = cached || rawBgm;
          const curAttr = this.bgmEl.getAttribute("src") || "";
          if (!curAttr || curAttr === this.SILENT_WAV_URI || (cached && curAttr !== cached && this.bgmEl.paused)) {
            this.bgmEl.src = chosen;
            this.bgmEl.load();
          }
          return chosen;
        }

        syncBgmWithVoicePlay() {
          this.hasVoiceSession = true;
          this.isSwitching = false;
          if (!this.bgmEl || !this.bgmEnabled || this.bgmBaseVolume <= 0) return;
          this.ensureBgmSourceReady();
          try { this.bgmEl.volume = this.bgmBaseVolume; } catch (_) {}
          if (this.bgmEl.paused) {
            const p = this.bgmEl.play();
            if (p && typeof p.catch === "function") p.catch(() => {});
          } else {
            this.rampBgmVolume(this.bgmBaseVolume, 320);
          }
        }

        onVoicePlaying() {
          this.hasVoiceSession = true;
          this.isSwitching = false;
          if (!this.bgmEl || !this.bgmEnabled || this.bgmBaseVolume <= 0) return;
          this.ensureBgmSourceReady();
          if (this.bgmEl.paused) {
            try { this.bgmEl.volume = this.bgmBaseVolume; } catch (_) {}
            const p = this.bgmEl.play();
            if (p && typeof p.catch === "function") p.catch(() => {});
          } else {
            // Audio Ducking mượt mà xuống mức nền 12% khi giọng đọc bắt đầu
            this.rampBgmVolume(this.bgmBaseVolume, 320);
          }
        }

        onVoicePausedOrSwitching() {
          if (!this.bgmEl || !this.bgmEnabled || !this.hasVoiceSession || this.bgmBaseVolume <= 0) return;
          if (!this.bgmEl.paused) {
            // Audio Ducking nâng nhẹ nhạc nền khi tạm dừng hoặc chuyển tập
            this.rampBgmVolume(this.getElevatedDuckVolume(), 360);
          }
        }

        onBookOrPreviewEnded() {
          this.isSwitching = false;
          if (!this.bgmEl || this.bgmEl.paused) return;
          this.rampBgmVolume(0, 420, () => {
            if (!this.isVoicePlaying()) {
              this.bgmEl.pause();
            }
          });
        }

        setSwitching(flag) {
          this.isSwitching = Boolean(flag);
          if (flag) this.onVoicePausedOrSwitching();
        }

        playVoiceDirect(playKey, primaryUrl, fallbackUrl, playbackRate) {
          this.unlockAllAudioChannels(true);
          this.hasVoiceSession = true;
          this.registry.revokeByPrefix("voice:", playKey);

          const resolved = this.registry.resolvePlaybackUrl(playKey, primaryUrl, fallbackUrl);
          const chosenUrl = resolved.url;
          this.voiceEl.pause();
          this.voiceEl.setAttribute("playsinline", "");
          this.voiceEl.setAttribute("webkit-playsinline", "true");
          this.voiceEl.src = chosenUrl;
          this.voiceEl.volume = 1.0;
          this.voiceEl.playbackRate = playbackRate || 1.0;
          this.voiceEl.load();
          const playPromise = this.voiceEl.play();
          this.syncBgmWithVoicePlay();

          if (!resolved.isBlob && this.registry.isSameOriginHttp(chosenUrl)) {
            this.registry.fetchAndRegisterBlob(playKey, chosenUrl);
          }
          return { playPromise, resolved };
        }

        toggleBgm() {
          this.unlockAllAudioChannels(true);
          this.bgmEnabled = !this.bgmEnabled;
          safeSetStorage(LS_BGM_ENABLED, this.bgmEnabled ? "1" : "0");
          if (!this.bgmEnabled) {
            if (this.bgmEl) {
              this.rampBgmVolume(0, 220, () => {
                if (!this.bgmEnabled) this.bgmEl.pause();
              });
            }
          } else if (this.bgmEl) {
            this.ensureBgmSourceReady();
            const targetVol = this.isVoicePlaying() ? this.bgmBaseVolume : this.getElevatedDuckVolume();
            try { this.bgmEl.volume = targetVol; } catch (_) {}
            const p = this.bgmEl.play();
            if (p && typeof p.catch === "function") p.catch(() => {});
          }
          this.syncBgmControlsUI();
          return this.bgmEnabled;
        }

        setBgmVolumePercent(pct) {
          const clampedPct = Math.min(30, Math.max(0, Math.round(Number(pct) || 0)));
          this.bgmBaseVolume = Number((clampedPct / 100).toFixed(2));
          safeSetStorage(LS_BGM_VOL, String(this.bgmBaseVolume));
          if (this.bgmEl && !this.bgmEl.paused) {
            const target = this.isVoicePlaying() ? this.bgmBaseVolume : this.getElevatedDuckVolume();
            this.rampBgmVolume(target, 120);
          }
          this.syncBgmControlsUI();
        }

        rotateNextBgmTrack() {
          if (this.bgmTracks.length <= 1) return;
          this.currentBgmIdx = (this.currentBgmIdx + 1) % this.bgmTracks.length;
          const rawBgm = this.getActiveBgmRawUrl();
          const chosen = this.registry.get("bgm:" + rawBgm) || rawBgm;
          if (this.bgmEl) {
            const wasPlaying = !this.bgmEl.paused;
            this.bgmEl.src = chosen;
            this.bgmEl.load();
            if (wasPlaying && this.bgmEnabled) {
              const p = this.bgmEl.play();
              if (p && typeof p.catch === "function") p.catch(() => {});
            }
          }
        }

        syncBgmControlsUI() {
          const pct = Math.round(this.bgmBaseVolume * 100);
          const labelTxt = this.bgmEnabled ? "🪷 Thiền: Bật" : "🔇 Thiền: Tắt";
          if (bgmToggleBtnEl) {
            bgmToggleBtnEl.classList.toggle("active", this.bgmEnabled);
            bgmToggleBtnEl.textContent = labelTxt;
          }
          if (abBgmToggleBtnEl) {
            abBgmToggleBtnEl.textContent = labelTxt;
          }
          if (bgmVolumeSliderEl) bgmVolumeSliderEl.value = String(pct);
          if (abBgmVolumeSliderEl) abBgmVolumeSliderEl.value = String(pct);
          if (bgmVolumeLabelEl) bgmVolumeLabelEl.textContent = pct + "%";
          if (abBgmVolumeLabelEl) abBgmVolumeLabelEl.textContent = pct + "%";
        }

        getState() {
          const voiceVol = this.voiceEl ? this.voiceEl.volume : 0;
          const bgmVol = this.bgmEl ? this.bgmEl.volume : 0;
          return {
            unlocked: this.unlocked,
            bgmEnabled: this.bgmEnabled,
            bgmBaseVolume: this.bgmBaseVolume,
            voiceSrc: this.voiceEl ? (this.voiceEl.currentSrc || this.voiceEl.src || "") : "",
            voicePaused: this.voiceEl ? this.voiceEl.paused : true,
            voiceVolume: voiceVol,
            bgmSrc: this.bgmEl ? (this.bgmEl.currentSrc || this.bgmEl.src || "") : "",
            bgmPaused: this.bgmEl ? this.bgmEl.paused : true,
            bgmVolume: Number(bgmVol.toFixed(3)),
            blobCount: this.registry.size()
          };
        }
      }

      const blobRegistry = new BlobAudioRegistry();
      const dualMixer = new DualChannelAudioMixer(chVoiceEl, chBgmEl, blobRegistry, META.bgm_tracks);
      window.BlobAudioRegistry = BlobAudioRegistry;
      window.DualChannelAudioMixer = DualChannelAudioMixer;
      window.unlockAllAudioChannels = function () { return dualMixer.unlockAllAudioChannels(false); };
      window.TuSachAudio = { blobRegistry, dualMixer, unlockAllAudioChannels: window.unlockAllAudioChannels };

      const abModalEl = document.getElementById("audiobookModal");
      const abNavCategoryEl = document.getElementById("abNavCategory");
      const abNavGenreEl = document.getElementById("abNavGenre");
      const abNavAuthorEl = document.getElementById("abNavAuthor");
      const abNavNarratorEl = document.getElementById("abNavNarrator");
      const abQuickBookPickerEl = document.getElementById("abQuickBookPicker");
      const abCloseBtnEl = document.getElementById("abCloseBtn");
      const abCoverImgEl = document.getElementById("abCoverImg");
      const abDurationBadgeEl = document.getElementById("abDurationBadge");
      const abListenStatsEl = document.getElementById("abListenStats");
      const abBookTitleEl = document.getElementById("abBookTitle");
      const abMetaCategoryEl = document.getElementById("abMetaCategory");
      const abMetaGenreEl = document.getElementById("abMetaGenre");
      const abMetaAuthorEl = document.getElementById("abMetaAuthor");
      const abMetaNarratorEl = document.getElementById("abMetaNarrator");
      const abSummaryEl = document.getElementById("abSummary");
      const abOpenFlipbookBtnEl = document.getElementById("abOpenFlipbookBtn");
      const abOpenKnowledgeBtnEl = document.getElementById("abOpenKnowledgeBtn");
      const abNowChapterTitleEl = document.getElementById("abNowChapterTitle");
      const abNowModeLabelEl = document.getElementById("abNowModeLabel");
      const abManualFallbackBtnEl = document.getElementById("abManualFallbackBtn");
      const abCurrentTimeLabelEl = document.getElementById("abCurrentTimeLabel");
      const abSeekSliderEl = document.getElementById("abSeekSlider");
      const abTotalTimeLabelEl = document.getElementById("abTotalTimeLabel");
      const abPrevChapterBtnEl = document.getElementById("abPrevChapterBtn");
      const abRewind15BtnEl = document.getElementById("abRewind15Btn");
      const abPlayPauseBtnEl = document.getElementById("abPlayPauseBtn");
      const abStopBtnEl = document.getElementById("abStopBtn");
      const abForward15BtnEl = document.getElementById("abForward15Btn");
      const abNextChapterBtnEl = document.getElementById("abNextChapterBtn");
      const abSpeedSelectEl = document.getElementById("abSpeedSelect");
      const abSleepTimerSelectEl = document.getElementById("abSleepTimerSelect");
      const abAutoNextCheckboxEl = document.getElementById("abAutoNextCheckbox");
      const abAutoReadStatusLabelEl = document.getElementById("abAutoReadStatusLabel");
      const abChaptersCountBadgeEl = document.getElementById("abChaptersCountBadge");
      const abChaptersListEl = document.getElementById("abChaptersList");
      const heroPreviewRowEl = document.getElementById("heroPreviewRow");
      const heroPreviewBtnEl = document.getElementById("heroPreviewBtn");
      const heroPreviewMetaEl = document.getElementById("heroPreviewMeta");

      const modalEl = document.getElementById("knowledgeModal");
      const modalCatBadgeEl = document.getElementById("modalCatBadge");
      const modalTitleEl = document.getElementById("modalTitle");
      const modalAuthorEl = document.getElementById("modalAuthor");
      const modalBodyEl = document.getElementById("modalBody");
      const modalFooterEl = document.getElementById("modalFooter");
      const closeModalBtnEl = document.getElementById("closeModalBtn");

      const flipbookModalEl = document.getElementById("flipbookModal");
      const flipbookDialogEl = document.getElementById("flipbookDialog");
      const flipbookStageEl = document.getElementById("flipbookStage");
      const flipbookModeBadgeEl = document.getElementById("flipbookModeBadge");
      const flipbookTitleEl = document.getElementById("flipbookTitle");
      const flipbookAuthorEl = document.getElementById("flipbookAuthor");
      const modeFullBookBtnEl = document.getElementById("modeFullBookBtn");
      const modeFlip3DBtnEl = document.getElementById("modeFlip3DBtn");
      const configAppsScriptBtnEl = document.getElementById("configAppsScriptBtn");
      const appsScriptDrawerEl = document.getElementById("appsScriptDrawer");
      const appsScriptUrlInputEl = document.getElementById("appsScriptUrlInput");
      const saveAppsScriptUrlBtnEl = document.getElementById("saveAppsScriptUrlBtn");
      const closeAppsScriptDrawerBtnEl = document.getElementById("closeAppsScriptDrawerBtn");
      const pickLocalPdfBtnEl = document.getElementById("pickLocalPdfBtn");
      const localPdfFileInputEl = document.getElementById("localPdfFileInput");
      const flipbookFullscreenBtnEl = document.getElementById("flipbookFullscreenBtn");
      const flipbookFullscreenLabelEl = document.getElementById("flipbookFullscreenLabel");
      const closeFlipbookBtnEl = document.getElementById("closeFlipbookBtn");
      const flipbookLoaderEl = document.getElementById("flipbookLoader");
      const flipbookLoaderTextEl = document.getElementById("flipbookLoaderText");
      const dropPdfHintEl = document.getElementById("dropPdfHint");
      const fullbook3dFrameEl = document.getElementById("fullbook3dFrame");
      const flipbookIframeEl = document.getElementById("flipbookIframe");

      const native3dWorkspaceEl = document.getElementById("native3dWorkspace");
      const native3dViewportEl = document.getElementById("native3dViewport");
      let book3dShellEl = document.getElementById("book3dShell");
      const fbPrevPageBtnEl = document.getElementById("fbPrevPageBtn");
      const fbNextPageBtnEl = document.getElementById("fbNextPageBtn");
      const fbPageJumpInputEl = document.getElementById("fbPageJumpInput");
      const fbTotalPagesLabelEl = document.getElementById("fbTotalPagesLabel");
      const fbLayoutModeBtnEl = document.getElementById("fbLayoutModeBtn");
      const fbZoomOutBtnEl = document.getElementById("fbZoomOutBtn");
      const fbZoomInBtnEl = document.getElementById("fbZoomInBtn");
      const fbZoomLabelEl = document.getElementById("fbZoomLabel");
      const fbSoundToggleBtnEl = document.getElementById("fbSoundToggleBtn");

      function escapeHtml(str) {
        return String(str || "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }

      function syncBodyScrollLock() {
        const anyModalOpen = state.flipbookOpen || modalEl.classList.contains("open") || abModalEl.classList.contains("open");
        document.body.style.overflow = anyModalOpen ? "hidden" : "auto";
      }

      function getDrivePreviewUrl(book) {
        if (book.drive_preview_url) return book.drive_preview_url;
        const fid = String(book.drive_file_id || book.drive_id || "").trim();
        return fid ? ("https://drive.google.com/file/d/" + fid + "/preview") : "";
      }

      function playPageFlipSound() {
        if (!state.flipSoundEnabled) return;
        try {
          const AudioContextCls = window.AudioContext || window.webkitAudioContext;
          if (!AudioContextCls) return;
          if (!state.audioCtx) state.audioCtx = new AudioContextCls();
          const ctx = state.audioCtx;
          if (ctx.state === "suspended") ctx.resume();
          const dur = 0.085;
          const bufSize = Math.floor(ctx.sampleRate * dur);
          const buffer = ctx.createBuffer(1, bufSize, ctx.sampleRate);
          const data = buffer.getChannelData(0);
          for (let i = 0; i < bufSize; i++) {
            data[i] = (Math.random() * 2 - 1) * Math.sin((i / bufSize) * Math.PI) * 0.14;
          }
          const src = ctx.createBufferSource();
          src.buffer = buffer;
          const filter = ctx.createBiquadFilter();
          filter.type = "bandpass";
          filter.frequency.value = 1400;
          filter.Q.value = 0.9;
          src.connect(filter);
          filter.connect(ctx.destination);
          src.start();
        } catch (_) {}
      }

      function getBookStatus(slug) { return statusMap[slug] || "unread"; }
      function setBookStatus(slug, newStatus) {
        statusMap[slug] = newStatus;
        safeSetStorage(LS_STATUS, JSON.stringify(statusMap));
        renderHeroStats();
        applyFiltersAndRender(false);
      }

      function getCategoryIndex(cat) {
        const idx = CATEGORIES.indexOf(cat);
        return idx >= 0 ? idx % 6 : 0;
      }

      function formatSeconds(sec) {
        if (!isFinite(sec) || sec < 0) return "00:00";
        const total = Math.floor(sec);
        const h = Math.floor(total / 3600);
        const m = Math.floor((total % 3600) / 60);
        const s = total % 60;
        if (h > 0) return h + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
        return String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
      }

      function formatHMS(sec) {
        if (!isFinite(sec) || sec < 0) return "0:00:00";
        const total = Math.floor(sec);
        const h = Math.floor(total / 3600);
        const m = Math.floor((total % 3600) / 60);
        const s = total % 60;
        return h + ":" + String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
      }

      /* Theme & Font Preferences */
      function applyTheme(theme) {
        const valid = theme === "dark" ? "dark" : "light";
        document.documentElement.setAttribute("data-theme", valid);
        safeSetStorage(LS_THEME, valid);
        document.getElementById("themeIcon").textContent = valid === "dark" ? "☀️" : "🌙";
        document.getElementById("themeLabel").textContent = valid === "dark" ? "Giao diện Sáng" : "Giao diện Tối";
      }

      function applyFontSize(sizeKey) {
        const valid = ["normal", "large", "xlarge"].includes(sizeKey) ? sizeKey : "normal";
        document.documentElement.setAttribute("data-font", valid);
        safeSetStorage(LS_FONT, valid);
        document.querySelectorAll(".font-btn").forEach((btn) => {
          btn.classList.toggle("active", btn.dataset.size === valid);
        });
      }

      /* Render Hero Stats & Category Chips */
      function renderHeroStats() {
        const total = BOOKS.length;
        const chapterBooks = BOOKS.filter((b) => b.has_chapters && Array.isArray(b.chapters) && b.chapters.length > 0);
        const totalChapters = chapterBooks.reduce((acc, b) => acc + b.chapters.length, 0);
        const readyStudioBooks = BOOKS.filter((b) => b.has_studio_sync).length;
        const completeStudioBooks = BOOKS.filter((b) => b.studio_sync_complete).length;
        const readyStudioParts = BOOKS.reduce((acc, b) => acc + (b.studio_dual_ready_parts || b.studio_ready_parts || 0), 0);
        const totalStudioParts = BOOKS.reduce((acc, b) => acc + (b.studio_total_parts || 0), 0);
        const favCount = BOOKS.filter((b) => getBookStatus(b.slug) === "favorite").length;
        const listeningCount = BOOKS.filter((b) => getBookStatus(b.slug) === "listening").length;

        const studioPill = totalStudioParts > 0
          ? '<div class="stat-pill">🎙️ Sách Nói Karaoke (Hoài My &amp; Nam Minh): <strong>' + readyStudioParts + '/' + totalStudioParts + ' phần (' + completeStudioBooks + ' xong 100%, ' + readyStudioBooks + ' đang có)</strong></div>'
          : '<div class="stat-pill">🎙️ Sách Nói Studio Karaoke 2 Giọng: <strong>Đang sẵn sàng</strong></div>';

        heroStatsEl.innerHTML =
          '<div class="stat-pill">📚 Kho sách PDF: <strong>' + total + ' cuốn</strong></div>' +
          '<div class="stat-pill">📖 Đọc Sách Lật 3D Toàn Văn: <strong>' + total + '/' + total + ' sẵn sàng</strong></div>' +
          studioPill +
          '<div class="stat-pill">🔥 Đang nghe: <strong>' + listeningCount + '</strong></div>' +
          '<div class="stat-pill">❤️ Tâm đắc: <strong>' + favCount + '</strong></div>';
      }

      function renderCategoryBar() {
        const counts = { all: BOOKS.length };
        CATEGORIES.forEach((c) => { counts[c] = 0; });
        BOOKS.forEach((b) => { if (counts[b.category] !== undefined) counts[b.category]++; });

        let html =
          '<button type="button" class="cat-chip ' + (state.category === "all" ? "active" : "") + '" data-cat="all">' +
          '<span>Tất cả</span><span class="cat-count">' + counts.all + '</span></button>';

        CATEGORIES.forEach((cat) => {
          const isActive = state.category === cat ? "active" : "";
          html +=
            '<button type="button" class="cat-chip ' + isActive + '" data-cat="' + escapeHtml(cat) + '">' +
            '<span>' + escapeHtml(cat) + '</span>' +
            '<span class="cat-count">' + (counts[cat] || 0) + '</span></button>';
        });

        categoryBarEl.innerHTML = html;
      }

      /* Smart Pagination Builder */
      function buildPageNumbers(curr, totalPages) {
        if (totalPages <= 7) return Array.from({ length: totalPages }, (_, i) => i + 1);
        const pages = [1];
        const left = Math.max(2, curr - 1);
        const right = Math.min(totalPages - 1, curr + 1);
        if (left > 2) pages.push("...");
        for (let p = left; p <= right; p++) pages.push(p);
        if (right < totalPages - 1) pages.push("...");
        pages.push(totalPages);
        return pages;
      }

      function renderPaginationControls() {
        const total = state.filteredBooks.length;
        const totalPages = Math.max(1, Math.ceil(total / state.perPage));
        if (state.currentPage > totalPages) state.currentPage = totalPages;
        if (state.currentPage < 1) state.currentPage = 1;

        const startIdx = total === 0 ? 0 : (state.currentPage - 1) * state.perPage + 1;
        const endIdx = Math.min(total, state.currentPage * state.perPage);

        const summaryText = total === 0
          ? "Không tìm thấy cuốn sách nào phù hợp"
          : "Hiển thị " + startIdx + "–" + endIdx + " trên tổng số " + total + " cuốn sách";

        const perPageHtml =
          '<label class="per-page-wrap">Hiển thị: ' +
            '<select class="per-page-select" data-action="per-page" aria-label="Số sách mỗi trang">' +
              '<option value="12" ' + (state.perPage === 12 ? "selected" : "") + '>12 cuốn/trang</option>' +
              '<option value="24" ' + (state.perPage === 24 ? "selected" : "") + '>24 cuốn/trang</option>' +
              '<option value="48" ' + (state.perPage === 48 ? "selected" : "") + '>48 cuốn/trang</option>' +
            '</select>' +
          '</label>';

        const nums = buildPageNumbers(state.currentPage, totalPages);
        const numsHtml = nums.map((item) => {
          if (item === "...") return '<span class="pg-ellipsis">…</span>';
          return '<button type="button" class="pg-btn ' + (item === state.currentPage ? "active" : "") + '" data-page="' + item + '">' + item + '</button>';
        }).join("");

        const buttonsHtml =
          '<div class="page-buttons">' +
            '<button type="button" class="pg-btn" data-page="1" ' + (state.currentPage <= 1 ? "disabled" : "") + ' title="Trang đầu">« Đầu</button>' +
            '<button type="button" class="pg-btn" data-page="' + (state.currentPage - 1) + '" ' + (state.currentPage <= 1 ? "disabled" : "") + ' title="Trang trước">‹ Trước</button>' +
            numsHtml +
            '<button type="button" class="pg-btn" data-page="' + (state.currentPage + 1) + '" ' + (state.currentPage >= totalPages ? "disabled" : "") + ' title="Trang sau">Sau ›</button>' +
            '<button type="button" class="pg-btn" data-page="' + totalPages + '" ' + (state.currentPage >= totalPages ? "disabled" : "") + ' title="Trang cuối">Cuối »</button>' +
          '</div>';

        const fullBarHtml =
          '<div class="pagination-summary"><span><strong>' + summaryText + '</strong></span>' + perPageHtml + '</div>' +
          buttonsHtml;

        paginationTopEl.innerHTML = fullBarHtml;
        paginationBottomEl.innerHTML = fullBarHtml;
      }

      function applyFiltersAndRender(resetPage = true) {
        if (resetPage) state.currentPage = 1;
        const qNorm = normalizeSearch(state.query.trim());

        state.filteredBooks = BOOKS.filter((book) => {
          if (state.category !== "all" && book.category !== state.category) return false;
          const st = getBookStatus(book.slug);
          if (state.status !== "all" && st !== state.status) return false;
          if (qNorm) {
            const idxText = SEARCH_INDEX.get(book.book_id || book.slug) || "";
            if (!idxText.includes(qNorm)) return false;
          }
          return true;
        });

        renderPaginationControls();
        renderBooksGrid();
      }

      function goToPage(pageNum, shouldScroll) {
        const totalPages = Math.max(1, Math.ceil(state.filteredBooks.length / state.perPage));
        const target = Math.max(1, Math.min(totalPages, pageNum));
        if (target === state.currentPage && !shouldScroll) return;
        state.currentPage = target;
        renderPaginationControls();
        renderBooksGrid();
        if (shouldScroll && resultsAnchorEl) {
          resultsAnchorEl.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      }

      function handlePaginationInteraction(container) {
        container.addEventListener("click", function (e) {
          const btn = e.target.closest("button[data-page]");
          if (!btn || btn.disabled) return;
          const targetPage = parseInt(btn.dataset.page, 10);
          if (!isNaN(targetPage)) goToPage(targetPage, true);
        });
        container.addEventListener("change", function (e) {
          const sel = e.target.closest('select[data-action="per-page"]');
          if (!sel) return;
          const val = parseInt(sel.value, 10);
          if ([12, 24, 48].includes(val)) {
            state.perPage = val;
            safeSetStorage(LS_PER_PAGE, String(val));
            goToPage(1, true);
          }
        });
      }
      handlePaginationInteraction(paginationTopEl);
      handlePaginationInteraction(paginationBottomEl);

      /* ==========================================================================
         Bìa Sách Gốc Nguyên Bản (Giữ nguyên 100% ảnh bìa gốc từ kho sách)
         ========================================================================== */
      function getCoverImageSrc(book) {
        if (book.cover_image) return "./" + String(book.cover_image).replace(/^\\.?\\//, "");
        return "./covers/" + encodeURIComponent(book.slug || "") + ".jpg";
      }

      function makeSvgCoverDataUri(title, author) {
        const t = String(title || "Tủ Sách Tinh Hoa").slice(0, 42).replace(/[<>&"]/g, "");
        const a = String(author || "Phạm Hoàng").slice(0, 32).replace(/[<>&"]/g, "");
        const svg =
          '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="460" viewBox="0 0 320 460">' +
            '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">' +
              '<stop offset="0%" stop-color="#3a2312"/><stop offset="100%" stop-color="#1a120b"/>' +
            '</linearGradient></defs>' +
            '<rect width="320" height="460" fill="url(#g)" rx="12"/>' +
            '<rect x="16" y="16" width="288" height="428" fill="none" stroke="#e07a38" stroke-width="2" rx="8" opacity="0.6"/>' +
            '<text x="160" y="175" text-anchor="middle" fill="#fde68a" font-family="Segoe UI,sans-serif" font-size="20" font-weight="bold">' + t.slice(0, 22) + '</text>' +
            '<text x="160" y="205" text-anchor="middle" fill="#fde68a" font-family="Segoe UI,sans-serif" font-size="18" font-weight="bold">' + t.slice(22) + '</text>' +
            '<text x="160" y="340" text-anchor="middle" fill="#e07a38" font-family="Segoe UI,sans-serif" font-size="14">' + a + '</text>' +
          '</svg>';
        return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
      }
      window.__tuSachFallbackCover = makeSvgCoverDataUri;

      function buildOriginalCoverHtml(book, mode) {
        const src = getCoverImageSrc(book);
        const alt = "Bìa sách gốc " + String(book.title || "");
        const fbTitle = escapeHtml(book.title || "");
        const fbAuthor = escapeHtml(book.author || "");
        const onerrAttr = ' onerror="this.onerror=null;if(window.__tuSachFallbackCover){this.src=window.__tuSachFallbackCover(this.dataset.fbTitle,this.dataset.fbAuthor);}"';
        if (mode === "flip") {
          return (
            '<div class="fb-cover-original">' +
              '<img src="' + escapeHtml(src) + '" alt="' + escapeHtml(alt) + '" data-fb-title="' + fbTitle + '" data-fb-author="' + fbAuthor + '"' + onerrAttr + ' />' +
            '</div>'
          );
        }
        return (
          '<div class="book-cover-frame">' +
            '<div class="book-spine-crease"></div>' +
            '<img class="book-cover-img" src="' + escapeHtml(src) + '" alt="' + escapeHtml(alt) + '" loading="lazy" decoding="async" data-fb-title="' + fbTitle + '" data-fb-author="' + fbAuthor + '"' + onerrAttr + ' />' +
          '</div>'
        );
      }

      function renderBooksGrid() {
        const total = state.filteredBooks.length;
        if (!total) {
          booksGridEl.innerHTML =
            '<div class="empty-state" style="grid-column:1/-1;">' +
            '<p style="font-size:1.1rem;font-weight:700;margin-bottom:6px;">Không tìm thấy cuốn sách phù hợp</p>' +
            '<p>Hãy thử xóa bộ lọc chủ đề, trạng thái hoặc nhập từ khóa không dấu khác.</p>' +
            '</div>';
          return;
        }

        const startIdx = (state.currentPage - 1) * state.perPage;
        const pageItems = state.filteredBooks.slice(startIdx, startIdx + state.perPage);

        booksGridEl.innerHTML = pageItems
          .map((book) => {
            const slug = book.slug;
            const card = book.knowledge_card || {};
            const catIdx = getCategoryIndex(book.category);
            const st = getBookStatus(slug);
            const isCurrentPlaying = state.currentSlug === slug && state.isPlaying;
            const statusClass = st === "favorite" ? "st-favorite" : (st === "listening" ? "st-listening" : "");
            const tagsHtml = (book.tags || []).slice(0, 3).map((t) => '<span class="tag-item">#' + escapeHtml(t) + "</span>").join("");

            const studioReady = Boolean(book.has_studio_sync);
            const stTotalParts = book.studio_total_parts || 0;
            const stDualParts = book.studio_dual_ready_parts || 0;
            const stReadyParts = book.studio_ready_parts || stDualParts || 0;
            const totalEpCnt = studioReady ? stTotalParts : (Array.isArray(book.chapters) ? book.chapters.length : 0);
            const shownCnt = studioReady
              ? stReadyParts
              : (Array.isArray(book.chapters) ? book.chapters.filter((c) => c.has_audio).length : 0);

            const audioBadge = studioReady
              ? ('<span class="audio-ready-tag" style="background:rgba(16,185,129,0.14);border-color:rgba(16,185,129,0.42);color:#047857;">🎙️ Studio Karaoke (' +
                (stDualParts > 0 ? (stDualParts + ' phần 2 giọng') : (stReadyParts + ' phần')) + ')</span>')
              : ('<span class="audio-ready-tag">🎙️ ' + escapeHtml(book.narrator_name || "Hoài My & Nam Minh") + '</span>');

            const chapterBadge = studioReady
              ? '<span class="audio-ready-tag" style="cursor:pointer;" data-action="open-audiobook-autoplay" data-slug="' + escapeHtml(slug) + '" title="Mở trình đọc Sách Nói Karaoke Sync 2 giọng">🎧 ' +
                stReadyParts + '/' + stTotalParts + ' phần MP3 • ' + escapeHtml(book.studio_total_duration || book.total_audio_duration || "00:00:00") + '</span>'
              : (totalEpCnt > 0
                ? '<span class="audio-ready-tag" style="cursor:pointer;" data-action="play-chapter" data-slug="' + escapeHtml(slug) + '" data-ch-idx="0" title="Phát Tập 1">🎧 ' +
                  totalEpCnt + ' tập (' + shownCnt + '/' + totalEpCnt + ' MP3) • ' + escapeHtml(book.total_audio_duration || "00:00:00") + '</span>'
                : '');

            return (
              '<article class="book-card ' + (isCurrentPlaying ? "is-playing" : "") + '" data-slug="' + escapeHtml(slug) + '">' +
                '<div class="book-cover-stage" data-action="open-flipbook" data-slug="' + escapeHtml(slug) + '" title="Bấm vào bìa sách để mở Sách Lật 3D">' +
                  '<div class="book-3d-cover">' + buildOriginalCoverHtml(book, "card") + '</div>' +
                  '<div class="cover-stage-shelf"></div>' +
                '</div>' +
                '<div class="book-card-body">' +
                  '<div>' +
                    '<div class="card-top">' +
                      '<span class="cat-badge cat-idx-' + catIdx + '">' + escapeHtml(book.category) + '</span>' +
                      '<select class="status-select ' + statusClass + '" data-action="status" data-slug="' + escapeHtml(slug) + '" aria-label="Trạng thái đọc">' +
                        '<option value="unread" ' + (st === "unread" ? "selected" : "") + '>⚪ Chưa đọc</option>' +
                        '<option value="listening" ' + (st === "listening" ? "selected" : "") + '>🎧 Đang nghe</option>' +
                        '<option value="favorite" ' + (st === "favorite" ? "selected" : "") + '>❤️ Tâm đắc</option>' +
                      '</select>' +
                    '</div>' +
                    '<h2 class="book-title" data-action="read-card" data-slug="' + escapeHtml(slug) + '">' + escapeHtml(book.title) + '</h2>' +
                    '<div class="book-meta">' +
                      '<span>✍️ ' + escapeHtml(book.author || "Tủ Sách Tinh Hoa") + '</span>' +
                      '<span>•</span>' +
                      '<span>📄 ' + escapeHtml(book.size_display || "Sách PDF") + '</span>' +
                      audioBadge +
                      chapterBadge +
                    '</div>' +
                    '<p class="core-quote">' + escapeHtml(book.core_message || card.core_message || "") + '</p>' +
                    '<div class="tags-list">' + tagsHtml + '</div>' +
                  '</div>' +
                  '<div class="card-actions">' +
                    '<button type="button" class="btn btn-audiobook" data-action="open-audiobook" data-slug="' + escapeHtml(slug) + '">' +
                      (isCurrentPlaying ? "⏸ Đang phát Karaoke" : "🎧 Nghe Sách Nói") +
                      (totalEpCnt ? (' <span style="opacity:0.88;font-weight:600;">(' + shownCnt + '/' + totalEpCnt + ' phần)</span>') : '') +
                    '</button>' +
                    '<button type="button" class="btn btn-pdf" data-action="open-flipbook" data-slug="' + escapeHtml(slug) + '">' +
                      '📖 Đọc Sách Lật 3D' +
                    '</button>' +
                    '<button type="button" class="btn" data-action="read-card" data-slug="' + escapeHtml(slug) + '">' +
                      '📝 Thẻ Tri Thức' +
                    '</button>' +
                  '</div>' +
                '</div>' +
              '</article>'
            );
          })
          .join("");
      }

      /* ==========================================================================
         Self-Hosted 3D PageFlip Engine (PDF.js + StPageFlip + Lazy Rendering)
         ========================================================================== */
      function resetBook3dShell() {
        native3dViewportEl.innerHTML = '<div class="book-3d-shell" id="book3dShell"></div>';
        book3dShellEl = document.getElementById("book3dShell");
        return book3dShellEl;
      }

      function destroyNative3DInstance() {
        if (state.pageFlipInstance) {
          try { state.pageFlipInstance.destroy(); } catch (_) {}
          state.pageFlipInstance = null;
        }
        if (state.pdfDoc) {
          try { state.pdfDoc.destroy(); } catch (_) {}
          state.pdfDoc = null;
        }
        state.renderedPdfPages.clear();
        state.renderingPdfPages.clear();
        resetBook3dShell();
        state.zoomLevel = 1.0;
        book3dShellEl.style.transform = "scale(1)";
        fbZoomLabelEl.textContent = "100%";
      }

      function computeBookPageDimensions(aspectRatio) {
        const vpW = Math.max(300, native3dViewportEl.clientWidth - 28);
        const vpH = Math.max(340, native3dViewportEl.clientHeight - 24);
        const usePortrait = state.forceSinglePage || window.innerWidth <= 768;
        const ratio = aspectRatio || 0.71;

        if (usePortrait) {
          let w = Math.min(vpW, Math.floor(vpH * ratio));
          let h = Math.floor(w / ratio);
          if (h > vpH) { h = vpH; w = Math.floor(h * ratio); }
          return { width: Math.max(260, w), height: Math.max(340, h), usePortrait: true };
        }

        const maxSingleW = Math.floor(vpW / 2);
        let h = vpH;
        let w = Math.floor(h * ratio);
        if (w > maxSingleW) { w = maxSingleW; h = Math.floor(w / ratio); }
        return { width: Math.max(290, w), height: Math.max(380, h), usePortrait: false };
      }

      function updateLayoutModeBtnLabel() {
        fbLayoutModeBtnEl.textContent = state.forceSinglePage ? "📄 1 trang" : "📖 2 trang";
      }
      updateLayoutModeBtnLabel();

      function sync3DPageCounters() {
        if (!state.pageFlipInstance) return;
        const curr = state.pageFlipInstance.getCurrentPageIndex() + 1;
        const total = state.pageFlipInstance.getPageCount();
        fbPageJumpInputEl.max = String(total);
        fbPageJumpInputEl.value = String(curr);
        fbTotalPagesLabelEl.textContent = "/ " + total;
      }

      async function renderPdfPageOnCanvas(pageNumber) {
        if (!state.pdfDoc) return;
        if (state.renderedPdfPages.has(pageNumber) || state.renderingPdfPages.has(pageNumber)) return;
        const pageWrap = book3dShellEl.querySelector('[data-pdf-page="' + pageNumber + '"]');
        if (!pageWrap) return;

        state.renderingPdfPages.add(pageNumber);
        try {
          const pdfPage = await state.pdfDoc.getPage(pageNumber);
          const baseVp = pdfPage.getViewport({ scale: 1 });
          const targetW = pageWrap.clientWidth || 440;
          const dpr = Math.min(window.devicePixelRatio || 1, 2);
          const scale = (targetW / baseVp.width) * dpr * 1.25;
          const viewport = pdfPage.getViewport({ scale: Math.max(1.1, scale) });

          const canvas = document.createElement("canvas");
          canvas.width = Math.floor(viewport.width);
          canvas.height = Math.floor(viewport.height);
          const ctx = canvas.getContext("2d", { alpha: false });
          ctx.fillStyle = "#ffffff";
          ctx.fillRect(0, 0, canvas.width, canvas.height);

          await pdfPage.render({ canvasContext: ctx, viewport: viewport }).promise;
          pageWrap.innerHTML = "";
          pageWrap.appendChild(canvas);
          state.renderedPdfPages.add(pageNumber);
        } catch (_) {
        } finally {
          state.renderingPdfPages.delete(pageNumber);
        }
      }

      function pruneDistantPdfCanvases(centerPage, total) {
        for (const p of Array.from(state.renderedPdfPages)) {
          if (Math.abs(p - centerPage) > 8) {
            const pageWrap = book3dShellEl.querySelector('[data-pdf-page="' + p + '"]');
            if (pageWrap) {
              pageWrap.innerHTML = '<div class="fb-page-spinner"><span>Trang ' + p + ' / ' + total + '</span></div>';
            }
            state.renderedPdfPages.delete(p);
          }
        }
      }

      function prefetchNearbyPdfPages(centerPage) {
        if (!state.pdfDoc) return;
        const total = state.pdfDoc.numPages;
        const start = Math.max(1, centerPage - 2);
        const end = Math.min(total, centerPage + 2);
        for (let p = start; p <= end; p++) renderPdfPageOnCanvas(p);
        pruneDistantPdfCanvases(centerPage, total);
      }

      function initStPageFlip(dims, onFlipCallback) {
        if (!window.St || !window.St.PageFlip) throw new Error("Thư viện StPageFlip chưa sẵn sàng.");
        const pf = new window.St.PageFlip(book3dShellEl, {
          width: dims.width,
          height: dims.height,
          size: "fixed",
          minWidth: 250,
          maxWidth: 920,
          minHeight: 320,
          maxHeight: 1200,
          drawShadow: true,
          maxShadowOpacity: 0.55,
          flippingTime: 650,
          showCover: true,
          usePortrait: dims.usePortrait,
          autoSize: true,
          mobileScrollSupport: false,
          useMouseEvents: true,
          clickEventForward: true
        });
        pf.loadFromHTML(book3dShellEl.querySelectorAll(".fb-page"));
        pf.on("flip", function (ev) {
          playPageFlipSound();
          sync3DPageCounters();
          if (onFlipCallback) onFlipCallback(ev.data);
        });
        state.pageFlipInstance = pf;
        sync3DPageCounters();
      }

      async function launchPdfInto3DFlipbook(pdfSource, sourceDesc) {
        if (!window.pdfjsLib) throw new Error("Thư viện PDF.js chưa được nạp.");

        destroyNative3DInstance();
        fullbook3dFrameEl.classList.remove("active");
        flipbookIframeEl.setAttribute("src", "about:blank");
        native3dWorkspaceEl.classList.add("active");

        flipbookLoaderTextEl.textContent = "Đang chuyển đổi PDF sang Sách Lật 3D (" + sourceDesc + ")...";
        flipbookLoaderEl.classList.remove("hidden");

        const loadParams = typeof pdfSource === "string" ? { url: pdfSource } : { data: pdfSource };
        if (window.location.protocol === "file:") loadParams.disableWorker = true;

        const pdfDoc = await window.pdfjsLib.getDocument(loadParams).promise;
        state.pdfDoc = pdfDoc;

        const firstPage = await pdfDoc.getPage(1);
        const vp1 = firstPage.getViewport({ scale: 1 });
        state.currentAspectRatio = vp1.width / vp1.height;
        const dims = computeBookPageDimensions(state.currentAspectRatio);

        const frag = document.createDocumentFragment();
        for (let i = 1; i <= pdfDoc.numPages; i++) {
          const pageEl = document.createElement("div");
          pageEl.className = "fb-page";
          if (i === 1 || i === pdfDoc.numPages) pageEl.setAttribute("data-density", "hard");

          const inner = document.createElement("div");
          inner.className = "fb-page-pdf";
          inner.setAttribute("data-pdf-page", String(i));
          inner.innerHTML =
            '<div class="fb-page-spinner">' +
              '<div class="spinner-3d" style="width:28px;height:28px;border-width:2px;"></div>' +
              '<span>Trang ' + i + ' / ' + pdfDoc.numPages + '</span>' +
            '</div>';
          pageEl.appendChild(inner);
          frag.appendChild(pageEl);
        }
        book3dShellEl.appendChild(frag);

        initStPageFlip(dims, function (pageIdx) { prefetchNearbyPdfPages(pageIdx + 1); });

        await Promise.all([renderPdfPageOnCanvas(1), renderPdfPageOnCanvas(2), renderPdfPageOnCanvas(3)]);
        prefetchNearbyPdfPages(1);

        flipbookModeBadgeEl.textContent = "📖 Sách Lật 3D • PDF (" + pdfDoc.numPages + " trang)";
        flipbookModeBadgeEl.className = "flipbook-mode-badge mode-3d";
        flipbookLoaderEl.classList.add("hidden");
      }

      function splitProseFor3DPages(text, maxChars) {
        const clean = String(text || "").trim();
        if (!clean) return [];
        const chunks = [];
        const paras = clean.split(/\\n+/).map((p) => p.trim()).filter(Boolean);
        let current = "";
        for (const para of paras) {
          const sentences = para.split(/(?<=[.!?…])\\s+/);
          for (const s of sentences) {
            if (!s) continue;
            if ((current + " " + s).trim().length <= maxChars) {
              current = current ? (current + " " + s) : s;
            } else {
              if (current) chunks.push(current.trim());
              current = s;
            }
          }
          if (current) {
            chunks.push(current.trim());
            current = "";
          }
        }
        if (current) chunks.push(current.trim());
        const merged = [];
        let buf = "";
        for (const c of chunks) {
          if (buf && (buf.length + c.length + 2) <= maxChars) {
            buf = buf + "\\n" + c;
          } else {
            if (buf) merged.push(buf);
            buf = c;
          }
        }
        if (buf) merged.push(buf);
        return merged.length ? merged : [clean];
      }

      function buildKnowledge3DFlipbook(book) {
        destroyNative3DInstance();
        fullbook3dFrameEl.classList.remove("active");
        flipbookIframeEl.setAttribute("src", "about:blank");
        native3dWorkspaceEl.classList.add("active");

        const card = book.knowledge_card || {};
        const coreMsg = book.core_message || card.core_message || "";
        const summaryArr = card.three_line_summary || (book.summary_short ? [book.summary_short] : []);
        const pillars = book.key_points || card.key_pillars || [];
        const actions = book.action_steps || card.immediate_actions || [];
        const scriptFull = String(book.audio_script || card.audio_script || "").trim();

        const pillarChunks = [];
        for (let i = 0; i < pillars.length; i += 3) {
          pillarChunks.push({ startNum: i + 1, items: pillars.slice(i, i + 3) });
        }
        if (!pillarChunks.length) {
          pillarChunks.push({ startNum: 1, items: ["Mỗi chương là một mảnh ghép giúp chuyển hóa nhận thức thành hành động thực tế."] });
        }

        const scriptPages = splitProseFor3DPages(scriptFull, 490);
        const tocCh1 = 3;
        const tocCh2 = 4;
        const tocCh3 = tocCh2 + pillarChunks.length;
        const tocCh4 = tocCh3 + 1;
        const tocFullIdx = tocCh4 + Math.max(1, scriptPages.length);

        const tocRows = [
          { label: "Chương I • Thông điệp cốt lõi & Tinh túy", page: tocCh1 },
          { label: "Chương II • Hệ thống Luận điểm Xương sống", page: tocCh2 },
          { label: "Chương III • 3 Hành động Áp dụng Ngay", page: tocCh3 },
          { label: "Chương IV • Toàn văn Kịch bản Dẫn đọc (" + Math.max(1, scriptPages.length) + " trang)", page: tocCh4 },
          { label: "Phụ lục • Mở Bản PDF Toàn Văn Từ Drive", page: tocFullIdx }
        ];

        const pagesHtml = [];

        // Trang 1: Giữ nguyên ảnh bìa sách gốc
        pagesHtml.push(
          '<div class="fb-page" data-density="hard">' +
            buildOriginalCoverHtml(book, "flip") +
          '</div>'
        );

        // Trang 2: Trang Lót & Mục Lục Tương Tác
        const tagsStr = (book.tags || []).slice(0, 4).map((t) => "#" + t).join("  ");
        pagesHtml.push(
          '<div class="fb-page">' +
            '<div class="fb-sheet">' +
              '<div class="fb-sheet-header"><span>Ấn Bản Sách Lật 3D</span><span>Mục Lục</span></div>' +
              '<div class="fb-sheet-content">' +
                '<h4>📑 ' + escapeHtml(book.title) + '</h4>' +
                '<p style="font-size:0.82rem;color:#6c5c49;margin-bottom:10px;">' +
                  'Tác giả: <strong>' + escapeHtml(book.author || "Tủ Sách Tinh Hoa") + '</strong> • ' +
                  escapeHtml(book.category || "") + ' • ' + escapeHtml(book.size_display || "PDF") +
                '</p>' +
                '<ul class="fb-toc-list">' +
                  tocRows.map((row) =>
                    '<li class="fb-toc-item" data-jump-page="' + row.page + '">' +
                      '<span>' + escapeHtml(row.label) + '</span>' +
                      '<span>Trang ' + row.page + ' →</span>' +
                    '</li>'
                  ).join("") +
                '</ul>' +
                (tagsStr ? '<p style="font-size:0.76rem;color:#8f5c23;margin-top:6px;">' + escapeHtml(tagsStr) + '</p>' : '') +
              '</div>' +
              '<div class="fb-sheet-footer"><span>Tủ Sách Tinh Hoa - Phạm Hoàng</span><span>Trang 2</span></div>' +
            '</div>' +
          '</div>'
        );

        // Trang 3: Chương I
        pagesHtml.push(
          '<div class="fb-page">' +
            '<div class="fb-sheet">' +
              '<div class="fb-sheet-header"><span>' + escapeHtml(book.title) + '</span><span>Chương I</span></div>' +
              '<div class="fb-sheet-content">' +
                '<h4>💎 Thông điệp cốt lõi</h4>' +
                '<div class="fb-quote-box">' + escapeHtml(coreMsg) + '</div>' +
                '<h4>⚡ Tóm tắt tinh túy</h4>' +
                '<ul class="fb-bullet-list">' + summaryArr.map((s) => "<li>" + escapeHtml(s) + "</li>").join("") + '</ul>' +
              '</div>' +
              '<div class="fb-sheet-footer"><span>' + escapeHtml(book.author || "") + '</span><span>Trang 3</span></div>' +
            '</div>' +
          '</div>'
        );

        // Chương II: Trụ cột tư tưởng phân trang tự động
        pillarChunks.forEach((chunk, cIdx) => {
          const pageNo = tocCh2 + cIdx;
          pagesHtml.push(
            '<div class="fb-page">' +
              '<div class="fb-sheet">' +
                '<div class="fb-sheet-header"><span>Luận điểm xương sống</span><span>Chương II (' + (cIdx + 1) + '/' + pillarChunks.length + ')</span></div>' +
                '<div class="fb-sheet-content">' +
                  '<h4>🏛️ Trụ cột tư tưởng (' + (cIdx + 1) + '/' + pillarChunks.length + ')</h4>' +
                  '<ol class="fb-bullet-list" start="' + chunk.startNum + '">' +
                    chunk.items.map((p) => "<li>" + escapeHtml(p) + "</li>").join("") +
                  '</ol>' +
                '</div>' +
                '<div class="fb-sheet-footer"><span>' + escapeHtml(book.author || "") + '</span><span>Trang ' + pageNo + '</span></div>' +
              '</div>' +
            '</div>'
          );
        });

        // Chương III: 3 Hành động áp dụng ngay
        pagesHtml.push(
          '<div class="fb-page">' +
            '<div class="fb-sheet">' +
              '<div class="fb-sheet-header"><span>Ứng dụng thực chiến</span><span>Chương III</span></div>' +
              '<div class="fb-sheet-content">' +
                '<h4>🚀 3 Hành động áp dụng ngay</h4>' +
                '<ol class="fb-bullet-list">' + actions.map((a) => "<li>" + escapeHtml(a) + "</li>").join("") + '</ol>' +
              '</div>' +
              '<div class="fb-sheet-footer"><span>Tủ Sách Tinh Hoa</span><span>Trang ' + tocCh3 + '</span></div>' +
            '</div>' +
          '</div>'
        );

        // Chương IV: Toàn văn dẫn đọc (không cắt bớt)
        const proseChunks = scriptPages.length ? scriptPages : ["Nội dung đang được cập nhật."];
        proseChunks.forEach((txt, pIdx) => {
          const pageNo = tocCh4 + pIdx;
          const parasHtml = txt.split(/\\n+/).map((para, i) =>
            '<p class="fb-prose-para ' + (pIdx === 0 && i === 0 ? "fb-dropcap" : "") + '">' + escapeHtml(para) + '</p>'
          ).join("");
          pagesHtml.push(
            '<div class="fb-page">' +
              '<div class="fb-sheet">' +
                '<div class="fb-sheet-header"><span>Dẫn đọc tinh hoa</span><span>Chương IV (' + (pIdx + 1) + '/' + proseChunks.length + ')</span></div>' +
                '<div class="fb-sheet-content">' +
                  (pIdx === 0 ? '<h4>🎙️ Toàn văn bài đọc tinh hoa</h4>' : '') +
                  parasHtml +
                '</div>' +
                '<div class="fb-sheet-footer"><span>' + escapeHtml(book.title) + '</span><span>Trang ' + pageNo + '</span></div>' +
              '</div>' +
            '</div>'
          );
        });

        // Phụ lục: Kết nối đọc trọn vẹn 100% trang PDF gốc
        const hasDrivePreview = Boolean(getDrivePreviewUrl(book));
        pagesHtml.push(
          '<div class="fb-page">' +
            '<div class="fb-sheet">' +
              '<div class="fb-sheet-header"><span>Toàn Văn File PDF Gốc</span><span>Phụ lục</span></div>' +
              '<div class="fb-sheet-content">' +
                '<h4>📖 Chuyển toàn bộ trang PDF vào Sách Lật 3D</h4>' +
                '<p class="fb-prose-para">Để đọc trọn vẹn từng trang file PDF gốc của cuốn <strong>' + escapeHtml(book.title) + '</strong> ở chế độ lật trang 3D, bạn có thể chọn một trong các phương thức sau ngay tại đây:</p>' +
                '<div class="fb-cta-card">' +
                  (hasDrivePreview ? '<button type="button" class="fb-inline-btn" data-flip-action="open-drive-frame">📚 Xem Bản Gốc PDF Từ Drive Ngay Trong Khung</button>' : '') +
                  '<button type="button" class="fb-inline-btn" data-flip-action="open-apps-script">🔗 Kết Nối Apps Script Để Lật 3D Toàn Bộ Trang Drive PDF</button>' +
                  '<button type="button" class="fb-inline-btn" data-flip-action="pick-local-pdf">📂 Chọn / Kéo Thả File PDF Cục Bộ Vào Sách Lật 3D</button>' +
                '</div>' +
              '</div>' +
              '<div class="fb-sheet-footer"><span>Không mở Drive trực tiếp</span><span>Trang ' + tocFullIdx + '</span></div>' +
            '</div>' +
          '</div>'
        );

        // Bìa sau cứng 3D
        pagesHtml.push(
          '<div class="fb-page" data-density="hard">' +
            '<div class="fb-cover">' +
              '<div class="fb-cover-ribbon">Tủ Sách Tinh Hoa • Phạm Hoàng</div>' +
              '<div class="fb-cover-main">' +
                '<div class="fb-cover-cat">' + escapeHtml(book.category || "Sách Tinh Hoa") + '</div>' +
                '<div class="fb-cover-title" style="font-size:1.32rem;">' + escapeHtml(book.title) + '</div>' +
                '<p style="font-size:0.86rem;color:#f3dfc1;line-height:1.65;margin:12px 0;">' +
                  escapeHtml(coreMsg || "Mỗi trang sách là một hạt giống tư duy góp phần nâng tầm trí tuệ và bản lĩnh hành động.") +
                '</p>' +
              '</div>' +
              '<div class="fb-cover-footer"><span>' + escapeHtml(book.size_display || "Sách PDF") + '</span><span>Hết • Chúc bạn đọc sách vui!</span></div>' +
            '</div>' +
          '</div>'
        );

        book3dShellEl.innerHTML = pagesHtml.join("");
        state.currentAspectRatio = 0.72;
        const dims = computeBookPageDimensions(0.72);
        initStPageFlip(dims);

        flipbookModeBadgeEl.textContent = "✨ Sách Lật 3D (" + pagesHtml.length + " trang)";
        flipbookModeBadgeEl.className = "flipbook-mode-badge mode-3d";
        flipbookLoaderEl.classList.add("hidden");
      }

      /* ==========================================================================
         Modal Flipbook Controller (Ưu tiên mặc định Sách Lật 3D Toàn Văn)
         ========================================================================== */
      function setActiveModeButtons(mode) {
        modeFlip3DBtnEl.classList.toggle("active-mode", mode === "3d");
        modeFullBookBtnEl.classList.toggle("active-mode", mode === "full");
      }

      async function tryFetchPdfBytesFor3D(book) {
        const slug = book.slug;
        if (PDF_BYTES_CACHE.has(slug)) return PDF_BYTES_CACHE.get(slug);

        if (book.has_local_pdf && book.local_pdf && window.location.protocol !== "file:") {
          try {
            flipbookLoaderTextEl.textContent = "Đang chuyển toàn bộ trang PDF thành Sách Lật 3D...";
            flipbookLoaderEl.classList.remove("hidden");
            const relUrl = "./" + String(book.local_pdf).replace(/^\\.?\\//, "");
            const resp = await fetch(relUrl);
            if (resp.ok) {
              const bytes = new Uint8Array(await resp.arrayBuffer());
              PDF_BYTES_CACHE.set(slug, bytes);
              return bytes;
            }
          } catch (_) {}
        }

        const readerUrl = getAppsScriptReaderUrl();
        const fid = String(book.drive_file_id || book.drive_id || "").trim();
        if (readerUrl && fid) {
          try {
            flipbookLoaderTextEl.textContent = "Đang tải toàn bộ PDF từ Drive sang Sách Lật 3D...";
            flipbookLoaderEl.classList.remove("hidden");
            const resp = await fetch(readerUrl + "?id=" + encodeURIComponent(fid));
            const json = await resp.json();
            if (json && json.ok && json.base64) {
              const binStr = atob(json.base64);
              const bytes = new Uint8Array(binStr.length);
              for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
              PDF_BYTES_CACHE.set(slug, bytes);
              return bytes;
            }
          } catch (_) {}
        }
        return null;
      }

      async function activateFlip3DMode(book) {
        if (state.flipbookLoadTimer) { clearTimeout(state.flipbookLoadTimer); state.flipbookLoadTimer = null; }
        state.activeViewMode = "3d";
        setActiveModeButtons("3d");

        const pdfBytes = await tryFetchPdfBytesFor3D(book);
        if (pdfBytes && state.activeFlipSlug === book.slug && state.flipbookOpen) {
          try {
            await launchPdfInto3DFlipbook(pdfBytes, book.title);
            return;
          } catch (_) {}
        }

        if (state.activeFlipSlug === book.slug && state.flipbookOpen) {
          buildKnowledge3DFlipbook(book);
        }
      }

      async function activateFullBookMode(book) {
        destroyNative3DInstance();
        native3dWorkspaceEl.classList.remove("active");
        state.activeViewMode = "full";
        setActiveModeButtons("full");

        const pdfBytes = await tryFetchPdfBytesFor3D(book);
        if (pdfBytes && state.activeFlipSlug === book.slug && state.flipbookOpen) {
          try {
            await launchPdfInto3DFlipbook(pdfBytes, book.title);
            return;
          } catch (_) {}
        }

        // Nhúng toàn văn nội dung sách từ /preview trong khung sách 3D có sandbox + lớp chắn góc trên phải
        const previewUrl = getDrivePreviewUrl(book);
        if (!previewUrl) {
          activateFlip3DMode(book);
          return;
        }

        fullbook3dFrameEl.classList.add("active");
        flipbookModeBadgeEl.textContent = "📚 Bản Gốc PDF (Khung Bảo Vệ)";
        flipbookModeBadgeEl.className = "flipbook-mode-badge mode-full";
        flipbookLoaderTextEl.textContent = "Đang tải bản PDF gốc vào khung đọc...";
        flipbookLoaderEl.classList.remove("hidden");
        flipbookIframeEl.setAttribute("src", previewUrl);
        state.flipbookLoadTimer = setTimeout(function () {
          flipbookLoaderEl.classList.add("hidden");
        }, 5000);
      }

      function openFlipbookModal(slug, startMode = "3d") {
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;

        if (state.flipbookLoadTimer) { clearTimeout(state.flipbookLoadTimer); state.flipbookLoadTimer = null; }

        state.activeFlipSlug = slug;
        state.flipbookOpen = true;
        appsScriptDrawerEl.classList.remove("open");
        appsScriptUrlInputEl.value = getAppsScriptReaderUrl();
        flipbookModalEl.classList.add("open");
        syncBodyScrollLock();

        flipbookTitleEl.textContent = book.title;
        flipbookAuthorEl.textContent = (book.author || "Tủ Sách Tinh Hoa") + " • " + (book.category || "");

        const hasPreview = Boolean(getDrivePreviewUrl(book));
        modeFullBookBtnEl.style.display = hasPreview ? "inline-flex" : "none";

        if (startMode === "full" && hasPreview) {
          activateFullBookMode(book);
        } else {
          activateFlip3DMode(book);
        }
      }

      function closeFlipbookModal() {
        if (!state.flipbookOpen) return;
        if (state.flipbookLoadTimer) { clearTimeout(state.flipbookLoadTimer); state.flipbookLoadTimer = null; }

        const fsEl = document.fullscreenElement || document.webkitFullscreenElement;
        if (fsEl) {
          if (document.exitFullscreen) document.exitFullscreen().catch(function () {});
          else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
        }

        state.flipbookOpen = false;
        state.activeFlipSlug = null;
        flipbookModalEl.classList.remove("open");
        flipbookLoaderEl.classList.add("hidden");
        fullbook3dFrameEl.classList.remove("active");
        native3dWorkspaceEl.classList.remove("active");

        destroyNative3DInstance();
        flipbookIframeEl.setAttribute("src", "about:blank");

        syncBodyScrollLock();
      }

      function toggleFlipbookFullscreen() {
        const fsEl = document.fullscreenElement || document.webkitFullscreenElement;
        if (!fsEl) {
          if (flipbookDialogEl.requestFullscreen) flipbookDialogEl.requestFullscreen().catch(function () {});
          else if (flipbookDialogEl.webkitRequestFullscreen) flipbookDialogEl.webkitRequestFullscreen();
        } else {
          if (document.exitFullscreen) document.exitFullscreen().catch(function () {});
          else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
        }
      }

      function updateFullscreenButtonLabel() {
        const isFs = Boolean(document.fullscreenElement || document.webkitFullscreenElement);
        flipbookFullscreenLabelEl.textContent = isFs ? "Thoát TMH" : "Toàn MH";
      }

      async function handleLocalPdfSelected(file) {
        if (!file) return;
        try {
          const buf = await file.arrayBuffer();
          const bytes = new Uint8Array(buf);
          state.activeViewMode = "3d";
          setActiveModeButtons("3d");
          await launchPdfInto3DFlipbook(bytes, file.name);
        } catch (err) {
          flipbookLoaderEl.classList.add("hidden");
          alert("Không thể đọc file PDF này: " + (err && err.message ? err.message : err));
        }
      }

      modeFullBookBtnEl.addEventListener("click", function () {
        const book = BOOKS.find((b) => b.slug === state.activeFlipSlug);
        if (book) activateFullBookMode(book);
      });

      modeFlip3DBtnEl.addEventListener("click", function () {
        const book = BOOKS.find((b) => b.slug === state.activeFlipSlug);
        if (book) activateFlip3DMode(book);
      });

      configAppsScriptBtnEl.addEventListener("click", function () {
        appsScriptUrlInputEl.value = getAppsScriptReaderUrl();
        appsScriptDrawerEl.classList.toggle("open");
      });

      closeAppsScriptDrawerBtnEl.addEventListener("click", function () {
        appsScriptDrawerEl.classList.remove("open");
      });

      saveAppsScriptUrlBtnEl.addEventListener("click", function () {
        const val = appsScriptUrlInputEl.value.trim();
        safeSetStorage(LS_APPS_SCRIPT, val);
        appsScriptDrawerEl.classList.remove("open");
        const book = BOOKS.find((b) => b.slug === state.activeFlipSlug);
        if (book) activateFlip3DMode(book);
      });

      function stopIfFlipInteractive(e) {
        if (e.target.closest("[data-jump-page], [data-flip-action], button, a, input")) {
          e.stopPropagation();
        }
      }
      native3dViewportEl.addEventListener("mousedown", stopIfFlipInteractive, true);
      native3dViewportEl.addEventListener("touchstart", stopIfFlipInteractive, { capture: true, passive: true });
      native3dViewportEl.addEventListener("click", function (e) {
        const jumpEl = e.target.closest("[data-jump-page]");
        if (jumpEl && state.pageFlipInstance) {
          e.preventDefault();
          e.stopPropagation();
          const targetPage = Math.max(1, parseInt(jumpEl.getAttribute("data-jump-page"), 10) || 1);
          state.pageFlipInstance.flip(targetPage - 1);
          return;
        }
        const actEl = e.target.closest("[data-flip-action]");
        if (actEl) {
          e.preventDefault();
          e.stopPropagation();
          const act = actEl.getAttribute("data-flip-action");
          const book = BOOKS.find((b) => b.slug === state.activeFlipSlug);
          if (act === "open-drive-frame" && book) activateFullBookMode(book);
          else if (act === "open-apps-script") {
            appsScriptUrlInputEl.value = getAppsScriptReaderUrl();
            appsScriptDrawerEl.classList.add("open");
          } else if (act === "pick-local-pdf") {
            localPdfFileInputEl.value = "";
            localPdfFileInputEl.click();
          }
        }
      }, true);

      pickLocalPdfBtnEl.addEventListener("click", function () {
        localPdfFileInputEl.value = "";
        localPdfFileInputEl.click();
      });

      localPdfFileInputEl.addEventListener("change", function () {
        if (localPdfFileInputEl.files && localPdfFileInputEl.files[0]) {
          handleLocalPdfSelected(localPdfFileInputEl.files[0]);
        }
      });

      flipbookStageEl.addEventListener("dragover", function (e) { e.preventDefault(); dropPdfHintEl.classList.add("active"); });
      flipbookStageEl.addEventListener("dragleave", function (e) {
        if (e.target === flipbookStageEl || e.target === dropPdfHintEl) dropPdfHintEl.classList.remove("active");
      });
      flipbookStageEl.addEventListener("drop", function (e) {
        e.preventDefault();
        dropPdfHintEl.classList.remove("active");
        const files = e.dataTransfer && e.dataTransfer.files;
        if (files && files[0] && (/\\.pdf$/i.test(files[0].name) || files[0].type === "application/pdf")) {
          handleLocalPdfSelected(files[0]);
        }
      });

      fbLayoutModeBtnEl.addEventListener("click", function () {
        if (!state.activeFlipSlug || state.activeViewMode !== "3d") return;
        const currIdx = state.pageFlipInstance ? state.pageFlipInstance.getCurrentPageIndex() : 0;
        state.forceSinglePage = !state.forceSinglePage;
        updateLayoutModeBtnLabel();
        const book = BOOKS.find((b) => b.slug === state.activeFlipSlug);
        if (!book) return;

        if (state.pdfDoc) {
          const pdfDocRef = state.pdfDoc;
          const total = pdfDocRef.numPages;
          const dims = computeBookPageDimensions(state.currentAspectRatio);
          if (state.pageFlipInstance) {
            try { state.pageFlipInstance.destroy(); } catch (_) {}
            state.pageFlipInstance = null;
          }
          state.renderedPdfPages.clear();
          state.renderingPdfPages.clear();
          resetBook3dShell();
          const frag = document.createDocumentFragment();
          for (let i = 1; i <= total; i++) {
            const pageEl = document.createElement("div");
            pageEl.className = "fb-page";
            if (i === 1 || i === total) pageEl.setAttribute("data-density", "hard");
            const inner = document.createElement("div");
            inner.className = "fb-page-pdf";
            inner.setAttribute("data-pdf-page", String(i));
            inner.innerHTML = '<div class="fb-page-spinner"><span>Trang ' + i + ' / ' + total + '</span></div>';
            pageEl.appendChild(inner);
            frag.appendChild(pageEl);
          }
          book3dShellEl.appendChild(frag);
          initStPageFlip(dims, function (idx) { prefetchNearbyPdfPages(idx + 1); });
          state.pageFlipInstance.turnToPage(currIdx);
          prefetchNearbyPdfPages(currIdx + 1);
        } else {
          buildKnowledge3DFlipbook(book);
          if (state.pageFlipInstance && currIdx > 0) state.pageFlipInstance.turnToPage(currIdx);
        }
      });

      fbPrevPageBtnEl.addEventListener("click", function () { if (state.pageFlipInstance) state.pageFlipInstance.flipPrev(); });
      fbNextPageBtnEl.addEventListener("click", function () { if (state.pageFlipInstance) state.pageFlipInstance.flipNext(); });
      fbPageJumpInputEl.addEventListener("change", function () {
        if (!state.pageFlipInstance) return;
        const total = state.pageFlipInstance.getPageCount();
        let target = parseInt(fbPageJumpInputEl.value, 10) || 1;
        target = Math.max(1, Math.min(total, target));
        state.pageFlipInstance.turnToPage(target - 1);
        fbPageJumpInputEl.value = String(target);
      });

      function apply3DZoom(nextZoom) {
        state.zoomLevel = Math.max(0.8, Math.min(1.8, Math.round(nextZoom * 10) / 10));
        book3dShellEl.style.transform = "scale(" + state.zoomLevel + ")";
        fbZoomLabelEl.textContent = Math.round(state.zoomLevel * 100) + "%";
      }
      fbZoomInBtnEl.addEventListener("click", function () { apply3DZoom(state.zoomLevel + 0.15); });
      fbZoomOutBtnEl.addEventListener("click", function () { apply3DZoom(state.zoomLevel - 0.15); });

      function syncFlipSoundBtn() {
        fbSoundToggleBtnEl.textContent = state.flipSoundEnabled ? "🔊 Tiếng lật: Bật" : "🔇 Tiếng lật: Tắt";
      }
      syncFlipSoundBtn();
      fbSoundToggleBtnEl.addEventListener("click", function () {
        state.flipSoundEnabled = !state.flipSoundEnabled;
        safeSetStorage(LS_FLIP_SOUND, state.flipSoundEnabled ? "1" : "0");
        syncFlipSoundBtn();
      });

      flipbookIframeEl.addEventListener("load", function () {
        const currentSrc = flipbookIframeEl.getAttribute("src") || "";
        if (state.flipbookOpen && currentSrc && currentSrc !== "about:blank") {
          if (state.flipbookLoadTimer) { clearTimeout(state.flipbookLoadTimer); state.flipbookLoadTimer = null; }
          flipbookLoaderEl.classList.add("hidden");
        }
      });

      flipbookFullscreenBtnEl.addEventListener("click", toggleFlipbookFullscreen);
      document.addEventListener("fullscreenchange", updateFullscreenButtonLabel);
      document.addEventListener("webkitfullscreenchange", updateFullscreenButtonLabel);

      closeFlipbookBtnEl.addEventListener("click", closeFlipbookModal);
      flipbookModalEl.addEventListener("click", function (e) { if (e.target === flipbookModalEl) closeFlipbookModal(); });

      /* ==========================================================================
         Audio & Web Speech Engine
         ========================================================================== */
      function stopWebSpeech() {
        state.speechQueueToken++;
        if (state.autoNextTimerId) { clearTimeout(state.autoNextTimerId); state.autoNextTimerId = null; }
        if (state.speechTimer) { clearInterval(state.speechTimer); state.speechTimer = null; }
        if ("speechSynthesis" in window) { try { window.speechSynthesis.cancel(); } catch (_) {} }
        state.usingWebSpeech = false;
        state.speechUtterance = null;
      }

      function splitSpeechSegments(txt) {
        const clean = String(txt || "").replace(/\\s+/g, " ").trim();
        if (!clean) return [];
        const parts = clean.split(/(?<=[.!?…])\\s+/);
        const out = [];
        let cur = "";
        for (let i = 0; i < parts.length; i++) {
          const p = parts[i].trim();
          if (!p) continue;
          if ((cur + " " + p).trim().length <= 240) {
            cur = (cur + " " + p).trim();
          } else {
            if (cur) out.push(cur);
            cur = p.length > 260 ? p.slice(0, 260) : p;
          }
        }
        if (cur) out.push(cur);
        return out.length ? out : [clean.slice(0, 240)];
      }

      function toWebAudioUrl(raw) {
        const s = String(raw || "").trim();
        if (!s) return "";
        if (/^https?:\\/\\//i.test(s)) return s;
        return "./" + s.replace(/^\\.?\\//, "");
      }

      function showStudioToast(msg) {
        if (!studioToastEl || !msg) return;
        studioToastEl.textContent = msg;
        studioToastEl.classList.add("visible");
        if (state.toastTimerId) clearTimeout(state.toastTimerId);
        state.toastTimerId = setTimeout(function () {
          studioToastEl.classList.remove("visible");
          state.toastTimerId = null;
        }, 3800);
      }

      const STUDIO_VOICE_LABELS = {
        hoai_my: "Giọng: Nữ miền Nam ấm áp (Hoài My)",
        nam_minh: "Giọng: Nam miền Bắc trầm ấm (Nam Minh)"
      };
      const SYNC_SCRIPT_PROMISES = new Map();

      function resolveStudioAudioUrl(vData) {
        if (!vData) return "";
        const localUrl = toWebAudioUrl(vData.audio_url || "");
        const cloudUrl = String(vData.audio_cloud_url || "").trim();
        const isLocalProto = window.location.protocol === "file:" || /^(localhost|127\\.0\\.0\\.1)$/i.test(window.location.hostname || "");
        if (isLocalProto) return localUrl || cloudUrl;
        if (META.studio_over_limit && cloudUrl) return cloudUrl;
        return localUrl || cloudUrl;
      }

      function getAvailableStudioVoices(partObj) {
        if (!partObj || !partObj.voices || typeof partObj.voices !== "object") return [];
        const preferredOrder = ["hoai_my", "nam_minh"];
        const keys = [];
        preferredOrder.forEach(function (k) {
          const vd = partObj.voices[k];
          if (vd && (vd.audio_url || vd.audio_cloud_url)) keys.push(k);
        });
        Object.keys(partObj.voices).forEach(function (k) {
          if (keys.indexOf(k) === -1) {
            const vd = partObj.voices[k];
            if (vd && (vd.audio_url || vd.audio_cloud_url)) keys.push(k);
          }
        });
        return keys;
      }

      function populateVoiceSelect(partObj, chosenVoiceId) {
        if (!voiceSelectEl) return "";
        const avail = getAvailableStudioVoices(partObj);
        if (!avail.length) {
          voiceSelectEl.innerHTML = '<option value="">Chưa có MP3 Studio</option>';
          voiceSelectEl.disabled = true;
          return "";
        }
        voiceSelectEl.disabled = false;
        const pick = avail.indexOf(chosenVoiceId) !== -1 ? chosenVoiceId : avail[0];
        voiceSelectEl.innerHTML = avail.map(function (vk) {
          const vd = partObj.voices[vk] || {};
          const lbl = vd.label || STUDIO_VOICE_LABELS[vk] || vk;
          return '<option value="' + escapeHtml(vk) + '"' + (vk === pick ? " selected" : "") + '>' + escapeHtml(lbl) + '</option>';
        }).join("");
        voiceSelectEl.value = pick;
        return pick;
      }

      function highlightKaraokeSegment(segIdx, shouldScroll) {
        const segs = Array.isArray(state.activeSegments) ? state.activeSegments : [];
        if (!segs.length) {
          state.currentSegIdx = 0;
          if (karaokeSegCounterEl) karaokeSegCounterEl.textContent = "Đoạn 0 / 0";
          return;
        }
        const safeIdx = Math.max(0, Math.min(segIdx, segs.length - 1));
        state.currentSegIdx = safeIdx;
        if (karaokeSegCounterEl) karaokeSegCounterEl.textContent = "Đoạn " + (safeIdx + 1) + " / " + segs.length;
        if (!karaokeScrollViewportEl) return;
        const oldActive = karaokeScrollViewportEl.querySelector(".karaoke-seg.active");
        const nextEl = karaokeScrollViewportEl.querySelector('.karaoke-seg[data-seg-idx="' + safeIdx + '"]');
        if (oldActive && oldActive !== nextEl) oldActive.classList.remove("active");
        if (nextEl) {
          nextEl.classList.add("active");
          if (shouldScroll) {
            try {
              nextEl.scrollIntoView({ behavior: "smooth", block: "center" });
            } catch (_) {
              nextEl.scrollIntoView();
            }
          }
        }
      }

      function updateKaraokeHighlightByTime(tSec, forceScroll) {
        const segs = Array.isArray(state.activeSegments) ? state.activeSegments : [];
        if (!segs.length) return;
        const t = Math.max(0, Number(tSec) || 0);
        let foundIdx = 0;
        for (let i = 0; i < segs.length; i++) {
          const s = segs[i];
          if (t >= (s.start_sec || 0) && t < (s.end_sec || 0)) {
            foundIdx = i;
            break;
          }
          if (t >= (s.start_sec || 0)) {
            foundIdx = i;
          }
        }
        if (foundIdx !== state.currentSegIdx || forceScroll) {
          highlightKaraokeSegment(foundIdx, true);
        }
      }

      function renderKaraokeViewport(partObj, voiceData) {
        if (!karaokeScrollViewportEl) return;
        const segs = (voiceData && Array.isArray(voiceData.segments)) ? voiceData.segments : [];
        state.activeSegments = segs;
        if (karaokeVoicePillEl) {
          const vLbl = (voiceData && voiceData.label) || STUDIO_VOICE_LABELS[state.currentVoiceId] || "Hoài My";
          karaokeVoicePillEl.textContent = "🎙️ " + vLbl;
        }
        if (!segs.length) {
          const fallbackTxt = (partObj && partObj.title) ? ("Phần '" + partObj.title + "' đang chờ tạo dữ liệu Karaoke Sync.") : "Chọn một phần để bắt đầu đọc đồng bộ Karaoke.";
          karaokeScrollViewportEl.innerHTML = '<div class="karaoke-empty-note">' + escapeHtml(fallbackTxt) + '</div>';
          highlightKaraokeSegment(0, false);
          return;
        }
        karaokeScrollViewportEl.innerHTML = segs.map(function (seg, idx) {
          const cls = "karaoke-seg" + (seg.is_heading ? " is-heading" : "") + (idx === state.currentSegIdx ? " active" : "");
          return (
            '<div class="' + cls + '" data-seg-idx="' + idx + '" title="Bấm để nhảy tới mốc ' + formatSeconds(seg.start_sec || 0) + '">' +
              '<span class="karaoke-seg-idx">#' + (idx + 1) + '</span>' +
              '<span>' + escapeHtml(seg.display_text || "") + '</span>' +
            '</div>'
          );
        }).join("");
        highlightKaraokeSegment(state.currentSegIdx || 0, true);
      }

      function ensureBookSyncDoc(book) {
        const bid = String((book && (book.book_id || book.drive_file_id || book.slug)) || "").trim();
        if (!bid) return Promise.resolve(null);
        window.TUSACH_SYNC_PARTS = window.TUSACH_SYNC_PARTS || {};
        if (window.TUSACH_SYNC_PARTS[bid]) {
          return Promise.resolve(window.TUSACH_SYNC_PARTS[bid]);
        }
        if (!book.has_studio_sync && !book.studio_sync_js) {
          return Promise.resolve(null);
        }
        if (SYNC_SCRIPT_PROMISES.has(bid)) {
          return SYNC_SCRIPT_PROMISES.get(bid);
        }
        const p = new Promise(function (resolve) {
          const scriptEl = document.createElement("script");
          const relJs = book.studio_sync_js ? toWebAudioUrl(book.studio_sync_js) : ("./sync_parts/" + encodeURIComponent(bid) + ".js");
          scriptEl.src = relJs + (window.location.protocol === "file:" ? "" : ("?v=" + (META.built_at || "")));
          scriptEl.onload = function () {
            resolve((window.TUSACH_SYNC_PARTS && window.TUSACH_SYNC_PARTS[bid]) || null);
          };
          scriptEl.onerror = function () {
            resolve(null);
          };
          document.head.appendChild(scriptEl);
        });
        SYNC_SCRIPT_PROMISES.set(bid, p);
        return p;
      }

      function renderStudioPartsList(book, syncDoc) {
        const parts = Array.isArray(syncDoc && syncDoc.parts) ? syncDoc.parts : [];
        const readyCnt = parts.filter(function (p) { return getAvailableStudioVoices(p).length > 0; }).length;
        abChaptersCountBadgeEl.textContent = parts.length + " phần (" + readyCnt + "/" + parts.length + " Karaoke)";
        abChaptersListEl.innerHTML = parts.map(function (pt, idx) {
          const isCurrent = state.currentSlug === book.slug && state.currentChapterIndex === idx;
          const avail = getAvailableStudioVoices(pt);
          const hasDual = avail.indexOf("hoai_my") !== -1 && avail.indexOf("nam_minh") !== -1;
          const badgeTxt = hasDual
            ? "🎙️ 2 giọng (Hoài My • Nam Minh)"
            : (avail.length ? ("🎙️ " + (avail[0] === "nam_minh" ? "Nam Minh" : "Hoài My")) : "⏳ Đang chờ");
          const activeVoice = (pt.voices && (pt.voices[state.currentVoiceId] || pt.voices[avail[0]])) || null;
          const durTxt = (activeVoice && activeVoice.duration) || "00:00";
          return (
            '<button type="button" class="ab-chapter-item ' + (isCurrent ? "active" : "") + '" data-ab-ch-idx="' + idx + '">' +
              '<span class="ab-ch-left">' +
                '<span>' + (isCurrent && state.isPlaying ? "⏸" : "▶") + '</span>' +
                '<span class="ab-ch-title">' + escapeHtml(pt.title || ("Phần " + (idx + 1))) + '</span>' +
              '</span>' +
              '<span class="ab-ch-right">' +
                '<span class="ab-ch-tag">' + badgeTxt + '</span>' +
                '<span>' + escapeHtml(durTxt) + '</span>' +
              '</span>' +
            '</button>'
          );
        }).join("");
      }

      function maybePreloadNextStudioPart() {
        if (!state.autoNext || !chPreloadEl || !state.activeSyncDoc || !Array.isArray(state.activeSyncDoc.parts)) return;
        if (!isFinite(audioEl.duration) || audioEl.duration <= 2) return;
        if ((audioEl.currentTime / audioEl.duration) < 0.75) return;
        const nextIdx = state.currentChapterIndex + 1;
        if (nextIdx < 0 || nextIdx >= state.activeSyncDoc.parts.length) return;
        const nextPart = state.activeSyncDoc.parts[nextIdx];
        const nextAvail = getAvailableStudioVoices(nextPart);
        if (!nextAvail.length) return;
        const vKey = nextAvail.indexOf(state.currentVoiceId) !== -1 ? state.currentVoiceId : nextAvail[0];
        const nextKey = state.activeSyncDoc.book_id + ":" + nextPart.part_id + ":" + vKey;
        if (state.preloadedNextKey === nextKey) return;
        const preUrl = resolveStudioAudioUrl(nextPart.voices[vKey]);
        if (!preUrl) return;
        state.preloadedNextKey = nextKey;
        try {
          chPreloadEl.src = preUrl;
          chPreloadEl.load();
        } catch (_) {}
      }

      function playStudioPart(slug, partIdx, resumeSec, forceAutoPlay) {
        const book = BOOKS.find(function (b) { return b.slug === slug; });
        if (!book) return;
        const bid = String(book.book_id || book.drive_file_id || book.slug || "");
        const syncDoc = (window.TUSACH_SYNC_PARTS && window.TUSACH_SYNC_PARTS[bid]) || state.activeSyncDoc;
        if (!syncDoc || !Array.isArray(syncDoc.parts) || !syncDoc.parts[partIdx]) return;

        state.activeSyncDoc = syncDoc;
        const partObj = syncDoc.parts[partIdx];
        const availVoices = getAvailableStudioVoices(partObj);
        const chosenVoice = populateVoiceSelect(partObj, state.currentVoiceId);
        const hasMp3 = Boolean(chosenVoice && availVoices.length);
        const voiceData = hasMp3 ? partObj.voices[chosenVoice] : null;
        const voiceLabel = (voiceData && voiceData.label) || STUDIO_VOICE_LABELS[chosenVoice] || "Hoài My";
        const shouldPlay = (typeof forceAutoPlay === "boolean") ? forceAutoPlay : true;

        stopWebSpeech();
        state.isSwitchingVoice = false;
        state.preloadedNextKey = "";
        state.currentSlug = slug;
        state.currentChapterIndex = partIdx;
        state.currentPartObj = partObj;
        if (chosenVoice) {
          state.currentVoiceId = chosenVoice;
          safeSetStorage(LS_STUDIO_VOICE, chosenVoice);
        }
        state.currentChapterHasMp3 = hasMp3;
        state.currentBookHasMp3 = hasMp3;
        state.currentChapterArtist = voiceLabel;
        state.currentChapterBgm = false;
        state.currentChapterDurLabel = (voiceData && voiceData.duration) || "00:00";
        state.pendingResumeSec = Math.max(0, Number(resumeSec) || 0);
        state.currentChapterCloudUrl = (voiceData && voiceData.audio_cloud_url) || "";
        state.currentChapterTextFallback = "";

        state.currentSegIdx = 0;
        if (state.pendingResumeSec > 0 && voiceData && Array.isArray(voiceData.segments)) {
          for (let i = 0; i < voiceData.segments.length; i++) {
            if (state.pendingResumeSec >= (voiceData.segments[i].start_sec || 0)) state.currentSegIdx = i;
          }
        }
        renderKaraokeViewport(partObj, voiceData);

        const partTitle = partObj.title || ("Phần " + (partIdx + 1));
        playerTitleEl.textContent = book.title + " — " + partTitle;
        playerSubEl.textContent = hasMp3
          ? ("🎙️ MP3 Studio • " + voiceLabel + " • " + state.currentChapterDurLabel)
          : ("⏳ Phần này chưa có MP3 Studio");
        currentTimeLabelEl.textContent = formatSeconds(state.pendingResumeSec);
        durationLabelEl.textContent = state.currentChapterDurLabel;
        seekSliderEl.value = 0;

        if (state.activeAudiobookSlug === slug) {
          abMetaNarratorEl.textContent = voiceLabel;
          abNowChapterTitleEl.textContent = partTitle;
          abTotalTimeLabelEl.textContent = formatHMS((voiceData && voiceData.duration_sec) || 0);
          abCurrentTimeLabelEl.textContent = formatHMS(state.pendingResumeSec);
          abNowModeLabelEl.textContent = hasMp3
            ? ("🎙️ MP3 Studio • " + voiceLabel)
            : "⏳ Phần này chưa tạo MP3 Studio";
          if (abManualFallbackBtnEl) abManualFallbackBtnEl.style.display = "none";
          renderStudioPartsList(book, syncDoc);
        }

        if (getBookStatus(slug) === "unread") setBookStatus(slug, "listening");
        saveAbProgress(slug, partIdx, state.pendingResumeSec, shouldPlay);

        const primaryUrl = resolveStudioAudioUrl(voiceData);
        audioEl.pause();
        if (hasMp3 && primaryUrl) {
          dualMixer.unlockAllAudioChannels(true);
          dualMixer.hasVoiceSession = true;
          delete audioEl.dataset.priming;
          audioEl.setAttribute("playsinline", "");
          audioEl.setAttribute("webkit-playsinline", "true");
          audioEl.src = primaryUrl;
          audioEl.volume = 1.0;
          audioEl.playbackRate = state.playbackRate;
          audioEl.load();
          if (shouldPlay) {
            state.isPlaying = true;
            const pPlay = audioEl.play();
            if (pPlay && typeof pPlay.catch === "function") {
              pPlay.catch(function (err) {
                state.isPlaying = false;
                if (state.activeAudiobookSlug === slug) {
                  abNowModeLabelEl.textContent = (err && err.name === "NotAllowedError")
                    ? ("▶ Chạm nút Phát • " + voiceLabel)
                    : ("⚠️ Lỗi tải MP3 Studio • Bấm ▶ thử lại");
                }
                updatePlayerUI();
              });
            }
          } else {
            state.isPlaying = false;
          }
        } else {
          audioEl.removeAttribute("src");
          audioEl.load();
          state.isPlaying = false;
        }
        updatePlayerUI();
      }

      function switchStudioVoiceImmediate(selectedVoiceId) {
        const partObj = state.currentPartObj;
        if (!partObj || !partObj.voices || !partObj.voices[selectedVoiceId]) return;
        if (selectedVoiceId === state.currentVoiceId && audioEl.src) return;

        const prevSegs = Array.isArray(state.activeSegments) ? state.activeSegments : [];
        const currentSegIdx = Math.max(0, Math.min(state.currentSegIdx || 0, Math.max(0, prevSegs.length - 1)));
        const wasPlaying = !audioEl.paused && !audioEl.ended;

        const currentVoiceId = selectedVoiceId;
        state.currentVoiceId = currentVoiceId;
        safeSetStorage(LS_STUDIO_VOICE, currentVoiceId);

        const voiceData = partObj.voices[currentVoiceId];
        const activeSegments = Array.isArray(voiceData.segments) ? voiceData.segments : [];
        state.activeSegments = activeSegments;

        const targetSeg = activeSegments[currentSegIdx] || activeSegments[0];
        const targetSec = targetSeg ? Math.max(0, Number(targetSeg.start_sec) || 0) : 0;
        const voiceLabel = voiceData.label || STUDIO_VOICE_LABELS[currentVoiceId] || currentVoiceId;

        state.currentChapterArtist = voiceLabel;
        state.currentChapterDurLabel = voiceData.duration || state.currentChapterDurLabel;
        state.currentChapterCloudUrl = String(voiceData.audio_cloud_url || "");
        state.pendingResumeSec = 0;
        state.preloadedNextKey = "";

        if (karaokeVoicePillEl) karaokeVoicePillEl.textContent = "🎙️ " + voiceLabel;
        if (abMetaNarratorEl) abMetaNarratorEl.textContent = voiceLabel;
        playerSubEl.textContent = "🎙️ MP3 Studio • " + voiceLabel + " • " + (voiceData.duration || "00:00");
        if (abNowModeLabelEl && state.activeAudiobookSlug === state.currentSlug) {
          abNowModeLabelEl.textContent = "🎙️ MP3 Studio • " + voiceLabel;
        }
        if (state.activeAudiobookSlug && state.activeSyncDoc) {
          const curBook = BOOKS.find(function (b) { return b.slug === state.activeAudiobookSlug; });
          if (curBook) renderStudioPartsList(curBook, state.activeSyncDoc);
        }
        highlightKaraokeSegment(currentSegIdx, true);

        const nextUrl = resolveStudioAudioUrl(voiceData);
        state.isSwitchingVoice = true;
        audioEl.pause();

        const onLoadedMeta = function () {
          audioEl.removeEventListener("loadedmetadata", onLoadedMeta);
          audioEl.playbackRate = state.playbackRate;
          if (isFinite(audioEl.duration) && audioEl.duration > 0) {
            audioEl.currentTime = Math.min(targetSec, Math.max(0, audioEl.duration - 0.1));
          } else {
            audioEl.currentTime = targetSec;
          }
          state.isSwitchingVoice = false;
          highlightKaraokeSegment(currentSegIdx, false);
          if (wasPlaying) {
            const rp = audioEl.play();
            if (rp && typeof rp.catch === "function") {
              rp.catch(function () {
                state.isPlaying = false;
                updatePlayerUI();
              });
            }
          } else {
            state.isPlaying = false;
            updatePlayerUI();
          }
        };
        audioEl.addEventListener("loadedmetadata", onLoadedMeta);
        audioEl.src = nextUrl;
        audioEl.load();

        showStudioToast("🎙️ Đã chuyển sang " + voiceLabel + " tại đoạn #" + (currentSegIdx + 1));
      }

      function stopPlayback() {
        stopWebSpeech();
        state.isSwitchingVoice = false;
        state.pendingResumeSec = 0;
        dualMixer.onBookOrPreviewEnded();
        if (audioEl) {
          audioEl.pause();
          try { audioEl.currentTime = 0; } catch (_) {}
        }
        state.isPlaying = false;
        currentTimeLabelEl.textContent = "00:00";
        abCurrentTimeLabelEl.textContent = "0:00:00";
        seekSliderEl.value = 0;
        abSeekSliderEl.value = 0;
        if (Array.isArray(state.activeSegments) && state.activeSegments.length) {
          highlightKaraokeSegment(0, true);
        }
        updatePlayerUI();
      }

      function resolveChapterSources(ch) {
        const localUrl = toWebAudioUrl(ch && (ch.audio_url || ch.audio_file || ch.mp3_path));
        const cloudUrl = String((ch && ch.audio_cloud_url) || "").trim();
        const hasMp3 = Boolean(ch && (ch.has_mp3 || ch.has_audio || localUrl || cloudUrl));
        const isLocalProto = window.location.protocol === "file:" || /^(localhost|127\\.0\\.0\\.1)$/i.test(window.location.hostname || "");
        let primarySrc = "";
        let alternateSrc = "";
        if (isLocalProto) {
          primarySrc = localUrl || cloudUrl;
          alternateSrc = (localUrl && cloudUrl && localUrl !== cloudUrl) ? cloudUrl : "";
        } else if (META.audio_over_limit && cloudUrl) {
          primarySrc = cloudUrl;
          alternateSrc = (localUrl && localUrl !== cloudUrl) ? localUrl : "";
        } else {
          primarySrc = localUrl || cloudUrl;
          alternateSrc = (cloudUrl && cloudUrl !== primarySrc) ? cloudUrl : "";
        }
        return { hasMp3, localUrl, cloudUrl, primarySrc, alternateSrc };
      }

      function chapterHasMp3(ch) {
        return resolveChapterSources(ch).hasMp3;
      }

      function scheduleNextEpisodeAdvance(curSlug, curIdx) {
        if (!state.autoNext) {
          dualMixer.onBookOrPreviewEnded();
          return;
        }
        const curBook = BOOKS.find((b) => b.slug === curSlug);
        const syncDoc = state.activeSyncDoc && (state.activeSyncDoc.slug === curSlug || state.activeSyncDoc.book_id === (curBook && curBook.book_id))
          ? state.activeSyncDoc
          : (curBook && window.TUSACH_SYNC_PARTS && window.TUSACH_SYNC_PARTS[curBook.book_id]);
        if (syncDoc && Array.isArray(syncDoc.parts) && curIdx >= 0 && curIdx + 1 < syncDoc.parts.length) {
          const nextPt = syncDoc.parts[curIdx + 1];
          if (getAvailableStudioVoices(nextPt).length > 0) {
            playStudioPart(curSlug, curIdx + 1, 0, true);
            return;
          }
        }
        if (curBook && Array.isArray(curBook.chapters) && curIdx >= 0 && curIdx + 1 < curBook.chapters.length) {
          dualMixer.setSwitching(true);
          const nextCh = curBook.chapters[curIdx + 1];
          if (chapterHasMp3(nextCh)) {
            playBookChapter(curSlug, curIdx + 1, 0);
            return;
          }
          if (state.activeAudiobookSlug === curSlug) {
            abNowModeLabelEl.textContent = "⏳ Đang chuyển sang tập tiếp theo...";
          }
          state.autoNextTimerId = setTimeout(function () {
            state.autoNextTimerId = null;
            playBookChapter(curSlug, curIdx + 1, 0);
          }, 800);
        } else {
          dualMixer.onBookOrPreviewEnded();
          state.currentChapterIndex = -1;
          updatePlayerUI();
          if (state.activeAudiobookSlug === curSlug) {
            abNowModeLabelEl.textContent = "✅ Đã hoàn thành toàn bộ các phần!";
          }
        }
      }

      function startWebSpeechFallback(book, customText, chapterTitle) {
        stopWebSpeech();
        if (!("speechSynthesis" in window)) {
          playerSubEl.textContent = "Trình duyệt không hỗ trợ Web Speech API.";
          if (state.activeAudiobookSlug === book.slug) abNowModeLabelEl.textContent = "Trình duyệt chưa hỗ trợ Web Speech";
          return;
        }
        const card = book.knowledge_card || {};
        const scriptText = customText || book.audio_script || card.audio_script || book.core_message || book.title;
        const segments = splitSpeechSegments(scriptText);
        const token = ++state.speechQueueToken;
        const voices = window.speechSynthesis.getVoices() || [];
        const viVoice = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("vi"));

        state.usingWebSpeech = true;
        state.isPlaying = true;
        state.speechStartTimestamp = Date.now();
        const estSeconds = Math.max(25, Math.round((scriptText.split(/\\s+/).length / 135) * 60 / state.playbackRate));
        durationLabelEl.textContent = formatSeconds(estSeconds);
        abTotalTimeLabelEl.textContent = formatHMS(estSeconds);

        const wsArtist = book.narrator_name || "Hoài My (Trầm Ấm)";
        playerSubEl.textContent = "🔊 Đọc Web • " + wsArtist + " • " + (book.author || "Tủ Sách Tinh Hoa");
        if (state.activeAudiobookSlug === book.slug) {
          abNowChapterTitleEl.textContent = chapterTitle || book.title;
          abNowModeLabelEl.textContent = "🔊 Đọc Web (" + wsArtist + " • " + segments.length + " đoạn)";
        }

        function speakSegmentAt(segIdx) {
          if (token !== state.speechQueueToken) return;
          if (segIdx >= segments.length) {
            state.isPlaying = false;
            const slugSnap = state.currentSlug;
            const chSnap = state.currentChapterIndex;
            stopWebSpeech();
            updatePlayerUI();
            if (slugSnap && chSnap >= 0) {
              scheduleNextEpisodeAdvance(slugSnap, chSnap);
            } else if (state.autoNext) {
              playAdjacentTrack(1);
            }
            return;
          }
          const utter = new SpeechSynthesisUtterance(segments[segIdx]);
          utter.lang = "vi-VN";
          utter.rate = state.playbackRate;
          if (viVoice) utter.voice = viVoice;
          state.speechUtterance = utter;
          utter.onend = function () {
            if (token === state.speechQueueToken) speakSegmentAt(segIdx + 1);
          };
          utter.onerror = function () {
            if (token === state.speechQueueToken) {
              state.isPlaying = false;
              stopWebSpeech();
              updatePlayerUI();
            }
          };
          window.speechSynthesis.speak(utter);
        }

        speakSegmentAt(0);

        state.speechTimer = setInterval(function () {
          if (!state.isPlaying || token !== state.speechQueueToken) return;
          const elapsed = (Date.now() - state.speechStartTimestamp) / 1000;
          currentTimeLabelEl.textContent = formatSeconds(Math.min(elapsed, estSeconds));
          seekSliderEl.value = Math.min(100, (elapsed / estSeconds) * 100);
          if (state.activeAudiobookSlug === book.slug) {
            abCurrentTimeLabelEl.textContent = formatHMS(Math.min(elapsed, estSeconds));
            abSeekSliderEl.value = seekSliderEl.value;
          }
        }, 500);

        updatePlayerUI();
      }

      function playBookBySlug(slug) {
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;

        if (book.has_studio_sync) {
          const bid = String(book.book_id || book.drive_file_id || book.slug || "");
          const syncDoc = (window.TUSACH_SYNC_PARTS && window.TUSACH_SYNC_PARTS[bid]) || null;
          if (!syncDoc) {
            openAudiobookView(slug, true);
            return;
          }
          const saved = abProgressMap[slug] || { chapterIndex: 0, currentTime: 0 };
          let targetIdx = Math.min(Math.max(0, saved.chapterIndex || 0), Math.max(0, syncDoc.parts.length - 1));
          if (!getAvailableStudioVoices(syncDoc.parts[targetIdx]).length) {
            const firstReady = syncDoc.parts.findIndex(function (p) { return getAvailableStudioVoices(p).length > 0; });
            if (firstReady >= 0) targetIdx = firstReady;
          }
          if (state.activeAudiobookSlug !== slug) {
            openAudiobookView(slug, false);
          }
          playStudioPart(slug, targetIdx, targetIdx === saved.chapterIndex ? (saved.currentTime || 0) : 0, true);
          return;
        }

        // Nếu cuốn sách có danh sách tập (ưu tiên MP3 đầy đủ), phát ngay tập đang dở hoặc Tập 1 MP3
        if (Array.isArray(book.chapters) && book.chapters.length > 0) {
          const saved = abProgressMap[slug] || { chapterIndex: 0, currentTime: 0 };
          let targetIdx = Math.min(Math.max(0, saved.chapterIndex || 0), book.chapters.length - 1);
          if (!chapterHasMp3(book.chapters[targetIdx])) {
            const firstMp3Idx = book.chapters.findIndex((c) => chapterHasMp3(c));
            if (firstMp3Idx >= 0) targetIdx = firstMp3Idx;
          }
          if (state.activeAudiobookSlug !== slug) {
            openAudiobookView(slug, false);
          }
          playBookChapter(slug, targetIdx, targetIdx === saved.chapterIndex ? (saved.currentTime || 0) : 0);
          return;
        }

        if (state.currentSlug === slug && state.currentChapterIndex === -1) { togglePlayPause(); return; }

        stopWebSpeech();
        audioEl.pause();
        const artist = book.narrator_name || "Hoài My (Trầm Ấm)";
        const hasBookMp3 = Boolean(book.has_mp3 || book.has_audio);
        state.currentSlug = slug;
        state.currentChapterIndex = -1;
        state.currentChapterHasMp3 = false;
        state.currentBookHasMp3 = hasBookMp3;
        state.currentChapterArtist = artist;
        state.currentChapterBgm = false;
        state.currentChapterDurLabel = book.total_duration || "00:00";
        state.pendingResumeSec = 0;
        if (getBookStatus(slug) === "unread") setBookStatus(slug, "listening");

        playerTitleEl.textContent = book.title;
        playerSubEl.textContent = (hasBookMp3 ? "🎙️ MP3 • " : "") + artist + " • " + (book.author || "Tủ Sách Tinh Hoa");
        currentTimeLabelEl.textContent = "00:00";
        durationLabelEl.textContent = book.total_duration || "00:00";
        seekSliderEl.value = 0;

        const relMp3 = toWebAudioUrl(book.audio_url || book.audio_file || book.mp3_path || ("./audio/" + slug + ".mp3"));
        if (hasBookMp3 && relMp3) {
          const playRes = dualMixer.playVoiceDirect("voice:summary:" + slug, relMp3, "", state.playbackRate);
          const playPromise = playRes.playPromise;
          state.isPlaying = true;
          updatePlayerUI();
          if (playPromise !== undefined) {
            playPromise.catch(function (err) {
              state.isPlaying = false;
              playerSubEl.textContent = (err && err.name === "NotAllowedError")
                ? ("▶ Chạm nút Phát để nghe MP3 • " + artist)
                : ("⚠️ Lỗi tải MP3 • Chạm ▶ thử lại • " + artist);
              updatePlayerUI();
            });
          }
        } else {
          startWebSpeechFallback(book);
        }
      }

      function playBookChapter(slug, chIndex, resumeSec) {
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book || !Array.isArray(book.chapters) || !book.chapters[chIndex]) return;
        if (state.currentSlug === slug && state.currentChapterIndex === chIndex && !resumeSec && audioEl.src && (audioEl.currentSrc || audioEl.src || "").indexOf("data:audio/wav") !== 0) { togglePlayPause(); return; }

        const ch = book.chapters[chIndex];
        const artist = book.narrator_name || "Hoài My (Trầm Ấm)";
        const resolved = resolveChapterSources(ch);
        const hasMp3 = resolved.hasMp3;
        const primarySrc = resolved.primarySrc;
        const lockedBadge = "🎙️ MP3 • " + artist + " • Nhạc nền thiền " + Math.round(dualMixer.bgmBaseVolume * 100) + "%";

        stopWebSpeech();
        const switchingBookOrChapter = (state.currentSlug !== slug || state.currentChapterIndex !== chIndex);
        if (switchingBookOrChapter) dualMixer.setSwitching(true);
        state.currentSlug = slug;
        state.currentChapterIndex = chIndex;
        state.currentChapterHasMp3 = hasMp3;
        state.currentBookHasMp3 = hasMp3;
        state.currentChapterArtist = artist;
        state.currentChapterBgm = Boolean(ch.bgm_mixed);
        state.currentChapterDurLabel = ch.duration || "00:00";
        state.pendingResumeSec = Math.max(0, Number(resumeSec) || 0);
        state.currentChapterCloudUrl = resolved.alternateSrc;
        state.currentChapterTextFallback = ch.text_preview || book.audio_script || book.core_message || book.title;

        // Kích hoạt phát âm thanh Dual-Channel đồng bộ ngay trong luồng click/touch (tối ưu iOS Safari & Android Chrome)
        audioEl.pause();
        if (hasMp3 && primarySrc) {
          const chKey = "voice:chapter:" + slug + ":" + chIndex;
          const playRes = dualMixer.playVoiceDirect(chKey, primarySrc, resolved.alternateSrc, state.playbackRate);
          const playPromise = playRes.playPromise;
          state.isPlaying = true;
          if (playPromise !== undefined) {
            playPromise.catch(function (err) {
              if (state.currentChapterCloudUrl) {
                const retryUrl = state.currentChapterCloudUrl;
                state.currentChapterCloudUrl = "";
                audioEl.pause();
                audioEl.src = retryUrl;
                audioEl.load();
                const retryP = audioEl.play();
                if (retryP !== undefined) {
                  retryP.catch(function (err2) {
                    state.isPlaying = false;
                    // TUYỆT ĐỐI KHÔNG tự nhảy sang "Đọc Web" khi tập đã có MP3
                    if (state.activeAudiobookSlug === slug) {
                      abNowModeLabelEl.textContent = (err2 && err2.name === "NotAllowedError")
                        ? (lockedBadge + " • ▶ Chạm nút Phát")
                        : (lockedBadge + " • ⚠️ Lỗi mạng, chạm ▶ thử lại");
                    }
                    playerSubEl.textContent = lockedBadge + " • " + state.currentChapterDurLabel;
                    updatePlayerUI();
                  });
                }
              } else {
                state.isPlaying = false;
                if (state.activeAudiobookSlug === slug) {
                  abNowModeLabelEl.textContent = (err && err.name === "NotAllowedError")
                    ? (lockedBadge + " • ▶ Chạm nút Phát")
                    : (lockedBadge + " • ⚠️ Lỗi tải MP3, chạm ▶ thử lại");
                }
                playerSubEl.textContent = lockedBadge + " • " + state.currentChapterDurLabel;
                updatePlayerUI();
              }
            });
          }
        } else {
          audioEl.removeAttribute("src");
          audioEl.load();
          state.isPlaying = false;
        }

        if (getBookStatus(slug) === "unread") setBookStatus(slug, "listening");
        saveAbProgress(slug, chIndex, state.pendingResumeSec, switchingBookOrChapter);

        const chLabel = ch.title || ("Tập " + (chIndex + 1));
        playerTitleEl.textContent = book.title + " — " + chLabel;
        playerSubEl.textContent = hasMp3
          ? (lockedBadge + " • " + (ch.duration || "00:00"))
          : ("🔊 Chưa có MP3 • " + artist + " • " + (ch.duration || "00:00"));
        currentTimeLabelEl.textContent = formatSeconds(state.pendingResumeSec);
        durationLabelEl.textContent = ch.duration || "00:00";
        seekSliderEl.value = 0;

        if (state.activeAudiobookSlug === slug) {
          abNowChapterTitleEl.textContent = chLabel;
          abTotalTimeLabelEl.textContent = formatHMS(ch.duration_sec || 0);
          abCurrentTimeLabelEl.textContent = formatHMS(state.pendingResumeSec);
          abNowModeLabelEl.textContent = hasMp3
            ? ("⏳ Đang tải âm thanh • " + lockedBadge)
            : ("🔊 Tập chưa có file MP3 (" + artist + ")");
          if (abManualFallbackBtnEl) {
            abManualFallbackBtnEl.style.display = hasMp3 ? "none" : "inline-flex";
          }
          renderAudiobookChaptersList(book);
        }

        updatePlayerUI();

        if (modalEl.classList.contains("open")) {
          openKnowledgeModal(slug);
        }
      }

      function populateAbFilters(currentBook) {
        const cats = [...new Set(BOOKS.map((b) => b.category).filter(Boolean))];
        abNavCategoryEl.innerHTML = '<option value="all">Danh Mục ▾ (Tất cả)</option>' +
          cats.map((c) => '<option value="' + escapeHtml(c) + '"' + (c === (currentBook && currentBook.category) ? " selected" : "") + '>' + escapeHtml(c) + '</option>').join("");

        const genres = [...new Set(BOOKS.flatMap((b) => b.tags || []).filter(Boolean))].slice(0, 60);
        abNavGenreEl.innerHTML = '<option value="all">Thể Loại ▾ (Tất cả)</option>' +
          genres.map((g) => '<option value="' + escapeHtml(g) + '">#' + escapeHtml(g) + '</option>').join("");

        const authors = [...new Set(BOOKS.map((b) => b.author).filter(Boolean))].sort();
        abNavAuthorEl.innerHTML = '<option value="all">Tác Giả ▾ (Tất cả)</option>' +
          authors.map((a) => '<option value="' + escapeHtml(a) + '"' + (a === (currentBook && currentBook.author) ? " selected" : "") + '>' + escapeHtml(a) + '</option>').join("");

        const artists = [...new Set(BOOKS.map((b) => b.narrator_name).filter(Boolean))];
        const curArtist = (currentBook && currentBook.narrator_name) ? currentBook.narrator_name : (state.narratorFilter || "all");
        abNavNarratorEl.innerHTML = '<option value="all">Giọng Đọc ▾ (Tất cả)</option>' +
          artists.map((n) => '<option value="' + escapeHtml(n) + '"' + (n === curArtist ? " selected" : "") + '>Giọng Đọc: ' + escapeHtml(n) + '</option>').join("");
        if (curArtist && curArtist !== "all") {
          state.narratorFilter = curArtist;
          abNavNarratorEl.value = curArtist;
        }

        // Sách ưu tiên có tập MP3 sẵn sàng lên đầu danh sách chọn nhanh
        const sortedQuick = [...BOOKS].sort((a, b) => (b.mp3_ready_count || b.mp3_chapters_count || 0) - (a.mp3_ready_count || a.mp3_chapters_count || 0) || (b.chapter_count || 0) - (a.chapter_count || 0));
        abQuickBookPickerEl.innerHTML = '<option value="">📚 Chuyển nhanh sách...</option>' +
          sortedQuick.map((b) => {
            const cntMp3 = b.mp3_ready_count || b.mp3_chapters_count || 0;
            const label = (cntMp3 ? "🎙️ " : "") + b.title + (b.chapter_count ? (" (" + cntMp3 + "/" + b.chapter_count + " MP3)") : "");
            return '<option value="' + escapeHtml(b.slug) + '"' + (currentBook && b.slug === currentBook.slug ? " selected" : "") + '>' + escapeHtml(label) + '</option>';
          }).join("");
      }

      function renderAudiobookChaptersList(book) {
        const chapters = Array.isArray(book.chapters) ? book.chapters : [];
        const readyCnt = chapters.filter((c) => chapterHasMp3(c)).length;
        abChaptersCountBadgeEl.textContent = chapters.length + " tập (" + readyCnt + "/" + chapters.length + " MP3)";

        abChaptersListEl.innerHTML = chapters.map((ch, idx) => {
          const isCurrent = state.currentSlug === book.slug && state.currentChapterIndex === idx;
          const hasEpMp3 = chapterHasMp3(ch);
          let badgeTxt = "🔊 Chưa có MP3";
          if (hasEpMp3) {
            badgeTxt = "🎙️ MP3" + (ch.bgm_mixed ? " • Thiền 12%" : "");
          }
          return (
            '<button type="button" class="ab-chapter-item ' + (isCurrent ? "active" : "") + '" data-ab-ch-idx="' + idx + '">' +
              '<span class="ab-ch-left">' +
                '<span>' + (isCurrent && state.isPlaying ? "⏸" : "▶") + '</span>' +
                '<span class="ab-ch-title">' + escapeHtml(ch.title || ("Tập " + (idx + 1))) + '</span>' +
              '</span>' +
              '<span class="ab-ch-right">' +
                '<span class="ab-ch-tag">' + badgeTxt + '</span>' +
                '<span>' + escapeHtml(ch.duration || "00:00") + '</span>' +
              '</span>' +
            '</button>'
          );
        }).join("");
      }

      function _renderLoadedAudiobookView(book, syncDoc, autoPlay) {
        const slug = book.slug;
        const saved = abProgressMap[slug] || { chapterIndex: 0, currentTime: 0, listens: 0 };

        if (syncDoc && Array.isArray(syncDoc.parts) && syncDoc.parts.length) {
          state.activeSyncDoc = syncDoc;
          const parts = syncDoc.parts;
          let initIdx = Math.min(Math.max(0, saved.chapterIndex || 0), parts.length - 1);
          if (!getAvailableStudioVoices(parts[initIdx]).length) {
            const firstReady = parts.findIndex(function (p) { return getAvailableStudioVoices(p).length > 0; });
            if (firstReady >= 0) initIdx = firstReady;
          }
          const activePartIdx = (state.currentSlug === slug && state.currentChapterIndex >= 0 && state.currentChapterIndex < parts.length)
            ? state.currentChapterIndex
            : initIdx;
          const partObj = parts[activePartIdx];
          const chosenVoice = populateVoiceSelect(partObj, state.currentVoiceId);
          const voiceData = chosenVoice ? partObj.voices[chosenVoice] : null;
          const voiceLabel = (voiceData && voiceData.label) || STUDIO_VOICE_LABELS[chosenVoice] || "Hoài My";
          const hasMp3 = Boolean(chosenVoice);

          const totalDur = book.studio_total_duration || book.total_duration || book.total_audio_duration || "00:00:00";
          abDurationBadgeEl.textContent = "🕒 " + totalDur;
          abListenStatsEl.textContent = (saved.listens || 0) + " lượt nghe • " + parts.length + " phần Studio Karaoke";
          abMetaNarratorEl.textContent = voiceLabel + " (2 giọng Hoài My & Nam Minh)";

          if (state.currentSlug !== slug || state.currentChapterIndex < 0) {
            state.currentPartObj = partObj;
            state.currentSegIdx = 0;
            renderKaraokeViewport(partObj, voiceData);
            abNowChapterTitleEl.textContent = partObj.title || ("Phần " + (activePartIdx + 1));
            abCurrentTimeLabelEl.textContent = formatHMS(activePartIdx === saved.chapterIndex ? (saved.currentTime || 0) : 0);
            abTotalTimeLabelEl.textContent = formatHMS((voiceData && voiceData.duration_sec) || 0);
            abSeekSliderEl.value = 0;
            abNowModeLabelEl.textContent = hasMp3
              ? ("🎙️ Studio Karaoke • " + voiceLabel)
              : "⏳ Phần này đang chờ tạo MP3 Studio";
          } else {
            renderKaraokeViewport(partObj, voiceData);
            abNowChapterTitleEl.textContent = partObj.title || book.title;
            abNowModeLabelEl.textContent = hasMp3
              ? ("🎙️ Studio Karaoke • " + voiceLabel)
              : "⏳ Phần này đang chờ tạo MP3 Studio";
          }
          if (abManualFallbackBtnEl) abManualFallbackBtnEl.style.display = "none";
          renderStudioPartsList(book, syncDoc);

          if (autoPlay && hasMp3) {
            playStudioPart(slug, activePartIdx, activePartIdx === saved.chapterIndex ? (saved.currentTime || 0) : 0, true);
          }
          return;
        }

        state.activeSyncDoc = null;
        state.currentPartObj = null;
        state.activeSegments = [];
        populateVoiceSelect(null, "");
        renderKaraokeViewport(null, null);

        const artist = book.narrator_name || "Hoài My (Trầm Ấm)";
        const chapters = Array.isArray(book.chapters) ? book.chapters : [];
        const initIdx = Math.min(Math.max(0, saved.chapterIndex || 0), Math.max(0, chapters.length - 1));
        const totalDur = book.total_duration || book.total_audio_duration || "00:00:00";
        abDurationBadgeEl.textContent = "🕒 " + totalDur;
        abListenStatsEl.textContent = (saved.listens || 0) + " lượt nghe • " + chapters.length + " phần";
        abMetaNarratorEl.textContent = artist + " • Giọng đồng nhất";

        if (state.currentSlug !== slug || state.currentChapterIndex < 0) {
          const initCh = chapters[initIdx] || {};
          const initHasMp3 = chapterHasMp3(initCh);
          abNowChapterTitleEl.textContent = initCh.title || "Chọn một phần để nghe";
          abCurrentTimeLabelEl.textContent = formatHMS(saved.currentTime || 0);
          abTotalTimeLabelEl.textContent = formatHMS(initCh.duration_sec || 0);
          abSeekSliderEl.value = 0;
          abNowModeLabelEl.textContent = saved.currentTime > 2
            ? ("⏱️ Tiếp tục từ " + formatHMS(saved.currentTime) + " • 🎙️ " + artist)
            : (initHasMp3 ? ("🎙️ MP3 • " + artist) : ("🔊 Chưa có MP3 (" + artist + ")"));
          if (abManualFallbackBtnEl) {
            abManualFallbackBtnEl.style.display = initHasMp3 ? "none" : "inline-flex";
          }
        } else {
          const activeCh = chapters[state.currentChapterIndex] || {};
          const actHasMp3 = chapterHasMp3(activeCh);
          abNowChapterTitleEl.textContent = activeCh.title || book.title;
          abNowModeLabelEl.textContent = actHasMp3
            ? ("🎙️ MP3 • " + artist)
            : ("🔊 Chưa có MP3 (" + artist + ")");
          if (abManualFallbackBtnEl) {
            abManualFallbackBtnEl.style.display = actHasMp3 ? "none" : "inline-flex";
          }
        }
        renderAudiobookChaptersList(book);

        if (autoPlay && chapters.length) {
          playBookChapter(slug, initIdx, saved.currentTime || 0);
        }
      }

      function openAudiobookView(slug, autoPlay) {
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;
        state.activeAudiobookSlug = slug;
        populateAbFilters(book);

        abCoverImgEl.onerror = function () {
          abCoverImgEl.onerror = null;
          abCoverImgEl.src = makeSvgCoverDataUri(book.title, book.author);
        };
        abCoverImgEl.src = getCoverImageSrc(book);
        abCoverImgEl.alt = "Bìa sách " + (book.title || "");

        abBookTitleEl.textContent = book.title || "";
        abMetaCategoryEl.textContent = book.category || "Sách tinh hoa";
        abMetaGenreEl.textContent = (book.tags || []).slice(0, 4).map((t) => "#" + t).join(" • ") || book.category;
        abMetaAuthorEl.textContent = book.author || "Đang cập nhật";
        abSummaryEl.textContent = book.core_message || book.summary_short || "";

        abSpeedSelectEl.value = String(state.playbackRate);
        abAutoNextCheckboxEl.checked = state.autoNext;

        abModalEl.classList.add("open");
        abModalEl.scrollTop = 0;
        syncBodyScrollLock();

        const bid = String(book.book_id || book.drive_file_id || book.slug || "");
        const cachedSync = (window.TUSACH_SYNC_PARTS && window.TUSACH_SYNC_PARTS[bid]) || null;
        if (cachedSync || (!book.has_studio_sync && !book.studio_sync_js)) {
          _renderLoadedAudiobookView(book, cachedSync, autoPlay);
          updatePlayerUI();
          return;
        }

        if (karaokeScrollViewportEl) {
          karaokeScrollViewportEl.innerHTML = '<div class="karaoke-empty-note">⏳ Đang nạp dữ liệu đồng bộ văn bản Karaoke...</div>';
        }
        ensureBookSyncDoc(book).then(function (loadedDoc) {
          if (state.activeAudiobookSlug === slug) {
            _renderLoadedAudiobookView(book, loadedDoc, autoPlay);
            updatePlayerUI();
          }
        });
      }

      function closeAudiobookView() {
        abModalEl.classList.remove("open");
        syncBodyScrollLock();
      }

      function resolvePreviewSources() {
        const localUrl = toWebAudioUrl(META.preview_audio_url || "");
        const cloudUrl = String(META.preview_cloud_url || "").trim();
        const isLocalProto = window.location.protocol === "file:" || /^(localhost|127\\.0\\.0\\.1)$/i.test(window.location.hostname || "");
        let primarySrc = "";
        let alternateSrc = "";
        if (isLocalProto) {
          primarySrc = localUrl || cloudUrl;
          alternateSrc = (cloudUrl && localUrl && cloudUrl !== localUrl) ? cloudUrl : "";
        } else if (META.audio_over_limit && cloudUrl) {
          primarySrc = cloudUrl;
          alternateSrc = (localUrl && localUrl !== cloudUrl) ? localUrl : "";
        } else {
          primarySrc = localUrl || cloudUrl;
          alternateSrc = (cloudUrl && cloudUrl !== primarySrc) ? cloudUrl : "";
        }
        return { hasPreview: Boolean(primarySrc), primarySrc, alternateSrc };
      }

      function updatePreviewButtonUI() {
        if (!heroPreviewRowEl || !heroPreviewBtnEl) return;
        const srcInfo = resolvePreviewSources();
        if (!srcInfo.hasPreview) {
          heroPreviewRowEl.style.display = "none";
          return;
        }
        heroPreviewRowEl.style.display = "flex";
        const durTxt = META.preview_duration || "00:30";
        const isPreviewPlaying = state.currentSlug === "__preview__" && state.isPlaying;
        heroPreviewBtnEl.classList.toggle("is-playing", isPreviewPlaying);
        heroPreviewBtnEl.textContent = isPreviewPlaying
          ? ("⏸ Tạm dừng nghe thử Hoài My (" + durTxt + ")")
          : ("🎙️ Nghe thử giọng Hoài My (-8%, -3Hz, -16 LUFS • " + durTxt + ")");
        if (heroPreviewMetaEl) {
          heroPreviewMetaEl.textContent = "Mẫu chuẩn 24kHz • 128kbps MP3 • Chuyên sâu tiếng Việt";
        }
      }

      function playPreviewSample() {
        const srcInfo = resolvePreviewSources();
        if (!srcInfo.hasPreview) return;
        if (state.currentSlug === "__preview__") {
          togglePlayPause();
          return;
        }
        stopWebSpeech();
        audioEl.pause();
        const artist = "Hoài My (Neural TTS)";
        const durTxt = META.preview_duration || "00:30";
        state.currentSlug = "__preview__";
        state.currentChapterIndex = -1;
        state.currentChapterHasMp3 = true;
        state.currentBookHasMp3 = true;
        state.currentChapterArtist = artist;
        state.currentChapterBgm = false;
        state.currentChapterDurLabel = durTxt;
        state.pendingResumeSec = 0;
        state.currentChapterCloudUrl = srcInfo.alternateSrc;
        state.currentChapterTextFallback = "";

        const playRes = dualMixer.playVoiceDirect("voice:preview", srcInfo.primarySrc, srcInfo.alternateSrc, state.playbackRate);
        const playPromise = playRes.playPromise;
        state.isPlaying = true;
        playerTitleEl.textContent = "Mẫu nghe thử: Giọng đọc Hoài My (-16 LUFS)";
        playerSubEl.textContent = "🎙️ MP3 • " + (META.preview_voice || "vi-VN-HoaiMyNeural") + " • " + durTxt;
        currentTimeLabelEl.textContent = "00:00";
        durationLabelEl.textContent = durTxt;
        seekSliderEl.value = 0;
        updatePlayerUI();

        if (playPromise !== undefined) {
          playPromise.catch(function (err) {
            if (state.currentChapterCloudUrl) {
              const retryUrl = state.currentChapterCloudUrl;
              state.currentChapterCloudUrl = "";
              audioEl.pause();
              audioEl.src = retryUrl;
              audioEl.load();
              audioEl.play().catch(function () {
                state.isPlaying = false;
                playerSubEl.textContent = "⚠️ Chạm ▶ để nghe mẫu Hoài My • " + durTxt;
                updatePlayerUI();
              });
            } else {
              state.isPlaying = false;
              playerSubEl.textContent = (err && err.name === "NotAllowedError")
                ? ("▶ Chạm ▶ để nghe mẫu Hoài My • " + durTxt)
                : ("⚠️ Không tải được mẫu preview_hoaimy.mp3");
              updatePlayerUI();
            }
          });
        }
      }

      function togglePlayPause() {
        if (!state.currentSlug) {
          const first = state.filteredBooks[0] || BOOKS[0];
          if (first) playBookBySlug(first.slug);
          return;
        }
        if (state.currentSlug === "__preview__" || state.currentSlug === "__local_blob__") {
          dualMixer.unlockAllAudioChannels(true);
          if (audioEl.paused) {
            audioEl.playbackRate = state.playbackRate;
            dualMixer.syncBgmWithVoicePlay();
            audioEl.play().then(function () { state.isPlaying = true; updatePlayerUI(); }).catch(function () {
              state.isPlaying = false;
              updatePlayerUI();
            });
          } else {
            audioEl.pause();
            state.isPlaying = false;
            updatePlayerUI();
          }
          return;
        }
        if (state.usingWebSpeech && "speechSynthesis" in window) {
          if (window.speechSynthesis.speaking && !window.speechSynthesis.paused) {
            window.speechSynthesis.pause();
            state.isPlaying = false;
          } else if (window.speechSynthesis.paused) {
            window.speechSynthesis.resume();
            state.isPlaying = true;
          } else {
            const book = BOOKS.find((b) => b.slug === state.currentSlug);
            if (book) startWebSpeechFallback(book);
          }
          updatePlayerUI();
          return;
        }
        if (audioEl.paused) {
          dualMixer.unlockAllAudioChannels(true);
          audioEl.playbackRate = state.playbackRate;
          if (!audioEl.src) {
            const b = BOOKS.find((x) => x.slug === state.currentSlug);
            if (b && b.has_studio_sync) {
              playStudioPart(b.slug, Math.max(0, state.currentChapterIndex), state.pendingResumeSec || 0, true);
              return;
            }
            if (b && Array.isArray(b.chapters) && b.chapters.length && state.currentChapterIndex >= 0) {
              playBookChapter(b.slug, state.currentChapterIndex, state.pendingResumeSec || 0);
              return;
            }
          }
          dualMixer.syncBgmWithVoicePlay();
          audioEl.play().then(function () { state.isPlaying = true; updatePlayerUI(); })
            .catch(function () {
              if (state.currentChapterHasMp3 || state.currentBookHasMp3) {
                state.isPlaying = false;
                if (state.activeAudiobookSlug === state.currentSlug) {
                  abNowModeLabelEl.textContent = "🎙️ MP3 • " + state.currentChapterArtist + " • ⚠️ Chạm ▶ thử lại";
                }
                updatePlayerUI();
                return;
              }
              const book = BOOKS.find((b) => b.slug === state.currentSlug);
              if (book) startWebSpeechFallback(book, state.currentChapterTextFallback);
            });
        } else {
          audioEl.pause();
          state.isPlaying = false;
          updatePlayerUI();
        }
      }

      function playAdjacentTrack(direction) {
        const list = state.filteredBooks.length ? state.filteredBooks : BOOKS;
        if (!list.length) return;
        const idx = list.findIndex((b) => b.slug === state.currentSlug);
        let nextIdx = idx === -1 ? 0 : idx + direction;
        if (nextIdx >= list.length) nextIdx = 0;
        if (nextIdx < 0) nextIdx = list.length - 1;
        state.currentSlug = null;
        playBookBySlug(list[nextIdx].slug);
      }

      function updatePlayerUI() {
        playPauseBtnEl.textContent = state.isPlaying ? "⏸ Tạm dừng" : "▶ Phát";
        abPlayPauseBtnEl.textContent = state.isPlaying ? "⏸" : "▶";
        updatePreviewButtonUI();
        if (state.activeAudiobookSlug) {
          const abBook = BOOKS.find((b) => b.slug === state.activeAudiobookSlug);
          if (abBook) {
            if (state.activeSyncDoc && (state.activeSyncDoc.book_id === abBook.book_id || state.activeSyncDoc.slug === abBook.slug)) {
              renderStudioPartsList(abBook, state.activeSyncDoc);
            } else {
              renderAudiobookChaptersList(abBook);
            }
          }
        }
        renderBooksGrid();
      }

      /* Knowledge Card Modal */
      function openKnowledgeModal(slug) {
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;
        const card = book.knowledge_card || {};
        const catIdx = getCategoryIndex(book.category);

        modalCatBadgeEl.className = "cat-badge cat-idx-" + catIdx;
        modalCatBadgeEl.textContent = book.category;
        modalTitleEl.textContent = book.title;
        modalAuthorEl.textContent = "Tác giả: " + (book.author || "Tủ Sách Tinh Hoa") + " • Dung lượng: " + (book.size_display || "Sách PDF");

        const summaryArr = card.three_line_summary || (book.summary_short ? [book.summary_short] : []);
        const pillarsArr = book.key_points || card.key_pillars || [];
        const actionsArr = book.action_steps || card.immediate_actions || [];
        const scriptTxt = book.audio_script || card.audio_script || "";
        const bp = book.book_blueprint || card.book_blueprint || {};

        const hookTxt = book.opening_hook_story || card.opening_hook_story || bp.core_paradox_or_problem || "";
        const breakdownArr = Array.isArray(book.detailed_breakdown) && book.detailed_breakdown.length
          ? book.detailed_breakdown
          : (Array.isArray(card.detailed_breakdown) ? card.detailed_breakdown : []);
        const appsArr = Array.isArray(book.practical_applications) && book.practical_applications.length
          ? book.practical_applications
          : (Array.isArray(card.practical_applications) ? card.practical_applications : []);
        const quotesArr = Array.isArray(book.memorable_quotes) && book.memorable_quotes.length
          ? book.memorable_quotes
          : (Array.isArray(card.memorable_quotes) && card.memorable_quotes.length
            ? card.memorable_quotes
            : (Array.isArray(bp.memorable_quotes) ? bp.memorable_quotes : []));

        const hookHtml = hookTxt
          ? '<div class="kc-section"><h3>🎬 Câu chuyện mở đầu &amp; Bối cảnh</h3><p style="line-height:1.68;">' + escapeHtml(hookTxt) + '</p></div>'
          : '';

        const breakdownHtml = breakdownArr.length
          ? '<div class="kc-section"><h3>🏛️ Phân tích chi tiết từng trụ cột nội dung</h3><ol class="kc-list" style="gap:12px;">' +
            breakdownArr.map((item) =>
              '<li>' +
                '<strong>' + escapeHtml(item.concept_name || "") + '</strong><br/>' +
                '<span style="color:var(--text-secondary);"><em>Cơ chế:</em> ' + escapeHtml(item.mechanism || "") + '</span><br/>' +
                '<span style="color:var(--accent);font-size:0.9rem;"><em>Dẫn chứng trong sách:</em> ' + escapeHtml(item.book_example || "") + '</span>' +
              '</li>'
            ).join("") +
            '</ol></div>'
          : '<div class="kc-section"><h3>🏛️ Phân tích chi tiết từng trụ cột nội dung</h3><ol class="kc-list">' + pillarsArr.map((p) => "<li>" + escapeHtml(p) + "</li>").join("") + '</ol></div>';

        const appsHtml = appsArr.length
          ? '<div class="kc-section"><h3>🚀 Hướng dẫn áp dụng thực chiến (Công việc &amp; Cuộc sống)</h3><ol class="kc-list" style="gap:12px;">' +
            appsArr.map((a) =>
              '<li>' +
                '<span class="audio-ready-tag" style="margin-right:6px;">' + escapeHtml(a.domain || "Thực hành") + '</span> ' +
                '<strong>Tình huống:</strong> ' + escapeHtml(a.situation || "") + '<br/>' +
                '<strong>Công cụ:</strong> ' + escapeHtml(a.book_tool || "") + '<br/>' +
                '<span style="color:var(--text-secondary);"><strong>Thực hành 5 phút:</strong> ' + escapeHtml(a.five_minute_action || "") + '</span>' +
              '</li>'
            ).join("") +
            '</ol></div>'
          : '<div class="kc-section"><h3>🚀 Hướng dẫn áp dụng thực chiến (Công việc &amp; Cuộc sống)</h3><ol class="kc-list">' + actionsArr.map((a) => "<li>" + escapeHtml(a) + "</li>").join("") + '</ol></div>';

        const quotesHtml = quotesArr.length
          ? '<div class="kc-section"><h3>💬 Trích dẫn nguyên văn</h3><ul class="kc-list">' +
            quotesArr.map((q) => '<li style="font-style:italic;border-left:3px solid var(--accent);padding-left:10px;list-style:none;">“' + escapeHtml(q) + '”</li>').join("") +
            '</ul></div>'
          : '';

        const chaptersArr = Array.isArray(book.chapters) ? book.chapters : [];
        const chaptersHtml = chaptersArr.length
          ? '<div class="kc-section"><h3>🎧 Sách Nói Theo Chương (Nhạc nền thiền Intro/Outro 12% • Tổng ' +
            escapeHtml(book.total_audio_duration || "00:00:00") + ')</h3><div style="display:flex;flex-direction:column;gap:8px;">' +
            chaptersArr.map((ch, idx) => {
              const isPlayingThis = state.currentSlug === slug && state.currentChapterIndex === idx && state.isPlaying;
              return '<button type="button" class="btn ' + (isPlayingThis ? "btn-primary" : "") + '" data-action="modal-play-chapter" data-ch-idx="' + idx + '" style="justify-content:space-between;width:100%;text-align:left;padding:10px 12px;">' +
                '<span>' + (isPlayingThis ? "⏸ " : "▶ ") + escapeHtml(ch.title || ("Chương " + (idx + 1))) + '</span>' +
                '<span style="font-size:0.82rem;opacity:0.88;">' +
                  (ch.bgm_mixed ? ("🧘 " + escapeHtml(ch.bgm_file || "12% BGM") + " • ") : "") +
                  escapeHtml(ch.duration || "00:00") +
                '</span>' +
              '</button>';
            }).join("") +
            '</div></div>'
          : '';

        modalBodyEl.innerHTML =
          chaptersHtml +
          hookHtml +
          '<div class="kc-section"><h3>💎 Thông điệp cốt lõi</h3><p class="kc-core">' + escapeHtml(book.core_message || card.core_message || "") + '</p></div>' +
          '<div class="kc-section"><h3>⚡ Tóm tắt nhanh 3 dòng</h3><ul class="kc-list">' + summaryArr.map((l) => "<li>" + escapeHtml(l) + "</li>").join("") + '</ul></div>' +
          breakdownHtml +
          appsHtml +
          quotesHtml +
          '<div class="kc-section"><h3>🎙️ Kịch bản đọc Audio</h3><p class="kc-script">' + escapeHtml(scriptTxt) + '</p></div>';

        const isFav = getBookStatus(slug) === "favorite";
        modalFooterEl.innerHTML =
          '<div style="display:flex;gap:8px;flex-wrap:wrap;">' +
            '<button type="button" class="btn btn-primary" id="modalPlayBtn">▶ Nghe tóm tắt sách này</button>' +
            '<button type="button" class="btn" id="modalFavBtn">' + (isFav ? "❤️ Đã lưu Tâm đắc" : "🤍 Đánh dấu Tâm đắc") + '</button>' +
          '</div>' +
          '<button type="button" class="btn btn-pdf" style="grid-column:auto;" id="modalOpenBookBtn">✨ Đọc Sách Lật 3D Toàn Văn</button>';

        modalBodyEl.querySelectorAll('[data-action="modal-play-chapter"]').forEach((btn) => {
          btn.addEventListener("click", function () {
            const idx = parseInt(btn.dataset.chIdx, 10);
            if (!isNaN(idx)) playBookChapter(slug, idx);
          });
        });
        document.getElementById("modalPlayBtn").addEventListener("click", function () { playBookBySlug(slug); });
        document.getElementById("modalFavBtn").addEventListener("click", function () {
          const nextSt = getBookStatus(slug) === "favorite" ? "listening" : "favorite";
          setBookStatus(slug, nextSt);
          openKnowledgeModal(slug);
        });
        document.getElementById("modalOpenBookBtn").addEventListener("click", function () { openFlipbookModal(slug, "3d"); });

        modalEl.classList.add("open");
        modalBodyEl.scrollTop = 0;
        syncBodyScrollLock();
      }

      function closeKnowledgeModal() {
        modalEl.classList.remove("open");
        syncBodyScrollLock();
      }

      /* Event Listeners */
      document.getElementById("themeToggleBtn").addEventListener("click", function () {
        const current = document.documentElement.getAttribute("data-theme");
        applyTheme(current === "dark" ? "light" : "dark");
      });

      document.querySelectorAll(".font-btn").forEach((btn) => {
        btn.addEventListener("click", function () { applyFontSize(btn.dataset.size); });
      });

      categoryBarEl.addEventListener("click", function (e) {
        const chip = e.target.closest(".cat-chip");
        if (!chip) return;
        state.category = chip.dataset.cat;
        renderCategoryBar();
        applyFiltersAndRender(true);
      });

      statusTabsEl.addEventListener("click", function (e) {
        const tab = e.target.closest(".status-tab");
        if (!tab) return;
        state.status = tab.dataset.status;
        document.querySelectorAll(".status-tab").forEach((t) => t.classList.toggle("active", t === tab));
        applyFiltersAndRender(true);
      });

      searchInputEl.addEventListener("input", function () {
        state.query = searchInputEl.value;
        clearSearchBtnEl.style.display = state.query ? "block" : "none";
        applyFiltersAndRender(true);
      });

      clearSearchBtnEl.addEventListener("click", function () {
        searchInputEl.value = "";
        state.query = "";
        clearSearchBtnEl.style.display = "none";
        applyFiltersAndRender(true);
      });

      booksGridEl.addEventListener("click", function (e) {
        const actionEl = e.target.closest("[data-action]");
        if (!actionEl) return;
        const action = actionEl.dataset.action;
        const slug = actionEl.dataset.slug;
        if (action === "play-audio") playBookBySlug(slug);
        else if (action === "open-audiobook") openAudiobookView(slug, false);
        else if (action === "open-audiobook-autoplay") openAudiobookView(slug, true);
        else if (action === "play-chapter") { openAudiobookView(slug, false); playBookChapter(slug, parseInt(actionEl.dataset.chIdx || "0", 10)); }
        else if (action === "read-card") openKnowledgeModal(slug);
        else if (action === "open-flipbook") openFlipbookModal(slug, "3d");
      });

      abCloseBtnEl.addEventListener("click", closeAudiobookView);
      abOpenFlipbookBtnEl.addEventListener("click", function () {
        if (state.activeAudiobookSlug) openFlipbookModal(state.activeAudiobookSlug, "3d");
      });
      abOpenKnowledgeBtnEl.addEventListener("click", function () {
        if (state.activeAudiobookSlug) openKnowledgeModal(state.activeAudiobookSlug);
      });
      abChaptersListEl.addEventListener("click", function (e) {
        const btn = e.target.closest("[data-ab-ch-idx]");
        if (!btn || !state.activeAudiobookSlug) return;
        const idx = parseInt(btn.dataset.abChIdx || "0", 10);
        if (isNaN(idx)) return;
        if (state.activeSyncDoc) {
          playStudioPart(state.activeAudiobookSlug, idx, 0, true);
        } else {
          playBookChapter(state.activeAudiobookSlug, idx, 0);
        }
      });
      if (karaokeScrollViewportEl) {
        karaokeScrollViewportEl.addEventListener("click", function (e) {
          const segEl = e.target.closest(".karaoke-seg[data-seg-idx]");
          if (!segEl) return;
          const segIdx = parseInt(segEl.dataset.segIdx || "0", 10);
          const seg = Array.isArray(state.activeSegments) ? state.activeSegments[segIdx] : null;
          if (!seg) return;
          const jumpSec = Math.max(0, Number(seg.start_sec) || 0);
          dualMixer.unlockAllAudioChannels(true);
          if (audioEl.src) {
            try { audioEl.currentTime = jumpSec; } catch (_) {}
            highlightKaraokeSegment(segIdx, true);
            if (audioEl.paused) {
              audioEl.playbackRate = state.playbackRate;
              audioEl.play().catch(function () {});
            }
          } else if (state.activeAudiobookSlug) {
            playStudioPart(state.activeAudiobookSlug, Math.max(0, state.currentChapterIndex), jumpSec, true);
          }
        });
      }
      if (voiceSelectEl) {
        voiceSelectEl.addEventListener("change", function () {
          switchStudioVoiceImmediate(voiceSelectEl.value);
        });
      }
      abPlayPauseBtnEl.addEventListener("click", function () {
        const slug = state.activeAudiobookSlug;
        if (!slug) { togglePlayPause(); return; }
        const b = BOOKS.find((x) => x.slug === slug);
        if (state.currentSlug !== slug || state.currentChapterIndex < 0) {
          const saved = abProgressMap[slug] || { chapterIndex: 0, currentTime: 0 };
          if (b && b.has_studio_sync) {
            playStudioPart(slug, saved.chapterIndex || 0, saved.currentTime || 0, true);
          } else {
            playBookChapter(slug, saved.chapterIndex || 0, saved.currentTime || 0);
          }
        } else {
          togglePlayPause();
        }
      });
      if (abStopBtnEl) abStopBtnEl.addEventListener("click", stopPlayback);
      if (stopAudioBtnEl) stopAudioBtnEl.addEventListener("click", stopPlayback);
      if (openKaraokeBarBtnEl) {
        openKaraokeBarBtnEl.addEventListener("click", function () {
          const targetSlug = (state.currentSlug && state.currentSlug !== "__preview__" && state.currentSlug !== "__local_blob__")
            ? state.currentSlug
            : (state.activeAudiobookSlug || (BOOKS.find(function (b) { return b.has_studio_sync; }) || BOOKS[0] || {}).slug);
          if (targetSlug) openAudiobookView(targetSlug, false);
        });
      }
      if (trackInfoBoxEl) {
        trackInfoBoxEl.addEventListener("click", function () {
          const targetSlug = (state.currentSlug && state.currentSlug !== "__preview__" && state.currentSlug !== "__local_blob__")
            ? state.currentSlug
            : (state.activeAudiobookSlug || "");
          if (targetSlug) openAudiobookView(targetSlug, false);
        });
      }
      abPrevChapterBtnEl.addEventListener("click", function () {
        const slug = state.activeAudiobookSlug || state.currentSlug;
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;
        const idx = state.currentSlug === slug && state.currentChapterIndex > 0 ? state.currentChapterIndex - 1 : 0;
        if (book.has_studio_sync && state.activeSyncDoc) {
          playStudioPart(slug, idx, 0, true);
        } else if (Array.isArray(book.chapters) && book.chapters.length) {
          playBookChapter(slug, idx, 0);
        }
      });
      abNextChapterBtnEl.addEventListener("click", function () {
        const slug = state.activeAudiobookSlug || state.currentSlug;
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;
        const next = state.currentSlug === slug && state.currentChapterIndex >= 0 ? state.currentChapterIndex + 1 : 0;
        if (book.has_studio_sync && state.activeSyncDoc && Array.isArray(state.activeSyncDoc.parts)) {
          if (next < state.activeSyncDoc.parts.length) playStudioPart(slug, next, 0, true);
        } else if (Array.isArray(book.chapters) && next < book.chapters.length) {
          playBookChapter(slug, next, 0);
        }
      });
      abRewind15BtnEl.addEventListener("click", function () {
        if (!state.usingWebSpeech && audioEl.src) audioEl.currentTime = Math.max(0, audioEl.currentTime - 15);
      });
      abForward15BtnEl.addEventListener("click", function () {
        if (!state.usingWebSpeech && audioEl.src && isFinite(audioEl.duration)) {
          audioEl.currentTime = Math.min(audioEl.duration, audioEl.currentTime + 15);
        }
      });
      if (abManualFallbackBtnEl) {
        abManualFallbackBtnEl.addEventListener("click", function () {
          const slug = state.activeAudiobookSlug || state.currentSlug;
          const book = BOOKS.find((b) => b.slug === slug);
          if (!book) return;
          const ch = (Array.isArray(book.chapters) && state.currentChapterIndex >= 0) ? book.chapters[state.currentChapterIndex] : null;
          if (ch && chapterHasMp3(ch)) return;
          startWebSpeechFallback(book, (ch && ch.text_preview) || state.currentChapterTextFallback, ch && ch.title);
        });
      }

      function attachTouchSeekHandlers(sliderEl) {
        if (!sliderEl) return;
        const startScrub = function () { state.isScrubbing = true; };
        const endScrub = function () {
          if (!state.usingWebSpeech && isFinite(audioEl.duration) && audioEl.duration > 0) {
            audioEl.currentTime = (parseFloat(sliderEl.value) / 100) * audioEl.duration;
          }
          state.isScrubbing = false;
        };
        sliderEl.addEventListener("touchstart", startScrub, { passive: true });
        sliderEl.addEventListener("mousedown", startScrub);
        sliderEl.addEventListener("touchmove", function () {
          if (!state.usingWebSpeech && isFinite(audioEl.duration) && audioEl.duration > 0) {
            const targetSec = (parseFloat(sliderEl.value) / 100) * audioEl.duration;
            currentTimeLabelEl.textContent = formatSeconds(targetSec);
            abCurrentTimeLabelEl.textContent = formatHMS(targetSec);
          }
        }, { passive: true });
        sliderEl.addEventListener("input", function () {
          if (!state.usingWebSpeech && isFinite(audioEl.duration) && audioEl.duration > 0) {
            const targetSec = (parseFloat(sliderEl.value) / 100) * audioEl.duration;
            audioEl.currentTime = targetSec;
            currentTimeLabelEl.textContent = formatSeconds(targetSec);
            abCurrentTimeLabelEl.textContent = formatHMS(targetSec);
            if (sliderEl === abSeekSliderEl) seekSliderEl.value = sliderEl.value;
            else abSeekSliderEl.value = sliderEl.value;
          }
        });
        sliderEl.addEventListener("touchend", endScrub);
        sliderEl.addEventListener("mouseup", endScrub);
        sliderEl.addEventListener("change", endScrub);
      }
      attachTouchSeekHandlers(abSeekSliderEl);
      attachTouchSeekHandlers(seekSliderEl);
      abSpeedSelectEl.addEventListener("change", function () {
        state.playbackRate = parseFloat(abSpeedSelectEl.value) || 1.0;
        speedSelectEl.value = String(state.playbackRate);
        safeSetStorage(LS_SPEED, String(state.playbackRate));
        audioEl.playbackRate = state.playbackRate;
      });
      function applySleepTimer(minsVal) {
        if (state.sleepTimerId) { clearTimeout(state.sleepTimerId); state.sleepTimerId = null; }
        const mins = parseInt(minsVal || "0", 10);
        if (abSleepTimerSelectEl) abSleepTimerSelectEl.value = String(mins);
        if (sleepTimerSelectEl) sleepTimerSelectEl.value = String(mins);
        if (mins > 0) {
          abNowModeLabelEl.textContent = "⏰ Đã hẹn giờ tắt sau " + mins + " phút";
          showStudioToast("⏰ Đã hẹn giờ tắt ngủ sau " + mins + " phút");
          state.sleepTimerId = setTimeout(function () {
            state.sleepTimerId = null;
            stopWebSpeech();
            audioEl.pause();
            state.isPlaying = false;
            updatePlayerUI();
            if (abSleepTimerSelectEl) abSleepTimerSelectEl.value = "0";
            if (sleepTimerSelectEl) sleepTimerSelectEl.value = "0";
            abNowModeLabelEl.textContent = "⏰ Đã tự động tắt theo hẹn giờ";
          }, mins * 60 * 1000);
        }
      }
      abSleepTimerSelectEl.addEventListener("change", function () { applySleepTimer(abSleepTimerSelectEl.value); });
      if (sleepTimerSelectEl) {
        sleepTimerSelectEl.addEventListener("change", function () { applySleepTimer(sleepTimerSelectEl.value); });
      }
      abAutoNextCheckboxEl.addEventListener("change", function () {
        state.autoNext = abAutoNextCheckboxEl.checked;
        safeSetStorage(LS_AUTONEXT, state.autoNext ? "1" : "0");
        syncAutoNextButton();
      });
      abQuickBookPickerEl.addEventListener("change", function () {
        if (abQuickBookPickerEl.value) openAudiobookView(abQuickBookPickerEl.value, false);
      });
      function jumpByAbFilter(filterType, val) {
        if (val === "all") return;
        let match = null;
        if (filterType === "cat") match = BOOKS.find((b) => b.category === val);
        else if (filterType === "genre") match = BOOKS.find((b) => (b.tags || []).includes(val));
        else if (filterType === "author") match = BOOKS.find((b) => b.author === val);
        else if (filterType === "narrator") {
          state.narratorFilter = val;
          match = BOOKS.find((b) => (b.narrator_name || "").includes(val));
        }
        if (match) openAudiobookView(match.slug, false);
      }
      abNavCategoryEl.addEventListener("change", function () { jumpByAbFilter("cat", abNavCategoryEl.value); });
      abNavGenreEl.addEventListener("change", function () { jumpByAbFilter("genre", abNavGenreEl.value); });
      abNavAuthorEl.addEventListener("change", function () { jumpByAbFilter("author", abNavAuthorEl.value); });
      abNavNarratorEl.addEventListener("change", function () { jumpByAbFilter("narrator", abNavNarratorEl.value); });

      booksGridEl.addEventListener("change", function (e) {
        const sel = e.target.closest('select[data-action="status"]');
        if (!sel) return;
        setBookStatus(sel.dataset.slug, sel.value);
      });

      closeModalBtnEl.addEventListener("click", closeKnowledgeModal);
      modalEl.addEventListener("click", function (e) { if (e.target === modalEl) closeKnowledgeModal(); });

      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") {
          if (state.flipbookOpen) { e.preventDefault(); closeFlipbookModal(); return; }
          if (modalEl.classList.contains("open")) { e.preventDefault(); closeKnowledgeModal(); return; }
          if (abModalEl.classList.contains("open")) { e.preventDefault(); closeAudiobookView(); }
        } else if (state.flipbookOpen && state.pageFlipInstance && state.activeViewMode === "3d") {
          if (document.activeElement === fbPageJumpInputEl) return;
          if (e.key === "ArrowRight") state.pageFlipInstance.flipNext();
          else if (e.key === "ArrowLeft") state.pageFlipInstance.flipPrev();
        }
      });

      /* Audio Player Events */
      playPauseBtnEl.addEventListener("click", togglePlayPause);
      prevTrackBtnEl.addEventListener("click", function () { playAdjacentTrack(-1); });
      nextTrackBtnEl.addEventListener("click", function () { playAdjacentTrack(1); });

      rewind15BtnEl.addEventListener("click", function () {
        if (!state.usingWebSpeech && audioEl.src) audioEl.currentTime = Math.max(0, audioEl.currentTime - 15);
      });
      forward15BtnEl.addEventListener("click", function () {
        if (!state.usingWebSpeech && audioEl.src && isFinite(audioEl.duration)) {
          audioEl.currentTime = Math.min(audioEl.duration, audioEl.currentTime + 15);
        }
      });

      function syncAudioMetadataUI() {
        if (isFinite(audioEl.duration) && audioEl.duration > 0) {
          const secTxt = formatSeconds(audioEl.duration);
          state.currentChapterDurLabel = secTxt;
          durationLabelEl.textContent = secTxt;
          abTotalTimeLabelEl.textContent = formatHMS(audioEl.duration);
          if (state.pendingResumeSec > 1 && state.pendingResumeSec < audioEl.duration - 2) {
            audioEl.currentTime = state.pendingResumeSec;
            state.pendingResumeSec = 0;
          } else if (state.pendingResumeSec > 0) {
            state.pendingResumeSec = 0;
          }
        }
      }
      audioEl.addEventListener("loadedmetadata", syncAudioMetadataUI);
      audioEl.addEventListener("durationchange", syncAudioMetadataUI);
      audioEl.addEventListener("playing", function () {
        state.isPlaying = true;
        dualMixer.onVoicePlaying();
        if (state.currentSlug === "__preview__") {
          playerSubEl.textContent = "🎙️ MP3 • " + (META.preview_voice || "vi-VN-HoaiMyNeural") + " • Nhạc nền thiền " + Math.round(dualMixer.bgmBaseVolume * 100) + "%";
          updatePlayerUI();
          return;
        }
        if (state.currentSlug === "__local_blob__") {
          updatePlayerUI();
          return;
        }
        if (state.currentChapterHasMp3 || state.currentBookHasMp3) {
          const lockedBadge = "🎙️ MP3 • " + state.currentChapterArtist + (dualMixer.bgmEnabled ? (" • Thiền " + Math.round(dualMixer.bgmBaseVolume * 100) + "%") : "");
          if (state.activeAudiobookSlug === state.currentSlug) {
            abNowModeLabelEl.textContent = lockedBadge;
          }
          playerSubEl.textContent = lockedBadge + " • " + (state.currentChapterDurLabel || durationLabelEl.textContent || "00:00");
        }
        updatePlayerUI();
      });
      audioEl.addEventListener("waiting", function () {
        dualMixer.onVoicePausedOrSwitching();
        if ((state.currentChapterHasMp3 || state.currentBookHasMp3) && state.activeAudiobookSlug === state.currentSlug) {
          abNowModeLabelEl.textContent = "⏳ Đang tải âm thanh • 🎙️ MP3 • " + state.currentChapterArtist;
        }
      });
      audioEl.addEventListener("timeupdate", function () {
        if (state.isSwitchingVoice) return;
        if (!state.isScrubbing) {
          currentTimeLabelEl.textContent = formatSeconds(audioEl.currentTime);
          abCurrentTimeLabelEl.textContent = formatHMS(audioEl.currentTime);
          if (isFinite(audioEl.duration) && audioEl.duration > 0) {
            const pct = (audioEl.currentTime / audioEl.duration) * 100;
            seekSliderEl.value = pct;
            abSeekSliderEl.value = pct;
          }
        }
        if (Array.isArray(state.activeSegments) && state.activeSegments.length && audioEl.duration > 0) {
          updateKaraokeHighlightByTime(audioEl.currentTime, false);
        }
        maybePreloadNextStudioPart();
        if (state.currentSlug && state.currentSlug !== "__preview__" && state.currentSlug !== "__local_blob__" && state.currentChapterIndex >= 0) {
          const now = Date.now();
          if (now - state.lastSavedProgressAt > 1500) {
            state.lastSavedProgressAt = now;
            saveAbProgress(state.currentSlug, state.currentChapterIndex, audioEl.currentTime, false);
          }
        }
      });
      audioEl.addEventListener("pause", function () {
        if (audioEl.dataset.priming === "1" || (audioEl.currentSrc || audioEl.src || "").indexOf("data:audio/wav;base64") === 0) return;
        if (!state.usingWebSpeech && !audioEl.ended) {
          dualMixer.onVoicePausedOrSwitching();
          state.isPlaying = false;
          updatePlayerUI();
        }
      });
      audioEl.addEventListener("play", function () {
        if (audioEl.dataset.priming === "1" || (audioEl.currentSrc || audioEl.src || "").indexOf("data:audio/wav;base64") === 0) return;
        state.isPlaying = true;
        updatePlayerUI();
      });
      audioEl.addEventListener("ended", function () {
        if (audioEl.dataset.priming === "1" || (audioEl.currentSrc || audioEl.src || "").indexOf("data:audio/wav;base64") === 0) return;
        state.isPlaying = false;
        if (state.currentSlug === "__preview__" || state.currentSlug === "__local_blob__") {
          dualMixer.onBookOrPreviewEnded();
          seekSliderEl.value = 0;
          currentTimeLabelEl.textContent = "00:00";
          updatePlayerUI();
          return;
        }
        if (!state.currentSlug) return;
        if (state.currentSlug && state.currentChapterIndex >= 0) {
          scheduleNextEpisodeAdvance(state.currentSlug, state.currentChapterIndex);
          return;
        }
        dualMixer.onBookOrPreviewEnded();
        state.currentChapterIndex = -1;
        updatePlayerUI();
        if (state.autoNext) playAdjacentTrack(1);
      });
      audioEl.addEventListener("error", function () {
        if (audioEl.dataset.priming === "1" || (audioEl.currentSrc || audioEl.src || "").indexOf("data:audio/wav;base64") === 0) return;
        if (state.currentSlug && !state.usingWebSpeech) {
          const book = BOOKS.find((b) => b.slug === state.currentSlug);
          if (state.currentChapterCloudUrl) {
            const retryUrl = state.currentChapterCloudUrl;
            state.currentChapterCloudUrl = "";
            audioEl.pause();
            audioEl.src = retryUrl;
            audioEl.load();
            audioEl.play().catch(function () {
              state.isPlaying = false;
              if (state.currentChapterHasMp3 || state.currentBookHasMp3) {
                if (state.activeAudiobookSlug === state.currentSlug) {
                  abNowModeLabelEl.textContent = "🎙️ MP3 • " + state.currentChapterArtist + " • ⚠️ Lỗi kết nối MP3";
                }
                updatePlayerUI();
                return;
              }
              if (book) startWebSpeechFallback(book, state.currentChapterTextFallback);
            });
            return;
          }
          // TUYỆT ĐỐI KHÔNG nhảy sang Đọc Web khi tập đã có file MP3
          if (state.currentChapterHasMp3 || state.currentBookHasMp3) {
            state.isPlaying = false;
            if (state.activeAudiobookSlug === state.currentSlug) {
              abNowModeLabelEl.textContent = "🎙️ MP3 • " + state.currentChapterArtist + " • ⚠️ Lỗi tải MP3 — Bấm ▶ thử lại";
            }
            updatePlayerUI();
            return;
          }
          if (book) startWebSpeechFallback(book, state.currentChapterTextFallback);
        }
      });

      speedSelectEl.value = String(state.playbackRate);
      speedSelectEl.addEventListener("change", function () {
        state.playbackRate = parseFloat(speedSelectEl.value) || 1.0;
        safeSetStorage(LS_SPEED, String(state.playbackRate));
        audioEl.playbackRate = state.playbackRate;
        if (state.usingWebSpeech && state.currentSlug && state.isPlaying) {
          const book = BOOKS.find((b) => b.slug === state.currentSlug);
          if (book) startWebSpeechFallback(book);
        }
      });

      function syncAutoNextButton() {
        autoNextBtnEl.classList.toggle("active", state.autoNext);
        autoNextBtnEl.textContent = state.autoNext ? "🔁 Liên tiếp: Bật" : "🔁 Liên tiếp: Tắt";
        abAutoNextCheckboxEl.checked = state.autoNext;
        abAutoReadStatusLabelEl.textContent = state.autoNext ? "Nghe liên tiếp: BẬT" : "Nghe liên tiếp: TẮT";
      }
      syncAutoNextButton();
      autoNextBtnEl.addEventListener("click", function () {
        state.autoNext = !state.autoNext;
        safeSetStorage(LS_AUTONEXT, state.autoNext ? "1" : "0");
        syncAutoNextButton();
      });

      /* Dual-Channel BGM & File API Blob URL Controls */
      [bgmToggleBtnEl, abBgmToggleBtnEl].forEach(function (btn) {
        if (!btn) return;
        btn.addEventListener("click", function () {
          dualMixer.toggleBgm();
        });
      });
      [bgmVolumeSliderEl, abBgmVolumeSliderEl].forEach(function (sl) {
        if (!sl) return;
        const onVolInput = function () { dualMixer.setBgmVolumePercent(sl.value); };
        sl.addEventListener("input", onVolInput);
        sl.addEventListener("change", onVolInput);
      });
      if (pickLocalMp3BtnEl && localAudioFileInputEl) {
        pickLocalMp3BtnEl.addEventListener("click", function () {
          localAudioFileInputEl.value = "";
          localAudioFileInputEl.click();
        });
        localAudioFileInputEl.addEventListener("change", function () {
          const file = localAudioFileInputEl.files && localAudioFileInputEl.files[0];
          if (!file) return;
          stopWebSpeech();
          const blobUrl = blobRegistry.registerLocalFile("voice:local", file);
          state.currentSlug = "__local_blob__";
          state.currentChapterIndex = -1;
          state.currentChapterHasMp3 = true;
          state.currentBookHasMp3 = true;
          state.currentChapterArtist = "Tệp MP3 từ máy";
          state.currentChapterBgm = dualMixer.bgmEnabled;
          state.currentChapterDurLabel = "00:00";
          state.pendingResumeSec = 0;
          state.currentChapterCloudUrl = "";
          playerTitleEl.textContent = file.name;
          playerSubEl.textContent = "📂 Blob URL • Dual-Channel (" + Math.round(dualMixer.bgmBaseVolume * 100) + "% BGM)";
          currentTimeLabelEl.textContent = "00:00";
          seekSliderEl.value = 0;
          dualMixer.playVoiceDirect("voice:local", blobUrl, "", state.playbackRate);
          state.isPlaying = true;
          updatePlayerUI();
        });
      }

      /* Initialize */
      applyTheme(safeGetStorage(LS_THEME, "light"));
      applyFontSize(safeGetStorage(LS_FONT, "normal"));
      if (heroPreviewBtnEl) {
        heroPreviewBtnEl.addEventListener("click", playPreviewSample);
      }
      updatePreviewButtonUI();
      renderHeroStats();
      renderCategoryBar();
      applyFiltersAndRender(true);
    })();
  </script>
</body>
</html>
"""


def _load_audio_cloud_map() -> Dict[str, str]:
    if AUDIO_CLOUD_MAP_PATH.exists():
        try:
            data = json.loads(AUDIO_CLOUD_MAP_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except Exception:
            pass
    return {}


def _load_studio_cloud_map() -> Dict[str, str]:
    if STUDIO_CLOUD_MAP_PATH.exists():
        try:
            data = json.loads(STUDIO_CLOUD_MAP_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except Exception:
            pass
    return {}


def _probe_audio_sec_safe(mp3_path: Path, tts_cfg: TTSConfig) -> float:
    for sr_opt in (24000, 44100, tts_cfg.sample_rate):
        try:
            info = neural_probe_mp3(mp3_path, expected_sample_rate=sr_opt)
            if info.get("duration_sec"):
                return float(info["duration_sec"])
        except Exception:
            pass
    try:
        from mutagen.mp3 import MP3 as _MutMP3
        return float(_MutMP3(str(mp3_path)).info.length or 0.0)
    except Exception:
        return 0.0


def _collect_studio_sync_book(
    book_id: str,
    studio_cloud_map: Dict[str, str],
    default_voice_id: str = "hoai_my",
) -> tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    sync_json_path = SYNC_PARTS_JSON_DIR / f"{book_id}.json"
    if not sync_json_path.exists():
        return (
            {
                "has_studio_sync": False,
                "studio_total_parts": 0,
                "studio_ready_parts": 0,
                "studio_dual_ready_parts": 0,
                "studio_sync_complete": False,
                "studio_total_duration_sec": 0.0,
                "studio_total_duration": "00:00:00",
                "studio_sync_js": "",
            },
            None,
        )
    try:
        sync_doc = json.loads(sync_json_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return (
            {
                "has_studio_sync": False,
                "studio_total_parts": 0,
                "studio_ready_parts": 0,
                "studio_dual_ready_parts": 0,
                "studio_sync_complete": False,
                "studio_total_duration_sec": 0.0,
                "studio_total_duration": "00:00:00",
                "studio_sync_js": "",
            },
            None,
        )

    parts = sync_doc.get("parts") or []
    ready_parts = 0
    dual_parts = 0
    total_dur_sec = 0.0
    doc_changed = False

    for p in parts:
        pid = str(p.get("part_id") or "")
        voices_map = p.get("voices") or {}
        valid_voices: Dict[str, Any] = {}
        for vk, vdata in list(voices_map.items()):
            if not isinstance(vdata, dict):
                continue
            rel_key = f"audio_parts/{book_id}/{vk}/{pid}.mp3"
            local_mp3 = BASE_DIR / "audio_parts" / book_id / vk / f"{pid}.mp3"
            has_local = local_mp3.exists() and local_mp3.stat().st_size > 1024
            cloud_url = (
                vdata.get("audio_cloud_url")
                or studio_cloud_map.get(rel_key)
                or studio_cloud_map.get(f"./{rel_key}")
                or ""
            )
            if cloud_url and vdata.get("audio_cloud_url") != cloud_url:
                vdata["audio_cloud_url"] = cloud_url
                doc_changed = True
            if (has_local or cloud_url) and vdata.get("segments"):
                vdata["audio_url"] = f"./{rel_key}"
                valid_voices[vk] = vdata
        if valid_voices:
            ready_parts += 1
        if "hoai_my" in valid_voices and "nam_minh" in valid_voices:
            dual_parts += 1
        pref = valid_voices.get(default_voice_id) or next(iter(valid_voices.values()), None)
        if pref:
            total_dur_sec += float(pref.get("duration_sec") or 0.0)

    # Bảo đảm đồng bộ sync_parts/<book_id>.js (Zero-CORS cho file:// và HTTP)
    SYNC_PARTS_JS_DIR.mkdir(parents=True, exist_ok=True)
    sync_js_path = SYNC_PARTS_JS_DIR / f"{book_id}.js"
    if doc_changed:
        sync_json_path.write_text(json.dumps(sync_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not sync_js_path.exists() or doc_changed:
        compact = json.dumps(sync_doc, ensure_ascii=False, separators=(",", ":"))
        sync_js_path.write_text(
            "window.TUSACH_SYNC_PARTS = window.TUSACH_SYNC_PARTS || {};\n"
            f"window.TUSACH_SYNC_PARTS[{json.dumps(book_id)}] = {compact};\n",
            encoding="utf-8",
        )

    hh, rem = divmod(int(round(total_dur_sec)), 3600)
    mm, ss = divmod(rem, 60)
    dur_str = f"{hh:02d}:{mm:02d}:{ss:02d}"
    has_sync = ready_parts > 0
    return (
        {
            "has_studio_sync": has_sync,
            "studio_total_parts": len(parts),
            "studio_ready_parts": ready_parts,
            "studio_dual_ready_parts": dual_parts,
            "studio_sync_complete": len(parts) > 0 and dual_parts == len(parts),
            "studio_total_duration_sec": round(total_dur_sec, 2),
            "studio_total_duration": dur_str,
            "studio_sync_js": f"./sync_parts/{book_id}.js" if has_sync or sync_js_path.exists() else "",
        },
        sync_doc if has_sync else None,
    )


def build_web() -> None:
    cfg: Dict[str, Any] = {}
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    tts_cfg = TTSConfig.from_env()
    studio_cfg = dict(cfg.get("studio_audiobook") or {})
    default_studio_voice = str(studio_cfg.get("default_voice_id") or "hoai_my")
    studio_max_mb = float(studio_cfg.get("github_pages_max_mb") or STUDIO_OVER_LIMIT_MB)

    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Chưa tìm thấy {LIBRARY_JSON_PATH}.")

    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    raw_books: List[Dict[str, Any]] = payload.get("books", []) if isinstance(payload, dict) else payload
    audio_cloud_map = _load_audio_cloud_map()
    studio_cloud_map = _load_studio_cloud_map()
    audio_chapters_mb = round(
        sum(p.stat().st_size for p in AUDIO_CHAPTERS_DIR.rglob("*.mp3") if p.is_file()) / (1024 * 1024),
        2,
    ) if AUDIO_CHAPTERS_DIR.exists() else 0.0
    audio_parts_mb = round(
        sum(p.stat().st_size for p in AUDIO_PARTS_DIR.rglob("*.mp3") if p.is_file() and not p.name.startswith("._"))
        / (1024 * 1024),
        2,
    ) if AUDIO_PARTS_DIR.exists() else 0.0

    # Đóng gói danh sách sạch cho giao diện Web:
    # KHÔNG xuất drive_view_url / drive_download_url / drive_url để tuyệt đối không cho phép mở trực tiếp file Drive gốc
    web_books: List[Dict[str, Any]] = []
    preloaded_sync_parts: Dict[str, Any] = {}
    preloaded_sync_bytes = 0
    MAX_PRELOAD_SYNC_BYTES = 5 * 1024 * 1024
    pdfs_dir = BASE_DIR / "pdfs"
    covers_dir = BASE_DIR / "covers"
    for book in raw_books:
        profile = get_locked_expressive_profile(book, cfg)
        slug = (book.get("slug") or "").strip()
        book_id = (book.get("book_id") or book.get("drive_file_id") or slug).strip()
        studio_info, studio_doc = _collect_studio_sync_book(book_id, studio_cloud_map, default_studio_voice)
        if studio_doc and preloaded_sync_bytes < MAX_PRELOAD_SYNC_BYTES:
            doc_bytes = len(json.dumps(studio_doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            if preloaded_sync_bytes + doc_bytes <= MAX_PRELOAD_SYNC_BYTES:
                preloaded_sync_parts[book_id] = studio_doc
                preloaded_sync_bytes += doc_bytes
        mp3_file = AUDIO_DIR / f"{slug}.mp3"
        has_valid_mp3 = mp3_file.exists() and mp3_file.stat().st_size > 1024
        pdf_file = pdfs_dir / f"{slug}.pdf"
        has_local_pdf = pdf_file.exists() and pdf_file.stat().st_size > 1024

        cover_by_id = covers_dir / f"{book_id}.jpg"
        cover_by_slug = covers_dir / f"{slug}.jpg"
        if cover_by_id.exists() and cover_by_id.stat().st_size > 512:
            cover_rel = f"covers/{book_id}.jpg"
        elif cover_by_slug.exists() and cover_by_slug.stat().st_size > 512:
            cover_rel = f"covers/{slug}.jpg"
        else:
            cover_rel = ""

        web_chapters: List[Dict[str, Any]] = []
        raw_chapters = book.get("chapters") or []
        split_file = BASE_DIR / "data" / "chapters" / f"{book_id}.json"
        split_preview_map: Dict[int, str] = {}
        if split_file.exists():
            try:
                sp = json.loads(split_file.read_text(encoding="utf-8-sig"))
                for sc in (sp.get("episodes") or sp.get("chapters") or []):
                    ep_k = int(sc.get("episode_index") or sc.get("chapter_index") or 0)
                    split_preview_map[ep_k] = (sc.get("text_content") or "")[:2400]
            except Exception:
                pass

        if isinstance(raw_chapters, list) and raw_chapters:
            for idx, ch in enumerate(raw_chapters, start=1):
                if not isinstance(ch, dict):
                    continue
                c_idx = int(ch.get("episode_index") or ch.get("chapter_index") or ch.get("chapter_number") or idx)
                fname = (ch.get("file_name") or f"tap_{c_idx:02d}.mp3").strip()
                ch_mp3 = AUDIO_CHAPTERS_DIR / book_id / fname
                rel_ch_audio = f"audio_chapters/{book_id}/{fname}"
                if not (ch_mp3.exists() and ch_mp3.stat().st_size > 1024):
                    alt_mp3 = AUDIO_CHAPTERS_DIR / slug / fname
                    if alt_mp3.exists() and alt_mp3.stat().st_size > 1024:
                        ch_mp3 = alt_mp3
                        rel_ch_audio = f"audio_chapters/{slug}/{fname}"
                has_ch_mp3 = ch_mp3.exists() and ch_mp3.stat().st_size > 1024
                web_rel_ch = f"./{rel_ch_audio}" if has_ch_mp3 else (ch.get("audio_url") or "")
                cloud_url = ch.get("audio_cloud_url") or audio_cloud_map.get(rel_ch_audio) or audio_cloud_map.get(f"./{rel_ch_audio}", "")
                tts_engine = ch.get("tts_engine") or book.get("tts_engine") or ("edge_neural_expressive" if has_ch_mp3 else "")
                is_neural_ch = tts_engine == "neural_tts_engine"
                ch_voice_id = ch.get("voice_id") or ch.get("voice") or (book.get("voice_id") if is_neural_ch else profile["voice_id"])
                ch_narrator = ch.get("narrator_name") or (book.get("narrator_name") if is_neural_ch else profile["narrator_name"])
                dur_sec = float(ch.get("duration_sec") or 0.0)
                dur_label = ch.get("duration") or "00:00"
                if has_ch_mp3 and (dur_sec <= 0.1 or dur_label == "00:00"):
                    probed_sec = _probe_audio_sec_safe(ch_mp3, tts_cfg)
                    if probed_sec > 0.1:
                        dur_sec = round(probed_sec, 2)
                        m_c, s_c = divmod(int(round(dur_sec)), 60)
                        dur_label = f"{m_c:02d}:{s_c:02d}"
                ep_status = "mp3_ready" if (has_ch_mp3 or bool(cloud_url)) else (ch.get("status") or "pending")
                has_any_mp3 = bool(has_ch_mp3 or cloud_url)
                web_chapters.append({
                    "chapter_index": c_idx,
                    "chapter_number": c_idx,
                    "title": ch.get("title") or ch.get("episode_title") or ch.get("chapter_title") or f"Tập {c_idx}",
                    "file_name": fname,
                    "audio_url": web_rel_ch if has_ch_mp3 else "",
                    "audio_file": web_rel_ch if has_ch_mp3 else "",
                    "mp3_path": web_rel_ch if has_ch_mp3 else "",
                    "audio_cloud_url": cloud_url,
                    "has_mp3": has_any_mp3,
                    "has_audio": has_any_mp3,
                    "status": ep_status,
                    "duration": dur_label,
                    "duration_sec": dur_sec,
                    "word_count": ch.get("word_count", 0),
                    "is_end": bool(ch.get("is_end", idx == len(raw_chapters))),
                    "bgm_mixed": bool(ch.get("bgm_mixed", False)),
                    "bgm_file": ch.get("bgm_file", ""),
                    "tts_engine": tts_engine,
                    "voice_id": ch_voice_id,
                    "voice_code": ch_voice_id,
                    "narrator_name": ch_narrator,
                    "text_preview": ch.get("text_preview") or split_preview_map.get(c_idx) or "",
                })
        elif has_valid_mp3:
            try:
                from mutagen.mp3 import MP3 as _MutMP3
                est_sec = float(_MutMP3(str(mp3_file)).info.length or 0.0)
            except Exception:
                est_sec = float(book.get("total_audio_duration_sec") or 0.0) or round(mp3_file.stat().st_size / 8000.0, 1)
            est_sec = max(5.0, est_sec)
            m_i, s_i = divmod(int(round(est_sec)), 60)
            b_title = book.get("title") or slug
            rel_sum = f"audio/{slug}.mp3"
            web_rel_sum = f"./{rel_sum}"
            web_chapters.append({
                "chapter_index": 1,
                "chapter_number": 1,
                "title": f"{b_title} - Trọn Bộ (End)",
                "file_name": f"{slug}.mp3",
                "audio_url": web_rel_sum,
                "audio_file": web_rel_sum,
                "mp3_path": web_rel_sum,
                "audio_cloud_url": audio_cloud_map.get(rel_sum) or audio_cloud_map.get(web_rel_sum, ""),
                "has_mp3": True,
                "has_audio": True,
                "status": "mp3_ready",
                "duration": f"{m_i:02d}:{s_i:02d}",
                "duration_sec": round(est_sec, 1),
                "word_count": len((book.get("audio_script") or "").split()),
                "is_end": True,
                "bgm_mixed": False,
                "bgm_file": "",
                "tts_engine": book.get("tts_engine") or "edge_neural_expressive",
                "voice_id": profile["voice_id"],
                "voice_code": profile["voice_id"],
                "narrator_name": profile["narrator_name"],
                "text_preview": book.get("audio_script") or book.get("core_message") or "",
            })

        mp3_ch_count = sum(1 for c in web_chapters if c.get("has_audio"))
        mp3_ready_cnt = sum(1 for c in web_chapters if c.get("has_audio") and c.get("status") == "mp3_ready")
        sum_ch_sec = sum(float(c.get("duration_sec") or 0.0) for c in web_chapters)
        if sum_ch_sec > 0.1 and not book.get("total_duration"):
            hh_t, rem_t = divmod(int(round(sum_ch_sec)), 3600)
            mm_t, ss_t = divmod(rem_t, 60)
            total_dur_str = f"{hh_t:02d}:{mm_t:02d}:{ss_t:02d}"
        else:
            total_dur_str = book.get("total_duration") or book.get("total_audio_duration") or (
                f"00:{web_chapters[0]['duration']}" if len(web_chapters) == 1 else "00:00:00"
            )
        is_neural_book = book.get("tts_engine") == "neural_tts_engine" or any(
            c.get("tts_engine") == "neural_tts_engine" for c in web_chapters
        )
        book_voice_id = (book.get("voice_id") if is_neural_book else None) or profile["voice_id"]
        book_narrator = (book.get("narrator_name") if is_neural_book else None) or profile["narrator_name"]
        book_tts_engine = book.get("tts_engine") or ("neural_tts_engine" if is_neural_book else "edge_neural_expressive")

        clean_item: Dict[str, Any] = {
            "order": book.get("order", 0),
            "book_id": book_id,
            "drive_file_id": book.get("drive_file_id") or book.get("drive_id") or "",
            "slug": slug,
            "title": book.get("title", ""),
            "author": book.get("author", ""),
            "category": book.get("category", ""),
            "tags": book.get("tags", []),
            "size_display": book.get("size_display", "Sách PDF"),
            "drive_preview_url": book.get("drive_preview_url") or (
                f"https://drive.google.com/file/d/{book.get('drive_file_id')}/preview"
                if book.get("drive_file_id")
                else ""
            ),
            "core_message": book.get("core_message", ""),
            "summary_short": book.get("summary_short", ""),
            "key_points": book.get("key_points", []),
            "action_steps": book.get("action_steps", []),
            "audio_script": book.get("audio_script", ""),
            "opening_hook_story": book.get("opening_hook_story") or (book.get("knowledge_card") or {}).get("opening_hook_story", ""),
            "detailed_breakdown": book.get("detailed_breakdown") or (book.get("knowledge_card") or {}).get("detailed_breakdown", []),
            "practical_applications": book.get("practical_applications") or (book.get("knowledge_card") or {}).get("practical_applications", []),
            "memorable_quotes": book.get("memorable_quotes") or (book.get("knowledge_card") or {}).get("memorable_quotes", []),
            "knowledge_card": book.get("knowledge_card", {}),
            "book_blueprint": book.get("book_blueprint") or (book.get("knowledge_card") or {}).get("book_blueprint") or {},
            "audio_url": f"./audio/{slug}.mp3" if has_valid_mp3 else "",
            "audio_file": f"./audio/{slug}.mp3" if has_valid_mp3 else "",
            "mp3_path": f"./audio/{slug}.mp3" if has_valid_mp3 else "",
            "has_mp3": has_valid_mp3 or mp3_ch_count > 0 or studio_info["has_studio_sync"],
            "has_audio": has_valid_mp3 or mp3_ch_count > 0 or studio_info["has_studio_sync"],
            "audio_voice": book_voice_id,
            "voice_id": book_voice_id,
            "voice_code": book_voice_id,
            "narrator_name": book_narrator,
            "narrator_label": book_narrator,
            "tts_engine": book_tts_engine,
            "chapters": web_chapters,
            "has_chapters": len(web_chapters) > 0,
            "chapter_count": len(web_chapters),
            "mp3_chapters_count": mp3_ch_count,
            "mp3_ready_count": mp3_ready_cnt,
            "total_audio_duration_sec": book.get("total_audio_duration_sec") or round(sum_ch_sec, 2),
            "total_duration": total_dur_str,
            "total_audio_duration": total_dur_str,
            "bgm_mixed": any(c.get("bgm_mixed") for c in web_chapters),
            "has_local_pdf": has_local_pdf,
            "local_pdf": f"pdfs/{slug}.pdf" if has_local_pdf else "",
            "cover_image": cover_rel,
            **studio_info,
        }
        if has_valid_mp3:
            clean_item["audio_size_kb"] = round(mp3_file.stat().st_size / 1024, 1)
        web_books.append(clean_item)

    preview_file = AUDIO_CHAPTERS_DIR / "preview_hoaimy.mp3"
    preview_dur_sec = _probe_audio_sec_safe(preview_file, tts_cfg) if preview_file.exists() else 0.0
    m_pv, s_pv = divmod(int(round(preview_dur_sec)), 60)
    preview_dur_str = f"{m_pv:02d}:{s_pv:02d}" if preview_dur_sec > 0 else "00:30"
    preview_cloud = (
        audio_cloud_map.get("audio_chapters/preview_hoaimy.mp3")
        or audio_cloud_map.get("./audio_chapters/preview_hoaimy.mp3")
        or ""
    )

    bgm_dir = BASE_DIR / "bgm"
    preferred_bgm = ["bgm_thien_528hz.mp3", "bgm_thien_432hz.mp3"]
    bgm_tracks: List[str] = []
    for pname in preferred_bgm:
        if (bgm_dir / pname).exists():
            bgm_tracks.append(f"./bgm/{pname}")
    if bgm_dir.exists():
        for extra in sorted(bgm_dir.glob("*.mp3")):
            if extra.name.startswith("._"):
                continue
            rel_bgm = f"./bgm/{extra.name}"
            if rel_bgm not in bgm_tracks:
                bgm_tracks.append(rel_bgm)

    meta = {
        "project_name": cfg.get("project_name", "Tủ Sách Tinh Hoa - Phạm Hoàng"),
        "categories": cfg.get("categories", DEFAULT_CATEGORIES),
        "books_per_page": cfg.get("books_per_page", 12),
        "flipbook_engine": cfg.get("flipbook_engine", "self_hosted_pdfjs_stpageflip"),
        "apps_script_reader_url": cfg.get("apps_script_reader_url", ""),
        "tts_provider": "neural_tts_engine",
        "neural_tts": {
            "voice": tts_cfg.voice,
            "rate": tts_cfg.rate,
            "pitch": tts_cfg.pitch,
            "volume": tts_cfg.volume,
            "sample_rate": 44100,
            "bitrate": "128k",
            "target_loudness": tts_cfg.target_loudness,
        },
        "dual_channel_mixer": {
            "enabled": True,
            "default_bgm_volume": 0.12,
            "max_bgm_volume": 0.30,
            "duck_pause_volume": 0.18,
            "bgm_tracks": bgm_tracks,
        },
        "bgm_tracks": bgm_tracks,
        "preview_audio_url": "./audio_chapters/preview_hoaimy.mp3" if preview_file.exists() else "",
        "preview_cloud_url": preview_cloud,
        "preview_duration_sec": round(preview_dur_sec, 2),
        "preview_duration": preview_dur_str,
        "preview_voice": tts_cfg.voice,
        "expressive_voice_profiles": load_expressive_profiles(cfg),
        "audio_chapters_mb": audio_chapters_mb,
        "audio_over_limit": audio_chapters_mb > AUDIO_OVER_LIMIT_MB,
        "audio_parts_mb": audio_parts_mb,
        "studio_over_limit": audio_parts_mb > studio_max_mb,
        "studio_audiobook": studio_cfg,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "total_books": len(web_books),
    }

    js_content = (
        "// Dữ liệu Tủ Sách Tinh Hoa - Phạm Hoàng (Tự động sinh bởi scripts/build_web.py)\n"
        "// Đã tắt toàn bộ liên kết mở Drive trực tiếp; tích hợp Studio Karaoke Sync 2 giọng.\n"
        f"window.TUSACH_META = {json.dumps(meta, ensure_ascii=False, indent=2)};\n\n"
        "window.TUSACH_SYNC_PARTS = Object.assign(window.TUSACH_SYNC_PARTS || {}, "
        f"{json.dumps(preloaded_sync_parts, ensure_ascii=False, separators=(',', ':'))});\n\n"
        f"window.BOOKS_DATA = {json.dumps(web_books, ensure_ascii=False, separators=(',', ':'))};\n"
    )

    BOOKS_DATA_JS_PATH.write_text(js_content, encoding="utf-8")
    build_ts = str(int(datetime.now(timezone.utc).timestamp()))
    INDEX_HTML_PATH.write_text(HTML_TEMPLATE.replace("__BUILD_TS__", build_ts), encoding="utf-8")

    mp3_ready = sum(1 for b in web_books if b["has_audio"])
    print(f"[OK] Đã xuất dữ liệu JS: {BOOKS_DATA_JS_PATH} ({len(web_books)} cuốn | {mp3_ready} MP3 sẵn sàng)")
    print(f"[OK] Đã xuất giao diện Web tĩnh (Tắt mở Drive trực tiếp + Đọc toàn văn & Lật 3D): {INDEX_HTML_PATH}")


if __name__ == "__main__":
    build_web()
