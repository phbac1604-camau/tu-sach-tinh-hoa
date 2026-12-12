# -*- coding: utf-8 -*-
"""
AI Podcast Writer:
- 4 modes: 5_min, 15_min, 20_min (default), 45_min + chapter reading mode
- Natural engaging Vietnamese storytelling style
- Produces both reading_script and tts_normalized_script (strips Markdown/URLs/page numbers,
  expands abbreviations, numbers, units, percentages, and Roman numerals for natural TTS)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from backend.app.config import AppConfig, get_config
from backend.app.constants import PODCAST_MODE_META, PodcastMode
from backend.app.engines.cost_guard import CostGuard
from backend.app.models import Book, Chapter
from backend.app.schemas.knowledge import KnowledgeDocument15

_ONES = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]

_ABBREVIATIONS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bTP\.?\s*HCM\b", re.IGNORECASE), "Thành phố Hồ Chí Minh"),
    (re.compile(r"\bPGS\.?\s*TS\.?\b", re.IGNORECASE), "Phó giáo sư Tiến sĩ"),
    (re.compile(r"\bTS\.?\b"), "Tiến sĩ"),
    (re.compile(r"\bThS\.?\b", re.IGNORECASE), "Thạc sĩ"),
    (re.compile(r"\bGS\.?\b"), "Giáo sư"),
    (re.compile(r"\bVD\s*:", re.IGNORECASE), "Ví dụ:"),
    (re.compile(r"\bCEO\b"), "giám đốc điều hành"),
    (re.compile(r"\bCFO\b"), "giám đốc tài chính"),
    (re.compile(r"\bCTO\b"), "giám đốc công nghệ"),
    (re.compile(r"\bKPI\b"), "chỉ số hiệu suất"),
    (re.compile(r"\bOKR\b"), "mục tiêu và kết quả then chốt"),
    (re.compile(r"\bROI\b"), "tỷ suất hoàn vốn"),
    (re.compile(r"\bEQ\b"), "trí tuệ cảm xúc"),
    (re.compile(r"\bIQ\b"), "chỉ số thông minh"),
    (re.compile(r"\bAI\b"), "trí tuệ nhân tạo"),
    (re.compile(r"\bPDF\b", re.IGNORECASE), "tài liệu điện tử"),
    (re.compile(r"\bURL\b", re.IGNORECASE), "địa chỉ liên kết"),
]

_ROMAN_MAP = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def roman_to_int(roman: str) -> Optional[int]:
    s = (roman or "").upper().strip()
    if not s or any(ch not in _ROMAN_MAP for ch in s):
        return None
    total = 0
    prev = 0
    for ch in reversed(s):
        val = _ROMAN_MAP[ch]
        if val < prev:
            total -= val
        else:
            total += val
        prev = val
    return total if 1 <= total <= 200 else None


def vi_number_to_words(n: int) -> str:
    """Convert non-negative integer (< 1,000,000) into natural Vietnamese spoken words."""
    if n < 0:
        return "âm " + vi_number_to_words(-n)
    if n < 10:
        return _ONES[n]

    def _under_1000(num: int, read_zero_hundred: bool = False) -> str:
        parts: List[str] = []
        hundreds = num // 100
        rem = num % 100
        tens = rem // 10
        ones = rem % 10

        if hundreds > 0 or read_zero_hundred:
            parts.append(f"{_ONES[hundreds]} trăm")
            if tens == 0 and ones > 0:
                parts.append("lẻ")

        if tens == 1:
            parts.append("mười")
            if ones == 5:
                parts.append("lăm")
            elif ones > 0:
                parts.append(_ONES[ones])
        elif tens > 1:
            parts.append(f"{_ONES[tens]} mươi")
            if ones == 1:
                parts.append("mốt")
            elif ones == 4:
                parts.append("tư")
            elif ones == 5:
                parts.append("lăm")
            elif ones > 0:
                parts.append(_ONES[ones])
        elif ones > 0:
            parts.append(_ONES[ones])

        return " ".join(parts)

    if n < 1000:
        return _under_1000(n)
    thousands = n // 1000
    rem = n % 1000
    if rem == 0:
        return f"{_under_1000(thousands)} nghìn"
    return f"{_under_1000(thousands)} nghìn {_under_1000(rem, read_zero_hundred=True)}"


def normalize_for_tts(raw_script: str) -> str:
    """
    Sanitize reading script for natural Neural TTS narration:
    - Strip Markdown formatting, URLs, page/source citations, provenance labels, technical codes
    - Normalize percentages, currencies, units, Roman numerals, abbreviations, and integers
    """
    text = raw_script or ""

    # 1. Remove URLs and email-like strings
    text = re.sub(r"https?://\S+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bwww\.\S+", "", text, flags=re.IGNORECASE)

    # 2. Convert Markdown links [label](url) -> label
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)

    # 3. Strip source citations, page numbers, provenance tags, and technical codes
    text = re.sub(r"\[(AUTHOR_FACT|AI_ANALYSIS|AI_EXAMPLE)\]", "", text, flags=re.IGNORECASE)
    text = re.sub(
        r"[\[(]\s*(?:trang|tr\.?|page|p\.?|chương|source|nguồn)\s*[:.]?\s*[0-9ivxlcdm\-, ]+[\])]",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\b(?:id|hash|sha256)\s*[:=]\s*[a-zA-Z0-9_\-]{6,}", "", text, flags=re.IGNORECASE)

    # 4. Strip Markdown syntax tokens
    text = re.sub(r"```[\s\S]*?```", " ", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*•+]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*>\s*", "", text, flags=re.MULTILINE)
    text = text.replace("**", "").replace("__", "").replace("~~", "").replace("*", "")

    # 5. Expand abbreviations before numeric normalization
    for pat, repl in _ABBREVIATIONS:
        text = pat.sub(repl, text)

    # 6. Roman numerals following Chương / Phần / Mục / Tập
    def _repl_roman(match: re.Match[str]) -> str:
        prefix = match.group(1)
        val = roman_to_int(match.group(2))
        if val is None:
            return match.group(0)
        return f"{prefix} {vi_number_to_words(val)}"

    text = re.sub(
        r"\b(Chương|Phần|Mục|Tập|Bước)\s+([IVXLCDM]{1,7})\b",
        _repl_roman,
        text,
        flags=re.IGNORECASE,
    )

    # 7. Currencies & Percentages & Ratios (e.g. 80/20, 10%, $100, 15 USD)
    def _repl_ratio(m: re.Match[str]) -> str:
        a, b = int(m.group(1)), int(m.group(2))
        if a <= 999 and b <= 999:
            return f"{vi_number_to_words(a)} {vi_number_to_words(b)}"
        return m.group(0)

    text = re.sub(r"\b(\d{1,3})/(\d{1,3})\b", _repl_ratio, text)

    def _repl_pct(m: re.Match[str]) -> str:
        whole = int(m.group(1))
        frac = m.group(2)
        if frac:
            return f"{vi_number_to_words(whole)} phẩy {vi_number_to_words(int(frac))} phần trăm"
        return f"{vi_number_to_words(whole)} phần trăm"

    text = re.sub(r"\b(\d{1,4})(?:[.,](\d{1,2}))?\s*%", _repl_pct, text)

    def _repl_usd(m: re.Match[str]) -> str:
        val = int(m.group(1))
        return f"{vi_number_to_words(val)} đô la Mỹ"

    text = re.sub(r"\$\s*(\d{1,6})\b", _repl_usd, text)
    text = re.sub(r"\b(\d{1,6})\s*USD\b", _repl_usd, text, flags=re.IGNORECASE)

    # 8. Common units attached to numbers
    unit_map = {
        "km": "ki lô mét",
        "kg": "ki lô gam",
        "cm": "xen ti mét",
        "mm": "mi li mét",
        "gb": "ghi ga bai",
        "mb": "mê ga bai",
        "h": "giờ",
        "p": "phút",
        "ms": "mi li giây",
    }

    def _repl_unit(m: re.Match[str]) -> str:
        num = int(m.group(1))
        unit = m.group(2).lower()
        return f"{vi_number_to_words(num)} {unit_map.get(unit, unit)}"

    text = re.sub(r"\b(\d{1,6})\s*(km|kg|cm|mm|gb|mb|ms|h|p)\b", _repl_unit, text, flags=re.IGNORECASE)

    # 9. Standalone integers up to 999,999
    def _repl_int(m: re.Match[str]) -> str:
        val = int(m.group(0))
        if val <= 999_999:
            return vi_number_to_words(val)
        return m.group(0)

    text = re.sub(r"\b\d{1,6}\b", _repl_int, text)

    # 10. Clean spacing while preserving paragraph breaks for 800ms pauses
    paragraphs = []
    for raw_para in re.split(r"\n\s*\n", text):
        cleaned = re.sub(r"[ \t]+", " ", raw_para.replace("\n", " ")).strip()
        cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
        if cleaned:
            paragraphs.append(cleaned)
    return "\n\n".join(paragraphs)


class _PodcastScriptPayload(BaseModel):
    title: str
    reading_script: str = Field(min_length=200)


@dataclass
class GeneratedPodcastScripts:
    mode: str
    title: str
    reading_script: str
    tts_normalized_script: str
    tts_engine_source: str = "local_template_storyteller"
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class PodcastWriter:
    """Produces natural storytelling scripts in 4 modes (+ chapter mode) + TTS-normalized scripts."""

    def __init__(self, cost_guard: Optional[CostGuard] = None, cfg: Optional[AppConfig] = None, client: Any = None) -> None:
        self.cfg = cfg or get_config()
        self.cost_guard = cost_guard
        self._client = client

    def _generate_via_gemini(
        self,
        book: Book,
        knowledge: KnowledgeDocument15,
        mode: str,
        chapter: Optional[Chapter],
    ) -> Optional[GeneratedPodcastScripts]:
        if not self.cfg.gemini_api_key:
            return None
        meta = PODCAST_MODE_META.get(mode, PODCAST_MODE_META[PodcastMode.TWENTY_MIN.value])
        target_words = meta["target_words"]
        chapter_context = (
            f"Trọng tâm CHƯƠNG {chapter.chapter_index}: {chapter.title}\n{chapter.summary or ''}"
            if chapter
            else json.dumps(knowledge.model_dump(mode="json"), ensure_ascii=False)[:14000]
        )
        prompt = (
            f"Bạn là người dẫn podcast tri thức ấm áp, sâu sắc.\n"
            f"Hãy viết kịch bản podcast bằng tiếng Việt cho cuốn '{book.title}' của {book.author}.\n"
            f"Chế độ: {meta['label']} (mục tiêu khoảng {target_words} từ).\n"
            "YÊU CẦU:\n"
            "- Văn phong kể chuyện tự nhiên, cuốn hút, dẫn dắt theo mạch cảm xúc và tình huống đời thực.\n"
            "- TUYỆT ĐỐI không liệt kê gạch đầu dòng khô cứng như văn bản slide.\n"
            "- Chia đoạn rõ ràng để giọng đọc Hoài My có nhịp thở êm ái.\n"
            f"DỮ LIỆU NGUỒN:\n{chapter_context}"
        )
        try:
            client = self._client or genai.Client(api_key=self.cfg.gemini_api_key)
            if self.cost_guard:
                self.cost_guard.assert_within_budget()
            resp = client.models.generate_content(
                model=self.cfg.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_PodcastScriptPayload,
                    temperature=0.55,
                ),
            )
            payload = _PodcastScriptPayload.model_validate_json((resp.text or "").strip())
            meta_usage = getattr(resp, "usage_metadata", None)
            in_tok = int(getattr(meta_usage, "prompt_token_count", 0) or 0) if meta_usage else 0
            out_tok = int(getattr(meta_usage, "candidates_token_count", 0) or 0) if meta_usage else 0
            cost = 0.0
            if self.cost_guard:
                log_row = self.cost_guard.record_usage(
                    job_id=None,
                    book_id=book.id,
                    stage="SCRIPT_WRITING",
                    message=f"Gemini biên soạn kịch bản podcast chế độ {mode}",
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    api_calls=1,
                    model_name=self.cfg.gemini_model,
                )
                cost = log_row.cost_usd
            return GeneratedPodcastScripts(
                mode=mode,
                title=payload.title,
                reading_script=payload.reading_script,
                tts_normalized_script=normalize_for_tts(payload.reading_script),
                tts_engine_source="gemini_storyteller",
                input_tokens=in_tok,
                output_tokens=out_tok,
                cost_usd=cost,
            )
        except Exception:
            return None

    def write_script(
        self,
        book: Book,
        knowledge: KnowledgeDocument15,
        *,
        mode: str = PodcastMode.TWENTY_MIN.value,
        chapter: Optional[Chapter] = None,
        use_ai: bool = True,
    ) -> GeneratedPodcastScripts:
        if mode not in PODCAST_MODE_META:
            raise ValueError(f"Chế độ podcast không hợp lệ: {mode}")

        if use_ai:
            ai_res = self._generate_via_gemini(book, knowledge, mode, chapter)
            if ai_res is not None:
                return ai_res

        return self._compose_storytelling_script(book, knowledge, mode, chapter)

    def _compose_storytelling_script(
        self,
        book: Book,
        knowledge: KnowledgeDocument15,
        mode: str,
        chapter: Optional[Chapter],
    ) -> GeneratedPodcastScripts:
        meta = PODCAST_MODE_META[mode]
        if chapter is not None and mode == PodcastMode.CHAPTER.value:
            title = f"{book.title} - Chương {chapter.chapter_index}: {chapter.title}"
            ch_txt = (chapter.summary or "").strip()
            intro = (
                f"Mời bạn cùng lắng nghe phần dẫn đọc chuyên sâu chương {chapter.chapter_index}, "
                f"với chủ đề {chapter.title}, trong tác phẩm {book.title} của tác giả {book.author}."
            )
            body_parts = [
                intro,
                f"Ở phần này, điều đáng chú ý nhất mà tác giả đặt ra nằm ở câu chuyện cốt lõi sau đây. {ch_txt or knowledge.overall_summary.overview}",
                f"Nếu gắn nguyên lý của chương này vào thực tế hằng ngày, bạn có thể bắt đầu ngay bằng hành động nhỏ: {knowledge.work_applications[0].action_step}",
                f"Hãy giữ lại câu hỏi suy ngẫm trước khi chuyển sang phần tiếp theo: {knowledge.five_inversion_questions[0].prompt_or_question}",
            ]
            reading_script = "\n\n".join(p for p in body_parts if p.strip())
            return GeneratedPodcastScripts(
                mode=mode,
                title=title,
                reading_script=reading_script,
                tts_normalized_script=normalize_for_tts(reading_script),
            )

        title = f"{book.title} — {meta['label']}"
        sections: List[str] = []

        # Warm storytelling hook
        sections.append(
            f"Bạn thân mến, có bao giờ bạn tự hỏi vì sao cùng đọc một quyển sách nhưng có người chuyển hóa rõ rệt, "
            f"còn đa số lại quên mất chỉ sau vài ngày? Hôm nay, chúng ta cùng ngồi lại với cuốn sách {book.title} "
            f"của tác giả {book.author} theo góc nhìn kể chuyện thực chiến."
        )
        sections.append(
            f"Điều làm nên linh hồn của tác phẩm này nằm ở thông điệp trung tâm: {knowledge.core_message.statement} "
            f"{knowledge.overall_summary.overview}"
        )

        # Narrative weave across chapters (depth scales cleanly by mode)
        max_ch = {"5_min": 2, "15_min": 5, "20_min": 8, "45_min": 12}.get(mode, 6)
        for ch in knowledge.chapter_summaries[:max_ch]:
            sections.append(
                f"Chương {ch.chapter_index}: {ch.title}.\n"
                f"Khi bước vào phần này, {book.author} dẫn dắt người đọc qua mạch tư duy rất rõ ràng: {ch.summary}"
            )
            if mode in {"20_min", "45_min"} and ch.key_facts:
                sections.append(
                    "Đi sâu hơn vào những chi tiết thực tế mà tác giả đưa ra, chúng ta thấy điểm mấu chốt nằm ở chỗ: "
                    + " ".join(ch.key_facts[:2])
                )

        if mode in {"15_min", "20_min", "45_min"}:
            mm_narratives = [
                f"Mô hình thứ nhất là {m.name}. {m.explanation} Mô hình này phát huy sức mạnh lớn nhất khi {m.when_to_use.lower()}."
                for m in knowledge.mental_models[:3]
            ]
            sections.append(
                "Bây giờ, hãy ghép bức tranh tổng thể qua các mô hình tư duy nổi bật của cuốn sách. "
                + " ".join(mm_narratives)
            )

        if mode in {"20_min", "45_min"}:
            sections.append(
                "Nhưng một người đọc tinh tế không chỉ nghe phần thuận tai. Dưới góc nhìn phản biện khách quan, "
                f"{knowledge.critical_analysis.counterpoint} Đồng thời, điều ít người nhận ra là {knowledge.hidden_insights[0].insight}"
            )
            sections.append(
                f"Đưa tri thức vào đời sống bắt đầu từ những tình huống rất gần gũi. Trong công việc, giả sử bạn gặp tình huống "
                f"{knowledge.work_applications[0].scenario.lower()}, hãy thử áp dụng bước sau: {knowledge.work_applications[0].action_step} "
                f"Còn trong nhịp sống gia đình và cảm xúc cá nhân, bạn có thể áp dụng ngay: {knowledge.life_applications[0].action_step}"
            )

        if mode == "45_min":
            lesson_story = " ".join(
                f"Bài học tiếp theo mang tên {l.title}: {l.lesson} Cách áp dụng cụ thể là {l.how_to_apply}"
                for l in knowledge.ten_valuable_lessons
            )
            sections.append("Để hành trình hai mươi mốt ngày sắp tới thực sự vững vàng, mời bạn đi sâu qua mười bài học cốt lõi. " + lesson_story)
            plan_story = " ".join(
                f"{p.title}: {p.micro_action}"
                for p in knowledge.plan_21_days[:7]
            )
            sections.append("Hãy bắt đầu tuần đầu tiên của lộ trình chuyển hóa bằng những bước nhỏ bền bỉ. " + plan_story)

        sections.append(
            f"Trước khi khép lại tập podcast này, tôi gửi tặng bạn một câu hỏi tư duy ngược để tự đối thoại trong yên tĩnh: "
            f"{knowledge.five_inversion_questions[0].prompt_or_question} "
            f"Chúc bạn có những phút giây lắng đọng và áp dụng thành công tinh hoa từ {book.title}."
        )

        reading_script = "\n\n".join(sections)
        return GeneratedPodcastScripts(
            mode=mode,
            title=title,
            reading_script=reading_script,
            tts_normalized_script=normalize_for_tts(reading_script),
        )
