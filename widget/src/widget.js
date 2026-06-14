/**
 * Vaakya embeddable voice widget — Phase 2.3
 *
 * Usage (embed in any web page):
 *   <script src="vaakya.min.js"
 *     data-app-id="YOUR_APP_ID"
 *     data-language="en"
 *     data-api-base="https://api.vaakya.ai"
 *     data-primary-color="#1D9E75"
 *     data-position="bottom-right">
 *   </script>
 *
 * For local dev, point data-api-base to http://localhost:8000
 */

import { queryText, queryVoice } from './api.js'
import {
  injectStyles, createButton, createPanel,
  addMessage, addAudioButton,
} from './ui.js'

;(function () {
  const script = document.currentScript ||
    [...document.querySelectorAll('script')].find(s => s.dataset.appId)
  if (!script) return

  const cfg = {
    appId: script.dataset.appId || '',
    language: script.dataset.language || 'en',
    apiBase: (script.dataset.apiBase || 'https://api.vaakya.ai').replace(/\/$/, ''),
    primaryColor: script.dataset.primaryColor || '#1D9E75',
    appName: script.dataset.appName || 'Vaakya Assistant',
    apiKey: script.dataset.apiKey || null,
  }

  if (!cfg.appId) { console.warn('[Vaakya] data-app-id is required'); return }

  injectStyles(cfg.primaryColor)
  const btn = createButton()
  const panel = createPanel(cfg.appName)
  document.body.appendChild(btn)
  document.body.appendChild(panel)

  const messagesEl = panel.querySelector('#vaakya-messages')
  const textBar = panel.querySelector('#vaakya-text-bar')
  const voiceBar = panel.querySelector('#vaakya-voice-bar')
  const textInput = panel.querySelector('#vaakya-text-input')
  const sendBtn = panel.querySelector('#vaakya-send-btn')
  const micBtn = panel.querySelector('#vaakya-mic-btn')
  const micStatus = panel.querySelector('#vaakya-mic-status')
  const tabs = panel.querySelectorAll('.vq-tab')

  let panelOpen = false
  let mode = 'text'          // 'text' | 'voice'
  let recording = false
  let mediaRecorder = null
  let audioChunks = []
  let busy = false

  // Toggle panel
  btn.addEventListener('click', () => {
    panelOpen = !panelOpen
    panel.classList.toggle('vaakya-hidden', !panelOpen)
    if (panelOpen && mode === 'text') textInput.focus()
  })

  // Tab switching
  tabs.forEach(tab => tab.addEventListener('click', () => {
    mode = tab.dataset.mode
    tabs.forEach(t => t.classList.toggle('active', t.dataset.mode === mode))
    textBar.style.display = mode === 'text' ? '' : 'none'
    voiceBar.style.display = mode === 'voice' ? '' : 'none'
  }))

  // ── Text mode ──────────────────────────────────────────────────────────────

  async function submitText() {
    const text = textInput.value.trim()
    if (!text || busy) return
    busy = true
    sendBtn.disabled = true
    textInput.disabled = true
    textInput.value = ''

    addMessage(messagesEl, text, 'user')
    const thinkEl = addMessage(messagesEl, '…', 'bot')

    try {
      const data = await queryText(cfg.apiBase, cfg.appId, text, cfg.language, cfg.apiKey)
      thinkEl.textContent = data.response_text
      const langBadge = `<span class="vq-lang-badge">${data.language.toUpperCase()}</span>`
      const metaEl = document.createElement('div')
      metaEl.className = 'vq-meta'
      metaEl.innerHTML = `${data.latency_ms}ms · ${data.steps_matched.length} steps ${langBadge}`
      thinkEl.appendChild(metaEl)
    } catch (err) {
      thinkEl.textContent = 'Sorry — something went wrong. Please try again.'
    } finally {
      busy = false
      sendBtn.disabled = false
      textInput.disabled = false
      textInput.focus()
    }
  }

  sendBtn.addEventListener('click', submitText)
  textInput.addEventListener('keydown', e => { if (e.key === 'Enter') submitText() })

  // ── Voice mode ─────────────────────────────────────────────────────────────

  micBtn.addEventListener('click', async () => {
    if (busy) return
    if (!recording) {
      await startRecording()
    } else {
      stopRecording()
    }
  })

  async function startRecording() {
    // Remove any previous denial message
    panel.querySelectorAll('.vq-mic-deny').forEach(el => el.remove())

    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      const deny = document.createElement('p')
      deny.className = 'vq-mic-deny'
      deny.textContent = 'Allow microphone access in your browser to use voice mode.'
      voiceBar.appendChild(deny)
      return
    }

    audioChunks = []
    mediaRecorder = new MediaRecorder(stream, { mimeType: 'audio/webm' })
    mediaRecorder.ondataavailable = e => { if (e.data.size > 0) audioChunks.push(e.data) }
    mediaRecorder.start(100)

    recording = true
    micBtn.classList.add('recording')
    micBtn.innerHTML = '⏹'
    micStatus.textContent = 'Recording… tap to stop'
  }

  function stopRecording() {
    if (!mediaRecorder) return
    mediaRecorder.stop()
    mediaRecorder.stream.getTracks().forEach(t => t.stop())
    recording = false
    micBtn.classList.remove('recording')
    micBtn.innerHTML = '🎤'
    micStatus.textContent = 'Processing…'

    mediaRecorder.onstop = async () => {
      const blob = new Blob(audioChunks, { type: 'audio/webm' })
      audioChunks = []
      await submitVoice(blob)
      micStatus.textContent = 'Tap to record'
    }
  }

  async function submitVoice(audioBlob) {
    busy = true
    micBtn.disabled = true
    const thinkEl = addMessage(messagesEl, '🎤 Processing voice query…', 'bot')

    try {
      const data = await queryVoice(cfg.apiBase, cfg.appId, audioBlob, cfg.language, cfg.apiKey)
      thinkEl.textContent = data.response_text

      const langLabel = data.detected_language?.toUpperCase() || cfg.language.toUpperCase()
      const langBadge = `<span class="vq-lang-badge">${langLabel}</span>`
      const metaEl = document.createElement('div')
      metaEl.className = 'vq-meta'
      metaEl.innerHTML = `${data.latency_ms}ms · ${data.steps_matched.length} steps ${langBadge}`
      thinkEl.appendChild(metaEl)

      if (data.audio_url) {
        addAudioButton(thinkEl, data.audio_url)
        // Autoplay response audio
        new Audio(data.audio_url).play().catch(() => {})
      }
    } catch (err) {
      thinkEl.textContent = 'Voice query failed — please try again.'
    } finally {
      busy = false
      micBtn.disabled = false
    }
  }
})()
