'use strict';

const recordBtn   = document.getElementById('recordBtn');
const appSelect   = document.getElementById('appSelect');
const statusBox   = document.getElementById('statusBox');
const statusText  = document.getElementById('statusText');
const progressBar = document.getElementById('progressBar');

let isRecording = false;

// ── Initialise ────────────────────────────────────────────────────────────────

async function init() {
  await loadApps();
  await syncState();
}

async function loadApps() {
  const stored = await chrome.storage.local.get(['apiUrl', 'apiKey', 'orgId', 'appId', 'apps']);

  // Show cached list immediately so the popup feels fast
  if (stored.apps?.length > 0) {
    populateSelect(stored.apps, stored.appId);
  }

  // Refresh from API in background
  const apiUrl = (stored.apiUrl || 'http://localhost:8000').replace(/\/$/, '');
  const apiKey = stored.apiKey || 'vaakya-dev-key';
  const orgId  = stored.orgId;

  if (!orgId) {
    if (!stored.apps?.length) {
      appSelect.innerHTML = '<option value="">Configure org in ⚙ Settings</option>';
    }
    return;
  }

  try {
    const resp = await fetch(`${apiUrl}/orgs/${orgId}/apps`, {
      headers: { 'X-API-Key': apiKey },
    });
    if (resp.ok) {
      const data = await resp.json();
      const apps = Array.isArray(data) ? data : (data.items || []);
      await chrome.storage.local.set({ apps });
      populateSelect(apps, stored.appId);
    }
  } catch {
    // Offline — use cached list (already shown above)
  }
}

function populateSelect(apps, selectedId) {
  appSelect.innerHTML = '';
  if (apps.length === 0) {
    appSelect.innerHTML = '<option value="">No apps — create one in Dashboard</option>';
    return;
  }
  apps.forEach(app => {
    const opt = document.createElement('option');
    opt.value = app.id;
    opt.textContent = app.name;
    if (app.id === selectedId) opt.selected = true;
    appSelect.appendChild(opt);
  });
}

async function syncState() {
  try {
    const state = await chrome.runtime.sendMessage({ type: 'getState' });
    applyState(state || { status: 'idle' });
  } catch {
    applyState({ status: 'idle' });
  }
}

// ── State machine ─────────────────────────────────────────────────────────────

function applyState(state) {
  const s = state.status || 'idle';
  statusBox.className = `status-box ${s}`;
  progressBar.classList.remove('visible');

  switch (s) {
    case 'recording':
      isRecording = true;
      recordBtn.className = 'record-btn recording';
      recordBtn.textContent = '⏹  Stop Recording';
      recordBtn.disabled = false;
      statusText.textContent = 'Recording… narrate the flow, then click Stop.';
      break;

    case 'uploading':
      isRecording = false;
      recordBtn.className = 'record-btn';
      recordBtn.textContent = 'Uploading…';
      recordBtn.disabled = true;
      statusText.textContent = 'Uploading video to Vaakya…';
      progressBar.classList.add('visible');
      break;

    case 'processing':
      isRecording = false;
      recordBtn.className = 'record-btn';
      recordBtn.textContent = 'Processing…';
      recordBtn.disabled = true;
      statusText.textContent = 'AI pipeline running — typically ~1 minute…';
      progressBar.classList.add('visible');
      break;

    case 'done': {
      isRecording = false;
      recordBtn.className = 'record-btn idle';
      recordBtn.textContent = '⏺  Start Recording';
      recordBtn.disabled = false;
      const stepMsg = state.stepCount ? ` (${state.stepCount} steps generated)` : '';
      statusText.textContent = `✓ KB updated${stepMsg} — ready for queries!`;
      break;
    }

    case 'error':
      isRecording = false;
      recordBtn.className = 'record-btn idle';
      recordBtn.textContent = '⏺  Start Recording';
      recordBtn.disabled = false;
      statusText.textContent = `✗ ${state.error || 'Unknown error'}`;
      break;

    default: // idle
      isRecording = false;
      recordBtn.className = 'record-btn idle';
      recordBtn.textContent = '⏺  Start Recording';
      recordBtn.disabled = false;
      statusText.textContent = 'Ready to record.';
  }
}

// ── Record button ─────────────────────────────────────────────────────────────

recordBtn.addEventListener('click', async () => {
  if (isRecording) {
    recordBtn.disabled = true;
    try {
      const result = await chrome.runtime.sendMessage({ type: 'stopRecording' });
      if (result?.error) applyState({ status: 'error', error: result.error });
      else applyState({ status: 'uploading' });
    } catch (e) {
      applyState({ status: 'error', error: e.message });
    }
    return;
  }

  const appId = appSelect.value;
  if (!appId) {
    statusText.textContent = 'Please select an app first.';
    return;
  }
  await chrome.storage.local.set({ appId });

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) {
    applyState({ status: 'error', error: 'No active tab found' });
    return;
  }

  recordBtn.disabled = true;
  try {
    const result = await chrome.runtime.sendMessage({
      type: 'startRecording',
      appId,
      tabId: tab.id,
    });
    if (result?.error) applyState({ status: 'error', error: result.error });
    else applyState({ status: 'recording' });
  } catch (e) {
    applyState({ status: 'error', error: e.message });
  }
});

// ── Settings link ─────────────────────────────────────────────────────────────

document.getElementById('optionsLink').addEventListener('click', e => {
  e.preventDefault();
  chrome.runtime.openOptionsPage();
});

// ── App select persistence ────────────────────────────────────────────────────

appSelect.addEventListener('change', () => {
  chrome.storage.local.set({ appId: appSelect.value });
});

// ── Status updates from background ───────────────────────────────────────────

chrome.runtime.onMessage.addListener(msg => {
  if (msg.type === 'statusUpdate') applyState(msg);
});

// Boot
init();
