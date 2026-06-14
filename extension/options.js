'use strict';

const apiUrlInput    = document.getElementById('apiUrl');
const apiKeyInput    = document.getElementById('apiKey');
const orgIdInput     = document.getElementById('orgId');
const defaultAppSel  = document.getElementById('defaultApp');
const saveBtn        = document.getElementById('saveBtn');
const testBtn        = document.getElementById('testBtn');
const loadAppsBtn    = document.getElementById('loadAppsBtn');
const statusEl       = document.getElementById('status');

function showStatus(msg, type = 'info') {
  statusEl.textContent = msg;
  statusEl.className = type;
}

function clearStatus() {
  statusEl.className = '';
  statusEl.textContent = '';
}

// ── Load saved settings on page open ─────────────────────────────────────────

async function loadSettings() {
  const stored = await chrome.storage.local.get(['apiUrl', 'apiKey', 'orgId', 'appId', 'apps']);
  apiUrlInput.value = stored.apiUrl || 'http://localhost:8000';
  apiKeyInput.value = stored.apiKey || 'vaakya-dev-key';
  orgIdInput.value  = stored.orgId  || '';
  if (stored.apps?.length > 0) {
    populateApps(stored.apps, stored.appId);
  }
}

function populateApps(apps, selectedId) {
  defaultAppSel.innerHTML = '';
  const placeholder = document.createElement('option');
  placeholder.value = '';
  placeholder.textContent = '— Select default app —';
  defaultAppSel.appendChild(placeholder);

  apps.forEach(app => {
    const opt = document.createElement('option');
    opt.value = app.id;
    opt.textContent = app.name;
    if (app.id === selectedId) opt.selected = true;
    defaultAppSel.appendChild(opt);
  });
}

// ── Save ──────────────────────────────────────────────────────────────────────

saveBtn.addEventListener('click', async () => {
  clearStatus();
  const apiUrl = apiUrlInput.value.trim().replace(/\/$/, '');
  const apiKey = apiKeyInput.value.trim();
  const orgId  = orgIdInput.value.trim();
  const appId  = defaultAppSel.value;

  if (!apiUrl) { showStatus('API URL is required.', 'err'); return; }
  if (!apiKey) { showStatus('API Key is required.', 'err'); return; }

  await chrome.storage.local.set({ apiUrl, apiKey, orgId, appId });
  showStatus('Settings saved!', 'ok');
  setTimeout(clearStatus, 2500);
});

// ── Test connection ───────────────────────────────────────────────────────────

testBtn.addEventListener('click', async () => {
  const apiUrl = apiUrlInput.value.trim().replace(/\/$/, '') || 'http://localhost:8000';
  const apiKey = apiKeyInput.value.trim() || 'vaakya-dev-key';

  showStatus('Connecting…', 'info');
  try {
    const resp = await fetch(`${apiUrl}/health`, {
      headers: { 'X-API-Key': apiKey },
    });
    if (resp.ok) {
      const data = await resp.json().catch(() => ({}));
      showStatus(`Connected ✓  ${JSON.stringify(data)}`, 'ok');
    } else {
      showStatus(`Server returned HTTP ${resp.status}`, 'err');
    }
  } catch (e) {
    showStatus(`Connection failed: ${e.message}`, 'err');
  }
});

// ── Load apps from API ────────────────────────────────────────────────────────

loadAppsBtn.addEventListener('click', async () => {
  clearStatus();
  const apiUrl = apiUrlInput.value.trim().replace(/\/$/, '') || 'http://localhost:8000';
  const apiKey = apiKeyInput.value.trim() || 'vaakya-dev-key';
  const orgId  = orgIdInput.value.trim();

  if (!orgId) { showStatus('Enter an Org ID first.', 'err'); return; }

  showStatus('Loading apps…', 'info');
  try {
    const resp = await fetch(`${apiUrl}/orgs/${orgId}/apps`, {
      headers: { 'X-API-Key': apiKey },
    });
    if (!resp.ok) {
      showStatus(`Failed to load apps: HTTP ${resp.status}`, 'err');
      return;
    }
    const data = await resp.json();
    const apps = Array.isArray(data) ? data : (data.items || []);
    if (apps.length === 0) {
      showStatus('No apps found for this org — create one in the Dashboard first.', 'err');
      return;
    }
    const { appId } = await chrome.storage.local.get(['appId']);
    populateApps(apps, appId);
    await chrome.storage.local.set({ apps });
    showStatus(`Loaded ${apps.length} app(s). Select your default app then Save.`, 'ok');
  } catch (e) {
    showStatus(`Error: ${e.message}`, 'err');
  }
});

// Boot
loadSettings();
