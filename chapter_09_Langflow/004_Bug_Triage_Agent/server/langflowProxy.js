/**
 * Vite dev-server middleware. The browser only ever talks to `/api/*`; this
 * layer calls Langflow (and, through the flow's API Request node, Jira) while
 * injecting the Jira Authorization header from `.env` server-side. That keeps
 * the credential out of the client bundle and avoids browser CORS entirely.
 */
import { Buffer } from 'node:buffer'

const DEFAULT_FLOW = '90eb6d17-9e0f-47d7-aab4-0d497d9b7147'
const DEFAULT_API_NODE = 'APIRequest-o0NkL'
const ISSUE_KEY = /^[A-Z][A-Z0-9_]*-\d+$/
const HEALTH_PATHS = ['/health', '/health_check']

// Langflow nests the Chat Output text differently across versions.
const TEXT_PATHS = [
  (p) => p?.outputs?.[0]?.outputs?.[0]?.results?.message?.text,
  (p) => p?.outputs?.[0]?.outputs?.[0]?.outputs?.message?.text,
  (p) => p?.outputs?.[0]?.outputs?.[0]?.results?.message?.data?.text,
  (p) => p?.outputs?.[0]?.outputs?.[0]?.outputs?.message?.data?.text,
]

const stripSlash = (value) => String(value || '').replace(/\/+$/, '')

function sendJson(res, status, body) {
  res.statusCode = status
  res.setHeader('Content-Type', 'application/json; charset=utf-8')
  res.setHeader('Cache-Control', 'no-store')
  res.end(JSON.stringify(body))
}

async function readJsonBody(req) {
  const chunks = []
  for await (const chunk of req) chunks.push(chunk)
  if (!chunks.length) return {}
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'))
  } catch {
    return {}
  }
}

/** Accepts either a pre-built base64 blob or email + token. Never logged. */
export function jiraAuthHeader(env = {}) {
  if (env.JIRA_AUTH_BASIC) return `Basic ${String(env.JIRA_AUTH_BASIC).trim()}`
  const email = String(env.JIRA_EMAIL || '').trim()
  const token = String(env.JIRA_API_TOKEN || '').trim()
  if (!email || !token) return ''
  return `Basic ${Buffer.from(`${email}:${token}`).toString('base64')}`
}

export function issueKeyFrom(text) {
  const match = /\b([A-Z][A-Z0-9_]*-\d+)\b/i.exec(String(text || ''))
  return match ? match[1].toUpperCase() : ''
}

function collectMessageText(node, found) {
  if (!node || typeof node !== 'object') return
  if (Array.isArray(node)) {
    node.forEach((child) => collectMessageText(child, found))
    return
  }
  const { message } = node
  if (typeof message === 'string' && message.trim()) found.push(message.trim())
  else if (message && typeof message.text === 'string' && message.text.trim()) found.push(message.text.trim())
  Object.values(node).forEach((child) => collectMessageText(child, found))
}

/** Pulls the agent's answer out of a Langflow run response. */
export function extractAnswerText(payload) {
  for (const read of TEXT_PATHS) {
    const value = read(payload)
    if (typeof value === 'string' && value.trim()) return value.trim()
  }
  const found = []
  collectMessageText(payload, found)
  return found.sort((a, b) => b.length - a.length)[0] || ''
}

async function probeLangflow(baseUrl, signal) {
  for (const path of HEALTH_PATHS) {
    try {
      const res = await fetch(`${baseUrl}${path}`, { signal })
      if (res.ok) return true
    } catch {
      return false
    }
  }
  return false
}

export function langflowProxy(env = {}) {
  const settings = {
    langflowUrl: stripSlash(env.LANGFLOW_URL || 'http://localhost:7860'),
    flow: env.LANGFLOW_FLOW || DEFAULT_FLOW,
    apiNodeId: env.LANGFLOW_API_NODE_ID || DEFAULT_API_NODE,
    apiKey: String(env.LANGFLOW_API_KEY || '').trim(),
    jiraBaseUrl: stripSlash(env.JIRA_BASE_URL || 'https://sanaitester4x.atlassian.net'),
    jiraAuth: jiraAuthHeader(env),
  }

  async function handleHealth(res) {
    const langflow = await probeLangflow(settings.langflowUrl, AbortSignal.timeout(2000))
    sendJson(res, 200, {
      langflow,
      langflowUrl: settings.langflowUrl,
      flow: settings.flow,
      jiraConfigured: Boolean(settings.jiraAuth),
      jiraBaseUrl: settings.jiraBaseUrl,
    })
  }

  async function handleTriage(req, res) {
    const body = await readJsonBody(req)

    // The message can be a bare key ("KAN-14") or prose ("triage KAN-14").
    const key = String(body.issueKey || issueKeyFrom(body.message) || '').trim().toUpperCase()
    if (!ISSUE_KEY.test(key)) {
      sendJson(res, 400, {
        error: key
          ? `"${key}" is not a Jira issue key. Use the PROJECT-123 format, e.g. KAN-14.`
          : 'No Jira issue key found. Type one, e.g. KAN-14.',
      })
      return
    }

    const issueUrl = `${settings.jiraBaseUrl}/rest/api/3/issue/${key}`
    const headers = [{ key: 'Accept', value: 'application/json' }]
    if (settings.jiraAuth) headers.push({ key: 'Authorization', value: settings.jiraAuth })

    const payload = {
      input_value: key,
      input_type: 'chat',
      output_type: 'chat',
      tweaks: {
        [settings.apiNodeId]: {
          url_input: issueUrl,
          method: 'GET',
          mode: 'URL',
          headers,
          include_httpx_metadata: false,
        },
      },
    }

    const startedAt = Date.now()
    let upstream
    try {
      upstream = await fetch(
        `${settings.langflowUrl}/api/v1/run/${encodeURIComponent(settings.flow)}?stream=false`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            ...(settings.apiKey ? { 'x-api-key': settings.apiKey } : {}),
          },
          body: JSON.stringify(payload),
          signal: AbortSignal.timeout(180_000),
        },
      )
    } catch (err) {
      const offline = err?.cause?.code === 'ECONNREFUSED' || err?.name === 'TimeoutError'
      sendJson(res, 502, {
        error: offline
          ? `Cannot reach Langflow at ${settings.langflowUrl}. Start Langflow, or set LANGFLOW_URL in .env.`
          : `Langflow request failed: ${err.message}`,
      })
      return
    }

    const text = await upstream.text()
    if (!upstream.ok) {
      sendJson(res, 502, {
        error: `Langflow returned HTTP ${upstream.status}.`,
        detail: text.slice(0, 2000),
      })
      return
    }

    let parsed
    try {
      parsed = JSON.parse(text)
    } catch {
      sendJson(res, 502, { error: 'Langflow returned a non-JSON response.', detail: text.slice(0, 2000) })
      return
    }

    sendJson(res, 200, {
      ok: true,
      issueKey: key,
      issueUrl: `${settings.jiraBaseUrl}/browse/${key}`,
      request: { method: 'GET', url: issueUrl },
      durationMs: Date.now() - startedAt,
      text: extractAnswerText(parsed),
      raw: parsed,
    })
  }

  return {
    name: 'langflow-triage-proxy',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const path = (req.url || '').split('?')[0]
        if (path !== '/api/health' && path !== '/api/triage') return next()

        try {
          if (path === '/api/health') return await handleHealth(res)
          if (req.method !== 'POST') return sendJson(res, 405, { error: 'Use POST for /api/triage.' })
          return await handleTriage(req, res)
        } catch (err) {
          sendJson(res, 500, { error: `Proxy error: ${err.message}` })
        }
      })
    },
  }
}
