# -*- coding: utf-8 -*-
"""Strict 15-section Pydantic v2 schemas for structured book knowledge with citations."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

AttributionTag = Literal["AUTHOR_FACT", "AI_ANALYSIS", "AI_EXAMPLE"]


class SourceCitation(BaseModel):
    chapter: str = Field(default="Toàn sách", description="Tên chương hoặc phần nguồn")
    page_start: Optional[int] = Field(default=None, ge=1)
    page_end: Optional[int] = Field(default=None, ge=1)
    quote: Optional[str] = Field(default=None, description="Trích dẫn hoặc mốc nội dung nguồn")


class BookInfoSection(BaseModel):
    title: str
    author: str
    author_bio: str = ""
    category: str = ""
    publication_context: str = ""
    attribution: AttributionTag = "AUTHOR_FACT"
    citations: List[SourceCitation] = Field(default_factory=list)


class OverallSummarySection(BaseModel):
    overview: str = Field(min_length=40)
    key_themes: List[str] = Field(min_length=2)
    attribution: AttributionTag = "AUTHOR_FACT"
    citations: List[SourceCitation] = Field(default_factory=list)


class ChapterSummarySection(BaseModel):
    chapter_index: int = Field(ge=1)
    title: str
    page_range: str = ""
    summary: str = Field(min_length=20)
    key_facts: List[str] = Field(default_factory=list)
    quote_with_citation: str = ""
    attribution: AttributionTag = "AUTHOR_FACT"
    citations: List[SourceCitation] = Field(default_factory=list)


class CoreMessageSection(BaseModel):
    statement: str = Field(min_length=15)
    explanation: str = Field(min_length=20)
    attribution: AttributionTag = "AI_ANALYSIS"
    citations: List[SourceCitation] = Field(default_factory=list)


class KnowledgeItem(BaseModel):
    title: str = Field(min_length=3)
    insight: str = Field(min_length=15)
    attribution: AttributionTag = "AUTHOR_FACT"
    citations: List[SourceCitation] = Field(default_factory=list)


class LessonItem(BaseModel):
    lesson_number: int = Field(ge=1, le=10)
    title: str = Field(min_length=3)
    lesson: str = Field(min_length=15)
    how_to_apply: str = Field(min_length=10)
    attribution: AttributionTag = "AI_ANALYSIS"
    citations: List[SourceCitation] = Field(default_factory=list)


class MentalModelItem(BaseModel):
    name: str = Field(min_length=3)
    explanation: str = Field(min_length=15)
    when_to_use: str = Field(min_length=10)
    attribution: AttributionTag = "AI_ANALYSIS"
    citations: List[SourceCitation] = Field(default_factory=list)


class MindmapLeaf(BaseModel):
    label: str
    detail: str = ""
    attribution: AttributionTag = "AUTHOR_FACT"
    citations: List[SourceCitation] = Field(default_factory=list)


class MindmapBranch(BaseModel):
    branch_title: str
    color_hint: str = "#10B981"
    nodes: List[MindmapLeaf] = Field(min_length=1)
    citations: List[SourceCitation] = Field(default_factory=list)


class MindmapRoot(BaseModel):
    central_topic: str
    branches: List[MindmapBranch] = Field(min_length=3)


class ApplicationExample(BaseModel):
    context: str
    scenario: str = Field(min_length=10)
    action_step: str = Field(min_length=10)
    expected_outcome: str = ""
    attribution: AttributionTag = "AI_EXAMPLE"
    citations: List[SourceCitation] = Field(default_factory=list)


class CriticalAnalysisSection(BaseModel):
    strengths: List[str] = Field(min_length=2)
    blind_spots_and_limits: List[str] = Field(min_length=2)
    counterpoint: str = Field(min_length=20)
    verdict: str = Field(min_length=20)
    attribution: AttributionTag = "AI_ANALYSIS"
    citations: List[SourceCitation] = Field(default_factory=list)


class PracticeDay(BaseModel):
    day: int = Field(ge=1, le=21)
    phase: str = ""
    title: str
    micro_action: str = Field(min_length=10)
    reflection_question: str = Field(min_length=5)
    estimated_minutes: int = Field(default=10, ge=1, le=120)
    attribution: AttributionTag = "AI_EXAMPLE"
    citations: List[SourceCitation] = Field(default_factory=list)


class PromptItem(BaseModel):
    title: str
    prompt_or_question: str = Field(min_length=10)
    purpose: str = ""
    attribution: AttributionTag = "AI_ANALYSIS"
    citations: List[SourceCitation] = Field(default_factory=list)


class KnowledgeDocument15(BaseModel):
    """Canonical 15-section knowledge artifact validated before DB persistence."""

    book_info: BookInfoSection
    overall_summary: OverallSummarySection
    chapter_summaries: List[ChapterSummarySection] = Field(min_length=1)
    core_message: CoreMessageSection
    pareto_80_20: List[KnowledgeItem] = Field(min_length=3)
    ten_valuable_lessons: List[LessonItem] = Field(min_length=10, max_length=10)
    mental_models: List[MentalModelItem] = Field(min_length=2)
    hidden_insights: List[KnowledgeItem] = Field(min_length=2)
    mindmap: MindmapRoot
    work_applications: List[ApplicationExample] = Field(min_length=2)
    life_applications: List[ApplicationExample] = Field(min_length=2)
    critical_analysis: CriticalAnalysisSection
    plan_21_days: List[PracticeDay] = Field(min_length=21, max_length=21)
    five_exploration_prompts: List[PromptItem] = Field(min_length=5, max_length=5)
    five_inversion_questions: List[PromptItem] = Field(min_length=5, max_length=5)

    source_verification_notes: str = ""
    prompt_version: str = "v3.0-15sec-hier"
    model_name: str = ""
    generation_mode: str = "gemini_5_stage"
    content_checksum: str = ""

    @field_validator("plan_21_days")
    @classmethod
    def check_21_days_sequential(cls, v: List[PracticeDay]) -> List[PracticeDay]:
        days = sorted(item.day for item in v)
        if days != list(range(1, 22)):
            raise ValueError("plan_21_days must contain unique days 1 through 21.")
        return sorted(v, key=lambda x: x.day)

    @field_validator("ten_valuable_lessons")
    @classmethod
    def check_10_lessons_numbered(cls, v: List[LessonItem]) -> List[LessonItem]:
        nums = sorted(item.lesson_number for item in v)
        if nums != list(range(1, 11)):
            raise ValueError("ten_valuable_lessons must be numbered 1 through 10.")
        return sorted(v, key=lambda x: x.lesson_number)
