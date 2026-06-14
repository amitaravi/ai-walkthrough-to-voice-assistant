/**
 * Vaakya widget UI — builds and manages all DOM elements.
 */

const LANG_LABELS = { en: 'EN', hi: 'हि', ta: 'த' }

export function injectStyles(primaryColor) {
  if (document.getElementById('vaakya-styles')) return
  const s = document.createElement('style')
  s.id = 'vaakya-styles'
  s.textContent = `
    #vaakya-btn {
      position: fixed; bottom: 24px; right: 24px; z-index: 999998;
      width: 56px; height: 56px; border-radius: 50%;
      background: ${primaryColor}; color: #fff; border: none;
      box-shadow: 0 4px 16px rgba(0,0,0,.22); cursor: pointer;
      font-size: 24px; display: flex; align-items: center; justify-content: center;
      transition: transform .15s;
    }
    #vaakya-btn:hover { transform: scale(1.08); }
    #vaakya-panel {
      position: fixed; bottom: 92px; right: 24px; z-index: 999999;
      width: 320px; height: 440px; background: #fff; border-radius: 16px;
      box-shadow: 0 8px 32px rgba(0,0,0,.18); display: flex; flex-direction: column;
      overflow: hidden; font-family: system-ui, sans-serif;
    }
    #vaakya-panel.vaakya-hidden { display: none; }
    .vq-header {
      padding: 12px 16px; background: ${primaryColor}; color: #fff;
      font-size: 13px; font-weight: 600; display: flex; justify-content: space-between;
      align-items: center;
    }
    .vq-tabs { display: flex; border-bottom: 1px solid #e5e7eb; }
    .vq-tab {
      flex: 1; padding: 8px; font-size: 12px; font-weight: 500;
      border: none; background: none; cursor: pointer; color: #6b7280;
      border-bottom: 2px solid transparent;
    }
    .vq-tab.active { color: ${primaryColor}; border-bottom-color: ${primaryColor}; }
    .vq-body { flex: 1; overflow-y: auto; padding: 12px 16px; }
    .vq-input-row { display: flex; gap: 8px; padding: 12px 16px; border-top: 1px solid #e5e7eb; }
    .vq-input {
      flex: 1; border: 1px solid #d1d5db; border-radius: 8px;
      padding: 8px 12px; font-size: 13px; outline: none;
    }
    .vq-input:focus { border-color: ${primaryColor}; }
    .vq-send-btn {
      padding: 8px 16px; background: ${primaryColor}; color: #fff;
      border: none; border-radius: 8px; font-size: 13px; cursor: pointer;
    }
    .vq-send-btn:disabled { opacity: .5; cursor: not-allowed; }
    .vq-mic-wrap { display: flex; flex-direction: column; align-items: center; padding: 24px 0; gap: 12px; }
    .vq-mic-btn {
      width: 64px; height: 64px; border-radius: 50%; border: none; cursor: pointer;
      background: ${primaryColor}; color: #fff; font-size: 28px;
      display: flex; align-items: center; justify-content: center;
      transition: background .15s;
    }
    .vq-mic-btn.recording { background: #ef4444; animation: vq-pulse 1s infinite; }
    @keyframes vq-pulse { 0%,100% { transform: scale(1); } 50% { transform: scale(1.08); } }
    .vq-mic-status { font-size: 12px; color: #6b7280; }
    .vq-mic-deny { font-size: 12px; color: #ef4444; text-align: center; padding: 8px; }
    .vq-message { padding: 8px 12px; border-radius: 8px; font-size: 13px; margin-bottom: 8px; }
    .vq-message.user { background: ${primaryColor}; color: #fff; margin-left: 24px; }
    .vq-message.bot { background: #f3f4f6; color: #111; margin-right: 24px; }
    .vq-meta { font-size: 11px; color: #9ca3af; margin-top: 4px; }
    .vq-audio-btn {
      margin-top: 6px; font-size: 11px; padding: 4px 8px;
      border: 1px solid #d1d5db; border-radius: 6px; background: none; cursor: pointer;
    }
    .vq-lang-badge {
      display: inline-block; font-size: 10px; padding: 1px 5px;
      background: #e5e7eb; border-radius: 4px; margin-left: 4px;
    }
  `
  document.head.appendChild(s)
}

export function createButton() {
  const btn = document.createElement('button')
  btn.id = 'vaakya-btn'
  btn.title = 'Ask Vaakya'
  btn.innerHTML = '🎙'
  return btn
}

export function createPanel(appName) {
  const panel = document.createElement('div')
  panel.id = 'vaakya-panel'
  panel.classList.add('vaakya-hidden')
  panel.innerHTML = `
    <div class="vq-header">
      <span>${appName || 'Vaakya Assistant'}</span>
      <span style="font-size:10px;opacity:.7">powered by Vaakya</span>
    </div>
    <div class="vq-tabs">
      <button class="vq-tab active" data-mode="text">Text</button>
      <button class="vq-tab" data-mode="voice">Voice</button>
    </div>
    <div class="vq-body" id="vaakya-messages"></div>
    <div id="vaakya-text-bar" class="vq-input-row">
      <input class="vq-input" id="vaakya-text-input" placeholder="Ask anything…" />
      <button class="vq-send-btn" id="vaakya-send-btn">Send</button>
    </div>
    <div id="vaakya-voice-bar" class="vq-mic-wrap" style="display:none">
      <button class="vq-mic-btn" id="vaakya-mic-btn">🎤</button>
      <span class="vq-mic-status" id="vaakya-mic-status">Tap to record</span>
    </div>
  `
  return panel
}

export function addMessage(messagesEl, text, role, meta = null) {
  const el = document.createElement('div')
  el.className = `vq-message ${role}`
  el.textContent = text
  if (meta) {
    const m = document.createElement('div')
    m.className = 'vq-meta'
    m.innerHTML = meta
    el.appendChild(m)
  }
  messagesEl.appendChild(el)
  messagesEl.scrollTop = messagesEl.scrollHeight
  return el
}

export function addAudioButton(parentEl, audioUrl) {
  const btn = document.createElement('button')
  btn.className = 'vq-audio-btn'
  btn.textContent = '▶ Play response'
  btn.onclick = () => { new Audio(audioUrl).play().catch(() => { btn.textContent = '⚠ Audio unavailable' }) }
  parentEl.appendChild(btn)
}
