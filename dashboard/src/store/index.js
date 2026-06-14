import { create } from 'zustand'
import * as api from '../api'

const useStore = create((set, get) => ({
  orgId: null,
  apps: [],
  currentApp: null,
  kbEntries: [],
  kbPage: 0,
  queries: [],  // last 5 queries in the current session
  loading: false,
  error: null,

  setError: error => set({ error }),

  fetchApps: async () => {
    set({ loading: true, error: null })
    try {
      const { data: orgs } = await api.getOrgs()
      if (!orgs.length) throw new Error('No organisations found — run: python -m scripts.seed')
      const orgId = orgs[0].id
      const { data: apps } = await api.getApps(orgId)
      set({ orgId, apps })
    } catch (err) {
      set({ error: err.response?.data?.detail || err.message || 'Failed to load apps' })
    } finally {
      set({ loading: false })
    }
  },

  createApp: async (name, platform) => {
    const { orgId } = get()
    if (!orgId) return null
    set({ loading: true, error: null })
    try {
      const { data } = await api.createApp(orgId, { name, platform })
      set(s => ({ apps: [data, ...s.apps] }))
      return data
    } catch (err) {
      set({ error: err.response?.data?.detail || 'Failed to create app' })
      return null
    } finally {
      set({ loading: false })
    }
  },

  selectApp: async appId => {
    set({ loading: true, error: null, kbEntries: [], queries: [], kbPage: 0 })
    try {
      const { data } = await api.getApp(appId)
      set({ currentApp: data })
    } catch (err) {
      set({ error: err.response?.data?.detail || 'Failed to load app' })
    } finally {
      set({ loading: false })
    }
  },

  fetchKB: async (appId, page = 0) => {
    set({ loading: true })
    try {
      const { data } = await api.getKBEntries(appId, page)
      set({ kbEntries: data, kbPage: page })
    } catch (err) {
      set({ error: 'Failed to load knowledge base' })
    } finally {
      set({ loading: false })
    }
  },

  submitQuery: async (appId, queryText) => {
    set({ loading: true, error: null })
    try {
      const { data } = await api.queryText(appId, queryText)
      const result = { ...data, query: queryText }
      set(s => ({ queries: [result, ...s.queries].slice(0, 5) }))
      return result
    } catch (err) {
      set({ error: err.response?.data?.detail || 'Query failed — is the KB populated?' })
      return null
    } finally {
      set({ loading: false })
    }
  },

  submitVoiceQuery: async (appId, audioBlob) => {
    set({ loading: true, error: null })
    try {
      const { data } = await api.queryVoice(appId, audioBlob)
      // Keep `query` for backward compat with text result cards; voice cards use transcribed_text
      const result = { ...data, query: data.transcribed_text || `🎤 Voice (${data.detected_language || 'en'})` }
      set(s => ({ queries: [result, ...s.queries].slice(0, 5) }))
      return result
    } catch (err) {
      set({ error: err.response?.data?.detail || 'Voice query failed — is the KB populated?' })
      return null
    } finally {
      set({ loading: false })
    }
  },
}))

export default useStore
