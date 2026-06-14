import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: { 'X-API-Key': 'vaakya-dev-key' },
})

api.interceptors.response.use(
  res => res,
  err => {
    console.error('[Vaakya API]', err.config?.url, err.response?.status, err.response?.data)
    return Promise.reject(err)
  }
)

export const getOrgs = () =>
  api.get('/orgs')

export const getApps = (orgId) =>
  api.get(`/orgs/${orgId}/apps`)

export const createApp = (orgId, data) =>
  api.post(`/orgs/${orgId}/apps`, data)

export const getApp = (appId) =>
  api.get(`/apps/${appId}`)

export const updateApp = (appId, data) =>
  api.patch(`/apps/${appId}`, data)

export const uploadVideo = (appId, file, onProgress) => {
  const form = new FormData()
  form.append('video_file', file)
  return api.post(`/apps/${appId}/videos/upload`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: evt =>
      onProgress?.(evt.total ? Math.round((evt.loaded * 100) / evt.total) : 0),
  })
}

export const pollVideoStatus = (appId, videoId) =>
  api.get(`/apps/${appId}/videos/${videoId}/status`)

export const getKBEntries = (appId, page = 0, limit = 50) =>
  api.get(`/apps/${appId}/kb`, { params: { offset: page * limit, limit } })

export const deleteKBEntry = (appId, entryId) =>
  api.delete(`/apps/${appId}/kb/${entryId}`)

export const notifyUpdate = (appId) =>
  api.post(`/apps/${appId}/notify-update`)

export const queryText = (appId, query, language = 'en') =>
  api.post(`/apps/${appId}/query/text`, { query, language })

export const queryVoice = (appId, audioBlob, language = null) => {
  const form = new FormData()
  form.append('audio_file', audioBlob, 'recording.webm')
  if (language) form.append('language', language)
  return api.post(`/apps/${appId}/query/voice`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export const getKBVersions = (appId) =>
  api.get(`/apps/${appId}/kb/versions`)

export const getKBVersionEntries = (appId, versionId) =>
  api.get(`/apps/${appId}/kb/versions/${versionId}/entries`)

export const getAnalytics = (appId) =>
  api.get(`/apps/${appId}/analytics/overview`)

export const getQueries = (appId) =>
  api.get(`/apps/${appId}/queries`)

export default api
