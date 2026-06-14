import { useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import useStore from '../store'
import ErrorBoundary from '../components/ErrorBoundary'
import VideoUpload from '../components/VideoUpload'
import KBTable from '../components/KBTable'
import QueryTester from '../components/QueryTester'
import WidgetPreview from '../components/WidgetPreview'
import AnalyticsDashboard from '../components/AnalyticsDashboard'
import KBVersionHistory from '../components/KBVersionHistory'

export default function AppDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { currentApp, loading, error, selectApp, fetchKB } = useStore()

  useEffect(() => { selectApp(id) }, [id])

  const handleUploadComplete = () => {
    // Reload KB entries after a new video is processed
    fetchKB(id)
  }

  return (
    <div className="min-h-screen bg-slate-100">
      <header className="bg-white border-b border-slate-200 px-8 py-4 flex items-center gap-4">
        <button
          onClick={() => navigate('/')}
          className="text-teal-600 hover:text-teal-700 text-sm font-medium transition-colors"
        >
          ← Apps
        </button>
        <div className="h-4 border-l border-slate-200" />
        <div className="min-w-0">
          {loading && !currentApp ? (
            <p className="text-sm text-slate-400">Loading…</p>
          ) : (
            <>
              <h1 className="text-base font-bold text-slate-800 truncate">
                {currentApp?.name ?? 'App'}
              </h1>
              {currentApp && (
                <p className="text-xs text-slate-400">
                  {currentApp.kb_entry_count} steps &middot; {currentApp.query_count} queries
                  {currentApp.platform && (
                    <span className="ml-2 capitalize">&middot; {currentApp.platform}</span>
                  )}
                </p>
              )}
            </>
          )}
        </div>
      </header>

      {error && (
        <div className="mx-8 mt-4 p-3 bg-red-50 border border-red-200 text-red-600 text-sm rounded-lg">
          {error}
        </div>
      )}

      <main className="px-8 py-8 max-w-4xl mx-auto space-y-6">
        <ErrorBoundary>
          <VideoUpload appId={id} onComplete={handleUploadComplete} />
        </ErrorBoundary>

        <ErrorBoundary>
          <KBTable appId={id} />
        </ErrorBoundary>

        <ErrorBoundary>
          <KBVersionHistory appId={id} />
        </ErrorBoundary>

        <ErrorBoundary>
          <QueryTester appId={id} />
        </ErrorBoundary>

        <ErrorBoundary>
          <AnalyticsDashboard appId={id} />
        </ErrorBoundary>

        <ErrorBoundary>
          <WidgetPreview appId={id} />
        </ErrorBoundary>
      </main>
    </div>
  )
}
