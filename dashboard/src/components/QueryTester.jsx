import { useEffect, useRef, useState } from 'react'
import useStore from '../store'

// ── Web Speech playback ────────────────────────────────────────────────────
function speakText(text, lang = 'en') {
  if (!window.speechSynthesis) return
  window.speechSynthesis.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  // Map lang codes to BCP-47 locales for better voice matching
  const localeMap = { en: 'en-IN', hi: 'hi-IN', ta: 'ta-IN' }
  utterance.lang = localeMap[lang] || 'en-IN'
  utterance.rate = 0.95
  window.speechSynthesis.speak(utterance)
}

// ── Shared result card ─────────────────────────────────────────────────────

function QueryResult({ result, defaultOpen }) {
  const [open, setOpen] = useState(defaultOpen)
  const audioRef = useRef(null)
  const lines = result.response_text.split('\n').filter(l => l.trim())
  const latencySec = (result.latency_ms / 1000).toFixed(1)
  const lang = result.detected_language || result.language || 'en'
  const isVoice = Boolean(result.transcribed_text)

  // Auto-speak voice query responses when the card first opens
  useEffect(() => {
    if (isVoice && defaultOpen && result.response_text) {
      speakText(result.response_text, lang)
    }
  }, [])

  return (
    <div className="border border-slate-200 rounded-lg overflow-hidden">
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between px-4 py-3 text-left bg-slate-50 hover:bg-slate-100 transition-colors"
      >
        <div className="min-w-0 mr-3">
          {isVoice ? (
            <div>
              <p className="text-xs text-slate-400 mb-0.5">🎤 Voice query</p>
              <p className="text-sm font-medium text-slate-700 truncate">
                "{result.transcribed_text}"
              </p>
            </div>
          ) : (
            <span className="text-sm font-medium text-slate-700 truncate">{result.query}</span>
          )}
        </div>
        <span className="text-xs text-slate-400 flex-shrink-0">{open ? '▲' : '▼'}</span>
      </button>

      {open && (
        <div className="px-4 py-4 space-y-1.5">
          {lines.map((line, i) => (
            <p key={i} className="text-sm text-slate-700">{line}</p>
          ))}

          {/* Audio player — shown when backend returns a URL (real Google TTS) */}
          {result.audio_url && (
            <audio
              ref={audioRef}
              controls
              src={result.audio_url}
              className="mt-3 w-full h-8"
            />
          )}

          {/* Web Speech replay button — always works in-browser */}
          <button
            onClick={() => speakText(result.response_text, lang)}
            className="mt-2 flex items-center gap-1.5 text-xs text-teal-600 hover:text-teal-700 transition-colors"
          >
            <span>🔊</span>
            <span>Speak response</span>
          </button>

          <p className="text-xs text-slate-400 pt-2 border-t border-slate-100 mt-3 flex items-center gap-2">
            <span>Answered in {latencySec}s</span>
            <span>·</span>
            <span>{result.steps_matched?.length ?? 0} steps matched</span>
            <span>·</span>
            <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-slate-100 font-mono uppercase">
              {lang}
            </span>
          </p>
        </div>
      )}
    </div>
  )
}

// ── Voice recorder hook ────────────────────────────────────────────────────

function useVoiceRecorder() {
  const [recording, setRecording] = useState(false)
  const [denied, setDenied] = useState(false)
  const mrRef = useRef(null)
  const chunksRef = useRef([])

  async function start() {
    setDenied(false)
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      setDenied(true)
      return null
    }
    chunksRef.current = []
    const mr = new MediaRecorder(stream, { mimeType: 'audio/webm' })
    mr.ondataavailable = e => { if (e.data.size > 0) chunksRef.current.push(e.data) }
    mr.start(100)
    mrRef.current = mr
    setRecording(true)
    return mr
  }

  function stop() {
    return new Promise(resolve => {
      const mr = mrRef.current
      if (!mr) { resolve(null); return }
      mr.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
        chunksRef.current = []
        resolve(blob)
      }
      mr.stop()
      mr.stream.getTracks().forEach(t => t.stop())
      mrRef.current = null
      setRecording(false)
    })
  }

  useEffect(() => () => { if (mrRef.current) mrRef.current.stream.getTracks().forEach(t => t.stop()) }, [])

  return { recording, denied, start, stop }
}

// ── Main component ─────────────────────────────────────────────────────────

export default function QueryTester({ appId }) {
  const [mode, setMode] = useState('text')
  const [input, setInput] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const { queries, submitQuery, submitVoiceQuery, error } = useStore()
  const { recording, denied, start, stop } = useVoiceRecorder()

  const ask = async e => {
    e.preventDefault()
    const text = input.trim()
    if (!text || submitting) return
    setSubmitting(true)
    await submitQuery(appId, text)
    setInput('')
    setSubmitting(false)
  }

  const handleMic = async () => {
    if (submitting) return
    if (!recording) {
      await start()
    } else {
      setSubmitting(true)
      const blob = await stop()
      if (blob) await submitVoiceQuery(appId, blob)
      setSubmitting(false)
    }
  }

  return (
    <section className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-base font-semibold text-slate-800">Query Tester</h2>

        <div className="flex rounded-lg border border-slate-200 overflow-hidden text-xs">
          {['text', 'voice'].map(m => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={`px-3 py-1.5 capitalize transition-colors ${
                mode === m
                  ? 'bg-teal-600 text-white'
                  : 'bg-white text-slate-500 hover:bg-slate-50'
              }`}
            >
              {m === 'voice' ? '🎤 Voice' : '💬 Text'}
            </button>
          ))}
        </div>
      </div>

      {/* ── Text mode ───────────────────────────────────────────────────── */}
      {mode === 'text' && (
        <form onSubmit={ask} className="flex gap-2">
          <input
            value={input}
            onChange={e => setInput(e.target.value)}
            placeholder="How do I book a GrabCar?"
            disabled={submitting}
            className="flex-1 border border-slate-300 rounded-lg px-3 py-2 text-sm
                       focus:outline-none focus:ring-2 focus:ring-teal-500
                       disabled:bg-slate-50 disabled:text-slate-400"
          />
          <button
            type="submit"
            disabled={submitting || !input.trim()}
            className="px-4 py-2 bg-teal-600 text-white text-sm rounded-lg
                       hover:bg-teal-700 disabled:opacity-50 disabled:cursor-not-allowed
                       transition-colors min-w-16 flex items-center justify-center"
          >
            {submitting
              ? <span className="block w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
              : 'Ask'}
          </button>
        </form>
      )}

      {/* ── Voice mode ──────────────────────────────────────────────────── */}
      {mode === 'voice' && (
        <div className="flex flex-col items-center gap-3 py-4">
          <button
            onClick={handleMic}
            disabled={submitting}
            className={`w-16 h-16 rounded-full flex items-center justify-center text-2xl
                        border-none cursor-pointer transition-all disabled:opacity-50
                        ${recording
                          ? 'bg-red-500 text-white animate-pulse'
                          : 'bg-teal-600 text-white hover:bg-teal-700'
                        }`}
          >
            {recording ? '⏹' : '🎤'}
          </button>

          <p className="text-sm text-slate-500">
            {submitting
              ? 'Processing…'
              : recording
              ? 'Recording — tap to stop & send'
              : 'Tap to record your question'}
          </p>

          {denied && (
            <p className="text-xs text-red-500 text-center max-w-xs">
              Microphone access was denied. Allow it in browser settings and try again.
            </p>
          )}
        </div>
      )}

      {/* ── Query history ────────────────────────────────────────────────── */}
      {queries.length > 0 && (
        <div className="mt-6 space-y-2">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
            History
          </p>
          {queries.map((q, i) => (
            <QueryResult key={q.query_id ?? i} result={q} defaultOpen={i === 0} />
          ))}
        </div>
      )}

      {queries.length === 0 && (
        <p className="mt-4 text-xs text-slate-400">
          {mode === 'text'
            ? 'Ask a question — e.g. "How do I book a GrabCar?"'
            : 'Tap the microphone and speak your question. The response will be read aloud automatically.'}
        </p>
      )}
    </section>
  )
}
