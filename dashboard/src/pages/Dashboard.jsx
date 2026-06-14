import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import useStore from '../store'
import ErrorBoundary from '../components/ErrorBoundary'

function PlatformBadge({ platform }) {
  const cls = {
    android: 'bg-green-100 text-green-700',
    ios: 'bg-blue-100 text-blue-700',
    web: 'bg-purple-100 text-purple-700',
  }[platform] ?? 'bg-slate-100 text-slate-500'
  return (
    <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${cls}`}>
      {platform ?? 'unknown'}
    </span>
  )
}

function AppCard({ app, onClick }) {
  return (
    <button
      onClick={onClick}
      className="text-left bg-white rounded-xl p-5 shadow-sm border border-slate-200
                 hover:border-teal-400 hover:shadow-md transition-all"
    >
      <div className="flex items-start justify-between mb-2 gap-2">
        <span className="font-semibold text-slate-800 text-base leading-tight">{app.name}</span>
        <PlatformBadge platform={app.platform} />
      </div>
      <p className="text-sm text-slate-500">
        {app.kb_entry_count ?? '—'} steps &middot; {app.query_count ?? '—'} queries
      </p>
      <p className="text-xs text-slate-400 mt-1.5">
        Created {new Date(app.created_at).toLocaleDateString()}
      </p>
    </button>
  )
}

function NewAppModal({ onClose, onCreate }) {
  const [name, setName] = useState('')
  const [platform, setPlatform] = useState('android')
  const [busy, setBusy] = useState(false)

  const submit = async e => {
    e.preventDefault()
    if (!name.trim()) return
    setBusy(true)
    await onCreate(name.trim(), platform)
    setBusy(false)
    onClose()
  }

  return (
    <div
      className="fixed inset-0 bg-black/40 flex items-center justify-center z-50"
      onClick={e => e.target === e.currentTarget && onClose()}
    >
      <div className="bg-white rounded-xl shadow-2xl w-full max-w-md mx-4 p-6">
        <h2 className="text-lg font-semibold text-slate-800 mb-5">New App</h2>
        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">App name</label>
            <input
              autoFocus
              value={name}
              onChange={e => setName(e.target.value)}
              placeholder="Airtel Thanks"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm
                         focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Platform</label>
            <select
              value={platform}
              onChange={e => setPlatform(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm
                         focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="android">Android</option>
              <option value="ios">iOS</option>
              <option value="web">Web</option>
            </select>
          </div>
          <div className="flex gap-3 justify-end pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm text-slate-600 hover:text-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy || !name.trim()}
              className="px-4 py-2 text-sm bg-teal-600 text-white rounded-lg
                         hover:bg-teal-700 disabled:opacity-50 transition-colors"
            >
              {busy ? 'Creating…' : 'Create App'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default function Dashboard() {
  const { apps, loading, error, fetchApps, createApp } = useStore()
  const [showModal, setShowModal] = useState(false)
  const navigate = useNavigate()

  useEffect(() => { fetchApps() }, [])

  return (
    <div className="min-h-screen bg-slate-100">
      <header className="bg-white border-b border-slate-200 px-8 py-4 flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-teal-600 tracking-tight">Vaakya</h1>
          <p className="text-xs text-slate-400 mt-0.5">Upload a video. Any app gets a voice assistant.</p>
        </div>
        <button
          onClick={() => setShowModal(true)}
          className="px-4 py-2 bg-teal-600 text-white text-sm font-medium rounded-lg
                     hover:bg-teal-700 transition-colors"
        >
          + New App
        </button>
      </header>

      <main className="px-8 py-8 max-w-5xl mx-auto">
        {error && (
          <div className="mb-5 p-3 bg-red-50 border border-red-200 text-red-600 text-sm rounded-lg">
            {error}
          </div>
        )}

        {loading && !apps.length ? (
          <div className="flex items-center gap-2 text-slate-400 text-sm">
            <span className="w-4 h-4 border-2 border-slate-300 border-t-teal-500 rounded-full animate-spin" />
            Loading apps…
          </div>
        ) : apps.length === 0 ? (
          <div className="text-center py-20 text-slate-400">
            <p className="text-5xl mb-4">📱</p>
            <p className="font-semibold text-slate-600">No apps yet</p>
            <p className="text-sm mt-1">Create your first app to get started</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {apps.map(app => (
              <ErrorBoundary key={app.id}>
                <AppCard app={app} onClick={() => navigate(`/apps/${app.id}`)} />
              </ErrorBoundary>
            ))}
          </div>
        )}
      </main>

      {showModal && (
        <NewAppModal
          onClose={() => setShowModal(false)}
          onCreate={createApp}
        />
      )}
    </div>
  )
}
