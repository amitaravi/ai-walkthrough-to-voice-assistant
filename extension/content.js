'use strict';

// Re-injection safety: remove previous handlers left by an older injection
// (happens when the extension is reloaded while this tab is already open).
if (typeof window.__vaakya_cleanup__ === 'function') {
  try { window.__vaakya_cleanup__(); } catch { /* old context invalidated — OK */ }
}
if (typeof window.__vaakya_click_handler__ === 'function') {
  document.removeEventListener('click', window.__vaakya_click_handler__, { capture: true });
  window.__vaakya_click_handler__ = null;
}

// ── State ─────────────────────────────────────────────────────────────────────

let events         = [];
let isLogging      = false;
let sessionId      = null;
let sessionKey     = null; // chrome.storage.session key passed by background

// ── Helpers ───────────────────────────────────────────────────────────────────

function generateUUID() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = (Math.random() * 16) | 0;
    return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16);
  });
}

function getXPath(el) {
  if (!el || el.nodeType !== Node.ELEMENT_NODE) return '';
  if (el === document.documentElement) return '/html';
  if (el === document.body) return '/html/body';
  const parts = [];
  let node = el;
  while (node && node.nodeType === Node.ELEMENT_NODE && node !== document.documentElement) {
    let idx = 1;
    let sib = node.previousElementSibling;
    while (sib) { if (sib.tagName === node.tagName) idx++; sib = sib.previousElementSibling; }
    parts.unshift(`${node.tagName.toLowerCase()}[${idx}]`);
    node = node.parentElement;
  }
  return '/html/' + parts.join('/');
}

// ── Click capture ─────────────────────────────────────────────────────────────

function handleClick(e) {
  if (!isLogging) return;
  const el = e.target;

  // Never capture values from form fields
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)) return;

  const rawText = (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
  const event = {
    t:      Date.now(),
    tag:    el.tagName.toLowerCase(),
    text:   rawText.slice(0, 100) || null,
    aria:   el.getAttribute('aria-label') || el.getAttribute('title') || null,
    action: 'click',
    xpath:  getXPath(el),
  };
  events.push(event);

  // Write the updated events array to session storage so background can read
  // it without needing a message round-trip. Failures here are non-fatal.
  if (sessionKey) {
    chrome.storage.session.set({ [sessionKey]: events }).catch(() => {});
  }
}

// ── Message handler ───────────────────────────────────────────────────────────

function onMessage(msg, _sender, sendResponse) {
  switch (msg.type) {

    case 'ping':
      sendResponse({ ok: true });
      return false;

    case 'startLogging':
      events     = [];
      isLogging  = true;
      sessionId  = generateUUID();
      sessionKey = msg.sessionKey || null;

      // Write an empty array immediately so background knows logging started
      if (sessionKey) {
        chrome.storage.session.set({ [sessionKey]: [] }).catch(() => {});
      }

      document.addEventListener('click', handleClick, { capture: true });
      window.__vaakya_click_handler__ = handleClick;
      sendResponse({ ok: true, sessionId });
      return false;

    case 'getLog':
      // Fallback: return in-memory array (used if storage approach fails)
      sendResponse({ session_id: sessionId || generateUUID(), events: events.slice() });
      return false;

    case 'stopLogging':
      isLogging = false;
      document.removeEventListener('click', handleClick, { capture: true });
      window.__vaakya_click_handler__ = null;
      sendResponse({ ok: true });
      return false;
  }
}

chrome.runtime.onMessage.addListener(onMessage);

window.__vaakya_cleanup__ = () => {
  chrome.runtime.onMessage.removeListener(onMessage);
  if (isLogging) {
    document.removeEventListener('click', handleClick, { capture: true });
    window.__vaakya_click_handler__ = null;
    isLogging = false;
  }
};
