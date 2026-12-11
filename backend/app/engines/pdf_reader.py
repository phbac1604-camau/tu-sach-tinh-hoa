# -*- coding: utf-8 -*-
"""
PDF Intelligent Reading Engine:
- PyMuPDF text/table/image/TOC extraction + printed page label tracking
- Automatic Tesseract OCR ('vie+eng') on missing/garbled text pages
- Watermark & repeated header/footer filtering without losing main content
- Full coverage report + missing TOC page detection + NEEDS_MANUAL_REVIEW flagging
- Strictly refuses to set full_book_read=True if any content page failed or needs review
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pymupdf
import requests
from PIL import Image

from backend.app.config import AppConfig, get_config

WATERMARK_LINE_RE = re.compile(
    r"^\s*(?:https?://)?(?:www\.)?(?:sachvui\.com|sachmoi\.net|nhasachmienphi\.com|"
    r"vnthuquan\.net|tve-4u\.org|dtv-ebook\.com|tailieuvn\.com)\s*$",
    re.IGNORECASE,
)

CHAPTER_HEADING_RE = re.compile(
    r"^\s*(?:chương|chuong|phần|phan|bài|bai|lời nói đầu|lời mở đầu|lời tựa|"
    r"dẫn nhập|kết luận|chapter|part)\s*(?:[0-9ivxlcdm]+)?\b.*$",
    re.IGNORECASE,
)

GARBLED_PUA_RE = re.compile(r"[\ufffd\uf000-\uf8ff]")


def _find_tesseract_exe() -> Optional[Path]:
    which = shutil.which("tesseract")
    if which:
        return Path(which)
    candidates = [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        Path(r"D:\Tools\Tesseract-OCR\tesseract.exe"),
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def ensure_tesseract_languages(cfg: Optional[AppConfig] = None, langs: Tuple[str, ...] = ("vie", "eng")) -> Dict[str, Any]:
    """Configure pytesseract and ensure Tesseract tessdata contains required languages."""
    cfg = cfg or get_config()
    cfg.tessdata_dir.mkdir(parents=True, exist_ok=True)
    tess_exe = _find_tesseract_exe()
    sys_tessdata = tess_exe.parent / "tessdata" if tess_exe else None

    # Copy base packs (eng, osd) into project tessdata dir if missing
    if sys_tessdata and sys_tessdata.exists():
        for base_file in ("eng.traineddata", "osd.traineddata"):
            src = sys_tessdata / base_file
            dst = cfg.tessdata_dir / base_file
            if src.exists() and not dst.exists():
                try:
                    shutil.copy2(src, dst)
                except OSError:
                    pass

    downloaded: List[str] = []
    available: List[str] = []
    for lang in langs:
        dst = cfg.tessdata_dir / f"{lang}.traineddata"
        sys_src = (sys_tessdata / f"{lang}.traineddata") if sys_tessdata else None
        if not dst.exists() and sys_src and sys_src.exists():
            try:
                shutil.copy2(sys_src, dst)
            except OSError:
                pass
        if not dst.exists():
            url = f"https://github.com/tesseract-ocr/tessdata_fast/raw/main/{lang}.traineddata"
            try:
                resp = requests.get(url, timeout=45)
                if resp.status_code == 200 and len(resp.content) > 50_000:
                    dst.write_bytes(resp.content)
                    downloaded.append(lang)
            except Exception:
                pass
        if dst.exists() and dst.stat().st_size > 10_000:
            available.append(lang)

    if tess_exe:
        os.environ["TESSDATA_PREFIX"] = str(cfg.tessdata_dir)
        try:
            import pytesseract

            pytesseract.pytesseract.tesseract_cmd = str(tess_exe)
        except ImportError:
            pass

    return {
        "tesseract_exe": str(tess_exe) if tess_exe else None,
        "tessdata_dir": str(cfg.tessdata_dir),
        "available_langs": available,
        "downloaded_langs": downloaded,
        "ready": bool(tess_exe and all(l in available for l in langs)),
    }


def _strip_watermarks(text: str) -> str:
    lines: List[str] = []
    for raw_line in (text or "").splitlines():
        s = raw_line.strip()
        if not s:
            lines.append("")
            continue
        if WATERMARK_LINE_RE.match(s):
            continue
        # Remove inline standalone domain watermark inside short headers
        if len(s) < 60 and re.search(r"(?:www\.)?sachvui\.com", s, re.IGNORECASE):
            cleaned = re.sub(r"(?:https?://)?(?:www\.)?sachvui\.com", "", s, flags=re.IGNORECASE).strip(" -|•")
            if not cleaned:
                continue
            lines.append(cleaned)
        else:
            lines.append(s)
    return "\n".join(lines).strip()


def _detect_repeated_edge_lines(raw_pages: List[str], min_repeat_ratio: float = 0.4) -> Tuple[set[str], set[str]]:
    """Identify header (top line) & footer (bottom line) patterns repeating across >=40% of pages."""
    if len(raw_pages) < 5:
        return set(), set()

    top_counter: Counter[str] = Counter()
    bot_counter: Counter[str] = Counter()

    for page_txt in raw_pages:
        non_empty = [ln.strip() for ln in page_txt.splitlines() if ln.strip()]
        if not non_empty:
            continue
        top = non_empty[0]
        bot = non_empty[-1]
        if 3 <= len(top) <= 85 and not CHAPTER_HEADING_RE.match(top):
            # Normalize trailing page numbers in running headers
            norm_top = re.sub(r"\b\d{1,4}\b", "<N>", top)
            top_counter[norm_top] += 1
        if 3 <= len(bot) <= 85 and not CHAPTER_HEADING_RE.match(bot):
            norm_bot = re.sub(r"\b\d{1,4}\b", "<N>", bot)
            bot_counter[norm_bot] += 1

    threshold = max(3, int(len(raw_pages) * min_repeat_ratio))
    rep_top = {k for k, v in top_counter.items() if v >= threshold}
    rep_bot = {k for k, v in bot_counter.items() if v >= threshold}
    return rep_top, rep_bot


def _remove_edge_headers_footers(text: str, rep_top: set[str], rep_bot: set[str]) -> str:
    lines = [ln.strip() for ln in text.splitlines()]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()

    if lines:
        norm_first = re.sub(r"\b\d{1,4}\b", "<N>", lines[0])
        if norm_first in rep_top or (lines[0].isdigit() and len(lines) > 2):
            lines.pop(0)
    if lines:
        norm_last = re.sub(r"\b\d{1,4}\b", "<N>", lines[-1])
        if norm_last in rep_bot or (lines[-1].isdigit() and len(lines) > 1):
            lines.pop()
    return "\n".join(lines).strip()


def _is_garbled_or_missing_text(clean_text: str, has_visual_content: bool) -> Tuple[bool, str]:
    stripped = re.sub(r"\s+", "", clean_text or "")
    if not stripped:
        return (True, "empty_text_with_visual_content" if has_visual_content else "blank_page")

    pua_hits = len(GARBLED_PUA_RE.findall(stripped))
    if pua_hits / max(1, len(stripped)) > 0.12:
        return True, f"garbled_encoding_ratio={pua_hits}/{len(stripped)}"

    # Low text on image-heavy page triggers OCR
    if has_visual_content and len(stripped) < 40:
        return True, "low_text_with_image"

    return False, ""


def _detect_chapter_heading(clean_text: str, toc_by_page: Dict[int, str], page_num: int) -> Optional[str]:
    if page_num in toc_by_page:
        return toc_by_page[page_num]
    for ln in (clean_text or "").splitlines()[:8]:
        s = ln.strip()
        if 4 <= len(s) <= 110 and CHAPTER_HEADING_RE.match(s):
            return unicodedata.normalize("NFC", s)
    return None


@dataclass
class ExtractedPage:
    page_number: int
    printed_page_label: str
    raw_text: str
    clean_text: str
    ocr_used: bool = False
    ocr_confidence: Optional[float] = None
    has_table: bool = False
    has_image: bool = False
    tables: List[Dict[str, Any]] = field(default_factory=list)
    images: List[Dict[str, Any]] = field(default_factory=list)
    chapter_heading: Optional[str] = None
    is_error: bool = False
    needs_manual_review: bool = False
    error_reason: Optional[str] = None


@dataclass
class ExtractedChunk:
    chunk_index: int
    start_page: int
    end_page: int
    chapter_title: str
    content: str
    char_count: int
    token_estimate: int
    checksum: str


@dataclass
class PdfReadReport:
    pdf_path: Path
    page_count: int
    pages: List[ExtractedPage]
    chunks: List[ExtractedChunk]
    toc: List[Dict[str, Any]]
    coverage_report: Dict[str, Any]
    needs_manual_review: bool
    full_book_read: bool
    content_checksum: str
    cover_saved_path: Optional[str] = None


class PdfIntelligentReader:
    """Reads PDF pages with PyMuPDF, selective Tesseract OCR, table/TOC extraction, and strict coverage auditing."""

    def __init__(self, cfg: Optional[AppConfig] = None) -> None:
        self.cfg = cfg or get_config()
        self.ocr_env = ensure_tesseract_languages(self.cfg, ("vie", "eng"))

    def _run_ocr_on_page(self, page: pymupdf.Page, dpi: int = 200) -> Tuple[str, float]:
        import pytesseract

        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        langs = "vie+eng" if "vie" in self.ocr_env.get("available_langs", []) else "eng"
        os.environ["TESSDATA_PREFIX"] = self.cfg.tessdata_dir.as_posix()
        data = pytesseract.image_to_data(
            img,
            lang=langs,
            config="--psm 3",
            output_type=pytesseract.Output.DICT,
        )
        words: List[str] = []
        confs: List[float] = []
        prev_block = -1
        prev_line = -1
        for i, txt in enumerate(data.get("text", [])):
            t = (txt or "").strip()
            blk = data["block_num"][i]
            ln = data["line_num"][i]
            try:
                conf = float(data["conf"][i])
            except (ValueError, TypeError):
                conf = -1.0
            if not t:
                continue
            if conf >= 0:
                confs.append(conf)
            if words and (blk != prev_block or ln != prev_line):
                words.append("\n" + t)
            elif words:
                words.append(" " + t)
            else:
                words.append(t)
            prev_block, prev_line = blk, ln

        joined = _strip_watermarks(unicodedata.normalize("NFC", "".join(words)).strip())
        avg_conf = round(sum(confs) / len(confs), 2) if confs else 0.0
        return joined, avg_conf

    def extract_cover_if_missing(self, doc: pymupdf.Document, book_id: str) -> Optional[str]:
        if len(doc) == 0 or not book_id:
            return None
        cover_path = self.cfg.covers_dir / f"{book_id}.jpg"
        if cover_path.exists() and cover_path.stat().st_size > 2048:
            return f"covers/{book_id}.jpg"
        try:
            pix = doc[0].get_pixmap(dpi=150, alpha=False)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            img.thumbnail((420, 620))
            cover_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(cover_path, format="JPEG", quality=85)
            return f"covers/{book_id}.jpg"
        except Exception:
            return None

    def read_pdf(
        self,
        pdf_path: Path,
        *,
        book_id: str = "",
        max_pages: Optional[int] = None,
        ocr_page_limit: Optional[int] = None,
    ) -> PdfReadReport:
        pdf_path = Path(pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"Không tìm thấy file PDF: {pdf_path}")

        doc = pymupdf.open(str(pdf_path))
        total_pages = len(doc)
        limit_pages = min(total_pages, max_pages) if max_pages else total_pages
        cover_rel = self.extract_cover_if_missing(doc, book_id)

        raw_toc = doc.get_toc(simple=True) or []
        toc_entries = [
            {
                "level": int(lvl),
                "title": unicodedata.normalize("NFC", str(title).strip()),
                "page": int(pg),
            }
            for lvl, title, pg in raw_toc
            if str(title).strip()
        ]
        toc_by_page = {e["page"]: e["title"] for e in toc_entries if e["level"] <= 2 and e["page"] >= 1}

        # Pass 1: extract raw text layer & tables/images metadata
        first_pass_texts: List[str] = []
        page_meta_list: List[Dict[str, Any]] = []
        tables_total = 0
        images_total = 0

        for idx in range(limit_pages):
            page = doc[idx]
            raw_text = unicodedata.normalize("NFC", page.get_text("text") or "")
            cleaned_wm = _strip_watermarks(raw_text)
            first_pass_texts.append(cleaned_wm)

            imgs = page.get_images(full=True) or []
            img_meta = [{"xref": im[0], "width": im[2], "height": im[3]} for im in imgs]
            images_total += len(img_meta)

            tbl_meta: List[Dict[str, Any]] = []
            try:
                finder = page.find_tables()
                for t in getattr(finder, "tables", []) or []:
                    rows = t.extract() or []
                    tbl_meta.append({"row_count": len(rows), "preview": rows[:3]})
            except Exception:
                pass
            tables_total += len(tbl_meta)

            has_drawings = bool(page.get_drawings())
            page_meta_list.append(
                {
                    "page": page,
                    "raw_text": raw_text,
                    "printed_label": (page.get_label() or str(idx + 1)).strip(),
                    "images": img_meta,
                    "tables": tbl_meta,
                    "has_visual": bool(img_meta or has_drawings),
                }
            )

        rep_top, rep_bot = _detect_repeated_edge_lines(first_pass_texts)

        # Pass 2: clean headers/footers, run OCR where needed, audit errors & manual review
        extracted_pages: List[ExtractedPage] = []
        ocr_count = 0
        text_count = 0
        blank_cover_count = 0
        error_pages: List[int] = []
        manual_review_pages: List[int] = []

        for idx in range(limit_pages):
            page_num = idx + 1
            meta = page_meta_list[idx]
            clean_txt = _remove_edge_headers_footers(first_pass_texts[idx], rep_top, rep_bot)
            need_ocr, reason = _is_garbled_or_missing_text(clean_txt, meta["has_visual"])

            ocr_used = False
            ocr_conf: Optional[float] = None
            is_error = False
            needs_review = False
            err_reason: Optional[str] = None

            if need_ocr and meta["has_visual"]:
                if ocr_page_limit is not None and ocr_count >= ocr_page_limit:
                    is_error = True
                    needs_review = True
                    err_reason = "ocr_page_limit_reached_unprocessed"
                else:
                    try:
                        ocr_text, ocr_conf = self._run_ocr_on_page(meta["page"])
                        ocr_text = _remove_edge_headers_footers(ocr_text, rep_top, rep_bot)
                        ocr_used = True
                        ocr_count += 1
                        if ocr_text.strip() and (ocr_conf is None or ocr_conf >= 20.0):
                            clean_txt = ocr_text
                        elif page_num == 1 and len(meta["images"]) >= 1:
                            # Cover artwork page with minimal decorative typography
                            blank_cover_count += 1
                        else:
                            clean_txt = ocr_text
                            is_error = True
                            needs_review = True
                            err_reason = f"low_ocr_confidence_or_empty (conf={ocr_conf})"
                    except Exception as exc:
                        is_error = True
                        needs_review = True
                        err_reason = f"ocr_exception: {exc}"
            elif need_ocr and reason == "blank_page":
                blank_cover_count += 1
            elif len(clean_txt.strip()) > 0:
                text_count += 1

            # Garbled check after all extraction attempts
            still_garbled, garble_reason = _is_garbled_or_missing_text(clean_txt, meta["has_visual"])
            if not is_error and still_garbled and reason != "blank_page" and not (page_num == 1 and meta["has_visual"]):
                if meta["has_visual"] or "garbled" in garble_reason:
                    is_error = True
                    needs_review = True
                    err_reason = garble_reason

            if is_error:
                error_pages.append(page_num)
            if needs_review:
                manual_review_pages.append(page_num)

            heading = _detect_chapter_heading(clean_txt, toc_by_page, page_num)
            extracted_pages.append(
                ExtractedPage(
                    page_number=page_num,
                    printed_page_label=meta["printed_label"],
                    raw_text=meta["raw_text"],
                    clean_text=clean_txt,
                    ocr_used=ocr_used,
                    ocr_confidence=ocr_conf,
                    has_table=bool(meta["tables"]),
                    has_image=bool(meta["images"]),
                    tables=meta["tables"],
                    images=meta["images"],
                    chapter_heading=heading,
                    is_error=is_error,
                    needs_manual_review=needs_review,
                    error_reason=err_reason,
                )
            )

        doc.close()

        # Check TOC targets against processed pages AND printed TOC references on early pages
        page_map = {p.page_number: p for p in extracted_pages}
        missing_toc_targets: List[Dict[str, Any]] = []
        for entry in toc_entries:
            tp = entry["page"]
            if tp < 1 or tp > total_pages:
                missing_toc_targets.append({"title": entry["title"], "page": tp, "reason": "out_of_range"})
            elif tp <= limit_pages:
                pg_obj = page_map.get(tp)
                if pg_obj and (pg_obj.is_error or (len(pg_obj.clean_text.strip()) < 10 and not pg_obj.has_image)):
                    missing_toc_targets.append({"title": entry["title"], "page": tp, "reason": "toc_target_empty_or_error"})
            else:
                missing_toc_targets.append({"title": entry["title"], "page": tp, "reason": "page_not_processed"})

        # Also inspect printed "Mục lục" / "Table of Contents" lines for referenced pages > total_pages
        toc_line_re = re.compile(r"^\s*((?:chương|phần|mục|chapter|part)\b[^\n.]{2,70})[\s._-]{2,}(\d{1,4})\s*$", re.IGNORECASE)
        for pg_obj in extracted_pages[: min(15, len(extracted_pages))]:
            if re.search(r"mục\s*lục|table\s*of\s*contents", pg_obj.clean_text or "", re.IGNORECASE):
                for ln in (pg_obj.clean_text or "").splitlines():
                    m_toc = toc_line_re.match(ln)
                    if m_toc:
                        ref_pg = int(m_toc.group(2))
                        if ref_pg > total_pages:
                            missing_toc_targets.append(
                                {"title": m_toc.group(1).strip(), "page": ref_pg, "reason": "printed_toc_exceeds_pdf_pages"}
                            )

        covered_pages = sum(1 for p in extracted_pages if not p.is_error)
        unprocessed_pages = max(0, total_pages - limit_pages)
        coverage_ratio = round(covered_pages / max(1, total_pages), 4)
        needs_manual_review_flag = bool(manual_review_pages or error_pages or missing_toc_targets)
        full_book_read_flag = bool(
            total_pages > 0
            and unprocessed_pages == 0
            and len(error_pages) == 0
            and len(manual_review_pages) == 0
            and len(missing_toc_targets) == 0
        )

        coverage_report = {
            "total_pages": total_pages,
            "processed_pages": limit_pages,
            "unprocessed_pages": unprocessed_pages,
            "covered_pages": covered_pages,
            "text_extracted_pages": text_count,
            "ocr_pages": ocr_count,
            "blank_or_cover_pages": blank_cover_count,
            "error_pages": error_pages,
            "manual_review_pages": manual_review_pages,
            "missing_toc_targets": missing_toc_targets,
            "tables_detected": tables_total,
            "images_detected": images_total,
            "coverage_ratio": coverage_ratio,
            "ocr_languages": self.ocr_env.get("available_langs", []),
            "full_book_read": full_book_read_flag,
        }

        chunks = self._build_chunks(extracted_pages)
        full_text_for_hash = "\n".join(f"[{p.page_number}]{p.clean_text}" for p in extracted_pages)
        content_checksum = hashlib.sha256(full_text_for_hash.encode("utf-8")).hexdigest()

        return PdfReadReport(
            pdf_path=pdf_path,
            page_count=total_pages,
            pages=extracted_pages,
            chunks=chunks,
            toc=toc_entries,
            coverage_report=coverage_report,
            needs_manual_review=needs_manual_review_flag,
            full_book_read=full_book_read_flag,
            content_checksum=content_checksum,
            cover_saved_path=cover_rel,
        )

    @staticmethod
    def _build_chunks(pages: List[ExtractedPage], max_chars: int = 12000) -> List[ExtractedChunk]:
        chunks: List[ExtractedChunk] = []
        buf: List[str] = []
        start_page: Optional[int] = None
        end_page: int = 1
        current_chapter = "Mở đầu"
        buf_len = 0

        def _flush() -> None:
            nonlocal buf, start_page, buf_len
            if not buf or start_page is None:
                return
            joined = "\n\n".join(buf).strip()
            if not joined:
                buf = []
                buf_len = 0
                start_page = None
                return
            chunks.append(
                ExtractedChunk(
                    chunk_index=len(chunks) + 1,
                    start_page=start_page,
                    end_page=end_page,
                    chapter_title=current_chapter,
                    content=joined,
                    char_count=len(joined),
                    token_estimate=max(1, len(joined) // 4),
                    checksum=hashlib.sha256(joined.encode("utf-8")).hexdigest()[:32],
                )
            )
            buf = []
            buf_len = 0
            start_page = None

        for pg in pages:
            if pg.chapter_heading and buf and buf_len > 2000:
                _flush()
            if pg.chapter_heading:
                current_chapter = pg.chapter_heading
            txt = (pg.clean_text or "").strip()
            if not txt:
                continue
            tagged = f"[Trang {pg.page_number} | In:{pg.printed_page_label}]\n{txt}"
            if buf_len + len(tagged) > max_chars and buf:
                _flush()
            if start_page is None:
                start_page = pg.page_number
            end_page = pg.page_number
            buf.append(tagged)
            buf_len += len(tagged)

        _flush()
        return chunks
