const TOKEN_KEY = 'qabuddy_token'

/**
 * Where the API lives.
 *
 * In development this is empty, so requests go to `/api` on the Vite dev server and
 * the proxy in vite.config.js forwards them - no CORS, no hard-coded host.
 *
 * In a split deployment (UI on Vercel, API on a droplet) that proxy does not exist,
 * so `VITE_API_BASE` must be set to the API's public origin, e.g.
 * `https://qabuddy-api.example.com`. See the deployment section of the README.
 */
export const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/+$/, '')

const BASE = `${API_BASE}/api`

const isLocalHost = ['localhost', '127.0.0.1'].includes(window.location.hostname)

/** True when this build has no way of reaching a backend at all. */
export const apiUnconfigured = !API_BASE && !isLocalHost

/** Raised on 401 so the UI can ask for the token instead of showing an error. */
export class AuthError extends Error {}

export const getToken = () => window.localStorage.getItem(TOKEN_KEY) || ''

export const setToken = (value) => {
  if (value) window.localStorage.setItem(TOKEN_KEY, value)
  else window.localStorage.removeItem(TOKEN_KEY)
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(`${BASE}${path}`, { ...options, headers })
  if (response.status === 401) throw new AuthError('invalid or missing API token')
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const body = await response.json()
      if (body.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      // keep the status text
    }
    throw new Error(detail)
  }
  return response.json()
}

const post = (path, body) =>
  request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

export const getHealth = () => request('/health')
export const getSources = () => request('/sources')
export const getStats = () => request('/stats')
export const getScheduler = () => request('/scheduler')
export const ask = (payload) => post('/ask', payload)
export const search = (payload) => post('/search', payload)
export const startIngest = (payload) => post('/ingest', payload)
export const getIngestStatus = () => request('/ingest/status')
export const getChunks = (sourceType, limit = 25) =>
  request(`/chunks?limit=${limit}${sourceType ? `&sourceType=${encodeURIComponent(sourceType)}` : ''}`)
