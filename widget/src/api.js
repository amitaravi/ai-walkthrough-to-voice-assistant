/**
 * Vaakya widget API client.
 * All requests go to the same origin as the configured apiBase.
 */

export async function queryText(apiBase, appId, query, language = 'en', apiKey = null) {
  const headers = { 'Content-Type': 'application/json' }
  if (apiKey) headers['X-API-Key'] = apiKey

  const res = await fetch(`${apiBase}/apps/${appId}/query/text`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ query, language }),
  })
  if (!res.ok) throw new Error(`Text query failed: ${res.status}`)
  return res.json()
}

export async function queryVoice(apiBase, appId, audioBlob, language = null, apiKey = null) {
  const form = new FormData()
  form.append('audio_file', audioBlob, 'recording.webm')
  if (language) form.append('language', language)

  const headers = {}
  if (apiKey) headers['X-API-Key'] = apiKey

  const res = await fetch(`${apiBase}/apps/${appId}/query/voice`, {
    method: 'POST',
    headers,
    body: form,
  })
  if (!res.ok) throw new Error(`Voice query failed: ${res.status}`)
  return res.json()
}
