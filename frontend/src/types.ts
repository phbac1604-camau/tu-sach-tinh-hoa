export type AttributionTag = 'AUTHOR_FACT' | 'AI_ANALYSIS' | 'AI_EXAMPLE'

export interface SourceCitation {
  chapter: string
  page_start?: number | null
  page_end?: number | null
  quote?: string | null
}

export interface BookCardItem {
  id: string
  slug: string
  title: string
  author: string
  category: string
  tags: string[]
  cover_url: string
  page_count: number
  status: string
  needs_manual_review: boolean
  full_book_read: boolean
  has_private_source: boolean
  learning_status: string
  podcasts_count: number
  total_audio_duration_sec: number
  error_message?: string | null
  updated_at?: string | null
}

export interface DashboardKpis {
  total_books: number
  books_read: number
  books_processing: number
  books_failed: number
  audiobooks_ready: number
  total_audio_duration_sec: number
  estimated_api_cost_usd: number
  overall_progress_pct: number
}

export interface CostGuardSummary {
  daily: { cost_usd: number; input_tokens: number; output_tokens: number; api_calls: number; ocr_pages: number }
  monthly: { cost_usd: number; input_tokens: number; output_tokens: number; api_calls: number; ocr_pages: number }
  all_time: { cost_usd: number; input_tokens: number; output_tokens: number; api_calls: number; ocr_pages: number }
  limits: { daily_limit_usd: number; monthly_limit_usd: number }
  daily_remaining_usd: number
  monthly_remaining_usd: number
  budget_ok: boolean
}

export interface DashboardResponse {
  kpis: DashboardKpis
  status_breakdown: Record<string, number>
  categories: string[]
  cost_guard: CostGuardSummary
}

export interface PodcastItem {
  id: string
  mode: string
  chapter_index?: number | null
  title: string
  reading_script: string
  tts_normalized_script: string
  voice: string
  rate: string
  pitch: string
  tts_engine: string
  duration_sec: number
  file_size_bytes: number
  loudness_lufs?: number | null
  status: string
  has_audio: boolean
  stream_url?: string | null
  download_url?: string | null
}

export interface KnowledgeDoc15 {
  book_info: {
    title: string
    author: string
    author_bio: string
    category: string
    publication_context: string
    attribution: AttributionTag
    citations: SourceCitation[]
  }
  overall_summary: {
    overview: string
    key_themes: string[]
    attribution: AttributionTag
    citations: SourceCitation[]
  }
  chapter_summaries: Array<{
    chapter_index: number
    title: string
    page_range: string
    summary: string
    key_facts: string[]
    quote_with_citation: string
    attribution: AttributionTag
    citations: SourceCitation[]
  }>
  core_message: {
    statement: string
    explanation: string
    attribution: AttributionTag
    citations: SourceCitation[]
  }
  pareto_80_20: Array<{
    title: string
    insight: string
    attribution: AttributionTag
    citations: SourceCitation[]
  }>
  ten_valuable_lessons: Array<{
    lesson_number: number
    title: string
    lesson: string
    how_to_apply: string
    attribution: AttributionTag
    citations: SourceCitation[]
  }>
  mental_models: Array<{
    name: string
    explanation: string
    when_to_use: string
    attribution: AttributionTag
    citations: SourceCitation[]
  }>
  hidden_insights: Array<{
    title: string
    insight: string
    attribution: AttributionTag
    citations: SourceCitation[]
  }>
  mindmap: {
    central_topic: string
    branches: Array<{
      branch_title: string
      color_hint: string
      nodes: Array<{
        label: string
        detail: string
        attribution: AttributionTag
        citations: SourceCitation[]
      }>
      citations: SourceCitation[]
    }>
  }
  work_applications: Array<{
    context: string
    scenario: string
    action_step: string
    expected_outcome: string
    attribution: AttributionTag
  }>
  life_applications: Array<{
    context: string
    scenario: string
    action_step: string
    expected_outcome: string
    attribution: AttributionTag
  }>
  critical_analysis: {
    strengths: string[]
    blind_spots_and_limits: string[]
    counterpoint: string
    verdict: string
    attribution: AttributionTag
  }
  plan_21_days: Array<{
    day: number
    phase: string
    title: string
    micro_action: string
    reflection_question: string
    estimated_minutes: number
    attribution: AttributionTag
  }>
  five_exploration_prompts: Array<{
    title: string
    prompt_or_question: string
    purpose: string
  }>
  five_inversion_questions: Array<{
    title: string
    prompt_or_question: string
    purpose: string
  }>
  source_verification_notes: string
  generation_mode: string
}

export interface BookDetailResponse {
  book: BookCardItem & {
    toc: Array<{ level: number; title: string; page: number }>
    coverage_report: Record<string, any>
    content_checksum?: string | null
  }
  knowledge: KnowledgeDoc15 | null
  summary_meta: {
    model_name: string
    prompt_version: string
    generation_mode: string
    cost_usd: number
    is_verified: boolean
  } | null
  chapters: Array<{
    chapter_index: number
    title: string
    start_page?: number | null
    end_page?: number | null
    word_count: number
    summary?: string | null
    key_points: string[]
    quotes: string[]
    duration: string
    duration_sec: number
    status: string
  }>
  podcasts: PodcastItem[]
  notes: Array<{
    id: string
    tab_name: string
    note_title: string
    content: string
    highlight_quote: string
    page_ref: string
    created_at?: string | null
  }>
  learning_progress: {
    podcast_id?: string | null
    last_chapter_index: number
    position_sec: number
    duration_sec: number
    playback_speed: number
    status: string
    checklist_21: Record<string, boolean>
  }
  jobs: Array<{
    id: string
    status: string
    current_stage: string
    paused: boolean
    retry_count: number
    error_message?: string | null
    updated_at?: string | null
  }>
}

export interface JobRow {
  id: string
  book_id: string
  book_title: string
  status: string
  current_stage: string
  paused: boolean
  retry_count: number
  error_message?: string | null
  updated_at?: string | null
}
