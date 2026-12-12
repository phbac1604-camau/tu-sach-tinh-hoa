import { useState } from 'react'
import { ArrowLeft, CheckSquare, Cpu, Headphones, Play, Sparkles, Square, Trash2, Volume2 } from 'lucide-react'
import type { BookDetailResponse, PodcastItem } from '../types'
import { createNote, deleteNote, generatePodcast, previewPodcast30s, processBookPipeline, saveLearningProgress } from '../api'
import { MindmapView } from './MindmapView'

const TABS = [
  { id: 'overview', label: '1. Tổng quan' },
  { id: 'summary', label: '2. Tóm tắt' },
  { id: 'chapters', label: '3. Từng chương' },
  { id: 'core', label: '4. Kiến thức cốt lõi' },
  { id: 'mindmap', label: '5. Sơ đồ tư duy' },
  { id: 'audiobook', label: '6. Sách nói' },
  { id: 'plan', label: '7. Kế hoạch ứng dụng' },
  { id: 'notes', label: '8. Ghi chú cá nhân' },
] as const

type TabId = (typeof TABS)[number]['id']

function AttributionBadge({ tag }: { tag?: string }) {
  if (!tag) return null
  const cls =
    tag === 'AUTHOR_FACT'
      ? 'bg-emerald-100 text-emerald-900 dark:bg-emerald-900/60 dark:text-emerald-200'
      : tag === 'AI_EXAMPLE'
        ? 'bg-[#FDE68A] text-amber-950 dark:bg-amber-900/50 dark:text-amber-200'
        : 'bg-sky-100 text-sky-900 dark:bg-sky-900/50 dark:text-sky-200'
  return <span className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-bold ${cls}`}>{tag}</span>
}

interface Props {
  detail: BookDetailResponse
  onBack: () => void
  onReload: () => void
  onPlayPodcast: (podcast: PodcastItem, bookTitle: string, bookId: string) => void
}

export function BookDetailView({ detail, onBack, onReload, onPlayPodcast }: Props) {
  const [activeTab, setActiveTab] = useState<TabId>('overview')
  const [selectedMode, setSelectedMode] = useState('20_min')
  const [busyMsg, setBusyMsg] = useState<string | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [scriptViewMode, setScriptViewMode] = useState<'reading' | 'tts'>('reading')
  const [noteTitle, setNoteTitle] = useState('')
  const [noteContent, setNoteContent] = useState('')
  const [noteQuote, setNoteQuote] = useState('')
  const [notePage, setNotePage] = useState('')

  const { book, knowledge, chapters, podcasts, notes, learning_progress } = detail
  const [checklist21, setChecklist21] = useState<Record<string, boolean>>(learning_progress.checklist_21 || {})

  async function handleRunFullPipeline() {
    setBusyMsg('Đang xếp hàng & xử lý PDF -> 15 mục tri thức -> Podcast Hoài My...')
    try {
      await processBookPipeline(book.id, selectedMode)
      onReload()
    } finally {
      setBusyMsg(null)
    }
  }

  async function handleGeneratePodcast(mode: string, chapterIndex?: number | null) {
    setBusyMsg(`Đang tạo kịch bản & giọng đọc Hoài My (${mode})...`)
    try {
      await generatePodcast(book.id, mode, chapterIndex)
      onReload()
    } finally {
      setBusyMsg(null)
    }
  }

  async function handlePreview30s() {
    setBusyMsg('Đang tạo đoạn nghe thử 30 giây giọng Hoài My (-8%, -3Hz, -16 LUFS)...')
    try {
      const res = await previewPodcast30s(book.id, selectedMode)
      setPreviewUrl(res.preview_url)
    } finally {
      setBusyMsg(null)
    }
  }

  async function toggleDayCheck(dayNum: number) {
    const k = `day_${dayNum}`
    const next = { ...checklist21, [k]: !checklist21[k] }
    setChecklist21(next)
    await saveLearningProgress(book.id, { checklist_21: next })
  }

  async function handleAddNote(e: React.FormEvent) {
    e.preventDefault()
    if (!noteContent.trim()) return
    await createNote(book.id, {
      note_title: noteTitle.trim(),
      content: noteContent.trim(),
      highlight_quote: noteQuote.trim(),
      page_ref: notePage.trim(),
    })
    setNoteTitle('')
    setNoteContent('')
    setNoteQuote('')
    setNotePage('')
    onReload()
  }

  const readyPodcasts = podcasts.filter((p) => p.has_audio)
  const checklistDoneCount = Object.values(checklist21).filter(Boolean).length

  return (
    <div className="space-y-5 pb-28">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          onClick={onBack}
          className="inline-flex items-center gap-2 rounded-xl border border-emerald-900/15 bg-white px-3.5 py-2 text-xs font-semibold text-[#064E3B] shadow-sm hover:bg-emerald-50 dark:border-slate-700 dark:bg-slate-900 dark:text-emerald-300"
        >
          <ArrowLeft className="h-4 w-4" /> Quay lại Thư viện
        </button>

        <div className="flex flex-wrap items-center gap-2">
          {readyPodcasts.length > 0 && (
            <button
              onClick={() => onPlayPodcast(readyPodcasts[0], book.title, book.id)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#064E3B] px-4 py-2 text-xs font-bold text-white shadow hover:bg-emerald-800"
            >
              <Play className="h-3.5 w-3.5" /> Nghe ngay ({readyPodcasts[0].mode})
            </button>
          )}
          <button
            onClick={handleRunFullPipeline}
            disabled={!!busyMsg}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#F59E0B] px-4 py-2 text-xs font-bold text-slate-950 shadow hover:bg-amber-400 disabled:opacity-60"
          >
            <Cpu className="h-3.5 w-3.5" /> Chạy Pipeline đầy đủ
          </button>
        </div>
      </div>

      {busyMsg && (
        <div className="rounded-xl border border-amber-400 bg-[#FDE68A]/50 px-4 py-3 text-xs font-semibold text-amber-950">
          {busyMsg}
        </div>
      )}

      {/* Header card */}
      <div className="flex flex-col gap-5 rounded-3xl border border-emerald-900/10 bg-white p-6 shadow-sm sm:flex-row dark:border-emerald-800/40 dark:bg-slate-900">
        <img
          src={book.cover_url}
          alt={book.title}
          className="h-56 w-40 shrink-0 rounded-2xl object-cover shadow-md border border-emerald-900/10"
        />
        <div className="flex-1 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-[#064E3B] px-3 py-0.5 text-[11px] font-bold text-[#FDE68A]">{book.category}</span>
            <span className="rounded-full bg-emerald-100 px-3 py-0.5 text-[11px] font-bold text-emerald-900 dark:bg-emerald-900/50 dark:text-emerald-200">
              {book.status}
            </span>
            {book.needs_manual_review && (
              <span className="rounded-full bg-rose-100 px-3 py-0.5 text-[11px] font-bold text-rose-800">
                NEEDS_MANUAL_REVIEW
              </span>
            )}
          </div>
          <h1 className="text-2xl font-extrabold text-[#064E3B] dark:text-emerald-200">{book.title}</h1>
          <p className="text-sm font-medium text-slate-600 dark:text-slate-300">Tác giả: {book.author}</p>
          {knowledge?.core_message && (
            <blockquote className="rounded-2xl border-l-4 border-[#10B981] bg-[#FAF8F5] p-3.5 text-xs leading-relaxed text-slate-800 dark:bg-slate-800 dark:text-slate-200">
              <div className="mb-1 flex items-center gap-2 font-bold text-[#064E3B] dark:text-emerald-300">
                Thông điệp cốt lõi <AttributionBadge tag={knowledge.core_message.attribution} />
              </div>
              {knowledge.core_message.statement}
            </blockquote>
          )}
        </div>
      </div>

      {/* 8 Tabs Navigation */}
      <div className="flex gap-1.5 overflow-x-auto pb-1">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setActiveTab(t.id)}
            className={`shrink-0 rounded-xl px-3.5 py-2 text-xs font-bold transition ${
              activeTab === t.id
                ? 'bg-[#064E3B] text-[#FDE68A] shadow'
                : 'border border-emerald-900/10 bg-white text-slate-700 hover:bg-emerald-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Tab Content */}
      <div className="rounded-3xl border border-emerald-900/10 bg-white p-6 shadow-sm dark:border-emerald-800/40 dark:bg-slate-900">
        {activeTab === 'overview' && (
          <div className="space-y-4 text-sm">
            <h3 className="text-base font-bold text-[#064E3B] dark:text-emerald-300">Thông tin sách & Độ bao phủ tài liệu</h3>
            {knowledge?.book_info && (
              <div className="rounded-2xl bg-[#FAF8F5] p-4 space-y-2 text-xs dark:bg-slate-800">
                <div className="flex items-center gap-2">
                  <span className="font-bold">Tiểu sử / Ngữ cảnh:</span>
                  <AttributionBadge tag={knowledge.book_info.attribution} />
                </div>
                <p>{knowledge.book_info.author_bio}</p>
                <p className="text-slate-500">{knowledge.book_info.publication_context}</p>
              </div>
            )}
            <div className="grid gap-3 sm:grid-cols-3 text-xs">
              <div className="rounded-xl border border-emerald-900/10 p-3 dark:border-slate-700">
                <div className="text-slate-500">Số trang PDF</div>
                <div className="mt-1 text-lg font-bold">{book.page_count || book.coverage_report?.total_pages || 0}</div>
              </div>
              <div className="rounded-xl border border-emerald-900/10 p-3 dark:border-slate-700">
                <div className="text-slate-500">Độ bao phủ & OCR</div>
                <div className="mt-1 text-lg font-bold">
                  {Math.round(((book.coverage_report?.coverage_ratio as number) || 0) * 100)}% (OCR: {book.coverage_report?.ocr_pages || 0} tr)
                </div>
              </div>
              <div className="rounded-xl border border-emerald-900/10 p-3 dark:border-slate-700">
                <div className="text-slate-500">Đọc toàn bộ sách</div>
                <div className="mt-1 text-lg font-bold">{book.full_book_read ? 'Đạt chuẩn 100%' : 'Đang kiểm soát / Chờ đọc'}</div>
              </div>
            </div>
            <p className="text-xs text-slate-500">
              Bảo mật nguồn gốc: Tài liệu gốc được lưu riêng tư trong hệ thống, tuyệt đối không công khai URL Google Drive.
            </p>
          </div>
        )}

        {activeTab === 'summary' && knowledge && (
          <div className="space-y-4 text-sm">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-[#064E3B] dark:text-emerald-300">Bản tóm tắt tổng thể</h3>
              <AttributionBadge tag={knowledge.overall_summary.attribution} />
            </div>
            <p className="leading-relaxed text-slate-800 dark:text-slate-200">{knowledge.overall_summary.overview}</p>
            <div>
              <h4 className="mb-2 text-xs font-bold uppercase text-emerald-700 dark:text-emerald-300">Chủ đề trọng tâm</h4>
              <div className="flex flex-wrap gap-2">
                {knowledge.overall_summary.key_themes.map((t, i) => (
                  <span key={i} className="rounded-xl bg-[#FAF8F5] px-3 py-1.5 text-xs font-medium dark:bg-slate-800">
                    {t}
                  </span>
                ))}
              </div>
            </div>
            {knowledge.source_verification_notes && (
              <div className="rounded-xl bg-emerald-50 p-3 text-xs text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
                <Sparkles className="mr-1 inline h-3.5 w-3.5" /> Kiểm chứng nguồn: {knowledge.source_verification_notes}
              </div>
            )}
          </div>
        )}

        {activeTab === 'chapters' && (
          <div className="space-y-3">
            <h3 className="text-base font-bold text-[#064E3B] dark:text-emerald-300">
              Từng chương & Tập sách ({chapters.length || knowledge?.chapter_summaries.length || 0})
            </h3>
            <div className="space-y-3">
              {(knowledge?.chapter_summaries || []).map((ch) => (
                <div key={ch.chapter_index} className="rounded-2xl border border-emerald-900/10 bg-[#FAF8F5] p-4 text-xs dark:border-slate-700 dark:bg-slate-800">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-bold text-sm text-[#064E3B] dark:text-emerald-300">
                      Chương {ch.chapter_index}: {ch.title} {ch.page_range && <span className="text-slate-500">({ch.page_range})</span>}
                    </div>
                    <div className="flex items-center gap-2">
                      <AttributionBadge tag={ch.attribution} />
                      <button
                        onClick={() => handleGeneratePodcast('chapter', ch.chapter_index)}
                        className="rounded-lg bg-[#064E3B] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-800"
                      >
                        Tạo Audio Chương
                      </button>
                    </div>
                  </div>
                  <p className="mt-2 leading-relaxed text-slate-700 dark:text-slate-200">{ch.summary}</p>
                  {ch.quote_with_citation && (
                    <p className="mt-2 italic text-amber-800 dark:text-amber-300">{ch.quote_with_citation}</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === 'core' && knowledge && (
          <div className="space-y-6 text-xs">
            <div>
              <h3 className="mb-2 text-sm font-bold text-[#064E3B] dark:text-emerald-300">Kiến thức quan trọng 80/20</h3>
              <div className="grid gap-3 md:grid-cols-2">
                {knowledge.pareto_80_20.map((p, i) => (
                  <div key={i} className="rounded-xl bg-[#FAF8F5] p-3.5 dark:bg-slate-800">
                    <div className="flex items-center justify-between font-bold">
                      <span>{p.title}</span>
                      <AttributionBadge tag={p.attribution} />
                    </div>
                    <p className="mt-1.5 text-slate-700 dark:text-slate-300">{p.insight}</p>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-sm font-bold text-[#064E3B] dark:text-emerald-300">10 Bài học giá trị</h3>
              <div className="grid gap-2.5 md:grid-cols-2">
                {knowledge.ten_valuable_lessons.map((l) => (
                  <div key={l.lesson_number} className="rounded-xl border border-emerald-900/10 p-3.5 dark:border-slate-700">
                    <div className="flex items-center justify-between font-bold text-[#064E3B] dark:text-emerald-300">
                      <span>#{l.lesson_number}. {l.title}</span>
                      <AttributionBadge tag={l.attribution} />
                    </div>
                    <p className="mt-1 text-slate-700 dark:text-slate-200">{l.lesson}</p>
                    <p className="mt-1 text-[11px] font-semibold text-amber-700 dark:text-amber-300">Áp dụng: {l.how_to_apply}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-2">
                <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Các mô hình tư duy</h3>
                {knowledge.mental_models.map((m, i) => (
                  <div key={i} className="rounded-xl bg-[#FAF8F5] p-3 dark:bg-slate-800">
                    <div className="flex items-center justify-between font-bold">{m.name} <AttributionBadge tag={m.attribution} /></div>
                    <p className="mt-1">{m.explanation}</p>
                    <p className="mt-1 text-[11px] text-emerald-700 dark:text-emerald-300">Khi dùng: {m.when_to_use}</p>
                  </div>
                ))}
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Những điều ít người nhận ra & Phản biện</h3>
                {knowledge.hidden_insights.map((h, i) => (
                  <div key={i} className="rounded-xl bg-[#FDE68A]/25 p-3 dark:bg-amber-950/30">
                    <div className="flex items-center justify-between font-bold">{h.title} <AttributionBadge tag={h.attribution} /></div>
                    <p className="mt-1">{h.insight}</p>
                  </div>
                ))}
                <div className="rounded-xl border border-rose-200 p-3 dark:border-rose-900/40">
                  <div className="font-bold text-rose-700 dark:text-rose-300">Phân tích phản biện</div>
                  <p className="mt-1">{knowledge.critical_analysis.counterpoint}</p>
                  <p className="mt-1 font-semibold">{knowledge.critical_analysis.verdict}</p>
                </div>
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-2">
                <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">5 Câu lệnh khai thác tri thức</h3>
                {knowledge.five_exploration_prompts.map((pr, i) => (
                  <div key={i} className="rounded-xl bg-[#FAF8F5] p-3 dark:bg-slate-800">
                    <div className="font-bold">{pr.title}</div>
                    <p className="mt-1 italic text-slate-700 dark:text-slate-300">"{pr.prompt_or_question}"</p>
                  </div>
                ))}
              </div>
              <div className="space-y-2">
                <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">5 Câu hỏi tư duy ngược (Inversion)</h3>
                {knowledge.five_inversion_questions.map((iq, i) => (
                  <div key={i} className="rounded-xl bg-[#FAF8F5] p-3 dark:bg-slate-800">
                    <div className="font-bold">{iq.title}</div>
                    <p className="mt-1 text-slate-700 dark:text-slate-300">{iq.prompt_or_question}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {activeTab === 'mindmap' && knowledge && <MindmapView mindmap={knowledge.mindmap} />}

        {activeTab === 'audiobook' && (
          <div className="space-y-5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-base font-bold text-[#064E3B] dark:text-emerald-300">Studio Sách Nói & Podcast (Hoài My Neural)</h3>
                <p className="text-slate-500">Giọng cố định: vi-VN-HoaiMyNeural (-8%, -3Hz) · Chuẩn hóa -16 LUFS · Streaming Proxy bảo mật HTTP 206</p>
              </div>
              <button
                onClick={handlePreview30s}
                disabled={!!busyMsg}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#FDE68A] px-3.5 py-2 font-bold text-amber-950 hover:bg-amber-300"
              >
                <Volume2 className="h-4 w-4" /> Nghe thử 30s Hoài My
              </button>
            </div>

            {previewUrl && (
              <div className="rounded-2xl border border-emerald-500/40 bg-emerald-50 p-3 dark:bg-emerald-950/40">
                <div className="mb-1.5 font-bold text-[#064E3B] dark:text-emerald-300">Đoạn nghe thử 30 giây (-16 LUFS):</div>
                <audio controls autoPlay src={previewUrl} className="w-full" />
              </div>
            )}

            {/* 4 Podcast Modes Selector */}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {[
                { id: '5_min', label: '5 phút Tinh hoa' },
                { id: '15_min', label: '15 phút Tiêu chuẩn' },
                { id: '20_min', label: '20 phút Phân tích (Mặc định)' },
                { id: '45_min', label: '45 phút Chuyên sâu' },
              ].map((m) => (
                <div
                  key={m.id}
                  onClick={() => setSelectedMode(m.id)}
                  className={`cursor-pointer rounded-2xl border p-3.5 transition ${
                    selectedMode === m.id
                      ? 'border-[#064E3B] bg-emerald-50 dark:border-emerald-400 dark:bg-emerald-950/60'
                      : 'border-emerald-900/10 bg-[#FAF8F5] dark:border-slate-700 dark:bg-slate-800'
                  }`}
                >
                  <div className="font-bold text-[#064E3B] dark:text-emerald-200">{m.label}</div>
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      handleGeneratePodcast(m.id)
                    }}
                    className="mt-2.5 w-full rounded-lg bg-[#064E3B] py-1.5 text-[11px] font-bold text-white hover:bg-emerald-800"
                  >
                    Tạo Podcast {m.id.replace('_', ' ')}
                  </button>
                </div>
              ))}
            </div>

            {/* Available Podcasts & Chapters */}
            <div className="space-y-2.5">
              <h4 className="font-bold text-sm text-[#064E3B] dark:text-emerald-300">Danh sách Audio hiện có ({podcasts.length})</h4>
              {podcasts.map((pod) => (
                <div
                  key={pod.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-900/10 bg-[#FAF8F5] p-3.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <div>
                    <div className="font-bold text-slate-900 dark:text-white">{pod.title}</div>
                    <div className="mt-0.5 text-[11px] text-slate-500">
                      Chế độ: {pod.mode} · Giọng: {pod.voice} · Thời lượng: {Math.round(pod.duration_sec)}s · {pod.loudness_lufs ? `${pod.loudness_lufs} LUFS` : pod.tts_engine}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {pod.has_audio ? (
                      <button
                        onClick={() => onPlayPodcast(pod, book.title, book.id)}
                        className="inline-flex items-center gap-1 rounded-xl bg-[#064E3B] px-3 py-1.5 font-bold text-white hover:bg-emerald-800"
                      >
                        <Headphones className="h-3.5 w-3.5" /> Phát Audio
                      </button>
                    ) : (
                      <span className="rounded-lg bg-amber-100 px-2.5 py-1 font-semibold text-amber-900">{pod.status}</span>
                    )}
                  </div>
                </div>
              ))}
            </div>

            {/* Reading vs TTS Normalized Script Dual Preview */}
            {podcasts[0] && (
              <div className="rounded-2xl border border-emerald-900/10 p-4 dark:border-slate-700">
                <div className="mb-2 flex items-center justify-between">
                  <span className="font-bold">Kiểm tra song song 2 phiên bản kịch bản</span>
                  <div className="space-x-1">
                    <button
                      onClick={() => setScriptViewMode('reading')}
                      className={`rounded-lg px-2.5 py-1 font-semibold ${scriptViewMode === 'reading' ? 'bg-[#064E3B] text-white' : 'bg-slate-100 dark:bg-slate-800'}`}
                    >
                      reading_script
                    </button>
                    <button
                      onClick={() => setScriptViewMode('tts')}
                      className={`rounded-lg px-2.5 py-1 font-semibold ${scriptViewMode === 'tts' ? 'bg-[#064E3B] text-white' : 'bg-slate-100 dark:bg-slate-800'}`}
                    >
                      tts_normalized_script
                    </button>
                  </div>
                </div>
                <pre className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-xl bg-[#FAF8F5] p-3 font-sans text-xs leading-relaxed dark:bg-slate-800">
                  {scriptViewMode === 'reading' ? podcasts[0].reading_script : podcasts[0].tts_normalized_script}
                </pre>
              </div>
            )}
          </div>
        )}

        {activeTab === 'plan' && knowledge && (
          <div className="space-y-6 text-xs">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-2.5">
                <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Ứng dụng trong Công việc</h3>
                {knowledge.work_applications.map((w, i) => (
                  <div key={i} className="rounded-xl bg-[#FAF8F5] p-3.5 dark:bg-slate-800">
                    <div className="flex items-center justify-between font-bold">{w.context} <AttributionBadge tag={w.attribution} /></div>
                    <p className="mt-1 text-slate-600 dark:text-slate-300">Tình huống: {w.scenario}</p>
                    <p className="mt-1 font-semibold text-emerald-800 dark:text-emerald-300">Hành động: {w.action_step}</p>
                  </div>
                ))}
              </div>
              <div className="space-y-2.5">
                <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Ứng dụng trong Cuộc sống</h3>
                {knowledge.life_applications.map((lf, i) => (
                  <div key={i} className="rounded-xl bg-[#FAF8F5] p-3.5 dark:bg-slate-800">
                    <div className="flex items-center justify-between font-bold">{lf.context} <AttributionBadge tag={lf.attribution} /></div>
                    <p className="mt-1 text-slate-600 dark:text-slate-300">Tình huống: {lf.scenario}</p>
                    <p className="mt-1 font-semibold text-emerald-800 dark:text-emerald-300">Hành động: {lf.action_step}</p>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Checklist Thực hành 21 Ngày</h3>
                <span className="rounded-full bg-[#FDE68A] px-3 py-1 font-bold text-amber-950">
                  Tiến độ: {checklistDoneCount} / 21 ngày
                </span>
              </div>
              <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                {knowledge.plan_21_days.map((d) => {
                  const checked = !!checklist21[`day_${d.day}`]
                  return (
                    <button
                      key={d.day}
                      onClick={() => toggleDayCheck(d.day)}
                      className={`rounded-2xl border p-3 text-left transition ${
                        checked
                          ? 'border-emerald-500 bg-emerald-50/80 dark:bg-emerald-950/60'
                          : 'border-emerald-900/10 bg-[#FAF8F5] dark:border-slate-700 dark:bg-slate-800'
                      }`}
                    >
                      <div className="flex items-center justify-between font-bold text-[#064E3B] dark:text-emerald-300">
                        <span>{d.title}</span>
                        {checked ? <CheckSquare className="h-4 w-4 text-emerald-600" /> : <Square className="h-4 w-4 text-slate-400" />}
                      </div>
                      <div className="mt-0.5 text-[10px] text-amber-700 dark:text-amber-300">{d.phase} · {d.estimated_minutes} phút</div>
                      <p className="mt-1.5 text-slate-700 dark:text-slate-200">{d.micro_action}</p>
                    </button>
                  )
                })}
              </div>
            </div>
          </div>
        )}

        {activeTab === 'notes' && (
          <div className="space-y-5 text-xs">
            <form onSubmit={handleAddNote} className="space-y-3 rounded-2xl bg-[#FAF8F5] p-4 dark:bg-slate-800">
              <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Thêm ghi chú học tập mới</h3>
              <div className="grid gap-2.5 sm:grid-cols-2">
                <input
                  value={noteTitle}
                  onChange={(e) => setNoteTitle(e.target.value)}
                  placeholder="Tiêu đề ghi chú..."
                  className="rounded-xl border border-emerald-900/15 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-900"
                />
                <input
                  value={notePage}
                  onChange={(e) => setNotePage(e.target.value)}
                  placeholder="Chương / Trang tham chiếu..."
                  className="rounded-xl border border-emerald-900/15 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-900"
                />
              </div>
              <input
                value={noteQuote}
                onChange={(e) => setNoteQuote(e.target.value)}
                placeholder="Trích dẫn ấn tượng (tùy chọn)..."
                className="w-full rounded-xl border border-emerald-900/15 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-900"
              />
              <textarea
                value={noteContent}
                onChange={(e) => setNoteContent(e.target.value)}
                rows={3}
                placeholder="Đúc kết hoặc hành động bạn muốn áp dụng..."
                className="w-full rounded-xl border border-emerald-900/15 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-900"
              />
              <button
                type="submit"
                className="rounded-xl bg-[#064E3B] px-4 py-2 font-bold text-white hover:bg-emerald-800"
              >
                Lưu ghi chú
              </button>
            </form>

            <div className="space-y-2.5">
              {notes.map((n) => (
                <div key={n.id} className="rounded-2xl border border-emerald-900/10 p-4 dark:border-slate-700">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-sm text-[#064E3B] dark:text-emerald-300">
                      {n.note_title || 'Ghi chú'} {n.page_ref && <span className="text-xs font-normal text-slate-500">({n.page_ref})</span>}
                    </span>
                    <button
                      onClick={async () => {
                        await deleteNote(book.id, n.id)
                        onReload()
                      }}
                      className="rounded-lg p-1 text-rose-600 hover:bg-rose-50"
                      title="Xóa ghi chú"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                  {n.highlight_quote && <p className="mt-1 italic text-amber-700 dark:text-amber-300">"{n.highlight_quote}"</p>}
                  <p className="mt-1.5 text-slate-700 dark:text-slate-200">{n.content}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
