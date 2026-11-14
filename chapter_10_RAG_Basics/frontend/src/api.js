const BASE = '/api'

/**
 * Shared fetch wrapper. On a non-2xx response the backend sends `{detail: "..."}`,
 * so we surface that message instead of a bare status code.
 */
async function request(path, { method = 'GET', body, signal } = {}) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      signal,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (err) {
    if (err?.name === 'AbortError') throw err
    throw new Error(
      `Cannot reach the API at ${BASE}${path}. Is the backend running on http://127.0.0.1:8000? (${err.message})`,
    )
  }

  const raw = await res.text()
  let payload = null
  if (raw) {
    try {
      payload = JSON.parse(raw)
    } catch {
      payload = null
    }
  }

  if (!res.ok) {
    const detail =
      payload && typeof payload.detail === 'string' && payload.detail.trim()
        ? payload.detail
        : payload && payload.detail
          ? JSON.stringify(payload.detail)
          : raw?.slice(0, 400) || `HTTP ${res.status} ${res.statusText}`
    throw new Error(detail)
  }

  return payload
}

export const getHealth = () => request('/health')

export const ingestPdf = () => request('/ingest', { method: 'POST' })

export const getChunks = ({ limit = 200, offset = 0 } = {}) =>
  request(`/chunks?limit=${encodeURIComponent(limit)}&offset=${encodeURIComponent(offset)}`)

export const searchChunks = (query, topK) =>
  request('/search', { method: 'POST', body: { query, topK } })

export const askQuestion = (query, topK) =>
  request('/ask', { method: 'POST', body: { query, topK } })
