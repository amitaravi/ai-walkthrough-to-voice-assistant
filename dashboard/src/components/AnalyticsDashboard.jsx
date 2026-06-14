import { useEffect, useState } from 'react'
import { getAnalytics } from '../api'

function StatCard({ label, value, sub, accent }) {
  return (
    <div className={`bg-white rounded-xl border p-5 flex flex-col gap-1 ${accent ? 'border-teal-200' : 'border-slate-200'}`}>
      <p className="text-xs font-medium text-slate-400 uppercase tracking-wide">{label}</p>
      <p className={`text-3xl font-bold ${accent ? 'text-teal-600' : 'text-slate-800'}`}>{value}</p>
      {sub && <p className="text-xs text-slate-400 mt-1">{sub}</p>}
    </div>
  )
}

export default function AnalyticsDashboard({ appId }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!appId) return
    setLoading(true)
    setError(null)
    getAnalytics(appId)
      .then(res => setData(res.data))
      .catch(err => setError(err.response?.data?.detail ?? 'Failed to load analytics'))
      .finally(() => setLoading(false))
  }, [appId])

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-6">
        <p className="text-sm text-slate-400 animate-pulse">Loading analytics…</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="bg-white rounded-xl border border-red-200 p-6">
        <p className="text-sm text-red-500">{error}</p>
      </div>
    )
  }

  const answerRate = data.total_queries > 0
    ? Math.round((data.answered_queries / data.total_queries) * 100)
    : 0

  return (
    <div className="space-y-4">
      <h2 className="text-sm font-semibold text-slate-600 uppercase tracking-wide">Analytics</h2>

      {/* Stat cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <StatCard
          label="Total Queries"
          value={data.total_queries}
          accent
        />
        <StatCard
          label="Answer Rate"
          value={`${answerRate}%`}
          sub={`${data.answered_queries} answered / ${data.unanswered_queries} missed`}
        />
        <StatCard
          label="Avg Latency"
          value={data.avg_latency_ms > 0 ? `${data.avg_latency_ms} ms` : '—'}
        />
        <StatCard
          label="KB Health"
          value={`${data.kb_entry_count} steps`}
          sub={data.stale_entry_count > 0 ? `${data.stale_entry_count} stale` : 'All fresh'}
        />
      </div>

      {/* Top questions */}
      <div className="bg-white rounded-xl border border-slate-200 p-5">
        <h3 className="text-sm font-semibold text-slate-700 mb-3">Top Questions</h3>
        {data.top_questions.length === 0 ? (
          <p className="text-sm text-slate-400">No queries yet. Test a query below to see data here.</p>
        ) : (
          <ol className="space-y-2">
            {data.top_questions.map((q, i) => (
              <li key={i} className="flex items-start gap-3">
                <span className="mt-0.5 flex-shrink-0 w-5 h-5 rounded-full bg-teal-50 text-teal-600 text-xs font-bold flex items-center justify-center">
                  {i + 1}
                </span>
                <span className="flex-1 text-sm text-slate-700 leading-snug">{q.query}</span>
                <span className="flex-shrink-0 text-xs text-slate-400 font-medium mt-0.5">
                  ×{q.count}
                </span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </div>
  )
}
