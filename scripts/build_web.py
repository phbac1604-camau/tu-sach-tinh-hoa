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

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config.json"
LIBRARY_JSON_PATH = BASE_DIR / "data" / "books_library.json"
AUDIO_DIR = BASE_DIR / "audio"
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

    /* Book Grid */
    .books-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 18px; }
    @media (max-width: 420px) { .books-grid { grid-template-columns: 1fr; } }

    .book-card {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 19px;
      box-shadow: var(--shadow-sm);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 14px;
      transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
    }

    .book-card:hover { transform: translateY(-2px); box-shadow: var(--shadow-md); border-color: var(--accent-border); }
    .book-card.is-playing { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent-soft), var(--shadow-md); }

    .card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }

    .cat-badge { font-size: 0.76rem; font-weight: 700; padding: 4px 10px; border-radius: 999px; display: inline-block; }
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
      font-size: 0.76rem;
      font-weight: 600;
      cursor: pointer;
    }

    .status-select.st-favorite { border-color: #e11d48; color: #e11d48; background: rgba(225, 29, 72, 0.08); }
    .status-select.st-listening { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }

    .book-title { font-size: 1.16rem; font-weight: 800; line-height: 1.32; color: var(--text-primary); margin-top: 8px; cursor: pointer; }
    .book-title:hover { color: var(--accent); }

    .book-meta { font-size: 0.85rem; color: var(--text-muted); margin-top: 4px; display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
    .audio-ready-tag { font-size: 0.74rem; padding: 2px 8px; border-radius: 6px; background: var(--accent-soft); color: var(--accent); font-weight: 600; }
    .flipbook-ready-tag { font-size: 0.74rem; padding: 2px 8px; border-radius: 6px; background: rgba(16, 185, 129, 0.14); color: #059669; font-weight: 700; }
    html[data-theme="dark"] .flipbook-ready-tag { background: rgba(16, 185, 129, 0.18); color: #6ee7b7; }

    .core-quote {
      background: var(--bg-elevated);
      border-left: 3px solid var(--accent);
      padding: 10px 12px;
      border-radius: 0 10px 10px 0;
      font-size: 0.9rem;
      color: var(--text-secondary);
      margin-top: 10px;
    }

    .tags-list { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
    .tag-item { font-size: 0.74rem; color: var(--text-muted); background: var(--bg-elevated); border: 1px solid var(--border); padding: 2px 8px; border-radius: 6px; }

    .card-actions { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; padding-top: 12px; border-top: 1px solid var(--border); }

    .btn {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-primary);
      padding: 8px 11px;
      border-radius: 10px;
      font-size: 0.85rem;
      font-weight: 700;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: all 0.15s ease;
      text-align: center;
    }

    .btn:hover { border-color: var(--accent); color: var(--accent); }
    .btn-primary { background: var(--accent); border-color: var(--accent); color: #fff; }
    .btn-primary:hover { background: var(--accent-hover); border-color: var(--accent-hover); color: #fff; }

    .btn-pdf {
      grid-column: 1 / -1;
      background: linear-gradient(135deg, rgba(156, 102, 40, 0.1), rgba(217, 155, 78, 0.18));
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
      z-index: 80;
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
      z-index: 95;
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
      padding: 10px 16px;
      background: linear-gradient(180deg, #22252d 0%, #191b21 100%);
      border-bottom: 1px solid rgba(255, 255, 255, 0.1);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      flex-shrink: 0;
    }

    .flipbook-title-group { display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1 1 250px; flex-wrap: wrap; }
    .flipbook-book-info { min-width: 0; }

    .flipbook-book-title { font-size: 1rem; font-weight: 800; color: #fff9f0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 38vw; }
    .flipbook-book-author { font-size: 0.78rem; color: #b7b0a6; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

    .flipbook-mode-badge { font-size: 0.75rem; font-weight: 700; padding: 4px 11px; border-radius: 999px; white-space: nowrap; }
    .flipbook-mode-badge.mode-full { background: rgba(16, 185, 129, 0.2); border: 1px solid rgba(52, 211, 153, 0.45); color: #a7f3d0; }
    .flipbook-mode-badge.mode-3d { background: rgba(217, 155, 78, 0.22); border: 1px solid rgba(235, 177, 103, 0.52); color: #ffd596; }

    .flipbook-controls { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }

    .fb-btn {
      border: 1px solid rgba(255, 255, 255, 0.16);
      background: rgba(255, 255, 255, 0.07);
      color: #f3efe9;
      padding: 6px 11px;
      border-radius: 10px;
      font-size: 0.81rem;
      font-weight: 700;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 5px;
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
    .fb-cover-title { font-family: "Segoe UI", Georgia, serif; font-size: clamp(1.28rem, 2.2vw, 1.85rem); font-weight: 800; line-height: 1.28; color: #fff5df; text-shadow: 0 2px 10px rgba(0, 0, 0, 0.4); margin-bottom: 10px; }
    .fb-cover-author { font-size: 0.94rem; color: #ebd0a3; }
    .fb-cover-footer { border-top: 1px solid rgba(244, 204, 142, 0.28); padding-top: 10px; font-size: 0.76rem; color: rgba(255, 243, 222, 0.8); display: flex; justify-content: space-between; align-items: center; }

    .fb-sheet { width: 100%; height: 100%; padding: 22px 24px 18px; display: flex; flex-direction: column; justify-content: space-between; background: linear-gradient(180deg, #fcf9f2 0%, #f6efe0 100%); color: #261e16; overflow-y: auto; }
    .fb-sheet-header { font-size: 0.72rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: #8f5c23; border-bottom: 1px solid #e4d6be; padding-bottom: 6px; margin-bottom: 12px; display: flex; justify-content: space-between; gap: 8px; }
    .fb-sheet-content { flex: 1; font-size: 0.91rem; line-height: 1.6; }
    .fb-sheet-content h4 { font-size: 1.05rem; font-weight: 800; color: #5e3811; margin-bottom: 9px; }
    .fb-quote-box { background: #f2e7d2; border-left: 4px solid #9c6628; padding: 11px 13px; border-radius: 0 10px 10px 0; font-size: 0.95rem; font-weight: 600; color: #2f2316; margin-bottom: 14px; }
    .fb-bullet-list { padding-left: 18px; display: flex; flex-direction: column; gap: 8px; }
    .fb-sheet-footer { border-top: 1px solid #e4d6be; padding-top: 8px; margin-top: 10px; font-size: 0.74rem; color: #7d6d5a; display: flex; justify-content: space-between; align-items: center; }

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
    }

    /* Sticky Bottom Audio Player */
    .audio-bar {
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      z-index: 60;
      background: var(--player-bg);
      backdrop-filter: blur(16px);
      border-top: 1px solid var(--accent-border);
      box-shadow: 0 -8px 26px rgba(0, 0, 0, 0.12);
      padding: 10px 18px;
    }

    .audio-inner { max-width: 1280px; margin: 0 auto; display: grid; grid-template-columns: minmax(180px, 1.1fr) minmax(260px, 2fr) auto; align-items: center; gap: 16px; }
    @media (max-width: 860px) { .audio-inner { grid-template-columns: 1fr; gap: 8px; } body { padding-bottom: 185px; } }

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
      <div class="hero-badge">✨ Thư viện Sách Lật 3D Toàn Văn • Audio Một Giọng Đọc Thống Nhất</div>
      <h1>Tủ Sách Tinh Hoa - Phạm Hoàng</h1>
      <p class="hero-sub">
        Kho tri thức tinh tuyển với trình đọc sách lật toàn văn tích hợp ngay trong trang, Thẻ tri thức 5 phút và hệ thống Audio tóm tắt tiếng Việt đồng bộ duy nhất một giọng đọc.
      </p>
      <div class="stats-row" id="heroStats"></div>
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

  <!-- Trình Đọc Sách Lật Toàn Văn & Sách Lật 3D Tích Hợp (Không cho phép mở trực tiếp Drive) -->
  <div class="flipbook-backdrop" id="flipbookModal" role="dialog" aria-modal="true" aria-labelledby="flipbookTitle">
    <div class="flipbook-dialog" id="flipbookDialog">
      <div class="flipbook-header">
        <div class="flipbook-title-group">
          <span class="flipbook-mode-badge mode-full" id="flipbookModeBadge">📖 Toàn văn sách (Từ Drive)</span>
          <div class="flipbook-book-info">
            <div class="flipbook-book-title" id="flipbookTitle">Đang mở sách...</div>
            <div class="flipbook-book-author" id="flipbookAuthor"></div>
          </div>
        </div>
        <div class="flipbook-controls">
          <button type="button" class="fb-btn active-mode" id="modeFullBookBtn" title="Đọc toàn bộ nội dung quyển sách ngay trong khung sách">
            <span aria-hidden="true">📚</span>
            <span>Đọc toàn văn sách</span>
          </button>
          <button type="button" class="fb-btn" id="modeFlip3DBtn" title="Chuyển sang chế độ lật trang 3D StPageFlip">
            <span aria-hidden="true">✨</span>
            <span>Lật trang 3D</span>
          </button>
          <button type="button" class="fb-btn" id="pickLocalPdfBtn" title="Chọn hoặc kéo thả file PDF từ máy tính để lật trang 3D">
            <span aria-hidden="true">📂</span>
            <span class="hide-mobile">Nạp PDF 3D</span>
          </button>
          <input type="file" id="localPdfFileInput" accept=".pdf,application/pdf" style="display:none;" />

          <button type="button" class="fb-btn" id="flipbookFullscreenBtn" title="Chế độ đọc Toàn màn hình">
            <span aria-hidden="true">⛶</span>
            <span id="flipbookFullscreenLabel" class="hide-mobile">Toàn màn hình</span>
          </button>
          <button type="button" class="fb-btn fb-btn-close" id="closeFlipbookBtn" title="Đóng khung đọc sách (Phím ESC)">
            <span aria-hidden="true">✕</span>
            <span>Đóng (ESC)</span>
          </button>
        </div>
      </div>

      <div class="flipbook-stage" id="flipbookStage">
        <div class="flipbook-loader hidden" id="flipbookLoader">
          <div class="spinner-3d" aria-hidden="true"></div>
          <div id="flipbookLoaderText" style="font-size:0.92rem;font-weight:600;">Đang tải toàn bộ nội dung sách...</div>
        </div>

        <div class="drop-hint-banner" id="dropPdfHint">
          <div style="font-size:2.4rem;">📖</div>
          <div>Thả file PDF vào đây để chuyển đổi thành Sách Lật 3D ngay lập tức!</div>
        </div>

        <!-- Khung đọc toàn văn sách từ link Google Drive (chế độ mặc định, bị khóa mở tab Drive ngoài) -->
        <div class="fullbook-3d-frame" id="fullbook3dFrame">
          <div class="book-casing-3d">
            <div class="drive-popout-shield" title="Chế độ đọc bảo vệ ngay trong trang — đã tắt mở trực tiếp sang Google Drive">🔒</div>
            <iframe
              id="flipbookIframe"
              class="flipbook-iframe"
              title="Trình đọc toàn văn sách lật"
              src="about:blank"
              sandbox="allow-scripts allow-same-origin allow-forms"
              allowfullscreen="allowfullscreen"
              loading="lazy"
            ></iframe>
          </div>
          <div class="fullbook-status-bar">
            <span>🔒 Chế độ đọc toàn văn khép kín ngay trong trang — đã tắt chức năng mở trực tiếp Google Drive</span>
            <span>Cuộn trang hoặc dùng thanh công cụ bên trên để chuyển sang <strong>✨ Lật trang 3D</strong></span>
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

  <!-- Thanh phát Audio cố định đáy màn hình -->
  <footer class="audio-bar" aria-label="Trình phát âm thanh tóm tắt sách">
    <audio id="htmlAudioPlayer" preload="metadata"></audio>
    <div class="audio-inner">
      <div class="track-info">
        <div class="track-title" id="playerTitle">Chọn một cuốn sách để nghe tóm tắt</div>
        <div class="track-sub" id="playerSub">Đồng bộ 1 giọng đọc tiếng Việt duy nhất cho toàn bộ kho sách</div>
      </div>

      <div class="player-center">
        <div class="transport-btns">
          <button type="button" class="ctrl-btn" id="prevTrackBtn" title="Cuốn trước">⏮</button>
          <button type="button" class="ctrl-btn" id="rewind15Btn" title="Tua lùi 15 giây">-15s</button>
          <button type="button" class="ctrl-btn play-main-btn" id="playPauseBtn">▶ Phát</button>
          <button type="button" class="ctrl-btn" id="forward15Btn" title="Tua tiến 15 giây">+15s</button>
          <button type="button" class="ctrl-btn" id="nextTrackBtn" title="Cuốn tiếp theo">⏭</button>
        </div>
        <div class="timeline-row">
          <span id="currentTimeLabel">00:00</span>
          <input type="range" id="seekSlider" min="0" max="100" value="0" step="0.1" aria-label="Thanh tua thời gian" />
          <span id="durationLabel">00:00</span>
        </div>
      </div>

      <div class="player-extra">
        <label for="speedSelect" style="font-size:0.78rem;color:var(--text-muted);font-weight:600;">Tốc độ:</label>
        <select id="speedSelect" class="speed-select" aria-label="Tốc độ phát">
          <option value="0.8">0.8x</option>
          <option value="1" selected>1.0x</option>
          <option value="1.25">1.25x</option>
          <option value="1.5">1.5x</option>
          <option value="1.75">1.75x</option>
        </select>
        <button type="button" class="ctrl-btn autonext-btn active" id="autoNextBtn" title="Tự động phát cuốn tiếp theo khi hết bài">
          🔁 Tự chuyển: Bật
        </button>
      </div>
    </div>
  </footer>

  <!-- Nạp dữ liệu & thư viện cục bộ chuẩn UTF-8 Zero-CORS; tự động fallback CDN nếu thiếu file cục bộ -->
  <script src="./vendor/page-flip.browser.min.js" onerror="var s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/page-flip@2.0.7/dist/js/page-flip.browser.min.js';document.head.appendChild(s);"></script>
  <script src="./vendor/pdf.min.js" onerror="var s=document.createElement('script');s.src='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js';document.head.appendChild(s);"></script>
  <script src="./books_data.js"></script>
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
      const APPS_SCRIPT_READER_URL = String(META.apps_script_reader_url || "").trim();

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

      function safeGetStorage(key, fallback) {
        try { const v = localStorage.getItem(key); return v !== null ? v : fallback; }
        catch (_) { return fallback; }
      }
      function safeSetStorage(key, val) {
        try { localStorage.setItem(key, val); } catch (_) {}
      }

      let statusMap = {};
      try { statusMap = JSON.parse(safeGetStorage(LS_STATUS, "{}")) || {}; } catch (_) { statusMap = {}; }

      const defaultPerPage = parseInt(safeGetStorage(LS_PER_PAGE, String(META.books_per_page || 12)), 10);

      let state = {
        category: "all",
        status: "all",
        query: "",
        filteredBooks: [...BOOKS],
        currentPage: 1,
        perPage: [12, 24, 48].includes(defaultPerPage) ? defaultPerPage : 12,
        currentSlug: null,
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
        activeViewMode: "full", // "full" | "3d"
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

      const audioEl = document.getElementById("htmlAudioPlayer");
      const playerTitleEl = document.getElementById("playerTitle");
      const playerSubEl = document.getElementById("playerSub");
      const playPauseBtnEl = document.getElementById("playPauseBtn");
      const rewind15BtnEl = document.getElementById("rewind15Btn");
      const forward15BtnEl = document.getElementById("forward15Btn");
      const prevTrackBtnEl = document.getElementById("prevTrackBtn");
      const nextTrackBtnEl = document.getElementById("nextTrackBtn");
      const seekSliderEl = document.getElementById("seekSlider");
      const currentTimeLabelEl = document.getElementById("currentTimeLabel");
      const durationLabelEl = document.getElementById("durationLabel");
      const speedSelectEl = document.getElementById("speedSelect");
      const autoNextBtnEl = document.getElementById("autoNextBtn");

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
        const anyModalOpen = state.flipbookOpen || modalEl.classList.contains("open");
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
        const m = Math.floor(total / 60);
        const s = total % 60;
        return String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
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
        const mp3Count = BOOKS.filter((b) => b.has_audio).length;
        const favCount = BOOKS.filter((b) => getBookStatus(b.slug) === "favorite").length;
        const listeningCount = BOOKS.filter((b) => getBookStatus(b.slug) === "listening").length;

        heroStatsEl.innerHTML =
          '<div class="stat-pill">📚 Kho sách PDF: <strong>' + total + ' cuốn</strong></div>' +
          '<div class="stat-pill">📖 Đọc Sách Lật Toàn Văn: <strong>' + total + '/' + total + ' sẵn sàng</strong></div>' +
          '<div class="stat-pill">🎙️ Audio MP3 (1 giọng Hoài My Neural): <strong>' + mp3Count + '/' + total + ' cuốn</strong></div>' +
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

            const audioBadge = book.has_audio
              ? '<span class="audio-ready-tag">🎙️ MP3 Đồng Bộ</span>'
              : '<span class="audio-ready-tag">🔊 Giọng Việt</span>';

            return (
              '<article class="book-card ' + (isCurrentPlaying ? "is-playing" : "") + '" data-slug="' + escapeHtml(slug) + '">' +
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
                    '<span class="flipbook-ready-tag">📖 Sách Lật Toàn Văn</span>' +
                  '</div>' +
                  '<p class="core-quote">' + escapeHtml(book.core_message || card.core_message || "") + '</p>' +
                  '<div class="tags-list">' + tagsHtml + '</div>' +
                '</div>' +
                '<div class="card-actions">' +
                  '<button type="button" class="btn btn-primary" data-action="play-audio" data-slug="' + escapeHtml(slug) + '">' +
                    (isCurrentPlaying ? "⏸ Tạm dừng" : "▶ Nghe tóm tắt") +
                  '</button>' +
                  '<button type="button" class="btn" data-action="read-card" data-slug="' + escapeHtml(slug) + '">' +
                    '📑 Đọc thẻ tri thức' +
                  '</button>' +
                  '<button type="button" class="btn btn-pdf" data-action="open-flipbook" data-slug="' + escapeHtml(slug) + '">' +
                    '📖 Đọc sách lật toàn văn' +
                  '</button>' +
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
        const scriptExcerpt = String(book.audio_script || card.audio_script || "").trim();

        const mid = Math.ceil(pillars.length / 2);
        const pillarsPart1 = pillars.slice(0, mid);
        const pillarsPart2 = pillars.slice(mid);

        const pagesHtml = [
          '<div class="fb-page" data-density="hard">' +
            '<div class="fb-cover">' +
              '<div class="fb-cover-ribbon">Tủ Sách Tinh Hoa • Phạm Hoàng</div>' +
              '<div class="fb-cover-main">' +
                '<div class="fb-cover-cat">' + escapeHtml(book.category) + '</div>' +
                '<div class="fb-cover-title">' + escapeHtml(book.title) + '</div>' +
                '<div class="fb-cover-author">Tác giả: ' + escapeHtml(book.author || "Tủ Sách Tinh Hoa") + '</div>' +
              '</div>' +
              '<div class="fb-cover-footer"><span>Ấn bản Lật Trang 3D</span><span>Lật trang để đọc →</span></div>' +
            '</div>' +
          '</div>',

          '<div class="fb-page">' +
            '<div class="fb-sheet">' +
              '<div class="fb-sheet-header"><span>' + escapeHtml(book.title) + '</span><span>Phần I</span></div>' +
              '<div class="fb-sheet-content">' +
                '<h4>💎 Thông điệp cốt lõi</h4>' +
                '<div class="fb-quote-box">' + escapeHtml(coreMsg) + '</div>' +
                '<h4>⚡ Tóm tắt tinh túy</h4>' +
                '<ul class="fb-bullet-list">' + summaryArr.map((s) => "<li>" + escapeHtml(s) + "</li>").join("") + '</ul>' +
              '</div>' +
              '<div class="fb-sheet-footer"><span>Tủ Sách Tinh Hoa</span><span>Trang 2</span></div>' +
            '</div>' +
          '</div>',

          '<div class="fb-page">' +
            '<div class="fb-sheet">' +
              '<div class="fb-sheet-header"><span>Luận điểm xương sống</span><span>Phần II</span></div>' +
              '<div class="fb-sheet-content">' +
                '<h4>🏛️ Trụ cột tư tưởng (1/2)</h4>' +
                '<ol class="fb-bullet-list">' + pillarsPart1.map((p) => "<li>" + escapeHtml(p) + "</li>").join("") + '</ol>' +
              '</div>' +
              '<div class="fb-sheet-footer"><span>' + escapeHtml(book.author || "") + '</span><span>Trang 3</span></div>' +
            '</div>' +
          '</div>',

          '<div class="fb-page">' +
            '<div class="fb-sheet">' +
              '<div class="fb-sheet-header"><span>Luận điểm xương sống</span><span>Phần III</span></div>' +
              '<div class="fb-sheet-content">' +
                '<h4>🏛️ Trụ cột tư tưởng (2/2)</h4>' +
                '<ol class="fb-bullet-list" start="' + (pillarsPart1.length + 1) + '">' +
                  (pillarsPart2.length
                    ? pillarsPart2.map((p) => "<li>" + escapeHtml(p) + "</li>").join("")
                    : "<li>Mỗi luận điểm là một mảnh ghép giúp chuyển hóa nhận thức thành hành động thực tế.</li>") +
                '</ol>' +
              '</div>' +
              '<div class="fb-sheet-footer"><span>' + escapeHtml(book.author || "") + '</span><span>Trang 4</span></div>' +
            '</div>' +
          '</div>',

          '<div class="fb-page">' +
            '<div class="fb-sheet">' +
              '<div class="fb-sheet-header"><span>Ứng dụng thực chiến</span><span>Phần IV</span></div>' +
              '<div class="fb-sheet-content">' +
                '<h4>🚀 3 Hành động áp dụng ngay</h4>' +
                '<ol class="fb-bullet-list" style="margin-bottom:14px;">' + actions.map((a) => "<li>" + escapeHtml(a) + "</li>").join("") + '</ol>' +
                '<h4>🎙️ Tinh hoa dẫn đọc</h4>' +
                '<p style="font-size:0.86rem;color:#4f4335;">' + escapeHtml(scriptExcerpt.slice(0, 420)) + (scriptExcerpt.length > 420 ? "..." : "") + '</p>' +
              '</div>' +
              '<div class="fb-sheet-footer"><span>Tủ Sách Tinh Hoa</span><span>Trang 5</span></div>' +
            '</div>' +
          '</div>',

          '<div class="fb-page" data-density="hard">' +
            '<div class="fb-cover">' +
              '<div class="fb-cover-ribbon">Đọc Toàn Văn Nội Dung Sách</div>' +
              '<div class="fb-cover-main">' +
                '<div class="fb-cover-title" style="font-size:1.26rem;">Chuyển Sang Chế Độ Đọc Toàn Văn Ngay Tại Đây</div>' +
                '<p style="font-size:0.86rem;color:#f3dfc1;line-height:1.6;margin:12px 0;">' +
                  'Bấm nút <strong>“📚 Đọc toàn văn sách”</strong> ngay trên thanh tiêu đề để đọc trọn vẹn toàn bộ số trang của cuốn sách này trực tiếp bên trong Tủ Sách Tinh Hoa.' +
                '</p>' +
              '</div>' +
              '<div class="fb-cover-footer"><span>' + escapeHtml(book.size_display || "Sách PDF") + '</span><span>Tủ Sách Tinh Hoa</span></div>' +
            '</div>' +
          '</div>'
        ];

        book3dShellEl.innerHTML = pagesHtml.join("");
        state.currentAspectRatio = 0.72;
        const dims = computeBookPageDimensions(0.72);
        initStPageFlip(dims);

        flipbookModeBadgeEl.textContent = "✨ Sách Lật 3D (Tóm tắt Tinh Hoa)";
        flipbookModeBadgeEl.className = "flipbook-mode-badge mode-3d";
        flipbookLoaderEl.classList.add("hidden");
      }

      /* ==========================================================================
         Modal Flipbook Controller (Mặc định mở Toàn Văn ngay trong Khung Sách 3D)
         ========================================================================== */
      function setActiveModeButtons(mode) {
        modeFullBookBtnEl.classList.toggle("active-mode", mode === "full");
        modeFlip3DBtnEl.classList.toggle("active-mode", mode === "3d");
      }

      async function activateFullBookMode(book) {
        destroyNative3DInstance();
        native3dWorkspaceEl.classList.remove("active");
        state.activeViewMode = "full";
        setActiveModeButtons("full");

        // Nếu người dùng đã triển khai Apps Script Web App reader -> tải PDF thành Sách Lật 3D toàn văn thật!
        const fid = String(book.drive_file_id || book.drive_id || "").trim();
        if (APPS_SCRIPT_READER_URL && fid) {
          try {
            flipbookLoaderTextEl.textContent = "Đang nạp toàn văn sách vào trình Lật Trang 3D...";
            flipbookLoaderEl.classList.remove("hidden");
            const resp = await fetch(APPS_SCRIPT_READER_URL + "?id=" + encodeURIComponent(fid));
            const json = await resp.json();
            if (json && json.ok && json.base64) {
              const binStr = atob(json.base64);
              const bytes = new Uint8Array(binStr.length);
              for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
              await launchPdfInto3DFlipbook(bytes, book.title);
              return;
            }
          } catch (_) {}
        }

        // Mặc định: Nhúng trực tiếp toàn bộ nội dung sách từ đường link Google Drive (/preview)
        // trong khung sách 3D có sandbox + lớp chắn góc trên phải để KHÔNG cho phép mở trực tiếp ra Google Drive
        const previewUrl = getDrivePreviewUrl(book);
        if (!previewUrl) {
          buildKnowledge3DFlipbook(book);
          return;
        }

        fullbook3dFrameEl.classList.add("active");
        flipbookModeBadgeEl.textContent = "📖 Toàn văn sách (Khung Sách 3D)";
        flipbookModeBadgeEl.className = "flipbook-mode-badge mode-full";
        flipbookLoaderTextEl.textContent = "Đang tải toàn bộ nội dung sách vào khung đọc...";
        flipbookLoaderEl.classList.remove("hidden");
        flipbookIframeEl.setAttribute("src", previewUrl);
        state.flipbookLoadTimer = setTimeout(function () {
          flipbookLoaderEl.classList.add("hidden");
        }, 5000);
      }

      function activateFlip3DMode(book) {
        if (state.flipbookLoadTimer) { clearTimeout(state.flipbookLoadTimer); state.flipbookLoadTimer = null; }
        state.activeViewMode = "3d";
        setActiveModeButtons("3d");
        buildKnowledge3DFlipbook(book);
      }

      function openFlipbookModal(slug, startMode = "full") {
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;

        if (state.flipbookLoadTimer) { clearTimeout(state.flipbookLoadTimer); state.flipbookLoadTimer = null; }

        state.activeFlipSlug = slug;
        state.flipbookOpen = true;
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
        flipbookFullscreenLabelEl.textContent = isFs ? "Thoát toàn màn hình" : "Toàn màn hình";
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
        if (state.speechTimer) { clearInterval(state.speechTimer); state.speechTimer = null; }
        if ("speechSynthesis" in window) { try { window.speechSynthesis.cancel(); } catch (_) {} }
        state.usingWebSpeech = false;
        state.speechUtterance = null;
      }

      function startWebSpeechFallback(book) {
        stopWebSpeech();
        if (!("speechSynthesis" in window)) {
          playerSubEl.textContent = "Trình duyệt không hỗ trợ Web Speech API.";
          return;
        }
        const card = book.knowledge_card || {};
        const scriptText = book.audio_script || card.audio_script || book.core_message || book.title;
        const utter = new SpeechSynthesisUtterance(scriptText);
        utter.lang = "vi-VN";
        utter.rate = state.playbackRate;

        const voices = window.speechSynthesis.getVoices() || [];
        const viVoice = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith("vi"));
        if (viVoice) utter.voice = viVoice;

        state.usingWebSpeech = true;
        state.speechUtterance = utter;
        state.isPlaying = true;
        state.speechStartTimestamp = Date.now();
        const estSeconds = Math.max(25, Math.round((scriptText.split(/\\s+/).length / 135) * 60 / state.playbackRate));
        durationLabelEl.textContent = formatSeconds(estSeconds);

        utter.onend = function () {
          state.isPlaying = false;
          stopWebSpeech();
          updatePlayerUI();
          if (state.autoNext) playAdjacentTrack(1);
        };
        utter.onerror = function () {
          state.isPlaying = false;
          stopWebSpeech();
          updatePlayerUI();
        };

        window.speechSynthesis.speak(utter);
        playerSubEl.textContent = book.author + " • Đọc trực tiếp bằng Web Speech tiếng Việt";

        state.speechTimer = setInterval(function () {
          if (!state.isPlaying) return;
          const elapsed = (Date.now() - state.speechStartTimestamp) / 1000;
          currentTimeLabelEl.textContent = formatSeconds(Math.min(elapsed, estSeconds));
          seekSliderEl.value = Math.min(100, (elapsed / estSeconds) * 100);
        }, 500);

        updatePlayerUI();
      }

      function playBookBySlug(slug) {
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;
        if (state.currentSlug === slug) { togglePlayPause(); return; }

        stopWebSpeech();
        audioEl.pause();
        state.currentSlug = slug;
        if (getBookStatus(slug) === "unread") setBookStatus(slug, "listening");

        playerTitleEl.textContent = book.title;
        playerSubEl.textContent = (book.author || "Tủ Sách Tinh Hoa") + " • Giọng đọc tiếng Việt đồng bộ";
        currentTimeLabelEl.textContent = "00:00";
        durationLabelEl.textContent = "00:00";
        seekSliderEl.value = 0;

        const relMp3 = "./" + String(book.audio_file || ("audio/" + slug + ".mp3")).replace(/^\\.?\\//, "");
        if (book.has_audio) {
          audioEl.src = relMp3;
          audioEl.playbackRate = state.playbackRate;
          const playPromise = audioEl.play();
          state.isPlaying = true;
          updatePlayerUI();
          if (playPromise !== undefined) {
            playPromise.catch(function () { startWebSpeechFallback(book); });
          }
        } else {
          startWebSpeechFallback(book);
        }
      }

      function togglePlayPause() {
        if (!state.currentSlug) {
          const first = state.filteredBooks[0] || BOOKS[0];
          if (first) playBookBySlug(first.slug);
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
          audioEl.playbackRate = state.playbackRate;
          audioEl.play().then(function () { state.isPlaying = true; updatePlayerUI(); })
            .catch(function () {
              const book = BOOKS.find((b) => b.slug === state.currentSlug);
              if (book) startWebSpeechFallback(book);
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

        modalBodyEl.innerHTML =
          '<div class="kc-section"><h3>💎 Thông điệp cốt lõi</h3><p class="kc-core">' + escapeHtml(book.core_message || card.core_message || "") + '</p></div>' +
          '<div class="kc-section"><h3>⚡ Tóm tắt nhanh 3 dòng</h3><ul class="kc-list">' + summaryArr.map((l) => "<li>" + escapeHtml(l) + "</li>").join("") + '</ul></div>' +
          '<div class="kc-section"><h3>🏛️ Luận điểm xương sống</h3><ol class="kc-list">' + pillarsArr.map((p) => "<li>" + escapeHtml(p) + "</li>").join("") + '</ol></div>' +
          '<div class="kc-section"><h3>🚀 3 Hành động áp dụng ngay</h3><ol class="kc-list">' + actionsArr.map((a) => "<li>" + escapeHtml(a) + "</li>").join("") + '</ol></div>' +
          '<div class="kc-section"><h3>🎙️ Kịch bản đọc Audio</h3><p class="kc-script">' + escapeHtml(scriptTxt) + '</p></div>';

        const isFav = getBookStatus(slug) === "favorite";
        modalFooterEl.innerHTML =
          '<div style="display:flex;gap:8px;flex-wrap:wrap;">' +
            '<button type="button" class="btn btn-primary" id="modalPlayBtn">▶ Nghe tóm tắt sách này</button>' +
            '<button type="button" class="btn" id="modalFavBtn">' + (isFav ? "❤️ Đã lưu Tâm đắc" : "🤍 Đánh dấu Tâm đắc") + '</button>' +
          '</div>' +
          '<button type="button" class="btn btn-pdf" style="grid-column:auto;" id="modalOpenBookBtn">📖 Đọc sách lật toàn văn</button>';

        document.getElementById("modalPlayBtn").addEventListener("click", function () { playBookBySlug(slug); });
        document.getElementById("modalFavBtn").addEventListener("click", function () {
          const nextSt = getBookStatus(slug) === "favorite" ? "listening" : "favorite";
          setBookStatus(slug, nextSt);
          openKnowledgeModal(slug);
        });
        document.getElementById("modalOpenBookBtn").addEventListener("click", function () { openFlipbookModal(slug, "full"); });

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
        else if (action === "read-card") openKnowledgeModal(slug);
        else if (action === "open-flipbook") openFlipbookModal(slug, "full");
      });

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
          if (modalEl.classList.contains("open")) { e.preventDefault(); closeKnowledgeModal(); }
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

      audioEl.addEventListener("loadedmetadata", function () { durationLabelEl.textContent = formatSeconds(audioEl.duration); });
      audioEl.addEventListener("timeupdate", function () {
        currentTimeLabelEl.textContent = formatSeconds(audioEl.currentTime);
        if (isFinite(audioEl.duration) && audioEl.duration > 0) {
          seekSliderEl.value = (audioEl.currentTime / audioEl.duration) * 100;
        }
      });
      audioEl.addEventListener("pause", function () {
        if (!state.usingWebSpeech && !audioEl.ended) { state.isPlaying = false; updatePlayerUI(); }
      });
      audioEl.addEventListener("play", function () { state.isPlaying = true; updatePlayerUI(); });
      audioEl.addEventListener("ended", function () {
        state.isPlaying = false;
        updatePlayerUI();
        if (state.autoNext) playAdjacentTrack(1);
      });
      audioEl.addEventListener("error", function () {
        if (state.currentSlug && !state.usingWebSpeech) {
          const book = BOOKS.find((b) => b.slug === state.currentSlug);
          if (book) startWebSpeechFallback(book);
        }
      });

      seekSliderEl.addEventListener("input", function () {
        if (!state.usingWebSpeech && isFinite(audioEl.duration) && audioEl.duration > 0) {
          audioEl.currentTime = (parseFloat(seekSliderEl.value) / 100) * audioEl.duration;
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
        autoNextBtnEl.textContent = state.autoNext ? "🔁 Tự chuyển: Bật" : "🔁 Tự chuyển: Tắt";
      }
      syncAutoNextButton();
      autoNextBtnEl.addEventListener("click", function () {
        state.autoNext = !state.autoNext;
        safeSetStorage(LS_AUTONEXT, state.autoNext ? "1" : "0");
        syncAutoNextButton();
      });

      /* Initialize */
      applyTheme(safeGetStorage(LS_THEME, "light"));
      applyFontSize(safeGetStorage(LS_FONT, "normal"));
      renderHeroStats();
      renderCategoryBar();
      applyFiltersAndRender(true);
    })();
  </script>
</body>
</html>
"""


def build_web() -> None:
    cfg: Dict[str, Any] = {}
    if CONFIG_PATH.exists():
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    if not LIBRARY_JSON_PATH.exists():
        raise FileNotFoundError(f"Chưa tìm thấy {LIBRARY_JSON_PATH}.")

    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    raw_books: List[Dict[str, Any]] = payload.get("books", []) if isinstance(payload, dict) else payload

    # Đóng gói danh sách sạch cho giao diện Web:
    # KHÔNG xuất drive_view_url / drive_download_url / drive_url để tuyệt đối không cho phép mở trực tiếp file Drive gốc
    web_books: List[Dict[str, Any]] = []
    for book in raw_books:
        slug = (book.get("slug") or "").strip()
        mp3_file = AUDIO_DIR / f"{slug}.mp3"
        has_valid_mp3 = mp3_file.exists() and mp3_file.stat().st_size > 1024

        clean_item: Dict[str, Any] = {
            "order": book.get("order", 0),
            "book_id": book.get("book_id", ""),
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
            "knowledge_card": book.get("knowledge_card", {}),
            "audio_file": f"audio/{slug}.mp3",
            "has_audio": has_valid_mp3,
            "audio_voice": book.get("audio_voice", "vi-VN-HoaiMyNeural"),
        }
        if has_valid_mp3:
            clean_item["audio_size_kb"] = round(mp3_file.stat().st_size / 1024, 1)
        web_books.append(clean_item)

    meta = {
        "project_name": cfg.get("project_name", "Tủ Sách Tinh Hoa - Phạm Hoàng"),
        "categories": cfg.get("categories", DEFAULT_CATEGORIES),
        "books_per_page": cfg.get("books_per_page", 12),
        "flipbook_engine": cfg.get("flipbook_engine", "self_hosted_pdfjs_stpageflip"),
        "apps_script_reader_url": cfg.get("apps_script_reader_url", ""),
        "built_at": datetime.now(timezone.utc).isoformat(),
        "total_books": len(web_books),
    }

    js_content = (
        "// Dữ liệu Tủ Sách Tinh Hoa - Phạm Hoàng (Tự động sinh bởi scripts/build_web.py)\n"
        "// Đã tắt toàn bộ liên kết mở Drive trực tiếp; đồng bộ 1 giọng đọc thống nhất.\n"
        f"window.TUSACH_META = {json.dumps(meta, ensure_ascii=False, indent=2)};\n\n"
        f"window.BOOKS_DATA = {json.dumps(web_books, ensure_ascii=False, separators=(',', ':'))};\n"
    )

    BOOKS_DATA_JS_PATH.write_text(js_content, encoding="utf-8")
    INDEX_HTML_PATH.write_text(HTML_TEMPLATE, encoding="utf-8")

    mp3_ready = sum(1 for b in web_books if b["has_audio"])
    print(f"[OK] Đã xuất dữ liệu JS: {BOOKS_DATA_JS_PATH} ({len(web_books)} cuốn | {mp3_ready} MP3 sẵn sàng)")
    print(f"[OK] Đã xuất giao diện Web tĩnh (Tắt mở Drive trực tiếp + Đọc toàn văn & Lật 3D): {INDEX_HTML_PATH}")


if __name__ == "__main__":
    build_web()
