'use strict';

// Offscreen document — the only context where MediaRecorder can run in MV3.
// Receives a tab stream ID from the background SW, captures via getUserMedia,
// records to webm, then handles upload + status polling directly.

let recorder = null;
let chunks = [];
let config = null; // { appId, apiUrl, apiKey }

// ── Message handler ───────────────────────────────────────────────────────────

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.target !== 'offscreen') return;

  switch (msg.type) {
    case 'startRecording':
      startRecording(msg)
        .then(() => sendResponse({ ok: true }))
        .catch(e => {
          console.error('[offscreen] startRecording failed:', e);
          relay({ status: 'error', error: e.message });
          sendResponse({ error: e.message });
        });
      return true;

    case 'stopRecording':
      stopRecording();
      sendResponse({ ok: true });
      return false;
  }
});

// ── Recording ─────────────────────────────────────────────────────────────────

async function startRecording({ streamId, appId, apiUrl, apiKey }) {
  chunks = [];
  config = { appId, apiUrl, apiKey };

  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      mandatory: {
        chromeMediaSource: 'tab',
        chromeMediaSourceId: streamId,
      }
    },
    video: {
      mandatory: {
        chromeMediaSource: 'tab',
        chromeMediaSourceId: streamId,
        maxWidth: 1920,
        maxHeight: 1080,
      }
    }
  });

  const preferredMime = 'video/webm;codecs=vp9,opus';
  const mimeType = MediaRecorder.isTypeSupported(preferredMime) ? preferredMime : 'video/webm';
  recorder = new MediaRecorder(stream, { mimeType });

  recorder.ondataavailable = (e) => {
    if (e.data && e.data.size > 0) chunks.push(e.data);
  };

  recorder.onstop = () => {
    stream.getTracks().forEach(t => t.stop());
    handleUploadAndPoll().catch(e => {
      relay({ status: 'error', error: `Upload error: ${e.message}` });
      chrome.runtime.sendMessage({ type: 'recordingDone' }).catch(() => {});
    });
  };

  recorder.start(1000); // collect chunks every second
}

function stopRecording() {
  if (recorder && recorder.state !== 'inactive') {
    recorder.stop();
  }
}

// ── Upload + poll ─────────────────────────────────────────────────────────────

async function handleUploadAndPoll() {
  const { appId, apiUrl, apiKey } = config;

  relay({ status: 'uploading' });

  // Ask background to retrieve the interaction log from the content script
  let interactionLog = null;
  try {
    const logResp = await chrome.runtime.sendMessage({ type: 'requestInteractionLog' });
    if (logResp?.events?.length > 0) {
      interactionLog = { ...logResp, app_id: appId };
    }
  } catch (e) {
    console.warn('[offscreen] Could not get interaction log:', e);
  }

  // Build multipart form
  const mimeType = recorder?.mimeType || 'video/webm';
  const blob = new Blob(chunks, { type: mimeType });
  const formData = new FormData();
  formData.append('video_file', blob, 'recording.webm');
  if (interactionLog) {
    formData.append('interaction_log', JSON.stringify(interactionLog));
  }

  // Upload
  let videoId;
  const uploadResp = await fetch(`${apiUrl}/apps/${appId}/videos/upload`, {
    method: 'POST',
    headers: { 'X-API-Key': apiKey },
    body: formData,
  });

  if (!uploadResp.ok) {
    const text = await uploadResp.text().catch(() => '');
    throw new Error(`HTTP ${uploadResp.status} — ${text.slice(0, 200)}`);
  }

  const uploadData = await uploadResp.json();
  videoId = uploadData.video_id;

  relay({ status: 'processing', videoId });

  // Poll until completed or failed (max 10 minutes)
  for (let i = 0; i < 120; i++) {
    await sleep(5000);
    try {
      const statusResp = await fetch(
        `${apiUrl}/apps/${appId}/videos/${videoId}/status`,
        { headers: { 'X-API-Key': apiKey } }
      );
      if (!statusResp.ok) continue;
      const statusData = await statusResp.json();

      if (statusData.status === 'completed') {
        relay({ status: 'done', stepCount: statusData.step_count, videoId });
        break;
      }
      if (statusData.status === 'failed') {
        relay({ status: 'error', error: statusData.error_message || 'Pipeline failed' });
        break;
      }
    } catch (e) {
      console.warn('[offscreen] poll error:', e.message);
    }
  }

  chrome.runtime.sendMessage({ type: 'recordingDone' }).catch(() => {});
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function relay(payload) {
  chrome.runtime.sendMessage({ type: 'statusUpdate', ...payload }).catch(() => {});
}

function sleep(ms) {
  return new Promise(r => setTimeout(r, ms));
}
