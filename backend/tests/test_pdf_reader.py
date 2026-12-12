# -*- coding: utf-8 -*-
"""Tests for PDF Intelligent Reading Engine: PyMuPDF, Tesseract OCR (vie+eng), watermark filter, TOC & coverage checks."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PIL import Image

from backend.app.config import AppConfig
from backend.app.engines.pdf_reader import PdfIntelligentReader


def _make_sample_text_image(path: Path, html_text: str) -> None:
    tmp_doc = pymupdf.open()
    pg = tmp_doc.new_page(width=700, height=220)
    pg.insert_htmlbox(
        pymupdf.Rect(24, 40, 676, 190),
        f"<p style='font-size:26px; font-family:sans-serif; color:#000;'>{html_text}</p>",
    )
    pix = pg.get_pixmap(dpi=200, alpha=False)
    pix.save(str(path))
    tmp_doc.close()


def test_pdf_reader_strips_watermarks_headers_runs_ocr_and_flags_missing_toc(isolated_env: AppConfig, tmp_path: Path):
    reader = PdfIntelligentReader(isolated_env)
    pdf_path = tmp_path / "sample_mixed.pdf"
    scan_img = tmp_path / "scan_page.png"
    blank_dark_img = tmp_path / "noise_fail.png"

    _make_sample_text_image(scan_img, "Kỷ luật tạo nên tự do. Focus and clarity bring success.")
    # Low-detail dark noise image produces unusable/empty OCR -> NEEDS_MANUAL_REVIEW
    bad_img = Image.new("RGB", (220, 220), color=(15, 15, 15))
    bad_img.save(blank_dark_img, format="PNG")

    doc = pymupdf.open()
    for i in range(6):
        p = doc.new_page()
        p.insert_htmlbox(pymupdf.Rect(72, 30, 520, 60), "<p style='font-size:10px;'>Tap chi Tri Thuc</p>")
        p.insert_htmlbox(
            pymupdf.Rect(72, 95, 520, 420),
            (
                "<p style='font-size:12px;'>"
                + ("Mục lục<br/>Chương 9: Phần bị thiếu ...... 99<br/>" if i == 0 else "Chương 1: Tư duy hệ thống<br/>")
                + "www.Sachvui.Com<br/>"
                + f"Nội dung thực tế trang {i + 1}: kỷ luật tạo nên tự do và năng suất bền vững trong công việc.</p>"
            ),
        )
        p.insert_htmlbox(pymupdf.Rect(72, 745, 520, 775), f"<p style='font-size:10px;'>Trang {i + 1}</p>")

    # Page 7: scanned image only (0 text layer) -> triggers Tesseract OCR (vie+eng)
    p7 = doc.new_page()
    p7.insert_image(pymupdf.Rect(40, 100, 540, 270), filename=str(scan_img))

    # Page 8: unreadable visual block -> must flag is_error + needs_manual_review
    p8 = doc.new_page()
    p8.insert_image(pymupdf.Rect(50, 100, 300, 350), filename=str(blank_dark_img))

    # Set TOC pointing to valid page 1 AND non-existent page 99 -> detects missing TOC target
    doc.set_toc([
        [1, "Chương 1: Tư duy hệ thống", 1],
        [1, "Chương 9: Phần bị thiếu", 99],
    ])
    doc.save(str(pdf_path))
    doc.close()

    report = reader.read_pdf(pdf_path, book_id="test_book_pdf")

    assert report.page_count == 8
    # Watermark stripped cleanly without losing main body text
    p1_clean = report.pages[0].clean_text
    assert "sachvui.com" not in p1_clean.lower()
    assert "kỷ luật tạo nên tự do" in p1_clean
    # Repeated top running header removed from middle page
    assert "Tap chi Tri Thuc" not in report.pages[3].clean_text

    # OCR triggered on page 7 with vie+eng
    p7_ext = report.pages[6]
    assert p7_ext.ocr_used is True
    assert "focus" in p7_ext.clean_text.lower() or "kỷ luật" in p7_ext.clean_text.lower()

    # Error page & missing printed-TOC target (page 99) detected -> full_book_read strictly False
    p8_ext = report.pages[7]
    assert p8_ext.needs_manual_review is True
    missing_pages = {m["page"] for m in report.coverage_report["missing_toc_targets"]}
    assert 8 in missing_pages and 99 in missing_pages
    assert report.needs_manual_review is True
    assert report.full_book_read is False
