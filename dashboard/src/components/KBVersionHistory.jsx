import { useEffect, useState } from 'react'
import { getKBVersions, getKBVersionEntries } from '../api'

function diffVersions(active, historic) {
  const activeByStep = Object.fromEntries(active.map(e => [e.step_number, e]))
  const historicByStep = Object.fromEntries(historic.map(e => [e.step_number, e]))
  const allSteps = new Set([
    ...active.map(e => e.step_number),
    ...historic.map(e => e.step_number),
  ])

  return Array.from(allSteps).sort((a, b) => a - b).map(step => {
    const a = activeByStep[step]
    const h = historicByStep[step]
    if (a && !h) return { step, status: 'added', active: a, historic: null }
    if (!a && h) return { step, status: 'removed', active: null, historic: h }
    if (a.instruction_en !== h.instruction_en) return { step, status: 'modified', active: a, historic: h }
    return { step, status: 'unchanged', active: a, historic: h }
  })
}

const STATUS_STYLES = {
  added:     'bg-emerald-50 border-l-4 border-emerald-400',
  removed:   'bg-red-50 border-l-4 border-red-400 opacity-70',
  modified:  'bg-amber-50 border-l-4 border-amber-400',
  unchanged: '',
}

const STATUS_BADGE = {
  added:    { label: 'Added',    cls: 'bg-emerald-100 text-emerald-700' },
  removed:  { label: 'Removed',  cls: 'bg-red-100 text-red-700' },
  modified: { label: 'Changed',  cls: 'bg-amber-100 text-amber-700' },
}

export default function KBVersionHistory({ appId }) {
  const [versions, setVersions] = useState([])
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState(null)       // historic version id to compare
  const [activeEntries, setActiveEntries] = useState([])
  const [historicEntries, setHistoricEntries] = useState([])
  const [diffLoading, setDiffLoading] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!appId) return
    setLoading(true)
    getKBVersions(appId)
      .then(res => {
        setVersions(res.data)
        // Pre-load active version entries for diffing
        const active = res.data.find(v => v.is_active)
        if (active) {
          return getKBVersionEntries(appId, active.id).then(r => setActiveEntries(r.data))
        }
      })
      .catch(err => setError(err.response?.data?.detail ?? 'Failed to load versions'))
      .finally(() => setLoading(false))
  }, [appId])

  const handleSelect = async (versionId) => {
    if (versionId === selected) { setSelected(null); setHistoricEntries([]); return }
    setSelected(versionId)
    setDiffLoading(true)
    try {
      const res = await getKBVersionEntries(appId, versionId)
      setHistoricEntries(res.data)
    } catch {
      setError('Failed to load version entries')
    } finally {
      setDiffLoading(false)
    }
  }

  if (loading) return (
    <div className="bg-white rounded-xl border border-slate-200 p-6">
      <p className="text-sm text-slate-400 animate-pulse">Loading version history…</p>
    </div>
  )

  if (error) return (
    <div className="bg-white rounded-xl border border-red-200 p-6">
      <p className="text-sm text-red-500">{error}</p>
    </div>
  )

  if (versions.length === 0) return (
    <div className="bg-white rounded-xl border border-slate-200 p-6">
      <h2 className="text-sm font-semibold text-slate-600 uppercase tracking-wide mb-3">Version History</h2>
      <p className="text-sm text-slate-400">No versions yet. Upload a video to create the first version.</p>
    </div>
  )

  const activeVersion = versions.find(v => v.is_active)
  const diff = selected && !diffLoading ? diffVersions(activeEntries, historicEntries) : []
  const selectedVersion = versions.find(v => v.id === selected)

  const changedCount = diff.filter(d => d.status !== 'unchanged').length

  return (
    <div className="space-y-4">
      <h2 className="text-sm font-semibold text-slate-600 uppercase tracking-wide">Version History</h2>

      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
        {/* Version list */}
        <div className="divide-y divide-slate-100">
          {versions.map(ver => (
            <button
              key={ver.id}
              onClick={() => !ver.is_active && handleSelect(ver.id)}
              disabled={ver.is_active}
              className={`w-full text-left px-5 py-3 flex items-center gap-4 transition-colors
                ${ver.is_active ? 'bg-teal-50 cursor-default' : 'hover:bg-slate-50 cursor-pointer'}
                ${selected === ver.id ? 'bg-slate-100' : ''}`}
            >
              <span className="text-xs font-mono text-slate-400 w-10 flex-shrink-0">
                v{ver.version_number}
              </span>
              <span className="flex-1 text-sm text-slate-700 truncate">
                {ver.video_filename ?? 'untitled video'}
              </span>
              <span className="text-xs text-slate-400 flex-shrink-0">
                {ver.step_count ?? '?'} steps
              </span>
              <span className="text-xs text-slate-400 flex-shrink-0">
                {new Date(ver.created_at).toLocaleDateString()}
              </span>
              {ver.is_active && (
                <span className="text-xs bg-teal-100 text-teal-700 font-medium px-2 py-0.5 rounded-full flex-shrink-0">
                  Active
                </span>
              )}
              {!ver.is_active && selected === ver.id && (
                <span className="text-xs bg-slate-200 text-slate-600 font-medium px-2 py-0.5 rounded-full flex-shrink-0">
                  Comparing ✕
                </span>
              )}
              {!ver.is_active && selected !== ver.id && (
                <span className="text-xs text-teal-600 font-medium flex-shrink-0">Compare →</span>
              )}
            </button>
          ))}
        </div>
      </div>

      {/* Diff panel */}
      {selected && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-100 flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold text-slate-700">
                v{selectedVersion?.version_number} → v{activeVersion?.version_number} (active)
              </p>
              {!diffLoading && (
                <p className="text-xs text-slate-400 mt-0.5">
                  {changedCount === 0
                    ? 'No changes between these versions'
                    : `${changedCount} step${changedCount !== 1 ? 's' : ''} changed`}
                </p>
              )}
            </div>
            <div className="flex gap-3 text-xs">
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-emerald-400 inline-block"/>Added</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-amber-400 inline-block"/>Changed</span>
              <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-sm bg-red-400 inline-block"/>Removed</span>
            </div>
          </div>

          {diffLoading ? (
            <div className="p-6"><p className="text-sm text-slate-400 animate-pulse">Computing diff…</p></div>
          ) : (
            <div className="divide-y divide-slate-50">
              {diff.map(row => (
                <div key={row.step} className={`px-5 py-3 ${STATUS_STYLES[row.status]}`}>
                  <div className="flex items-start gap-3">
                    <span className="text-xs font-mono text-slate-400 w-8 flex-shrink-0 mt-0.5">
                      {row.step}
                    </span>
                    <div className="flex-1 min-w-0">
                      {/* Removed shows only historic */}
                      {row.status === 'removed' && (
                        <p className="text-sm text-slate-500 line-through">{row.historic.instruction_en}</p>
                      )}
                      {/* Added shows only active */}
                      {row.status === 'added' && (
                        <p className="text-sm text-slate-700">{row.active.instruction_en}</p>
                      )}
                      {/* Modified shows old → new */}
                      {row.status === 'modified' && (
                        <div className="space-y-1">
                          <p className="text-xs text-slate-400 line-through">{row.historic.instruction_en}</p>
                          <p className="text-sm text-slate-700">{row.active.instruction_en}</p>
                        </div>
                      )}
                      {/* Unchanged */}
                      {row.status === 'unchanged' && (
                        <p className="text-sm text-slate-600">{row.active.instruction_en}</p>
                      )}
                    </div>
                    {STATUS_BADGE[row.status] && (
                      <span className={`text-xs font-medium px-2 py-0.5 rounded-full flex-shrink-0 ${STATUS_BADGE[row.status].cls}`}>
                        {STATUS_BADGE[row.status].label}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
