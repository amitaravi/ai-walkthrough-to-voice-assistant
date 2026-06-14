'use strict';

// Service worker — orchestrates recording lifecycle via an offscreen document.
//
// Event capture architecture:
//   - Content script writes click events to chrome.storage.session after each click
//   - Background reads from storage when requestInteractionLog arrives
//   - No fragile getLog message round-trip; storage is always available

const OFFSCREEN_URL = chrome.runtime.getURL('offscreen.html');

// ── Offscreen document helpers ────────────────────────────────────────────────

async function ensureOffscreenDocument() {
  const existing = await chrome.runtime.getContexts({
    contextTypes: ['OFFSCREEN_DOCUMENT'],
    documentUrls: [OFFSCREEN_URL],
  });
  if (existing.length > 0) return;
  await chrome.offscreen.createDocument({
    url: 'offscreen.html',
    reasons: ['USER_MEDIA'],
    justification: 'Record tab audio/video for Vaakya walkthrough upload',
  });
}

async function closeOffscreenDocument() {
  const existing = await chrome.runtime.getContexts({
    contextTypes: ['OFFSCREEN_DOCUMENT'],
    documentUrls: [OFFSCREEN_URL],
  });
  if (existing.length > 0) await chrome.offscreen.closeDocument();
}

function sendToPopup(payload) {
  chrome.runtime.sendMessage({ type: 'statusUpdate', ...payload }).catch(() => {});
}

// ── Message router ────────────────────────────────────────────────────────────

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.target === 'offscreen') return;

  switch (msg.type) {
    case 'startRecording':
      handleStart(msg)
        .then(() => sendResponse({ ok: true }))
        .catch(e => sendResponse({ error: e.message }));
      return true;

    case 'stopRecording':
      handleStop()
        .then(() => sendResponse({ ok: true }))
        .catch(e => sendResponse({ error: e.message }));
      return true;

    case 'getState':
      chrome.storage.session.get(['recordingState']).then(({ recordingState }) => {
        sendResponse(recordingState || { status: 'idle' });
      });
      return true;

    case 'statusUpdate':
      chrome.storage.session.set({ recordingState: msg });
      sendToPopup(msg);
      sendResponse({ ok: true });
      return false;

    // Offscreen asks for the interaction log.
    // We read it directly from session storage — no content-script message needed.
    case 'requestInteractionLog':
      chrome.storage.session.get(['sessionKey', 'targetTabId']).then(async (stored) => {
        const key = stored.sessionKey;
        if (!key) {
          console.warn('[background] requestInteractionLog: no sessionKey in storage');
          sendResponse({ events: [] });
          return;
        }
        const result = await chrome.storage.session.get([key]);
        const events = result[key] || [];
        console.log(`[background] requestInteractionLog: ${events.length} events from storage key "${key}"`);
        sendResponse({ session_id: key, events });
        // Clean up the per-recording key
        chrome.storage.session.remove([key]).catch(() => {});
      });
      return true;

    case 'recordingDone':
      closeOffscreenDocument().catch(() => {});
      sendResponse({ ok: true });
      return false;
  }
});

// ── Content script injection ──────────────────────────────────────────────────

async function ensureContentScript(tabId) {
  let alive = false;
  try {
    const pong = await chrome.tabs.sendMessage(tabId, { type: 'ping' });
    alive = pong?.ok === true;
  } catch {
    alive = false;
  }

  if (alive) {
    console.log('[background] content.js already live in tab', tabId);
    return;
  }

  try {
    await chrome.scripting.executeScript({
      target: { tabId, allFrames: false },
      files: ['content.js'],
    });
    await new Promise(r => setTimeout(r, 150));
    console.log('[background] content.js injected into tab', tabId);
  } catch (e) {
    console.warn('[background] Could not inject content script:', e.message);
  }
}

// ── Start recording ───────────────────────────────────────────────────────────

async function handleStart({ appId, tabId }) {
  const { recordingState } = await chrome.storage.session.get(['recordingState']);
  if (recordingState?.status === 'recording') throw new Error('Already recording');

  const stored = await chrome.storage.local.get(['apiUrl', 'apiKey', 'appId']);
  const targetAppId = appId || stored.appId;
  if (!targetAppId) throw new Error('No app selected — open Settings and choose an app');

  const apiUrl = (stored.apiUrl || 'http://localhost:8000').replace(/\/$/, '');
  const apiKey = stored.apiKey || 'vaakya-dev-key';

  const streamId = await new Promise((resolve, reject) => {
    chrome.tabCapture.getMediaStreamId({ targetTabId: tabId }, (id) => {
      if (chrome.runtime.lastError) reject(new Error(chrome.runtime.lastError.message));
      else resolve(id);
    });
  });

  await ensureOffscreenDocument();

  // Unique key for this recording's events in session storage
  const sessionKey = `vaakya_events_${tabId}_${Date.now()}`;

  await chrome.storage.session.set({
    targetTabId: tabId,
    sessionKey,
    recordingState: { status: 'recording' },
  });

  await ensureContentScript(tabId);

  // Send startLogging WITH the sessionKey so content script knows where to write events
  try {
    const resp = await chrome.tabs.sendMessage(tabId, { type: 'startLogging', sessionKey });
    console.log('[background] startLogging OK:', resp);
  } catch (e) {
    console.warn('[background] startLogging failed (page may be protected):', e.message);
  }

  chrome.runtime.sendMessage({
    target: 'offscreen',
    type: 'startRecording',
    streamId,
    appId: targetAppId,
    apiUrl,
    apiKey,
  }).catch(e => console.error('[background] Could not start offscreen recording:', e));
}

// ── Stop recording ────────────────────────────────────────────────────────────

async function handleStop() {
  const { recordingState, targetTabId } = await chrome.storage.session.get([
    'recordingState', 'targetTabId',
  ]);
  if (recordingState?.status !== 'recording') throw new Error('Not currently recording');

  if (targetTabId) {
    chrome.tabs.sendMessage(targetTabId, { type: 'stopLogging' }).catch(() => {});
  }

  chrome.runtime.sendMessage({
    target: 'offscreen',
    type: 'stopRecording',
  }).catch(e => console.error('[background] Could not stop offscreen recording:', e));

  await chrome.storage.session.set({ recordingState: { status: 'uploading' } });
}
