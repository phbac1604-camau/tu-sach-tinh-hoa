import { useCallback, useEffect, useState } from 'react'
import { BarChart3, BookMarked, Headphones, Moon, Search, Sun } from 'lucide-react'
import { fetchBookDetail, fetchBooks, fetchDashboard, fetchJobs, initSession } from './api'
import type { BookCardItem, BookDetailResponse, DashboardResponse, JobRow, PodcastItem } from './types'
import { DashboardPanel } from './components/DashboardPanel'
import { BookDetailView } from './components/BookDetailView'
import { StickyAudioPlayer } from './components/StickyAudioPlayer'

const ALL_STATES = [
  'DISCOVERED', 'QUEUED', 'DOWNLOADING', 'OCR_PROCESSING', 'ANALYZING', 'SUMMARIZING',
  'VERIFYING', 'SCRIPT_WRITING', 'TTS_PROCESSING', 'AUDIO_MERGING', 'UPLOADING', 'COMPLETED', 'PARTIAL', 'FAILED',
]

export default function App() {
  const [darkMode, setDarkMode] = useState<boolean>(() => localStorage.getItem('ts_theme') === 'dark')
  const [view, setView] = useState<'library' | 'dashboard'>('library')
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null)
  const [jobs, setJobs] = useState<JobRow[]>([])
  const [books, setBooks] = useState<BookCardItem[]>([])
  const [totalBooks, setTotalBooks] = useState(0)
  const [page, setPage] = useState(1)
  const [searchQ, setSearchQ] = useState('')
  const [category, setCategory] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [audioFilter, setAudioFilter] = useState('')
  const [selectedBook, setSelectedBook] = useState<BookDetailResponse | null>(null)
  const [activeAudio, setActiveAudio] = useState<{ podcast: PodcastItem; bookTitle: string; bookId: string; startPos: number } | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode)
    localStorage.setItem('ts_theme', darkMode ? 'dark' : 'light')
  }, [darkMode])

  const loadCore = useCallback(async () => {
    setLoading(true)
    try {
      await initSession().catch(() => undefined)
      const [dashRes, booksRes, jobsRes] = await Promise.all([
        fetchDashboard(),
        fetchBooks({ q: searchQ, category, status: statusFilter, has_audio: audioFilter, page, page_size: 24 }),
        fetchJobs(),
      ])
      setDashboard(dashRes)
      setBooks(booksRes.items)
      setTotalBooks(booksRes.total)
      setJobs(jobsRes)
    } finally {
      setLoading(false)
    }
  }, [searchQ, category, statusFilter, audioFilter, page])

  useEffect(() => {
    loadCore()
  }, [loadCore])

  async function openBook(bookId: string) {
    const det = await fetchBookDetail(bookId)
    setSelectedBook(det)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <div className="min-h-screen bg-[#FAF8F5] text-slate-900 transition-colors dark:bg-slate-950 dark:text-slate-100">
      {/* Top Navbar */}
      <header className="sticky top-0 z-40 border-b border-emerald-900/10 bg-[#064E3B] text-[#FAF8F5] shadow-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5 cursor-pointer" onClick={() => { setSelectedBook(null); setView('library') }}>
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#FDE68A] font-black text-[#064E3B]">TS</span>
            <div>
              <div className="text-sm font-extrabold tracking-tight text-[#FAF8F5]">Tủ Sách Tinh Hoa — Phạm Hoàng</div>
              <div className="text-[11px] text-emerald-200">Kho Tri Thức & Sách Nói Neural AI</div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => { setSelectedBook(null); setView('library') }}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-bold ${view === 'library' && !selectedBook ? 'bg-[#FDE68A] text-[#064E3B]' : 'bg-emerald-900/60 hover:bg-emerald-800'}`}
            >
              <BookMarked className="h-3.5 w-3.5" /> Thư viện ({dashboard?.kpis.total_books ?? '...'})
            </button>
            <button
              onClick={() => { setSelectedBook(null); setView('dashboard') }}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-bold ${view === 'dashboard' && !selectedBook ? 'bg-[#FDE68A] text-[#064E3B]' : 'bg-emerald-900/60 hover:bg-emerald-800'}`}
            >
              <BarChart3 className="h-3.5 w-3.5" /> Dashboard & Hàng đợi
            </button>
            <button
              onClick={() => setDarkMode((d) => !d)}
              className="rounded-xl bg-emerald-900/70 p-2 text-[#FDE68A] hover:bg-emerald-800"
              title="Chuyển Sáng / Tối"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 pb-28">
        {selectedBook ? (
          <BookDetailView
            detail={selectedBook}
            onBack={() => setSelectedBook(null)}
            onReload={() => openBook(selectedBook.book.id)}
            onPlayPodcast={(pod, title, bId) =>
              setActiveAudio({
                podcast: pod,
                bookTitle: title,
                bookId: bId,
                startPos: selectedBook.learning_progress?.podcast_id === pod.id ? selectedBook.learning_progress.position_sec : 0,
              })
            }
          />
        ) : view === 'dashboard' ? (
          <DashboardPanel dashboard={dashboard} jobs={jobs} onRefresh={loadCore} onSelectBook={openBook} />
        ) : (
          <div className="space-y-6">
            {/* Compact KPI Strip */}
            <DashboardPanel dashboard={dashboard} jobs={[]} onRefresh={loadCore} onSelectBook={openBook} />

            {/* Multi-dimensional Search & Filter Bar */}
            <div className="rounded-3xl border border-emerald-900/10 bg-white p-4 shadow-sm dark:border-emerald-800/40 dark:bg-slate-900">
              <div className="grid gap-3 md:grid-cols-4">
                <div className="relative md:col-span-2">
                  <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                  <input
                    value={searchQ}
                    onChange={(e) => { setSearchQ(e.target.value); setPage(1) }}
                    placeholder="Tìm tên sách, tác giả, từ khóa (hỗ trợ không dấu)..."
                    className="w-full rounded-xl border border-emerald-900/15 bg-[#FAF8F5] py-2 pl-9 pr-3 text-xs outline-none focus:border-emerald-600 dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
                <select
                  value={category}
                  onChange={(e) => { setCategory(e.target.value); setPage(1) }}
                  className="rounded-xl border border-emerald-900/15 bg-[#FAF8F5] px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="">Tất cả 6 chủ đề</option>
                  {(dashboard?.categories || []).map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <select
                    value={statusFilter}
                    onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}
                    className="rounded-xl border border-emerald-900/15 bg-[#FAF8F5] px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Mọi trạng thái</option>
                    {ALL_STATES.map((st) => <option key={st} value={st}>{st}</option>)}
                  </select>
                  <select
                    value={audioFilter}
                    onChange={(e) => { setAudioFilter(e.target.value); setPage(1) }}
                    className="rounded-xl border border-emerald-900/15 bg-[#FAF8F5] px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Tất cả Sách</option>
                    <option value="true">Đã có MP3</option>
                    <option value="false">Chưa có MP3</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Book Grid */}
            {loading ? (
              <div className="py-16 text-center text-sm font-medium text-emerald-800">Đang tải thư viện thông minh...</div>
            ) : (
              <>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  {books.map((b) => (
                    <div
                      key={b.id}
                      onClick={() => openBook(b.id)}
                      className="group cursor-pointer overflow-hidden rounded-3xl border border-emerald-900/10 bg-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-lg dark:border-emerald-800/40 dark:bg-slate-900"
                    >
                      <div className="relative h-52 overflow-hidden bg-[#064E3B]">
                        <img src={b.cover_url} alt={b.title} className="h-full w-full object-cover transition group-hover:scale-105" loading="lazy" />
                        <span className="absolute left-3 top-3 rounded-full bg-slate-950/75 px-2.5 py-0.5 text-[10px] font-bold text-[#FDE68A]">
                          {b.status}
                        </span>
                        {b.podcasts_count > 0 && (
                          <span className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full bg-[#10B981] px-2.5 py-0.5 text-[10px] font-bold text-slate-950">
                            <Headphones className="h-3 w-3" /> {b.podcasts_count} Audio
                          </span>
                        )}
                      </div>
                      <div className="p-4 space-y-1.5">
                        <div className="text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">{b.category}</div>
                        <h3 className="line-clamp-2 text-sm font-bold text-slate-900 dark:text-white">{b.title}</h3>
                        <p className="truncate text-xs text-slate-500">{b.author}</p>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Pagination */}
                <div className="flex items-center justify-between text-xs">
                  <span>Hiển thị {books.length} / {totalBooks} cuốn sách</span>
                  <div className="space-x-2">
                    <button
                      disabled={page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                      className="rounded-xl border border-emerald-900/15 bg-white px-3 py-1.5 font-semibold disabled:opacity-40 dark:bg-slate-900"
                    >
                      Trang trước
                    </button>
                    <span className="font-bold">Trang {page}</span>
                    <button
                      disabled={page * 24 >= totalBooks}
                      onClick={() => setPage((p) => p + 1)}
                      className="rounded-xl border border-emerald-900/15 bg-white px-3 py-1.5 font-semibold disabled:opacity-40 dark:bg-slate-900"
                    >
                      Trang sau
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </main>

      {activeAudio && (
        <StickyAudioPlayer
          podcast={activeAudio.podcast}
          bookTitle={activeAudio.bookTitle}
          bookId={activeAudio.bookId}
          initialPosition={activeAudio.startPos}
          onClose={() => setActiveAudio(null)}
        />
      )}
    </div>
  )
}
