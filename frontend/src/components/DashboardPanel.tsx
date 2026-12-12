import { useState } from 'react'
import { AlertTriangle, BookOpen, CheckCircle2, Clock, Cpu, DollarSign, Headphones, Pause, Play, RefreshCw, TrendingUp } from 'lucide-react'
import type { DashboardResponse, JobRow } from '../types'
import { pauseJob, resumeJob, retryJob } from '../api'

function formatDuration(sec: number): string {
  const s = Math.max(0, Math.floor(sec))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const r = s % 60
  return h > 0 ? `${h}g ${String(m).padStart(2, '0')}p` : `${m}p ${String(r).padStart(2, '0')}s`
}

interface Props {
  dashboard: DashboardResponse | null
  jobs: JobRow[]
  onRefresh: () => void
  onSelectBook: (bookId: string) => void
}

export function DashboardPanel({ dashboard, jobs, onRefresh, onSelectBook }: Props) {
  const [busyJobId, setBusyJobId] = useState<string | null>(null)
  if (!dashboard) return null

  const { kpis, cost_guard, status_breakdown } = dashboard

  const cards = [
    { label: 'Tổng số sách', value: String(kpis.total_books), icon: BookOpen, accent: 'text-emerald-700 dark:text-emerald-300', bg: 'bg-emerald-50 dark:bg-emerald-950/60' },
    { label: 'Số sách đã đọc', value: String(kpis.books_read), icon: CheckCircle2, accent: 'text-emerald-700 dark:text-emerald-300', bg: 'bg-emerald-50 dark:bg-emerald-950/60' },
    { label: 'Số sách đang xử lý', value: String(kpis.books_processing), icon: Cpu, accent: 'text-amber-600 dark:text-amber-300', bg: 'bg-amber-50 dark:bg-amber-950/50' },
    { label: 'Số sách bị lỗi', value: String(kpis.books_failed), icon: AlertTriangle, accent: 'text-rose-600 dark:text-rose-400', bg: 'bg-rose-50 dark:bg-rose-950/40' },
    { label: 'Số sách nói MP3', value: String(kpis.audiobooks_ready), icon: Headphones, accent: 'text-emerald-800 dark:text-emerald-200', bg: 'bg-[#FDE68A]/40 dark:bg-amber-900/30' },
    { label: 'Tổng thời lượng audio', value: formatDuration(kpis.total_audio_duration_sec), icon: Clock, accent: 'text-emerald-700 dark:text-emerald-300', bg: 'bg-emerald-50 dark:bg-emerald-950/60' },
    { label: 'Chi phí API ước tính', value: `$${kpis.estimated_api_cost_usd.toFixed(4)}`, icon: DollarSign, accent: 'text-amber-700 dark:text-amber-300', bg: 'bg-amber-50 dark:bg-amber-950/40' },
    { label: 'Tiến độ xử lý thực tế', value: `${kpis.overall_progress_pct}%`, icon: TrendingUp, accent: 'text-emerald-800 dark:text-emerald-200', bg: 'bg-emerald-50 dark:bg-emerald-950/60' },
  ]

  async function handleAction(fn: (id: string) => Promise<unknown>, jobId: string) {
    setBusyJobId(jobId)
    try {
      await fn(jobId)
      onRefresh()
    } finally {
      setBusyJobId(null)
    }
  }

  return (
    <section className="space-y-6">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {cards.map((c) => {
          const Icon = c.icon
          return (
            <div
              key={c.label}
              className="rounded-2xl border border-emerald-900/10 bg-white/90 p-4 shadow-sm transition hover:shadow-md dark:border-emerald-800/40 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-600 dark:text-slate-400">{c.label}</span>
                <span className={`rounded-xl p-2 ${c.bg} ${c.accent}`}>
                  <Icon className="h-4 w-4" />
                </span>
              </div>
              <p className={`mt-2 text-2xl font-bold ${c.accent}`}>{c.value}</p>
            </div>
          )
        })}
      </div>

      {/* Cost Guard & 14-State Summary */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-emerald-900/10 bg-white p-5 shadow-sm dark:border-emerald-800/40 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Cost Guard & Hạn mức ngân sách</h3>
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${cost_guard.budget_ok ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200' : 'bg-rose-100 text-rose-700'}`}>
              {cost_guard.budget_ok ? 'An toàn ngân sách' : 'Chạm trần hạn mức'}
            </span>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl bg-[#FAF8F5] p-3 dark:bg-slate-800">
              <div className="text-slate-500 dark:text-slate-400">Hôm nay</div>
              <div className="mt-1 text-base font-bold text-slate-900 dark:text-white">
                ${cost_guard.daily.cost_usd.toFixed(4)} / ${cost_guard.limits.daily_limit_usd.toFixed(2)}
              </div>
              <div className="mt-1 text-[11px] text-slate-500">
                Tokens: {cost_guard.daily.input_tokens + cost_guard.daily.output_tokens} · OCR: {cost_guard.daily.ocr_pages} tr
              </div>
            </div>
            <div className="rounded-xl bg-[#FAF8F5] p-3 dark:bg-slate-800">
              <div className="text-slate-500 dark:text-slate-400">Tháng này</div>
              <div className="mt-1 text-base font-bold text-slate-900 dark:text-white">
                ${cost_guard.monthly.cost_usd.toFixed(4)} / ${cost_guard.limits.monthly_limit_usd.toFixed(2)}
              </div>
              <div className="mt-1 text-[11px] text-slate-500">
                API Calls: {cost_guard.monthly.api_calls} · OCR: {cost_guard.monthly.ocr_pages} tr
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-emerald-900/10 bg-white p-5 shadow-sm dark:border-emerald-800/40 dark:bg-slate-900">
          <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Phân bổ 14 Trạng thái Pipeline</h3>
          <div className="mt-3 flex flex-wrap gap-2">
            {Object.entries(status_breakdown).map(([st, cnt]) => (
              <span
                key={st}
                className="inline-flex items-center gap-1.5 rounded-full border border-emerald-900/15 bg-[#FAF8F5] px-3 py-1 text-xs font-medium dark:border-slate-700 dark:bg-slate-800"
              >
                <span className="font-semibold text-[#064E3B] dark:text-emerald-300">{st}</span>
                <span className="rounded-full bg-[#FDE68A] px-1.5 py-0.2 text-[11px] font-bold text-amber-950">{cnt}</span>
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Queue Monitor */}
      <div className="rounded-2xl border border-emerald-900/10 bg-white p-5 shadow-sm dark:border-emerald-800/40 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Hàng đợi xử lý & Checkpoint</h3>
          <button
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-700/20 px-3 py-1.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-50 dark:text-emerald-300 dark:hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Làm mới
          </button>
        </div>
        {jobs.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500">Chưa có job hàng đợi nào được tạo trong phiên này. Bạn có thể bấm "Xử lý Pipeline" trên từng cuốn sách.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-700">
                <tr>
                  <th className="py-2 pr-3">Sách</th>
                  <th className="py-2 pr-3">Trạng thái</th>
                  <th className="py-2 pr-3">Giai đoạn</th>
                  <th className="py-2 pr-3">Retry</th>
                  <th className="py-2 text-right">Điều khiển</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {jobs.map((j) => (
                  <tr key={j.id}>
                    <td className="py-2.5 pr-3 font-medium">
                      <button onClick={() => onSelectBook(j.book_id)} className="text-left hover:text-emerald-700 hover:underline">
                        {j.book_title}
                      </button>
                      {j.error_message && <div className="text-[11px] text-rose-600">{j.error_message}</div>}
                    </td>
                    <td className="py-2.5 pr-3">
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-900 dark:bg-emerald-900/50 dark:text-emerald-200">
                        {j.paused ? 'PAUSED' : j.status}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-slate-600 dark:text-slate-400">{j.current_stage}</td>
                    <td className="py-2.5 pr-3">{j.retry_count}</td>
                    <td className="py-2.5 text-right space-x-1">
                      {!j.paused ? (
                        <button
                          disabled={busyJobId === j.id}
                          onClick={() => handleAction(pauseJob, j.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-amber-100 px-2 py-1 text-[11px] font-semibold text-amber-900 hover:bg-amber-200"
                        >
                          <Pause className="h-3 w-3" /> Tạm dừng
                        </button>
                      ) : (
                        <button
                          disabled={busyJobId === j.id}
                          onClick={() => handleAction(resumeJob, j.id)}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-100 px-2 py-1 text-[11px] font-semibold text-emerald-900 hover:bg-emerald-200"
                        >
                          <Play className="h-3 w-3" /> Tiếp tục
                        </button>
                      )}
                      <button
                        disabled={busyJobId === j.id}
                        onClick={() => handleAction(retryJob, j.id)}
                        className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2 py-1 text-[11px] font-semibold text-slate-800 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200"
                      >
                        <RefreshCw className="h-3 w-3" /> Chạy lại
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  )
}
