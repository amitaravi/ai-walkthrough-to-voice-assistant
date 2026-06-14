import { useState, useCallback, useRef, useEffect } from 'react'
import { uploadVideo, pollVideoStatus } from '../api'

const STAGES = [
  'Transcribing audio…',
  'Analysing frames…',
  'Building knowledge base…',
  'Almost done…',
]

function fmt(bytes) {
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

export default function VideoUpload({ appId, onComplete }) {
  const [file, setFile] = useState(null)
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState(0)
  // idle | uploading | processing | done | failed
  const [phase, setPhase] = useState('idle')
  const [stageIdx, setStageIdx] = useState(0)
  const [stepCount, setStepCount] = useState(null)
  const [errorMsg, setErrorMsg] = useState('')
  const pollTimer = useRef(null)
  const stageTimer = useRef(null)
  const inputRef = useRef(null)

  const stopTimers = () => {
    clearInterval(pollTimer.current)
    clearInterval(stageTimer.current)
  }

  useEffect(() => () => stopTimers(), [])

  const startPolling = videoId => {
    stageTimer.current = setInterval(
      () => setStageIdx(i => (i + 1) % STAGES.length),
      8000
    )
    pollTimer.current = setInterval(async () => {
      try {
        const { data } = await pollVideoStatus(appId, videoId)
        if (data.status === 'completed') {
          stopTimers()
          setStepCount(data.step_count)
          setPhase('done')
          onComplete?.()
        } else if (data.status === 'failed') {
          stopTimers()
          setErrorMsg(data.error_message || 'Processing failed — check backend logs')
          setPhase('failed')
        }
      } catch {
        // transient error — keep polling
      }
    }, 1500)
  }

  const pick = f => {
    if (!f) return
    const ext = f.name.split('.').pop().toLowerCase()
    if (!['mp4', 'mov', 'webm'].includes(ext)) {
      setErrorMsg('Only MP4, MOV, and WebM are accepted')
      return
    }
    setFile(f)
    setErrorMsg('')
    setPhase('idle')
  }

  const onDrop = useCallback(e => {
    e.preventDefault()
    setDragging(false)
    pick(e.dataTransfer.files[0])
  }, [])

  const upload = async () => {
    if (!file) return
    setPhase('uploading')
    setProgress(0)
    setErrorMsg('')
    try {
      const { data } = await uploadVideo(appId, file, setProgress)
      setPhase('processing')
      setStageIdx(0)
      startPolling(data.video_id)
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || 'Upload failed')
      setPhase('failed')
    }
  }

  const reset = () => {
    stopTimers()
    setFile(null)
    setPhase('idle')
    setErrorMsg('')
    setProgress(0)
  }

  return (
    <section className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
      <h2 className="text-base font-semibold text-slate-800 mb-4">Upload Video</h2>

      {phase === 'idle' && (
        <>
          <div
            onDragEnter={() => setDragging(true)}
            onDragLeave={() => setDragging(false)}
            onDragOver={e => e.preventDefault()}
            onDrop={onDrop}
            onClick={() => inputRef.current?.click()}
            className={`border-2 border-dashed rounded-xl p-10 text-center cursor-pointer transition-colors
              ${dragging ? 'border-teal-500 bg-teal-50' : 'border-slate-300 hover:border-teal-400 hover:bg-slate-50'}`}
          >
            <p className="text-3xl mb-2">🎬</p>
            {file ? (
              <p className="text-sm font-medium text-teal-600">
                {file.name} <span className="text-slate-400 font-normal">({fmt(file.size)})</span>
              </p>
            ) : (
              <p className="text-sm text-slate-500">
                Drag & drop or <span className="text-teal-600 underline">browse</span>
              </p>
            )}
            <p className="text-xs text-slate-400 mt-1">MP4, MOV, WebM · max 500 MB</p>
            <input
              ref={inputRef}
              type="file"
              accept=".mp4,.mov,.webm"
              className="hidden"
              onChange={e => pick(e.target.files[0])}
            />
          </div>
          {file && (
            <div className="mt-4 flex gap-3">
              <button
                onClick={upload}
                className="px-5 py-2 bg-teal-600 text-white text-sm rounded-lg hover:bg-teal-700 transition-colors"
              >
                Upload & Process
              </button>
              <button
                onClick={reset}
                className="px-4 py-2 text-sm text-slate-500 hover:text-slate-700"
              >
                Clear
              </button>
            </div>
          )}
          {errorMsg && <p className="mt-3 text-sm text-red-600">{errorMsg}</p>}
        </>
      )}

      {phase === 'uploading' && (
        <div className="space-y-3">
          <p className="text-sm text-slate-600">Uploading <span className="font-medium">{file?.name}</span>…</p>
          <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
            <div
              className="bg-teal-500 h-2 rounded-full transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
          <p className="text-xs text-slate-400">{progress}%</p>
        </div>
      )}

      {phase === 'processing' && (
        <div className="flex items-center gap-3">
          <div className="w-5 h-5 border-2 border-teal-500 border-t-transparent rounded-full animate-spin flex-shrink-0" />
          <div>
            <p className="text-sm font-medium text-slate-700">{STAGES[stageIdx]}</p>
            <p className="text-xs text-slate-400 mt-0.5">
              Typically 1–3 min for a 5-minute video
            </p>
          </div>
        </div>
      )}

      {phase === 'done' && (
        <div className="flex items-start gap-3">
          <span className="text-2xl">✅</span>
          <div>
            <p className="text-sm font-semibold text-slate-800">
              {stepCount} steps added to knowledge base
            </p>
            <button
              onClick={reset}
              className="text-xs text-teal-600 hover:underline mt-1"
            >
              Upload another video
            </button>
          </div>
        </div>
      )}

      {phase === 'failed' && (
        <div className="space-y-2">
          <div className="flex items-center gap-2 text-red-600">
            <span>❌</span>
            <p className="text-sm font-semibold">Processing failed</p>
          </div>
          {errorMsg && <p className="text-xs text-red-500 ml-6">{errorMsg}</p>}
          <button onClick={reset} className="text-xs text-teal-600 hover:underline ml-6">
            Try again
          </button>
        </div>
      )}
    </section>
  )
}
