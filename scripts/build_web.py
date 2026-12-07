#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Module 4: Trình đóng gói Website tĩnh chạy trực tiếp trên giao thức file:// (Zero-CORS) và GitHub Pages.
- Đọc dữ liệu từ data/books_library.json và đối chiếu thư mục audio/.
- Tích hợp Khung Đọc Sách Lật 3D (Modal Flipbook Viewer) trực tiếp ngay trong trang Web:
  + Ưu tiên 1: Nhúng sách lật 3D Heyzine (flipbook_url) kèm hiệu ứng Loading Spinner, Toàn màn hình, Mở tab mới, Đóng (ESC).
  + Ưu tiên 2: Tự động chuyển đổi link Google Drive .../view sang .../preview để đọc trực tiếp trong Modal.
  + Tự động giải phóng bộ nhớ (iframe src="about:blank") khi đóng và bảo toàn tiến trình Audio đang phát.
- Xuất D:\\Projects\\TuSach_TinhHoa\\books_data.js và D:\\Projects\\TuSach_TinhHoa\\index.html chuẩn UTF-8.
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
]

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="vi" data-theme="light" data-font="normal">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Tủ Sách Tinh Hoa - Phạm Hoàng</title>
  <meta name="description" content="Tủ Sách Tinh Hoa - Phạm Hoàng: Thư viện Thẻ tri thức 5 phút, Audio tiếng Việt Neural & Khung đọc sách lật 3D trực tiếp." />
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
      --badge-1-bg: #eef4ff; --badge-1-fg: #1e40af;
      --badge-2-bg: #ecfdf5; --badge-2-fg: #065f46;
      --badge-3-bg: #fff7ed; --badge-3-fg: #9a3412;
      --badge-4-bg: #f5f3ff; --badge-4-fg: #5b21b6;
      --badge-5-bg: #fdf2f8; --badge-5-fg: #9d174d;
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
      --badge-1-bg: rgba(59, 130, 246, 0.16); --badge-1-fg: #93c5fd;
      --badge-2-bg: rgba(16, 185, 129, 0.16); --badge-2-fg: #6ee7b7;
      --badge-3-bg: rgba(249, 115, 22, 0.16); --badge-3-fg: #fdba74;
      --badge-4-bg: rgba(139, 92, 246, 0.16); --badge-4-fg: #c4b5fd;
      --badge-5-bg: rgba(236, 72, 153, 0.16); --badge-5-fg: #f9a8d4;
      --shadow-sm: 0 2px 10px rgba(0, 0, 0, 0.28);
      --shadow-md: 0 12px 30px rgba(0, 0, 0, 0.42);
      --shadow-lg: 0 26px 60px rgba(0, 0, 0, 0.65);
      --player-bg: rgba(25, 27, 33, 0.96);
    }

    html[data-font="normal"] { --font-scale: 1; }
    html[data-font="large"]  { --font-scale: 1.11; }
    html[data-font="xlarge"] { --font-scale: 1.22; }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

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
      max-width: 1240px;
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

    .toolbar-controls {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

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

    .font-btn + .font-btn {
      border-left: 1px solid var(--border);
    }

    .font-btn.active {
      background: var(--accent);
      color: #fff;
    }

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

    .icon-toggle-btn:hover {
      border-color: var(--accent);
      color: var(--accent);
    }

    /* Hero Banner */
    .hero {
      background: var(--bg-hero);
      color: #fdf8f0;
      padding: 36px 20px 32px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }

    .hero-inner {
      max-width: 1240px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 18px;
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

    .hero h1 {
      font-size: clamp(1.75rem, 3.2vw, 2.5rem);
      line-height: 1.2;
      font-weight: 800;
      letter-spacing: -0.02em;
    }

    .hero-sub {
      color: rgba(253, 248, 240, 0.84);
      max-width: 780px;
      font-size: 0.98rem;
    }

    .stats-row {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-top: 4px;
    }

    .stat-pill {
      background: rgba(255, 255, 255, 0.1);
      border: 1px solid rgba(255, 255, 255, 0.14);
      padding: 7px 14px;
      border-radius: 12px;
      font-size: 0.86rem;
      color: #fff8ee;
    }

    .stat-pill strong {
      color: #ffd596;
      font-weight: 700;
    }

    /* Main Container & Filters */
    .container {
      max-width: 1240px;
      margin: 0 auto;
      padding: 24px 20px;
    }

    .filter-panel {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 18px;
      box-shadow: var(--shadow-sm);
      margin-bottom: 24px;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .search-status-row {
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      align-items: center;
    }

    .search-box {
      flex: 1 1 300px;
      position: relative;
    }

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

    .search-box input:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px var(--accent-soft);
    }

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

    .status-tabs {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }

    .status-tab {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-secondary);
      padding: 8px 13px;
      border-radius: 10px;
      font-size: 0.86rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }

    .status-tab:hover {
      border-color: var(--accent);
    }

    .status-tab.active {
      background: var(--accent-soft);
      border-color: var(--accent);
      color: var(--accent);
    }

    .category-bar {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }

    .cat-chip {
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-secondary);
      padding: 7px 14px;
      border-radius: 999px;
      font-size: 0.87rem;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 7px;
      transition: all 0.15s ease;
    }

    .cat-chip:hover {
      border-color: var(--accent);
      color: var(--accent);
    }

    .cat-chip.active {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }

    .cat-count {
      font-size: 0.76rem;
      padding: 1px 7px;
      border-radius: 999px;
      background: rgba(128, 128, 128, 0.15);
    }

    .cat-chip.active .cat-count {
      background: rgba(255, 255, 255, 0.25);
      color: #fff;
    }

    /* Book Grid */
    .results-info {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 14px;
      color: var(--text-secondary);
      font-size: 0.9rem;
      flex-wrap: wrap;
      gap: 8px;
    }

    .books-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: 20px;
    }

    @media (max-width: 420px) {
      .books-grid {
        grid-template-columns: 1fr;
      }
    }

    .book-card {
      background: var(--bg-surface);
      border: 1px solid var(--border);
      border-radius: var(--radius-lg);
      padding: 20px;
      box-shadow: var(--shadow-sm);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 15px;
      transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
    }

    .book-card:hover {
      transform: translateY(-2px);
      box-shadow: var(--shadow-md);
      border-color: var(--accent-border);
    }

    .book-card.is-playing {
      border-color: var(--accent);
      box-shadow: 0 0 0 2px var(--accent-soft), var(--shadow-md);
    }

    .card-top {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 10px;
    }

    .cat-badge {
      font-size: 0.78rem;
      font-weight: 700;
      padding: 4px 10px;
      border-radius: 999px;
      display: inline-block;
    }
    .cat-idx-0 { background: var(--badge-1-bg); color: var(--badge-1-fg); }
    .cat-idx-1 { background: var(--badge-2-bg); color: var(--badge-2-fg); }
    .cat-idx-2 { background: var(--badge-3-bg); color: var(--badge-3-fg); }
    .cat-idx-3 { background: var(--badge-4-bg); color: var(--badge-4-fg); }
    .cat-idx-4 { background: var(--badge-5-bg); color: var(--badge-5-fg); }

    .status-select {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-secondary);
      border-radius: 8px;
      padding: 4px 8px;
      font-size: 0.78rem;
      font-weight: 600;
      cursor: pointer;
    }

    .status-select.st-favorite {
      border-color: #e11d48;
      color: #e11d48;
      background: rgba(225, 29, 72, 0.08);
    }

    .status-select.st-listening {
      border-color: var(--accent);
      color: var(--accent);
      background: var(--accent-soft);
    }

    .book-title {
      font-size: 1.22rem;
      font-weight: 800;
      line-height: 1.32;
      color: var(--text-primary);
      margin-top: 8px;
      cursor: pointer;
    }

    .book-title:hover {
      color: var(--accent);
    }

    .book-meta {
      font-size: 0.87rem;
      color: var(--text-muted);
      margin-top: 4px;
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .audio-ready-tag {
      font-size: 0.75rem;
      padding: 2px 8px;
      border-radius: 6px;
      background: var(--accent-soft);
      color: var(--accent);
      font-weight: 600;
    }

    .flipbook-ready-tag {
      font-size: 0.75rem;
      padding: 2px 8px;
      border-radius: 6px;
      background: rgba(16, 185, 129, 0.14);
      color: #059669;
      font-weight: 700;
    }

    html[data-theme="dark"] .flipbook-ready-tag {
      background: rgba(16, 185, 129, 0.18);
      color: #6ee7b7;
    }

    .core-quote {
      background: var(--bg-elevated);
      border-left: 3px solid var(--accent);
      padding: 11px 13px;
      border-radius: 0 10px 10px 0;
      font-size: 0.92rem;
      color: var(--text-secondary);
      margin-top: 10px;
    }

    .tags-list {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 10px;
    }

    .tag-item {
      font-size: 0.76rem;
      color: var(--text-muted);
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      padding: 2px 8px;
      border-radius: 6px;
    }

    .card-actions {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      padding-top: 12px;
      border-top: 1px solid var(--border);
    }

    .btn {
      border: 1px solid var(--border);
      background: var(--bg-elevated);
      color: var(--text-primary);
      padding: 9px 12px;
      border-radius: 10px;
      font-size: 0.87rem;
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

    .btn:hover {
      border-color: var(--accent);
      color: var(--accent);
    }

    .btn-primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }

    .btn-primary:hover {
      background: var(--accent-hover);
      border-color: var(--accent-hover);
      color: #fff;
    }

    .btn-pdf {
      grid-column: 1 / -1;
      background: var(--bg-elevated);
      border-color: var(--accent-border);
    }

    .btn-pdf.has-3d {
      background: linear-gradient(135deg, rgba(156, 102, 40, 0.12), rgba(217, 155, 78, 0.2));
      border-color: var(--accent);
      color: var(--accent);
    }

    .btn-pdf.has-3d:hover {
      background: var(--accent);
      color: #fff;
    }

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

    .modal-backdrop.open {
      display: flex;
    }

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

    .modal-body {
      padding: 24px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 20px;
    }

    .kc-section {
      background: var(--bg-elevated);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px 18px;
    }

    .kc-section h3 {
      font-size: 0.98rem;
      color: var(--accent);
      margin-bottom: 10px;
      display: flex;
      align-items: center;
      gap: 8px;
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }

    .kc-core {
      font-size: 1.08rem;
      font-weight: 700;
      line-height: 1.5;
    }

    .kc-list {
      padding-left: 20px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }

    .kc-script {
      white-space: pre-line;
      color: var(--text-secondary);
      line-height: 1.75;
    }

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
       Modal Flipbook Viewer 3D (Khung Đọc Sách Lật 3D Tích Hợp Ngay Trong Trang)
       ========================================================================== */
    .flipbook-backdrop {
      position: fixed;
      inset: 0;
      z-index: 95;
      background: rgba(10, 9, 8, 0.78);
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 2vh 3vw;
      opacity: 0;
      visibility: hidden;
      pointer-events: none;
      transition: opacity 0.22s ease, visibility 0.22s ease;
    }

    .flipbook-backdrop.open {
      opacity: 1;
      visibility: visible;
      pointer-events: auto;
    }

    .flipbook-dialog {
      width: 94vw;
      max-width: 1680px;
      height: 92vh;
      background: #16181d;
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

    .flipbook-backdrop.open .flipbook-dialog {
      transform: scale(1) translateY(0);
    }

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
      gap: 12px;
      flex-wrap: wrap;
      flex-shrink: 0;
    }

    .flipbook-title-group {
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
      flex: 1 1 260px;
      flex-wrap: wrap;
    }

    .flipbook-book-info {
      min-width: 0;
    }

    .flipbook-book-title {
      font-size: 1rem;
      font-weight: 800;
      color: #fff9f0;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: 52vw;
    }

    .flipbook-book-author {
      font-size: 0.78rem;
      color: #b7b0a6;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .flipbook-mode-badge {
      font-size: 0.75rem;
      font-weight: 700;
      padding: 4px 11px;
      border-radius: 999px;
      white-space: nowrap;
      letter-spacing: 0.01em;
    }

    .flipbook-mode-badge.mode-heyzine {
      background: rgba(217, 155, 78, 0.2);
      border: 1px solid rgba(235, 177, 103, 0.5);
      color: #ffd596;
    }

    .flipbook-mode-badge.mode-drive {
      background: rgba(56, 189, 248, 0.16);
      border: 1px solid rgba(56, 189, 248, 0.42);
      color: #bae6fd;
    }

    .flipbook-controls {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }

    .fb-btn {
      border: 1px solid rgba(255, 255, 255, 0.16);
      background: rgba(255, 255, 255, 0.07);
      color: #f3efe9;
      padding: 7px 12px;
      border-radius: 10px;
      font-size: 0.82rem;
      font-weight: 700;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.15s ease;
      white-space: nowrap;
    }

    .fb-btn:hover {
      background: rgba(217, 155, 78, 0.22);
      border-color: #ebb167;
      color: #fff;
    }

    .fb-btn-close {
      background: rgba(225, 29, 72, 0.18);
      border-color: rgba(244, 63, 94, 0.45);
      color: #fecdd3;
    }

    .fb-btn-close:hover {
      background: #e11d48;
      border-color: #e11d48;
      color: #fff;
    }

    .flipbook-stage {
      position: relative;
      flex: 1;
      width: 100%;
      background: radial-gradient(circle at center, #20232b 0%, #121318 100%);
      overflow: hidden;
    }

    .flipbook-iframe {
      width: 100%;
      height: 100%;
      border: 0;
      display: block;
      background: transparent;
    }

    .flipbook-loader {
      position: absolute;
      inset: 0;
      z-index: 4;
      background: rgba(18, 19, 24, 0.92);
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 14px;
      color: #e7dfd3;
      transition: opacity 0.25s ease, visibility 0.25s ease;
    }

    .flipbook-loader.hidden {
      opacity: 0;
      visibility: hidden;
      pointer-events: none;
    }

    .spinner-3d {
      width: 46px;
      height: 46px;
      border-radius: 50%;
      border: 3px solid rgba(217, 155, 78, 0.22);
      border-top-color: #ebb167;
      animation: flipbookSpin 0.85s linear infinite;
    }

    @keyframes flipbookSpin {
      to { transform: rotate(360deg); }
    }

    .flipbook-fallback-notice {
      position: absolute;
      inset: 0;
      z-index: 3;
      display: none;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      padding: 28px;
      gap: 14px;
      color: #e5dfd5;
    }

    .flipbook-fallback-notice.visible {
      display: flex;
    }

    @media (max-width: 480px) {
      .fb-btn span.hide-mobile {
        display: none;
      }
    }

    @media (max-width: 768px) {
      .flipbook-backdrop {
        padding: 0;
      }
      .flipbook-dialog {
        width: 100vw;
        height: 100dvh;
        max-height: 100dvh;
        border-radius: 0;
        border: none;
      }
      .flipbook-header {
        padding: 8px 12px;
      }
      .flipbook-book-title {
        max-width: 86vw;
        font-size: 0.93rem;
      }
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

    .audio-inner {
      max-width: 1240px;
      margin: 0 auto;
      display: grid;
      grid-template-columns: minmax(180px, 1.1fr) minmax(260px, 2fr) auto;
      align-items: center;
      gap: 16px;
    }

    @media (max-width: 860px) {
      .audio-inner {
        grid-template-columns: 1fr;
        gap: 8px;
      }
      body {
        padding-bottom: 185px;
      }
    }

    .track-info {
      min-width: 0;
    }

    .track-title {
      font-weight: 700;
      font-size: 0.94rem;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .track-sub {
      font-size: 0.8rem;
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .player-center {
      display: flex;
      flex-direction: column;
      gap: 5px;
    }

    .transport-btns {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
    }

    .ctrl-btn {
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-primary);
      padding: 5px 10px;
      border-radius: 9px;
      font-size: 0.8rem;
      font-weight: 700;
      cursor: pointer;
    }

    .ctrl-btn:hover {
      border-color: var(--accent);
      color: var(--accent);
    }

    .play-main-btn {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
      padding: 7px 18px;
      border-radius: 999px;
      font-size: 0.88rem;
    }

    .play-main-btn:hover {
      background: var(--accent-hover);
      color: #fff;
    }

    .timeline-row {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 0.78rem;
      color: var(--text-muted);
      font-variant-numeric: tabular-nums;
    }

    .timeline-row input[type="range"] {
      flex: 1;
      accent-color: var(--accent);
      cursor: pointer;
      height: 5px;
    }

    .player-extra {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 8px;
      flex-wrap: wrap;
    }

    .speed-select {
      border: 1px solid var(--border);
      background: var(--bg-surface);
      color: var(--text-primary);
      padding: 5px 8px;
      border-radius: 8px;
      font-size: 0.8rem;
      font-weight: 700;
      cursor: pointer;
    }

    .autonext-btn.active {
      background: var(--accent-soft);
      border-color: var(--accent);
      color: var(--accent);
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
      <div class="hero-badge">✨ Kho tri thức tinh tuyển • Sách quý PTBT_THAY TUAN TU TE TU TAM</div>
      <h1>Tủ Sách Tinh Hoa - Phạm Hoàng</h1>
      <p class="hero-sub">
        Hệ thống Thẻ tri thức 5 phút, Audio tóm tắt giọng đọc tiếng Việt truyền cảm và Khung đọc sách lật 3D trực tiếp ngay trên trang Web.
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
            placeholder="Tìm nhanh theo tên sách, tác giả, từ khóa hoặc thông điệp..."
            autocomplete="off"
          />
          <button type="button" class="clear-search-btn" id="clearSearchBtn" aria-label="Xóa từ khóa">×</button>
        </div>
        <div class="status-tabs" id="statusTabs" role="tablist" aria-label="Lọc theo trạng thái đọc">
          <button type="button" class="status-tab active" data-status="all">Tất cả</button>
          <button type="button" class="status-tab" data-status="unread">Chưa nghe</button>
          <button type="button" class="status-tab" data-status="listening">Đang nghe</button>
          <button type="button" class="status-tab" data-status="favorite">❤️ Tâm đắc</button>
        </div>
      </div>
      <div class="category-bar" id="categoryBar" role="tablist" aria-label="Lọc theo 5 nhóm chủ đề"></div>
    </section>

    <div class="results-info">
      <span id="resultsCountText">Đang tải danh mục sách...</span>
      <span id="activeFilterHint"></span>
    </div>

    <section class="books-grid" id="booksGrid" aria-live="polite"></section>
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

  <!-- Khung Đọc Sách Lật 3D Tích Hợp Ngay Trong Trang (Modal Flipbook Viewer) -->
  <div class="flipbook-backdrop" id="flipbookModal" role="dialog" aria-modal="true" aria-labelledby="flipbookTitle">
    <div class="flipbook-dialog" id="flipbookDialog">
      <div class="flipbook-header">
        <div class="flipbook-title-group">
          <span class="flipbook-mode-badge mode-heyzine" id="flipbookModeBadge">✨ Sách lật 3D Heyzine</span>
          <div class="flipbook-book-info">
            <div class="flipbook-book-title" id="flipbookTitle">Đang mở sách...</div>
            <div class="flipbook-book-author" id="flipbookAuthor"></div>
          </div>
        </div>
        <div class="flipbook-controls">
          <button type="button" class="fb-btn" id="flipbookFullscreenBtn" title="Chế độ đọc Toàn màn hình">
            <span aria-hidden="true">⛶</span>
            <span id="flipbookFullscreenLabel">Toàn màn hình</span>
          </button>
          <a class="fb-btn" id="flipbookNewTabLink" href="#" target="_blank" rel="noopener noreferrer" title="Mở sách trong tab trình duyệt mới">
            <span aria-hidden="true">↗</span>
            <span class="hide-mobile">Mở tab mới</span>
          </a>
          <button type="button" class="fb-btn fb-btn-close" id="closeFlipbookBtn" title="Đóng khung đọc sách (Phím ESC)">
            <span aria-hidden="true">✕</span>
            <span>Đóng (ESC)</span>
          </button>
        </div>
      </div>

      <div class="flipbook-stage">
        <div class="flipbook-loader" id="flipbookLoader">
          <div class="spinner-3d" aria-hidden="true"></div>
          <div id="flipbookLoaderText" style="font-size:0.92rem;font-weight:600;">Đang tải không gian sách lật 3D...</div>
        </div>

        <div class="flipbook-fallback-notice" id="flipbookFallbackNotice">
          <div style="font-size:2.4rem;" aria-hidden="true">📚</div>
          <h3 id="flipbookFallbackHeading" style="font-size:1.18rem;color:#fff8ee;">Sách đang chờ đồng bộ mã File ID trực tiếp</h3>
          <p style="max-width:520px;color:#bdb6ac;font-size:0.92rem;">
            Ấn phẩm này hiện đang liên kết qua truy vấn tìm kiếm Google Drive (Google hạn chế nhúng trang tìm kiếm trực tiếp trong khung). Bạn có thể mở tìm nhanh trên Google Drive ở tab mới hoặc chạy đồng bộ Apps Script / Heyzine để đọc lật trang 3D ngay tại đây.
          </p>
          <a class="btn btn-primary" id="flipbookFallbackOpenBtn" href="#" target="_blank" rel="noopener noreferrer" style="margin-top:4px;padding:10px 18px;">
            ↗ Mở trực tiếp trên Google Drive
          </a>
        </div>

        <iframe
          id="flipbookIframe"
          class="flipbook-iframe"
          title="Khung đọc sách lật 3D và xem nhanh PDF"
          src="about:blank"
          allowfullscreen="allowfullscreen"
          scrolling="no"
          allow="clipboard-write; fullscreen; autoplay"
          loading="lazy"
        ></iframe>
      </div>
    </div>
  </div>

  <!-- Thanh phát Audio cố định đáy màn hình -->
  <footer class="audio-bar" aria-label="Trình phát âm thanh tóm tắt sách">
    <audio id="htmlAudioPlayer" preload="metadata"></audio>
    <div class="audio-inner">
      <div class="track-info">
        <div class="track-title" id="playerTitle">Chọn một cuốn sách để nghe tóm tắt</div>
        <div class="track-sub" id="playerSub">Giọng đọc Neural tiếng Việt • Tủ Sách Tinh Hoa</div>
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

  <!-- Nạp dữ liệu trực tiếp qua thẻ script tương đối: không bao giờ bị lỗi CORS trên file:// -->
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
            "Tâm hồn & Lẽ sống"
          ];

      const LS_THEME = "tusach_theme_v1";
      const LS_FONT = "tusach_fontsize_v1";
      const LS_STATUS = "tusach_book_status_v1";
      const LS_SPEED = "tusach_audio_speed_v1";
      const LS_AUTONEXT = "tusach_autonext_v1";

      function safeGetStorage(key, fallback) {
        try {
          const val = localStorage.getItem(key);
          return val !== null ? val : fallback;
        } catch (_) {
          return fallback;
        }
      }

      function safeSetStorage(key, val) {
        try {
          localStorage.setItem(key, val);
        } catch (_) {}
      }

      let statusMap = {};
      try {
        statusMap = JSON.parse(safeGetStorage(LS_STATUS, "{}")) || {};
      } catch (_) {
        statusMap = {};
      }

      let state = {
        category: "all",
        status: "all",
        query: "",
        filteredBooks: [...BOOKS],
        currentSlug: null,
        isPlaying: false,
        usingWebSpeech: false,
        speechUtterance: null,
        speechStartTimestamp: 0,
        speechTimer: null,
        autoNext: safeGetStorage(LS_AUTONEXT, "1") !== "0",
        playbackRate: parseFloat(safeGetStorage(LS_SPEED, "1")) || 1.0,
        flipbookOpen: false,
        flipbookLoadTimer: null
      };

      // DOM Elements
      const heroStatsEl = document.getElementById("heroStats");
      const categoryBarEl = document.getElementById("categoryBar");
      const statusTabsEl = document.getElementById("statusTabs");
      const searchInputEl = document.getElementById("searchInput");
      const clearSearchBtnEl = document.getElementById("clearSearchBtn");
      const resultsCountTextEl = document.getElementById("resultsCountText");
      const activeFilterHintEl = document.getElementById("activeFilterHint");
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

      // Flipbook 3D Modal Elements
      const flipbookModalEl = document.getElementById("flipbookModal");
      const flipbookDialogEl = document.getElementById("flipbookDialog");
      const flipbookModeBadgeEl = document.getElementById("flipbookModeBadge");
      const flipbookTitleEl = document.getElementById("flipbookTitle");
      const flipbookAuthorEl = document.getElementById("flipbookAuthor");
      const flipbookFullscreenBtnEl = document.getElementById("flipbookFullscreenBtn");
      const flipbookFullscreenLabelEl = document.getElementById("flipbookFullscreenLabel");
      const flipbookNewTabLinkEl = document.getElementById("flipbookNewTabLink");
      const closeFlipbookBtnEl = document.getElementById("closeFlipbookBtn");
      const flipbookLoaderEl = document.getElementById("flipbookLoader");
      const flipbookLoaderTextEl = document.getElementById("flipbookLoaderText");
      const flipbookFallbackNoticeEl = document.getElementById("flipbookFallbackNotice");
      const flipbookFallbackOpenBtnEl = document.getElementById("flipbookFallbackOpenBtn");
      const flipbookIframeEl = document.getElementById("flipbookIframe");

      function escapeHtml(str) {
        return String(str || "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }

      function normalizeSearch(str) {
        return String(str || "")
          .toLowerCase()
          .normalize("NFD")
          .replace(/[\\u0300-\\u036f]/g, "")
          .replace(/đ/g, "d");
      }

      function syncBodyScrollLock() {
        const anyModalOpen = state.flipbookOpen || modalEl.classList.contains("open");
        document.body.style.overflow = anyModalOpen ? "hidden" : "auto";
      }

      function hasHeyzineFlipbook(book) {
        if (!book) return false;
        const fb = String(book.flipbook_url || book.heyzine_url || "").trim();
        if (fb) return true;
        const drv = String(book.drive_url || "").trim();
        return /heyzine\\.com/i.test(drv);
      }

      /**
       * Phân giải thông minh nguồn nhúng sách lật 3D Heyzine (Ưu tiên 1)
       * hoặc chuyển đổi URL Google Drive .../view sang .../preview (Ưu tiên 2).
       */
      function resolveViewerSource(book) {
        const fbUrl = String(book.flipbook_url || book.heyzine_url || "").trim();
        const rawDriveUrl = String(book.drive_url || book.preview_url || "").trim();

        // Ưu tiên 1: Sách đã có flipbook_url của Heyzine (hoặc link Heyzine trong drive_url)
        if (fbUrl) {
          return {
            mode: "heyzine",
            badgeText: "✨ Sách lật 3D Heyzine",
            loaderText: "Đang tải không gian sách lật 3D Heyzine...",
            embedUrl: fbUrl,
            externalUrl: fbUrl,
            canEmbed: true
          };
        }

        if (/heyzine\\.com/i.test(rawDriveUrl)) {
          return {
            mode: "heyzine",
            badgeText: "✨ Sách lật 3D Heyzine",
            loaderText: "Đang tải không gian sách lật 3D Heyzine...",
            embedUrl: rawDriveUrl,
            externalUrl: rawDriveUrl,
            canEmbed: true
          };
        }

        // Ưu tiên 2: Tự động chuyển đổi URL Google Drive từ .../view... sang .../preview
        if (rawDriveUrl) {
          if (/drive\\.google\\.com\\/drive\\/search/i.test(rawDriveUrl)) {
            return {
              mode: "drive",
              badgeText: "📄 Xem nhanh PDF Drive",
              loaderText: "Đang kiểm tra liên kết Google Drive...",
              embedUrl: "about:blank",
              externalUrl: rawDriveUrl,
              canEmbed: false
            };
          }

          let previewUrl = rawDriveUrl;
          const fileIdMatch =
            rawDriveUrl.match(/\\/file\\/d\\/([a-zA-Z0-9_-]+)/) ||
            rawDriveUrl.match(/[?&]id=([a-zA-Z0-9_-]+)/);

          if (fileIdMatch && fileIdMatch[1]) {
            previewUrl = "https://drive.google.com/file/d/" + fileIdMatch[1] + "/preview";
          } else if (/\\/view(\\?.*)?$/i.test(rawDriveUrl)) {
            previewUrl = rawDriveUrl.replace(/\\/view(\\?.*)?$/i, "/preview");
          }

          return {
            mode: "drive",
            badgeText: "📄 Xem nhanh PDF Drive",
            loaderText: "Đang tải bản xem nhanh PDF từ Google Drive...",
            embedUrl: previewUrl,
            externalUrl: rawDriveUrl,
            canEmbed: true
          };
        }

        return {
          mode: "drive",
          badgeText: "📄 Xem nhanh PDF Drive",
          loaderText: "Chưa có liên kết sách gốc",
          embedUrl: "about:blank",
          externalUrl: "#",
          canEmbed: false
        };
      }

      function getBookStatus(slug) {
        return statusMap[slug] || "unread";
      }

      function setBookStatus(slug, newStatus) {
        statusMap[slug] = newStatus;
        safeSetStorage(LS_STATUS, JSON.stringify(statusMap));
        renderHeroStats();
        applyFiltersAndRender();
      }

      function getCategoryIndex(cat) {
        const idx = CATEGORIES.indexOf(cat);
        return idx >= 0 ? idx % 5 : 0;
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
        const audioCount = BOOKS.filter((b) => b.has_audio).length;
        const flipbookCount = BOOKS.filter((b) => hasHeyzineFlipbook(b)).length;
        const favCount = BOOKS.filter((b) => getBookStatus(b.slug) === "favorite").length;
        const listeningCount = BOOKS.filter((b) => getBookStatus(b.slug) === "listening").length;

        heroStatsEl.innerHTML =
          '<div class="stat-pill">📚 Tổng số sách: <strong>' + total + ' cuốn</strong></div>' +
          '<div class="stat-pill">🎧 Audio Neural MP3: <strong>' + audioCount + '/' + total + ' sẵn sàng</strong></div>' +
          (flipbookCount > 0 ? '<div class="stat-pill">📖 Sách lật 3D: <strong>' + flipbookCount + ' cuốn</strong></div>' : '') +
          '<div class="stat-pill">🔥 Đang nghe: <strong>' + listeningCount + '</strong></div>' +
          '<div class="stat-pill">❤️ Tâm đắc: <strong>' + favCount + '</strong></div>';
      }

      function renderCategoryBar() {
        const counts = { all: BOOKS.length };
        CATEGORIES.forEach((c) => { counts[c] = 0; });
        BOOKS.forEach((b) => {
          if (counts[b.category] !== undefined) counts[b.category]++;
        });

        let html =
          '<button type="button" class="cat-chip ' + (state.category === "all" ? "active" : "") + '" data-cat="all">' +
          '<span>Tất cả chủ đề</span><span class="cat-count">' + counts.all + '</span></button>';

        CATEGORIES.forEach((cat) => {
          const isActive = state.category === cat ? "active" : "";
          html +=
            '<button type="button" class="cat-chip ' + isActive + '" data-cat="' + escapeHtml(cat) + '">' +
            '<span>' + escapeHtml(cat) + '</span>' +
            '<span class="cat-count">' + (counts[cat] || 0) + '</span></button>';
        });

        categoryBarEl.innerHTML = html;
      }

      function applyFiltersAndRender() {
        const qNorm = normalizeSearch(state.query.trim());

        state.filteredBooks = BOOKS.filter((book) => {
          if (state.category !== "all" && book.category !== state.category) {
            return false;
          }
          const st = getBookStatus(book.slug);
          if (state.status !== "all" && st !== state.status) {
            return false;
          }
          if (qNorm) {
            const card = book.knowledge_card || {};
            const haystack = normalizeSearch(
              [
                book.title,
                book.author,
                book.category,
                (book.tags || []).join(" "),
                card.core_message || ""
              ].join(" ")
            );
            if (!haystack.includes(qNorm)) return false;
          }
          return true;
        });

        resultsCountTextEl.textContent =
          "Hiển thị " + state.filteredBooks.length + " / " + BOOKS.length + " đầu sách tinh hoa";

        const hints = [];
        if (state.category !== "all") hints.push("Chủ đề: " + state.category);
        if (state.status !== "all") {
          const mapLabel = { unread: "Chưa nghe", listening: "Đang nghe", favorite: "Tâm đắc" };
          hints.push("Trạng thái: " + (mapLabel[state.status] || state.status));
        }
        if (state.query.trim()) hints.push('Từ khóa: "' + state.query.trim() + '"');
        activeFilterHintEl.textContent = hints.join(" • ");

        renderBooksGrid();
      }

      function renderBooksGrid() {
        if (!state.filteredBooks.length) {
          booksGridEl.innerHTML =
            '<div class="empty-state" style="grid-column:1/-1;">' +
            '<p style="font-size:1.1rem;font-weight:700;margin-bottom:6px;">Không tìm thấy cuốn sách phù hợp</p>' +
            '<p>Hãy thử xóa bộ lọc chủ đề, trạng thái hoặc nhập từ khóa tìm kiếm khác.</p>' +
            '</div>';
          return;
        }

        booksGridEl.innerHTML = state.filteredBooks
          .map((book) => {
            const slug = book.slug;
            const card = book.knowledge_card || {};
            const catIdx = getCategoryIndex(book.category);
            const st = getBookStatus(slug);
            const isCurrentPlaying = state.currentSlug === slug && state.isPlaying;
            const is3d = hasHeyzineFlipbook(book);
            const statusClass = st === "favorite" ? "st-favorite" : (st === "listening" ? "st-listening" : "");
            const tagsHtml = (book.tags || [])
              .slice(0, 4)
              .map((t) => '<span class="tag-item">#' + escapeHtml(t) + "</span>")
              .join("");

            const audioBadge = book.has_audio
              ? '<span class="audio-ready-tag">🎙️ MP3 Neural</span>'
              : '<span class="audio-ready-tag">🔊 Web Speech</span>';

            const flipBadge = is3d
              ? '<span class="flipbook-ready-tag">✨ Sách lật 3D</span>'
              : '';

            const openBookBtnLabel = is3d
              ? "📖 Mở sách gốc (Sách lật 3D)"
              : "📂 Mở sách gốc (PDF)";

            return (
              '<article class="book-card ' + (isCurrentPlaying ? "is-playing" : "") + '" data-slug="' + escapeHtml(slug) + '">' +
                '<div>' +
                  '<div class="card-top">' +
                    '<span class="cat-badge cat-idx-' + catIdx + '">' + escapeHtml(book.category) + '</span>' +
                    '<select class="status-select ' + statusClass + '" data-action="status" data-slug="' + escapeHtml(slug) + '" aria-label="Trạng thái đọc">' +
                      '<option value="unread" ' + (st === "unread" ? "selected" : "") + '>⚪ Chưa nghe</option>' +
                      '<option value="listening" ' + (st === "listening" ? "selected" : "") + '>🎧 Đang nghe</option>' +
                      '<option value="favorite" ' + (st === "favorite" ? "selected" : "") + '>❤️ Tâm đắc</option>' +
                    '</select>' +
                  '</div>' +
                  '<h2 class="book-title" data-action="read-card" data-slug="' + escapeHtml(slug) + '">' + escapeHtml(book.title) + '</h2>' +
                  '<div class="book-meta">' +
                    '<span>✍️ ' + escapeHtml(book.author || "Tủ Sách Tinh Hoa") + '</span>' +
                    '<span>•</span>' +
                    '<span>📄 ' + escapeHtml(book.size_display || "PDF") + '</span>' +
                    audioBadge +
                    flipBadge +
                  '</div>' +
                  '<p class="core-quote">' + escapeHtml(card.core_message || "") + '</p>' +
                  '<div class="tags-list">' + tagsHtml + '</div>' +
                '</div>' +
                '<div class="card-actions">' +
                  '<button type="button" class="btn btn-primary" data-action="play-audio" data-slug="' + escapeHtml(slug) + '">' +
                    (isCurrentPlaying ? "⏸ Tạm dừng" : "▶ Nghe tóm tắt") +
                  '</button>' +
                  '<button type="button" class="btn" data-action="read-card" data-slug="' + escapeHtml(slug) + '">' +
                    '📑 Đọc thẻ tri thức' +
                  '</button>' +
                  '<button type="button" class="btn btn-pdf ' + (is3d ? "has-3d" : "") + '" data-action="open-flipbook" data-slug="' + escapeHtml(slug) + '">' +
                    openBookBtnLabel +
                  '</button>' +
                '</div>' +
              '</article>'
            );
          })
          .join("");
      }

      /* ==========================================================================
         Modal Flipbook Viewer 3D Logic
         ========================================================================== */
      function openFlipbookModal(slug) {
        const book = BOOKS.find((b) => b.slug === slug);
        if (!book) return;

        const source = resolveViewerSource(book);

        if (state.flipbookLoadTimer) {
          clearTimeout(state.flipbookLoadTimer);
          state.flipbookLoadTimer = null;
        }

        flipbookTitleEl.textContent = book.title;
        flipbookAuthorEl.textContent =
          (book.author || "Tủ Sách Tinh Hoa") + " • " + (book.category || "");

        flipbookModeBadgeEl.textContent = source.badgeText;
        flipbookModeBadgeEl.className =
          "flipbook-mode-badge " + (source.mode === "heyzine" ? "mode-heyzine" : "mode-drive");

        flipbookNewTabLinkEl.href = source.externalUrl || "#";
        flipbookFallbackOpenBtnEl.href = source.externalUrl || "#";

        state.flipbookOpen = true;
        flipbookModalEl.classList.add("open");
        syncBodyScrollLock();

        if (source.canEmbed && source.embedUrl && source.embedUrl !== "about:blank") {
          flipbookFallbackNoticeEl.classList.remove("visible");
          flipbookLoaderTextEl.textContent = source.loaderText;
          flipbookLoaderEl.classList.remove("hidden");
          flipbookIframeEl.style.display = "block";
          flipbookIframeEl.src = source.embedUrl;

          // Chốt an toàn tự ẩn spinner sau 6.5 giây nếu trang nhúng chặn sự kiện onload
          state.flipbookLoadTimer = setTimeout(function () {
            flipbookLoaderEl.classList.add("hidden");
          }, 6500);
        } else {
          flipbookLoaderEl.classList.add("hidden");
          flipbookIframeEl.src = "about:blank";
          flipbookIframeEl.style.display = "none";
          flipbookFallbackNoticeEl.classList.add("visible");
        }
      }

      function closeFlipbookModal() {
        if (!state.flipbookOpen) return;

        if (state.flipbookLoadTimer) {
          clearTimeout(state.flipbookLoadTimer);
          state.flipbookLoadTimer = null;
        }

        const fsEl = document.fullscreenElement || document.webkitFullscreenElement;
        if (fsEl) {
          if (document.exitFullscreen) {
            document.exitFullscreen().catch(function () {});
          } else if (document.webkitExitFullscreen) {
            document.webkitExitFullscreen();
          }
        }

        state.flipbookOpen = false;
        flipbookModalEl.classList.remove("open");
        flipbookLoaderEl.classList.add("hidden");
        flipbookFallbackNoticeEl.classList.remove("visible");

        // Giải phóng hoàn toàn RAM và dừng âm thanh lật trang ngầm
        flipbookIframeEl.setAttribute("src", "about:blank");

        // Mở lại khóa cuộn trang (nếu hộp thoại Thẻ tri thức không đang mở)
        syncBodyScrollLock();
      }

      function toggleFlipbookFullscreen() {
        const fsEl = document.fullscreenElement || document.webkitFullscreenElement;
        if (!fsEl) {
          if (flipbookDialogEl.requestFullscreen) {
            flipbookDialogEl.requestFullscreen().catch(function () {});
          } else if (flipbookDialogEl.webkitRequestFullscreen) {
            flipbookDialogEl.webkitRequestFullscreen();
          }
        } else {
          if (document.exitFullscreen) {
            document.exitFullscreen().catch(function () {});
          } else if (document.webkitExitFullscreen) {
            document.webkitExitFullscreen();
          }
        }
      }

      function updateFullscreenButtonLabel() {
        const isFs = Boolean(document.fullscreenElement || document.webkitFullscreenElement);
        flipbookFullscreenLabelEl.textContent = isFs ? "Thoát toàn màn hình" : "Toàn màn hình";
      }

      flipbookIframeEl.addEventListener("load", function () {
        const currentSrc = flipbookIframeEl.getAttribute("src") || "";
        if (state.flipbookOpen && currentSrc && currentSrc !== "about:blank") {
          if (state.flipbookLoadTimer) {
            clearTimeout(state.flipbookLoadTimer);
            state.flipbookLoadTimer = null;
          }
          flipbookLoaderEl.classList.add("hidden");
        }
      });

      flipbookFullscreenBtnEl.addEventListener("click", toggleFlipbookFullscreen);
      document.addEventListener("fullscreenchange", updateFullscreenButtonLabel);
      document.addEventListener("webkitfullscreenchange", updateFullscreenButtonLabel);

      closeFlipbookBtnEl.addEventListener("click", closeFlipbookModal);
      flipbookModalEl.addEventListener("click", function (e) {
        if (e.target === flipbookModalEl) {
          closeFlipbookModal();
        }
      });

      /* ==========================================================================
         Audio & Web Speech Engine (Hoàn toàn độc lập với Modal Flipbook 3D)
         ========================================================================== */
      function stopWebSpeech() {
        if (state.speechTimer) {
          clearInterval(state.speechTimer);
          state.speechTimer = null;
        }
        if ("speechSynthesis" in window) {
          try {
            window.speechSynthesis.cancel();
          } catch (_) {}
        }
        state.usingWebSpeech = false;
        state.speechUtterance = null;
      }

      function startWebSpeechFallback(book) {
        stopWebSpeech();
        if (!("speechSynthesis" in window)) {
          playerSubEl.textContent = "Trình duyệt không hỗ trợ Web Speech API cho sách chưa có MP3.";
          return;
        }
        const card = book.knowledge_card || {};
        const scriptText = card.audio_script || card.core_message || book.title;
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
        const estSeconds = Math.max(30, Math.round((scriptText.split(/\\s+/).length / 135) * 60 / state.playbackRate));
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
        playerSubEl.textContent = book.author + " • Đang đọc bằng Web Speech tiếng Việt";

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

        if (state.currentSlug === slug) {
          togglePlayPause();
          return;
        }

        stopWebSpeech();
        audioEl.pause();
        state.currentSlug = slug;

        if (getBookStatus(slug) === "unread") {
          setBookStatus(slug, "listening");
        }

        playerTitleEl.textContent = book.title;
        playerSubEl.textContent = (book.author || "Tủ Sách Tinh Hoa") + " • " + book.category;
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
            playPromise.catch(function () {
              startWebSpeechFallback(book);
            });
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
          audioEl.play().then(function () {
            state.isPlaying = true;
            updatePlayerUI();
          }).catch(function () {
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
        const is3d = hasHeyzineFlipbook(book);

        modalCatBadgeEl.className = "cat-badge cat-idx-" + catIdx;
        modalCatBadgeEl.textContent = book.category;
        modalTitleEl.textContent = book.title;
        modalAuthorEl.textContent = "Tác giả: " + (book.author || "Tủ Sách Tinh Hoa") + " • Dung lượng gốc: " + (book.size_display || "PDF");

        const summaryLines = (card.three_line_summary || [])
          .map((line) => "<li>" + escapeHtml(line) + "</li>")
          .join("");
        const pillars = (card.key_pillars || [])
          .map((p) => "<li>" + escapeHtml(p) + "</li>")
          .join("");
        const actions = (card.immediate_actions || [])
          .map((a) => "<li>" + escapeHtml(a) + "</li>")
          .join("");

        modalBodyEl.innerHTML =
          '<div class="kc-section">' +
            '<h3>💎 Thông điệp cốt lõi</h3>' +
            '<p class="kc-core">' + escapeHtml(card.core_message || "") + '</p>' +
          '</div>' +
          '<div class="kc-section">' +
            '<h3>⚡ Tóm tắt nhanh 3 dòng</h3>' +
            '<ul class="kc-list">' + summaryLines + '</ul>' +
          '</div>' +
          '<div class="kc-section">' +
            '<h3>🏛️ Luận điểm xương sống</h3>' +
            '<ol class="kc-list">' + pillars + '</ol>' +
          '</div>' +
          '<div class="kc-section">' +
            '<h3>🚀 3 Hành động áp dụng ngay</h3>' +
            '<ol class="kc-list">' + actions + '</ol>' +
          '</div>' +
          '<div class="kc-section">' +
            '<h3>🎙️ Toàn văn kịch bản Audio (5 phút)</h3>' +
            '<p class="kc-script">' + escapeHtml(card.audio_script || "") + '</p>' +
          '</div>';

        const isFav = getBookStatus(slug) === "favorite";
        const openOriginLabel = is3d ? "📖 Mở sách gốc (Sách lật 3D)" : "📂 Mở sách gốc (PDF)";

        modalFooterEl.innerHTML =
          '<div style="display:flex;gap:8px;flex-wrap:wrap;">' +
            '<button type="button" class="btn btn-primary" id="modalPlayBtn">▶ Nghe tóm tắt sách này</button>' +
            '<button type="button" class="btn" id="modalFavBtn">' + (isFav ? "❤️ Đã lưu Tâm đắc" : "🤍 Đánh dấu Tâm đắc") + '</button>' +
          '</div>' +
          '<button type="button" class="btn ' + (is3d ? "has-3d" : "") + '" id="modalOpenBookBtn">' + openOriginLabel + '</button>';

        document.getElementById("modalPlayBtn").addEventListener("click", function () {
          playBookBySlug(slug);
        });
        document.getElementById("modalFavBtn").addEventListener("click", function () {
          const nextSt = getBookStatus(slug) === "favorite" ? "listening" : "favorite";
          setBookStatus(slug, nextSt);
          openKnowledgeModal(slug);
        });
        document.getElementById("modalOpenBookBtn").addEventListener("click", function () {
          openFlipbookModal(slug);
        });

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
        btn.addEventListener("click", function () {
          applyFontSize(btn.dataset.size);
        });
      });

      categoryBarEl.addEventListener("click", function (e) {
        const chip = e.target.closest(".cat-chip");
        if (!chip) return;
        state.category = chip.dataset.cat;
        renderCategoryBar();
        applyFiltersAndRender();
      });

      statusTabsEl.addEventListener("click", function (e) {
        const tab = e.target.closest(".status-tab");
        if (!tab) return;
        state.status = tab.dataset.status;
        document.querySelectorAll(".status-tab").forEach((t) => t.classList.toggle("active", t === tab));
        applyFiltersAndRender();
      });

      searchInputEl.addEventListener("input", function () {
        state.query = searchInputEl.value;
        clearSearchBtnEl.style.display = state.query ? "block" : "none";
        applyFiltersAndRender();
      });

      clearSearchBtnEl.addEventListener("click", function () {
        searchInputEl.value = "";
        state.query = "";
        clearSearchBtnEl.style.display = "none";
        applyFiltersAndRender();
      });

      booksGridEl.addEventListener("click", function (e) {
        const actionEl = e.target.closest("[data-action]");
        if (!actionEl) return;
        const action = actionEl.dataset.action;
        const slug = actionEl.dataset.slug;
        if (action === "play-audio") {
          playBookBySlug(slug);
        } else if (action === "read-card") {
          openKnowledgeModal(slug);
        } else if (action === "open-flipbook") {
          openFlipbookModal(slug);
        }
      });

      booksGridEl.addEventListener("change", function (e) {
        const sel = e.target.closest('select[data-action="status"]');
        if (!sel) return;
        setBookStatus(sel.dataset.slug, sel.value);
      });

      closeModalBtnEl.addEventListener("click", closeKnowledgeModal);
      modalEl.addEventListener("click", function (e) {
        if (e.target === modalEl) closeKnowledgeModal();
      });

      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") {
          // Ưu tiên đóng Khung đọc sách lật 3D trước nếu đang mở chồng lên Thẻ tri thức
          if (state.flipbookOpen) {
            e.preventDefault();
            closeFlipbookModal();
            return;
          }
          if (modalEl.classList.contains("open")) {
            e.preventDefault();
            closeKnowledgeModal();
          }
        }
      });

      /* Audio Player Events */
      playPauseBtnEl.addEventListener("click", togglePlayPause);
      prevTrackBtnEl.addEventListener("click", function () { playAdjacentTrack(-1); });
      nextTrackBtnEl.addEventListener("click", function () { playAdjacentTrack(1); });

      rewind15BtnEl.addEventListener("click", function () {
        if (!state.usingWebSpeech && audioEl.src) {
          audioEl.currentTime = Math.max(0, audioEl.currentTime - 15);
        }
      });

      forward15BtnEl.addEventListener("click", function () {
        if (!state.usingWebSpeech && audioEl.src && isFinite(audioEl.duration)) {
          audioEl.currentTime = Math.min(audioEl.duration, audioEl.currentTime + 15);
        }
      });

      audioEl.addEventListener("loadedmetadata", function () {
        durationLabelEl.textContent = formatSeconds(audioEl.duration);
      });

      audioEl.addEventListener("timeupdate", function () {
        currentTimeLabelEl.textContent = formatSeconds(audioEl.currentTime);
        if (isFinite(audioEl.duration) && audioEl.duration > 0) {
          seekSliderEl.value = (audioEl.currentTime / audioEl.duration) * 100;
        }
      });

      audioEl.addEventListener("pause", function () {
        if (!state.usingWebSpeech && !audioEl.ended) {
          state.isPlaying = false;
          updatePlayerUI();
        }
      });

      audioEl.addEventListener("play", function () {
        state.isPlaying = true;
        updatePlayerUI();
      });

      audioEl.addEventListener("ended", function () {
        state.isPlaying = false;
        updatePlayerUI();
        if (state.autoNext) {
          playAdjacentTrack(1);
        }
      });

      audioEl.addEventListener("error", function () {
        if (state.currentSlug && !state.usingWebSpeech) {
          const book = BOOKS.find((b) => b.slug === state.currentSlug);
          if (book) startWebSpeechFallback(book);
        }
      });

      seekSliderEl.addEventListener("input", function () {
        if (!state.usingWebSpeech && isFinite(audioEl.duration) && audioEl.duration > 0) {
          const pct = parseFloat(seekSliderEl.value) / 100;
          audioEl.currentTime = pct * audioEl.duration;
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
      applyFiltersAndRender();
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
        raise FileNotFoundError(f"Chưa tìm thấy {LIBRARY_JSON_PATH}. Hãy chạy dữ liệu sách trước khi build web.")

    payload = json.loads(LIBRARY_JSON_PATH.read_text(encoding="utf-8-sig"))
    books: List[Dict[str, Any]] = payload.get("books", []) if isinstance(payload, dict) else payload

    # Xác thực thực tế từng file MP3 trong thư mục audio/ để không bao giờ dẫn link hỏng
    for book in books:
        slug = (book.get("slug") or "").strip()
        mp3_file = AUDIO_DIR / f"{slug}.mp3"
        has_valid_mp3 = mp3_file.exists() and mp3_file.stat().st_size > 1024
        book["audio_file"] = f"audio/{slug}.mp3"
        book["has_audio"] = has_valid_mp3
        if has_valid_mp3:
            book["audio_size_kb"] = round(mp3_file.stat().st_size / 1024, 1)

    meta = {
        "project_name": cfg.get("project_name", "Tủ Sách Tinh Hoa - Phạm Hoàng"),
        "drive_folder_name": cfg.get("drive_folder_name", "Sách quý PTBT_THAY TUAN TU TE TU TAM"),
        "categories": cfg.get("categories", DEFAULT_CATEGORIES),
        "built_at": datetime.now(timezone.utc).isoformat(),
        "total_books": len(books),
    }

    js_content = (
        "// Dữ liệu Tủ Sách Tinh Hoa - Phạm Hoàng (Tự động sinh bởi scripts/build_web.py)\n"
        "// Dùng biến toàn cục window.BOOKS_DATA để chạy mượt mà trên cả file:// lẫn GitHub Pages không bị lỗi CORS.\n"
        f"window.TUSACH_META = {json.dumps(meta, ensure_ascii=False, indent=2)};\n\n"
        f"window.BOOKS_DATA = {json.dumps(books, ensure_ascii=False, indent=2)};\n"
    )

    BOOKS_DATA_JS_PATH.write_text(js_content, encoding="utf-8")
    INDEX_HTML_PATH.write_text(HTML_TEMPLATE, encoding="utf-8")

    print(f"[OK] Đã xuất dữ liệu JS: {BOOKS_DATA_JS_PATH} ({len(books)} cuốn sách)")
    print(f"[OK] Đã xuất giao diện Web tĩnh (tích hợp Modal Flipbook 3D): {INDEX_HTML_PATH}")


if __name__ == "__main__":
    build_web()
