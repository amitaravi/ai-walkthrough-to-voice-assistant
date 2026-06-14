import { useEffect, useRef, useState } from 'react'

// Cleans up any widget DOM left by a previous injection
function _removeWidget() {
  document.getElementById('vaakya-btn')?.remove()
  document.getElementById('vaakya-panel')?.remove()
  document.getElementById('vaakya-styles')?.remove()
  document.querySelectorAll('script[data-vaakya-preview]').forEach(s => s.remove())
}

export default function WidgetPreview({ appId }) {
  const [active, setActive] = useState(false)
  const [copied, setCopied] = useState(false)
  const cleanedUp = useRef(false)

  const embedSnippet = `<script
  src="https://cdn.vaakya.ai/widget/v1/vaakya.min.js"
  data-app-id="${appId}"
  data-language="en"
  data-position="bottom-right"
  data-primary-color="#1D9E75">
<\/script>`

  // Inject or remove the widget when active toggles
  useEffect(() => {
    if (active) {
      _removeWidget()
      const script = document.createElement('script')
      script.src = '/vaakya.min.js'          // served from dashboard/public
      script.setAttribute('data-vaakya-preview', '1')
      script.dataset.appId = appId
      // Use the Vite proxy path so the browser treats this as same-origin (no CORS).
      // In production, change this to your real API URL (e.g. https://api.vaakya.ai).
      script.dataset.apiBase = '/api'
      script.dataset.apiKey = 'vaakya-dev-key'
      script.dataset.appName = 'Widget Preview'
      script.dataset.primaryColor = '#1D9E75'
      document.body.appendChild(script)
      cleanedUp.current = false
    } else {
      if (!cleanedUp.current) {
        _removeWidget()
        cleanedUp.current = true
      }
    }
    // Always clean up on unmount
    return () => { if (!cleanedUp.current) { _removeWidget(); cleanedUp.current = true } }
  }, [active, appId])

  const copySnippet = () => {
    navigator.clipboard.writeText(embedSnippet).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    })
  }

  return (
    <section className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-base font-semibold text-slate-800">Widget Preview</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Embed Vaakya in any web page with a single script tag
          </p>
        </div>

        <button
          onClick={() => setActive(a => !a)}
          className={`px-4 py-2 text-sm rounded-lg font-medium transition-colors ${
            active
              ? 'bg-red-50 text-red-600 border border-red-200 hover:bg-red-100'
              : 'bg-teal-600 text-white hover:bg-teal-700'
          }`}
        >
          {active ? 'Remove widget' : '🎙 Show live widget'}
        </button>
      </div>

      {active && (
        <div className="mb-4 p-3 bg-teal-50 border border-teal-200 rounded-lg text-sm text-teal-700">
          The <strong>🎙 floating button</strong> is now live — look in the bottom-right corner.
          Switch to Voice tab inside the widget to try voice queries.
        </div>
      )}

      {/* Embed code snippet */}
      <div className="relative">
        <pre className="bg-slate-900 text-slate-100 rounded-lg p-4 text-xs overflow-x-auto leading-relaxed">
          {embedSnippet}
        </pre>
        <button
          onClick={copySnippet}
          className="absolute top-3 right-3 px-2.5 py-1 bg-slate-700 hover:bg-slate-600
                     text-slate-200 text-xs rounded transition-colors"
        >
          {copied ? '✓ Copied' : 'Copy'}
        </button>
      </div>
    </section>
  )
}
