import { useEffect, useRef, useState } from 'react'
import { Download, Pause, Play, RotateCcw, RotateCw, Timer, X } from 'lucide-react'
import type { PodcastItem } from '../types'
import { saveLearningProgress } from '../api'

function fmt(sec: number): string {
  const s = Math.max(0, Math.floor(sec || 0))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const r = s % 60
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}` : `${m}:${String(r).padStart(2, '0')}`
}

interface Props {
  podcast: PodcastItem | null
  bookTitle: string
  bookId: string
  initialPosition?: number
  onClose: () => void
}

export function StickyAudioPlayer({ podcast, bookTitle, bookId, initialPosition = 0, onClose }: Props) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(initialPosition)
  const [duration, setDuration] = useState(podcast?.duration_sec || 0)
  const [speed, setSpeed] = useState(1.0)
  const [sleepMinutes, setSleepMinutes] = useState<number>(0)
  const [sleepEndAtEpisode, setSleepEndAtEpisode] = useState(false)
  const lastSavedRef = useRef(0)

  useEffect(() => {
    const el = audioRef.current
    if (!el || !podcast?.stream_url) return
    el.src = podcast.stream_url
    el.playbackRate = speed
    el.currentTime = initialPosition || 0
    el.play().then(() => setPlaying(true)).catch(() => setPlaying(false))
  }, [podcast?.id])

  useEffect(() => {
    if (!sleepMinutes) return
    const timerId = window.setTimeout(() => {
      if (audioRef.current) {
        audioRef.current.pause()
        setPlaying(false)
      }
      setSleepMinutes(0)
    }, sleepMinutes * 60_000)
    return () => window.clearTimeout(timerId)
  }, [sleepMinutes])

  if (!podcast) return null

  function persistProgress(pos: number, statusOverride?: string) {
    if (!podcast) return
    saveLearningProgress(bookId, {
      podcast_id: podcast.id,
      last_chapter_index: podcast.chapter_index || 1,
      position_sec: Math.round(pos),
      duration_sec: Math.round(duration || podcast.duration_sec),
      playback_speed: speed,
      status: statusOverride,
    }).catch(() => undefined)
  }

  function togglePlay() {
    const el = audioRef.current
    if (!el) return
    if (el.paused) {
      el.play().then(() => setPlaying(true)).catch(() => undefined)
    } else {
      el.pause()
      setPlaying(false)
      persistProgress(el.currentTime, 'listening')
    }
  }

  function seekBy(delta: number) {
    const el = audioRef.current
    if (!el) return
    el.currentTime = Math.max(0, Math.min(el.duration || duration, el.currentTime + delta))
    setCurrentTime(el.currentTime)
  }

  function handleSpeedChange(nextSpeed: number) {
    setSpeed(nextSpeed)
    if (audioRef.current) audioRef.current.playbackRate = nextSpeed
  }

  return (
    <div className="fixed inset-x-0 bottom-0 z-50 border-t border-emerald-500/30 bg-[#064E3B] px-4 py-3 text-[#FAF8F5] shadow-2xl">
      <audio
        ref={audioRef}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || podcast.duration_sec)}
        onTimeUpdate={(e) => {
          const cur = e.currentTarget.currentTime
          setCurrentTime(cur)
          if (Math.abs(cur - lastSavedRef.current) >= 8) {
            lastSavedRef.current = cur
            persistProgress(cur, 'listening')
          }
        }}
        onEnded={() => {
          setPlaying(false)
          if (sleepEndAtEpisode) setSleepEndAtEpisode(false)
          persistProgress(duration, 'completed')
        }}
      />

      <div className="mx-auto flex max-w-6xl flex-col gap-2 md:flex-row md:items-center md:justify-between">
        <div className="flex items-center justify-between gap-3 md:w-1/3">
          <div className="min-w-0">
            <div className="truncate text-xs font-bold text-[#FDE68A]">{podcast.title}</div>
            <div className="truncate text-[11px] text-emerald-100/80">
              {bookTitle} · {podcast.voice}
            </div>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 hover:bg-emerald-800 md:hidden" title="Đóng trình phát">
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Center controls */}
        <div className="flex flex-1 flex-col items-center gap-1.5">
          <div className="flex items-center gap-3">
            <button onClick={() => seekBy(-15)} className="inline-flex items-center gap-0.5 rounded-lg px-2 py-1 text-xs hover:bg-emerald-800" title="Tua lùi 15 giây">
              <RotateCcw className="h-4 w-4" /> 15s
            </button>
            <button
              onClick={togglePlay}
              className="flex h-10 w-10 items-center justify-center rounded-full bg-[#FDE68A] text-[#064E3B] shadow hover:bg-amber-300"
              title={playing ? 'Tạm dừng' : 'Phát'}
            >
              {playing ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5 ml-0.5" />}
            </button>
            <button onClick={() => seekBy(15)} className="inline-flex items-center gap-0.5 rounded-lg px-2 py-1 text-xs hover:bg-emerald-800" title="Tua tới 15 giây">
              15s <RotateCw className="h-4 w-4" />
            </button>
          </div>
          <div className="flex w-full max-w-md items-center gap-2 text-[11px]">
            <span className="w-11 text-right font-mono">{fmt(currentTime)}</span>
            <input
              type="range"
              min={0}
              max={Math.max(1, duration)}
              value={Math.min(currentTime, duration || 1)}
              onChange={(e) => {
                const v = Number(e.target.value)
                if (audioRef.current) audioRef.current.currentTime = v
                setCurrentTime(v)
              }}
              className="h-1.5 flex-1 accent-[#F59E0B]"
            />
            <span className="w-11 font-mono">{fmt(duration)}</span>
          </div>
        </div>

        {/* Speed, Sleep Timer, Download */}
        <div className="flex items-center justify-between gap-2 text-xs md:w-1/3 md:justify-end">
          <select
            value={speed}
            onChange={(e) => handleSpeedChange(Number(e.target.value))}
            className="rounded-lg border border-emerald-400/30 bg-emerald-900 px-2 py-1 text-xs font-semibold text-white"
            aria-label="Tốc độ phát"
          >
            {[0.75, 1.0, 1.15, 1.25, 1.5, 1.75].map((sp) => (
              <option key={sp} value={sp}>{sp}x</option>
            ))}
          </select>

          <div className="inline-flex items-center gap-1 rounded-lg border border-emerald-400/30 bg-emerald-900 px-2 py-1">
            <Timer className="h-3.5 w-3.5 text-[#FDE68A]" />
            <select
              value={sleepEndAtEpisode ? 'end' : String(sleepMinutes)}
              onChange={(e) => {
                if (e.target.value === 'end') {
                  setSleepEndAtEpisode(true)
                  setSleepMinutes(0)
                } else {
                  setSleepEndAtEpisode(false)
                  setSleepMinutes(Number(e.target.value))
                }
              }}
              className="bg-transparent text-xs font-semibold text-white outline-none"
              aria-label="Hẹn giờ tắt"
            >
              <option value="0" className="text-slate-900">Hẹn giờ: Tắt</option>
              <option value="15" className="text-slate-900">15 phút</option>
              <option value="30" className="text-slate-900">30 phút</option>
              <option value="45" className="text-slate-900">45 phút</option>
              <option value="end" className="text-slate-900">Hết tập</option>
            </select>
          </div>

          {podcast.download_url && (
            <a
              href={podcast.download_url}
              className="inline-flex items-center gap-1 rounded-lg bg-[#F59E0B] px-2.5 py-1.5 font-bold text-slate-950 hover:bg-amber-400"
              title="Tải MP3 có kiểm tra quyền"
            >
              <Download className="h-3.5 w-3.5" /> MP3
            </a>
          )}

          <button onClick={onClose} className="hidden rounded-lg p-1.5 hover:bg-emerald-800 md:block" title="Đóng trình phát">
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  )
}
