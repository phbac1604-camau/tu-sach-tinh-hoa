import type { BookDetailResponse, DashboardResponse, JobRow } from './types'

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!res.ok) {
    const errText = await res.text()
    throw new Error(errText || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export function initSession(): Promise<{ authenticated: boolean }> {
  return apiJson('/api/settings/session', { method: 'POST' })
}

export function fetchDashboard(): Promise<DashboardResponse> {
  return apiJson('/api/dashboard/kpis')
}

export function fetchBooks(params: {
  q?: string
  category?: string
  status?: string
  has_audio?: string
  page?: number
  page_size?: number
}) {
  const qs = new URLSearchParams()
  if (params.q) qs.set('q', params.q)
  if (params.category) qs.set('category', params.category)
  if (params.status) qs.set('status', params.status)
  if (params.has_audio === 'true') qs.set('has_audio', 'true')
  if (params.has_audio === 'false') qs.set('has_audio', 'false')
  qs.set('page', String(params.page || 1))
  qs.set('page_size', String(params.page_size || 24))
  return apiJson<{ total: number; page: number; page_size: number; items: import('./types').BookCardItem[] }>(
    `/api/books?${qs.toString()}`
  )
}

export function fetchBookDetail(bookId: string): Promise<BookDetailResponse> {
  return apiJson(`/api/books/${encodeURIComponent(bookId)}`)
}

export function processBookPipeline(bookId: string, mode = '20_min') {
  return apiJson<{ job_id: string; status: string }>(`/api/books/${encodeURIComponent(bookId)}/process`, {
    method: 'POST',
    body: JSON.stringify({ mode, run_async: true }),
  })
}

export function generatePodcast(bookId: string, mode: string, chapterIndex?: number | null) {
  return apiJson<{
    podcast_id: string
    stream_url?: string | null
    status: string
    duration_sec: number
  }>(`/api/books/${encodeURIComponent(bookId)}/podcasts/generate`, {
    method: 'POST',
    body: JSON.stringify({ mode, chapter_index: chapterIndex || null, synthesize_audio: true }),
  })
}

export function previewPodcast30s(bookId: string, mode = '20_min') {
  return apiJson<{ podcast_id: string; preview_url: string; duration_sec: number; voice: string }>(
    `/api/books/${encodeURIComponent(bookId)}/podcasts/preview?mode=${encodeURIComponent(mode)}`,
    { method: 'POST' }
  )
}

export function createNote(
  bookId: string,
  payload: { note_title: string; content: string; highlight_quote: string; page_ref: string }
) {
  return apiJson(`/api/books/${encodeURIComponent(bookId)}/notes`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function deleteNote(bookId: string, noteId: string) {
  return apiJson(`/api/books/${encodeURIComponent(bookId)}/notes/${encodeURIComponent(noteId)}`, {
    method: 'DELETE',
  })
}

export function saveLearningProgress(
  bookId: string,
  payload: {
    podcast_id?: string | null
    last_chapter_index?: number
    position_sec?: number
    duration_sec?: number
    playback_speed?: number
    status?: string
    checklist_21?: Record<string, boolean>
  }
) {
  return apiJson(`/api/books/${encodeURIComponent(bookId)}/progress`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  })
}

export function fetchJobs(): Promise<JobRow[]> {
  return apiJson('/api/jobs?limit=50')
}

export function pauseJob(jobId: string) {
  return apiJson(`/api/jobs/${encodeURIComponent(jobId)}/pause`, { method: 'POST' })
}

export function resumeJob(jobId: string) {
  return apiJson(`/api/jobs/${encodeURIComponent(jobId)}/resume?run_now=true`, { method: 'POST' })
}

export function retryJob(jobId: string) {
  return apiJson(`/api/jobs/${encodeURIComponent(jobId)}/retry?run_now=true`, { method: 'POST' })
}
