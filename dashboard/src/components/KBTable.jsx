import { useEffect } from 'react'
import useStore from '../store'

export default function KBTable({ appId }) {
  const { kbEntries, loading, fetchKB } = useStore()

  useEffect(() => {
    if (appId) fetchKB(appId)
  }, [appId])

  if (loading && kbEntries.length === 0) {
    return (
      <section className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
        <h2 className="text-base font-semibold text-slate-800 mb-4">Knowledge Base</h2>
        <div className="flex items-center gap-3 py-8 text-slate-400">
          <div className="w-4 h-4 border-2 border-teal-400 border-t-transparent rounded-full animate-spin flex-shrink-0" />
          <p className="text-sm">Loading knowledge base…</p>
        </div>
      </section>
    )
  }

  return (
    <section className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-base font-semibold text-slate-800">Knowledge Base</h2>
        {kbEntries.length > 0 && (
          <span className="text-xs text-slate-400">{kbEntries.length} steps</span>
        )}
      </div>

      {kbEntries.length === 0 ? (
        <div className="text-center py-12 text-slate-400">
          <p className="text-3xl mb-2">📚</p>
          <p className="text-sm font-medium">No steps yet</p>
          <p className="text-xs mt-1">Upload a video above to build the knowledge base</p>
        </div>
      ) : (
        <div className="overflow-x-auto -mx-6 px-6">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left border-b border-slate-100">
                <th className="pb-2 pr-3 text-xs font-medium text-slate-400 w-12">Step</th>
                <th className="pb-2 pr-3 text-xs font-medium text-slate-400">Instruction</th>
                <th className="pb-2 pr-3 text-xs font-medium text-slate-400 hidden sm:table-cell">Element</th>
                <th className="pb-2 pr-3 text-xs font-medium text-slate-400 hidden md:table-cell">Screen</th>
                <th className="pb-2 text-xs font-medium text-slate-400">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-50">
              {kbEntries.map((entry) => (
                <tr key={entry.id} className="hover:bg-slate-50 transition-colors">
                  <td className="py-3 pr-3 font-mono text-slate-400 text-xs">{entry.step_number}</td>
                  <td className="py-3 pr-3 text-slate-700">{entry.instruction_en}</td>
                  <td className="py-3 pr-3 text-slate-500 text-xs hidden sm:table-cell">
                    {entry.element_label || '—'}
                  </td>
                  <td className="py-3 pr-3 text-slate-500 text-xs hidden md:table-cell">
                    {entry.screen_context || '—'}
                  </td>
                  <td className="py-3">
                    {entry.is_stale ? (
                      <span className="text-xs bg-amber-100 text-amber-700 font-medium px-2 py-0.5 rounded-full">
                        Stale
                      </span>
                    ) : (
                      <span className="text-xs bg-emerald-100 text-emerald-700 font-medium px-2 py-0.5 rounded-full">
                        Live
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
