import { useState } from 'react'
import { ZoomIn, ZoomOut } from 'lucide-react'
import type { KnowledgeDoc15 } from '../types'

export function MindmapView({ mindmap }: { mindmap: KnowledgeDoc15['mindmap'] }) {
  const [zoom, setZoom] = useState(1)
  const [selectedDetail, setSelectedDetail] = useState<{ title: string; detail: string; tag: string } | null>(null)

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-bold text-[#064E3B] dark:text-emerald-300">Sơ đồ tư duy trực quan</h4>
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setZoom((z) => Math.max(0.75, +(z - 0.1).toFixed(2)))}
            className="rounded-lg border border-emerald-900/15 p-1.5 hover:bg-emerald-50 dark:border-slate-700 dark:hover:bg-slate-800"
            title="Thu nhỏ"
          >
            <ZoomOut className="h-4 w-4" />
          </button>
          <span className="text-xs font-semibold w-12 text-center">{Math.round(zoom * 100)}%</span>
          <button
            onClick={() => setZoom((z) => Math.min(1.3, +(z + 0.1).toFixed(2)))}
            className="rounded-lg border border-emerald-900/15 p-1.5 hover:bg-emerald-50 dark:border-slate-700 dark:hover:bg-slate-800"
            title="Phóng to"
          >
            <ZoomIn className="h-4 w-4" />
          </button>
        </div>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-emerald-900/10 bg-[#FAF8F5] p-6 dark:border-slate-700 dark:bg-slate-900/70">
        <div style={{ transform: `scale(${zoom})`, transformOrigin: 'top center' }} className="flex flex-col items-center gap-6 transition-transform">
          {/* Central Node */}
          <div className="rounded-2xl border-2 border-[#F59E0B] bg-[#064E3B] px-6 py-3 text-center text-sm font-bold text-[#FAF8F5] shadow-lg">
            {mindmap.central_topic}
          </div>

          <div className="h-6 w-0.5 bg-emerald-600/40" />

          {/* Branches */}
          <div className="grid w-full gap-4 md:grid-cols-2 xl:grid-cols-3">
            {mindmap.branches.map((br, idx) => (
              <div
                key={idx}
                className="rounded-2xl border border-emerald-900/15 bg-white p-4 shadow-sm dark:border-emerald-800/50 dark:bg-slate-800"
              >
                <div className="mb-3 flex items-center gap-2 border-b border-slate-100 pb-2 dark:border-slate-700">
                  <span className="h-3 w-3 rounded-full" style={{ backgroundColor: br.color_hint || '#10B981' }} />
                  <h5 className="text-xs font-bold uppercase tracking-wide text-[#064E3B] dark:text-emerald-300">
                    {br.branch_title}
                  </h5>
                </div>
                <div className="space-y-2">
                  {br.nodes.map((node, nIdx) => (
                    <button
                      key={nIdx}
                      onClick={() => setSelectedDetail({ title: node.label, detail: node.detail, tag: node.attribution })}
                      className="w-full rounded-xl border border-emerald-900/10 bg-[#FAF8F5] px-3 py-2 text-left text-xs transition hover:border-emerald-500 hover:bg-emerald-50/70 dark:border-slate-700 dark:bg-slate-900 dark:hover:border-emerald-500"
                    >
                      <div className="font-semibold text-slate-900 dark:text-slate-100">{node.label}</div>
                      {node.detail && <div className="mt-0.5 line-clamp-2 text-[11px] text-slate-500 dark:text-slate-400">{node.detail}</div>}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {selectedDetail && (
        <div className="rounded-xl border border-amber-400/50 bg-[#FDE68A]/30 p-4 text-xs dark:bg-amber-950/30">
          <div className="flex items-center justify-between">
            <span className="font-bold text-[#064E3B] dark:text-amber-300">{selectedDetail.title}</span>
            <span className="rounded-full bg-emerald-900/10 px-2 py-0.5 text-[10px] font-bold">{selectedDetail.tag}</span>
          </div>
          <p className="mt-1.5 text-slate-700 dark:text-slate-200">{selectedDetail.detail}</p>
        </div>
      )}
    </div>
  )
}
